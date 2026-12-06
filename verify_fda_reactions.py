
import sqlite3

from pathlib import Path
from unittest.mock import patch, Mock

from fda_reactions import (
    REACTION_FIELD,
    TOP_REACTIONS,
    fetch_fda_reactions,
    save_fda_reactions,
    is_reaction_cache_valid,
    enrich_product_reactions
)

from fda_client import build_search_query


BASE_DIR = Path(__file__).resolve().parent

INGREDIENT = "Diphenhydramine HCl 50 mg"
NORMALIZED = "DIPHENHYDRAMINE HYDROCHLORIDE"
QUERY = build_search_query(NORMALIZED)


def mock_response():
    response = Mock()

    response.status_code = 200

    response.json.return_value = {
        "meta": {
            "last_updated": "2026-10-28"
        },
        "results": [
            {"term": "HEADACHE", "count": 100},
            {"term": "NAUSEA", "count": 300},
            {"term": "FATIGUE", "count": 200}
        ]
    }

    return response


def verify():

    connection = sqlite3.connect(":memory:")

    connection.execute("PRAGMA foreign_keys=ON")

    connection.executescript(
        (BASE_DIR / "schema.sql").read_text(
            encoding="utf-8"
        )
    )

    connection.execute("""
        INSERT INTO products (
            product_id,
            product_name,
            active_ingredient
        )
        VALUES (?, ?, ?)
    """, ("P01", "Calmeryn Night", INGREDIENT))

    connection.commit()

    try:

        print("\n--- TEST 1: Valid reaction response ---")

        with patch(
            "fda_reactions.requests.get",
            return_value=mock_response()
        ) as request:

            result = fetch_fda_reactions(NORMALIZED)

            assert result["status"] == "success"
            assert len(result["reactions"]) == 3

            params = request.call_args.kwargs["params"]

            assert params["search"] == QUERY
            assert params["count"] == REACTION_FIELD
            assert params["limit"] == TOP_REACTIONS

        print("PASS: Valid reaction response and query")

        print("\n--- TEST 2: Reaction ranking ---")

        assert [
            row["reaction_term"]
            for row in result["reactions"]
        ] == ["NAUSEA", "FATIGUE", "HEADACHE"]

        assert [
            row["reaction_rank"]
            for row in result["reactions"]
        ] == [1, 2, 3]

        print("PASS: Reactions ranked by descending count")

        print("\n--- TEST 3: Database persistence ---")

        save_fda_reactions(
            connection,
            "P01",
            INGREDIENT,
            NORMALIZED,
            result
        )

        assert connection.execute("""
            SELECT COUNT(*) FROM fda_reaction_enrichment
        """).fetchone()[0] == 1

        assert connection.execute("""
            SELECT COUNT(*) FROM fda_reactions
        """).fetchone()[0] == 3

        print("PASS: Metadata and reactions saved")

        print("\n--- TEST 4: Cache reuse ---")

        assert is_reaction_cache_valid(
            connection,
            "P01",
            INGREDIENT,
            NORMALIZED,
            QUERY
        )

        with patch(
            "fda_reactions.requests.get"
        ) as request:

            counts = enrich_product_reactions(
                connection,
                verbose=False
            )

            request.assert_not_called()

        assert counts["cached"] == 1
        assert counts["api_requests"] == 0

        print("PASS: Cached reactions require no API calls")

        print("\n--- TEST 5: Expired cache ---")

        connection.execute("""
            UPDATE fda_reaction_enrichment
            SET fetched_at = '2000-01-01T00:00:00+00:00'
        """)

        connection.commit()

        assert not is_reaction_cache_valid(
            connection,
            "P01",
            INGREDIENT,
            NORMALIZED,
            QUERY
        )

        print("PASS: Expired snapshot rejected")

        print("\n--- TEST 6: Changed ingredient ---")

        save_fda_reactions(
            connection,
            "P01",
            INGREDIENT,
            NORMALIZED,
            result
        )

        assert not is_reaction_cache_valid(
            connection,
            "P01",
            "Changed ingredient",
            NORMALIZED,
            QUERY
        )

        print("PASS: Changed ingredient invalidates cache")

        print("\n--- TEST 7: Invalid reaction count ---")

        response = mock_response()

        response.json.return_value["results"][0]["count"] = -1

        with patch(
            "fda_reactions.requests.get",
            return_value=response
        ):

            invalid = fetch_fda_reactions(NORMALIZED)

        assert invalid["status"] == "failed"
        assert invalid["reactions"] == []

        print("PASS: Invalid reaction count rejected")

        print("\n--- TEST 8: Duplicate reaction term ---")

        response = mock_response()

        response.json.return_value["results"].append({
            "term": "HEADACHE",
            "count": 50
        })

        with patch(
            "fda_reactions.requests.get",
            return_value=response
        ):

            invalid = fetch_fda_reactions(NORMALIZED)

        assert invalid["status"] == "failed"

        print("PASS: Duplicate reaction rejected")

        print("\n--- TEST 9: Confirmed no results ---")

        response = Mock()

        response.status_code = 404

        response.json.return_value = {
            "error": {
                "code": "NOT_FOUND",
                "message": "No matches found!"
            }
        }

        with patch(
            "fda_reactions.requests.get",
            return_value=response
        ):

            empty = fetch_fda_reactions(NORMALIZED)

        assert empty["status"] == "no_results"
        assert empty["reactions"] == []

        print("PASS: No-results response handled")

        print("\n--- TEST 10: Network failure ---")

        import requests

        with patch(
            "fda_reactions.requests.get",
            side_effect=requests.Timeout
        ):

            failed = fetch_fda_reactions(NORMALIZED)

        assert failed["status"] == "failed"
        assert failed["error_message"]

        print("PASS: Timeout handled safely")

        print("\n--- TEST 11: Snapshot replacement ---")

        save_fda_reactions(
            connection,
            "P01",
            INGREDIENT,
            NORMALIZED,
            result
        )

        save_fda_reactions(
            connection,
            "P01",
            INGREDIENT,
            NORMALIZED,
            result
        )

        assert connection.execute("""
            SELECT COUNT(*) FROM fda_reactions
        """).fetchone()[0] == 3

        print("PASS: No duplicate reaction records")

        print("\n--- TEST 12: Transaction rollback ---")

        invalid_result = {
            **result,
            "reactions": [
                {
                    "reaction_term": "INVALID",
                    "reaction_count": -1,
                    "reaction_rank": 1
                }
            ]
        }

        before = connection.execute("""
            SELECT * FROM fda_reactions
            ORDER BY reaction_rank
        """).fetchall()

        try:

            save_fda_reactions(
                connection,
                "P01",
                INGREDIENT,
                NORMALIZED,
                invalid_result
            )

        except sqlite3.IntegrityError:

            pass

        else:

            raise AssertionError(
                "Invalid reaction should have failed"
            )

        after = connection.execute("""
            SELECT * FROM fda_reactions
            ORDER BY reaction_rank
        """).fetchall()

        assert before == after

        print("PASS: Previous snapshot preserved after rollback")

        print("\n--- TEST 13: Failed refresh ---")

        save_fda_reactions(
            connection,
            "P01",
            INGREDIENT,
            NORMALIZED,
            failed
        )

        assert connection.execute("""
            SELECT COUNT(*) FROM fda_reactions
        """).fetchone()[0] == 0

        assert not is_reaction_cache_valid(
            connection,
            "P01",
            INGREDIENT,
            NORMALIZED,
            QUERY
        )

        print("PASS: Failed snapshot remains retryable")

        print("\n--- TEST 14: Database integrity ---")

        assert connection.execute(
            "PRAGMA foreign_key_check"
        ).fetchall() == []

        assert connection.execute(
            "PRAGMA integrity_check"
        ).fetchone()[0] == "ok"

        print("PASS: Database integrity preserved")

        print("\nALL 14 FDA REACTION TESTS PASSED")

    finally:

        connection.close()


if __name__ == "__main__":
    verify()
