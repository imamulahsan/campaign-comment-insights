
import sqlite3

from datetime import datetime, timezone, timedelta
from pathlib import Path
from unittest.mock import patch

from fda_client import (
    normalize_ingredient,
    build_search_query,
    save_fda_enrichment,
    is_fda_cache_valid,
    enrich_products
)

from verify_import import process_delivery


BASE_DIR = Path(__file__).resolve().parent


FAKE_COUNTS = {
    "DIPHENHYDRAMINE HYDROCHLORIDE": 401297,
    "CALCIUM CARBONATE": 359787,
    "HYDROCORTISONE": 114667
}


def fake_fetch(normalized_ingredient):

    return {
        "report_count": FAKE_COUNTS[
            normalized_ingredient
        ],
        "search_query": build_search_query(
            normalized_ingredient
        ),
        "source_last_updated": "2026-10-28",
        "status": "success",
        "error_message": None
    }


def verify():

    connection = sqlite3.connect(":memory:")

    try:

        connection.execute("PRAGMA foreign_keys = ON")

        connection.executescript(
            (BASE_DIR / "schema.sql").read_text(
                encoding="utf-8"
            )
        )

        process_delivery(
            connection,
            BASE_DIR / "data" / "delivery_1"
        )

        # TEST 1: Initial enrichment
        print("\n--- TEST 1: Initial FDA enrichment ---")

        with patch(
            "fda_client.fetch_fda_report_count",
            side_effect=fake_fetch
        ) as mock_fetch:

            counts = enrich_products(
                connection,
                verbose=False
            )

            assert mock_fetch.call_count == 3

        assert counts["success"] == 3
        assert counts["failed"] == 0
        assert counts["api_requests"] == 3

        rows = connection.execute("""
            SELECT product_id, report_count
            FROM fda_enrichment
            ORDER BY product_id
        """).fetchall()

        assert rows == [
            ("P01", 401297),
            ("P02", 359787),
            ("P03", 114667)
        ]

        print("PASS: Three FDA results stored")
        print("PASS: Correct report counts persisted")

        # TEST 2: Reuse cached results
        print("\n--- TEST 2: Cache reuse ---")

        with patch(
            "fda_client.fetch_fda_report_count",
            side_effect=fake_fetch
        ) as mock_fetch:

            counts = enrich_products(
                connection,
                verbose=False
            )

            mock_fetch.assert_not_called()

        assert counts["cached"] == 3
        assert counts["api_requests"] == 0

        print("PASS: All three cached results reused")
        print("PASS: Zero additional API requests")

        # TEST 3: Expired cache
        print("\n--- TEST 3: Expired cache ---")

        old_timestamp = (
            datetime.now(timezone.utc)
            - timedelta(days=8)
        ).isoformat()

        connection.execute("""
            UPDATE fda_enrichment
            SET fetched_at = ?
            WHERE product_id = 'P01'
        """, (old_timestamp,))

        connection.commit()

        with patch(
            "fda_client.fetch_fda_report_count",
            side_effect=fake_fetch
        ) as mock_fetch:

            counts = enrich_products(
                connection,
                verbose=False
            )

            mock_fetch.assert_called_once_with(
                "DIPHENHYDRAMINE HYDROCHLORIDE"
            )

        assert counts["success"] == 1
        assert counts["cached"] == 2

        print("PASS: Expired result refreshed")
        print("PASS: Fresh results reused")

        # TEST 4: Changed ingredient metadata
        print("\n--- TEST 4: Ingredient change ---")

        connection.execute("""
            UPDATE products
            SET active_ingredient = ?
            WHERE product_id = 'P02'
        """, ("hydrocortisone 1%",))

        connection.commit()

        with patch(
            "fda_client.fetch_fda_report_count",
            side_effect=fake_fetch
        ) as mock_fetch:

            counts = enrich_products(
                connection,
                verbose=False
            )

            mock_fetch.assert_called_once_with(
                "HYDROCORTISONE"
            )

        assert counts["success"] == 1
        assert counts["cached"] == 2

        row = connection.execute("""
            SELECT
                active_ingredient,
                normalized_ingredient,
                report_count
            FROM fda_enrichment
            WHERE product_id = 'P02'
        """).fetchone()

        assert row == (
            "hydrocortisone 1%",
            "HYDROCORTISONE",
            114667
        )

        print("PASS: Changed ingredient detected")
        print("PASS: Outdated FDA result replaced")

        # Restore the original test product.
        connection.execute("""
            UPDATE products
            SET active_ingredient = ?
            WHERE product_id = 'P02'
        """, ("Calcium Carbonate 680mg",))

        connection.commit()

        # TEST 5: Failed request
        print("\n--- TEST 5: Failed FDA request ---")

        failed_response = {
            "report_count": None,
            "search_query": build_search_query(
                "CALCIUM CARBONATE"
            ),
            "source_last_updated": None,
            "status": "failed",
            "error_message": "Simulated API timeout"
        }

        with patch(
            "fda_client.fetch_fda_report_count",
            return_value=failed_response
        ) as mock_fetch:

            counts = enrich_products(
                connection,
                verbose=False
            )

            assert mock_fetch.call_count == 1

        assert counts["failed"] == 1
        assert counts["cached"] == 2

        row = connection.execute("""
            SELECT report_count, status
            FROM fda_enrichment
            WHERE product_id = 'P02'
        """).fetchone()

        assert row == (None, "failed")

        print("PASS: Failure persisted with NULL count")

        # TEST 6: Retry failed result
        print("\n--- TEST 6: Retry failed result ---")

        with patch(
            "fda_client.fetch_fda_report_count",
            side_effect=fake_fetch
        ) as mock_fetch:

            counts = enrich_products(
                connection,
                verbose=False
            )

            mock_fetch.assert_called_once_with(
                "CALCIUM CARBONATE"
            )

        assert counts["success"] == 1
        assert counts["cached"] == 2

        row = connection.execute("""
            SELECT
                report_count,
                status,
                error_message
            FROM fda_enrichment
            WHERE product_id = 'P02'
        """).fetchone()

        assert row == (
            359787,
            "success",
            None
        )

        print("PASS: Failed request retried successfully")
        print("PASS: Previous error cleared")

        # TEST 7: Confirmed no results
        print("\n--- TEST 7: Cache zero-result response ---")

        normalized = normalize_ingredient(
            "hydrocortisone 1%"
        )

        no_results = {
            "report_count": 0,
            "search_query": build_search_query(
                normalized
            ),
            "source_last_updated": None,
            "status": "no_results",
            "error_message": None
        }

        save_fda_enrichment(
            connection,
            "P03",
            "hydrocortisone 1%",
            normalized,
            no_results
        )

        with patch(
            "fda_client.fetch_fda_report_count",
            side_effect=fake_fetch
        ) as mock_fetch:

            counts = enrich_products(
                connection,
                verbose=False
            )

            mock_fetch.assert_not_called()

        assert counts["cached"] == 3

        print("PASS: Confirmed zero-result response cached")

        # TEST 8: Force refresh
        print("\n--- TEST 8: Force refresh ---")

        with patch(
            "fda_client.fetch_fda_report_count",
            side_effect=fake_fetch
        ) as mock_fetch:

            counts = enrich_products(
                connection,
                force_refresh=True,
                verbose=False
            )

            assert mock_fetch.call_count == 3

        assert counts["success"] == 3
        assert counts["cached"] == 0

        print("PASS: Manual refresh bypasses cache")

        # TEST 9: Unsupported ingredient
        print("\n--- TEST 9: Unsupported ingredient ---")

        connection.execute("""
            UPDATE products
            SET active_ingredient = ?
            WHERE product_id = 'P03'
        """, ("Unknown ingredient",))

        connection.commit()

        with patch(
            "fda_client.fetch_fda_report_count",
            side_effect=fake_fetch
        ) as mock_fetch:

            counts = enrich_products(
                connection,
                verbose=False
            )

            mock_fetch.assert_not_called()

        assert counts["failed"] == 1
        assert counts["cached"] == 2

        row = connection.execute("""
            SELECT report_count, status
            FROM fda_enrichment
            WHERE product_id = 'P03'
        """).fetchone()

        assert row == (None, "failed")

        print("PASS: Unsupported ingredient handled safely")
        print("PASS: No incorrect API query sent")

        # TEST 10: Database integrity
        print("\n--- TEST 10: Database integrity ---")

        assert connection.execute("""
            SELECT COUNT(*)
            FROM fda_enrichment
        """).fetchone()[0] == 3

        assert connection.execute("""
            SELECT COUNT(*)
            FROM comments
        """).fetchone()[0] == 3030

        assert connection.execute(
            "PRAGMA foreign_key_check"
        ).fetchall() == []

        assert connection.execute(
            "PRAGMA integrity_check"
        ).fetchone()[0] == "ok"

        print("PASS: No duplicate FDA records")
        print("PASS: Existing comments preserved")
        print("PASS: No foreign-key violations")
        print("PASS: SQLite integrity check")

        print("\nALL FDA PERSISTENCE TESTS PASSED")

    finally:
        connection.close()


if __name__ == "__main__":
    verify()
