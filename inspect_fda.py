
import sqlite3
from pathlib import Path

from fda_client import (
    normalize_ingredient,
    build_search_query,
    is_fda_cache_valid
)

from classifier import get_pending_comments


BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "campaigns.db"


def inspect():

    connection = sqlite3.connect(
        DB_PATH.as_uri() + "?mode=ro",
        uri=True
    )

    try:

        print("\n--- FDA ENRICHMENT OVERVIEW ---")

        rows = connection.execute("""
            SELECT
                p.product_id,
                p.product_name,
                p.active_ingredient,
                f.normalized_ingredient,
                f.report_count,
                f.search_query,
                f.source_last_updated,
                f.fetched_at,
                f.status,
                f.error_message
            FROM products AS p
            LEFT JOIN fda_enrichment AS f
                ON p.product_id = f.product_id
            ORDER BY p.product_id
        """).fetchall()

        valid_records = 0

        for row in rows:

            (
                product_id,
                product_name,
                active_ingredient,
                normalized_ingredient,
                report_count,
                search_query,
                source_last_updated,
                fetched_at,
                status,
                error_message
            ) = row

            print("\n" + "=" * 50)

            print(f"Product ID: {product_id}")
            print(f"Product: {product_name}")

            print(
                f"Original ingredient: "
                f"{active_ingredient}"
            )

            print(
                f"Normalized ingredient: "
                f"{normalized_ingredient}"
            )

            if report_count is not None:

                print(
                    f"FDA report count: "
                    f"{report_count:,}"
                )

            else:

                print("FDA report count: Unavailable")

            print(f"Search query: {search_query}")
            print(f"Source last updated: {source_last_updated}")
            print(f"Fetched at: {fetched_at}")
            print(f"Status: {status or 'missing'}")
            print(f"Error: {error_message}")

            try:

                expected_ingredient = normalize_ingredient(
                    active_ingredient
                )

                expected_query = build_search_query(
                    expected_ingredient
                )

                cache_valid = is_fda_cache_valid(
                    connection,
                    product_id,
                    active_ingredient,
                    expected_ingredient,
                    expected_query
                )

            except ValueError:

                cache_valid = False

            print(f"Cache valid: {cache_valid}")

            valid_records += int(cache_valid)

        print("\n--- DATABASE INTEGRITY ---")

        product_count = connection.execute("""
            SELECT COUNT(*) FROM products
        """).fetchone()[0]

        fda_count = connection.execute("""
            SELECT COUNT(*) FROM fda_enrichment
        """).fetchone()[0]

        comment_count = connection.execute("""
            SELECT COUNT(*) FROM comments
        """).fetchone()[0]

        classification_count = connection.execute("""
            SELECT COUNT(*) FROM classifications
        """).fetchone()[0]

        pending_count = len(
            get_pending_comments(connection)
        )

        foreign_key_violations = connection.execute(
            "PRAGMA foreign_key_check"
        ).fetchall()

        integrity = connection.execute(
            "PRAGMA integrity_check"
        ).fetchone()[0]

        print(f"Products: {product_count}")
        print(f"FDA records: {fda_count}")
        print(f"Valid FDA records: {valid_records}")
        print(f"Comments: {comment_count}")
        print(f"Classifications: {classification_count}")
        print(f"Pending classifications: {pending_count}")

        print(
            "Foreign-key violations:",
            len(foreign_key_violations)
        )

        print(f"SQLite integrity: {integrity}")

        assert product_count == 3
        assert fda_count == product_count
        assert valid_records == product_count
        assert comment_count == 3464
        assert classification_count == 3464
        assert pending_count == 0
        assert not foreign_key_violations
        assert integrity == "ok"

        print("\nALL FDA INTEGRITY CHECKS PASSED")

    finally:

        connection.close()


if __name__ == "__main__":
    inspect()
