
import sqlite3
from pathlib import Path


BASE_DIR = Path(__file__).resolve().parent
SCHEMA_PATH = BASE_DIR / "schema.sql"


def verify():

    connection = sqlite3.connect(":memory:")

    try:

        connection.execute("PRAGMA foreign_keys = ON")

        connection.executescript(
            SCHEMA_PATH.read_text(encoding="utf-8")
        )

        # TEST 1: Table creation
        print("\n--- TEST 1: FDA table creation ---")

        table = connection.execute("""
            SELECT name
            FROM sqlite_master
            WHERE type = 'table'
            AND name = 'fda_enrichment'
        """).fetchone()

        assert table is not None

        print("PASS: FDA enrichment table created")

        # Create a simulated product
        connection.execute("""
            INSERT INTO products (
                product_id,
                product_name,
                category,
                form,
                active_ingredient,
                launch_date
            )
            VALUES (?, ?, ?, ?, ?, ?)
        """, (
            "TEST01",
            "Test Product",
            "Test category",
            "Tablets",
            "Diphenhydramine HCl 50 mg",
            "2025-01-01"
        ))

        def insert_result(
            status,
            count,
            error=None,
            product_id="TEST01"
        ):

            connection.execute("""
                INSERT INTO fda_enrichment (
                    product_id,
                    active_ingredient,
                    normalized_ingredient,
                    report_count,
                    search_query,
                    source_last_updated,
                    fetched_at,
                    status,
                    error_message
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                product_id,
                "Diphenhydramine HCl 50 mg",
                "DIPHENHYDRAMINE HYDROCHLORIDE",
                count,
                (
                    "patient.drug.openfda."
                    "substance_name.exact:"
                    '"DIPHENHYDRAMINE HYDROCHLORIDE"'
                ),
                "2026-10-28" if status == "success" else None,
                "2026-12-06T10:30:00+00:00",
                status,
                error
            ))

        def expect_rejection(*args, **kwargs):

            try:
                insert_result(*args, **kwargs)

            except sqlite3.IntegrityError:
                return

            raise AssertionError(
                "Invalid FDA record was accepted"
            )

        # TEST 2: Successful result
        print("\n--- TEST 2: Successful FDA result ---")

        insert_result("success", 401297)

        count = connection.execute("""
            SELECT report_count
            FROM fda_enrichment
            WHERE product_id = 'TEST01'
        """).fetchone()[0]

        assert count == 401297

        print("PASS: Valid report count stored")

        # TEST 3: Duplicate protection
        print("\n--- TEST 3: Duplicate enrichment ---")

        expect_rejection("success", 100)

        print("PASS: Duplicate product record rejected")

        connection.execute("DELETE FROM fda_enrichment")

        # TEST 4: No-results response
        print("\n--- TEST 4: No matching reports ---")

        insert_result("no_results", 0)

        print("PASS: Zero report count accepted")

        connection.execute("DELETE FROM fda_enrichment")

        # TEST 5: Failed response
        print("\n--- TEST 5: API failure ---")

        insert_result(
            "failed",
            None,
            "Simulated timeout"
        )

        count = connection.execute("""
            SELECT report_count
            FROM fda_enrichment
        """).fetchone()[0]

        assert count is None

        print("PASS: Failed request stored with NULL count")

        connection.execute("DELETE FROM fda_enrichment")

        # TEST 6: Invalid records
        print("\n--- TEST 6: Invalid FDA records ---")

        expect_rejection("success", -1)
        expect_rejection("success", None)
        expect_rejection("no_results", 100)
        expect_rejection("no_results", None)

        expect_rejection(
            "failed",
            0,
            "Simulated timeout"
        )

        expect_rejection("failed", None)
        expect_rejection("unknown", 100)

        print("PASS: Negative report count rejected")
        print("PASS: Inconsistent statuses rejected")
        print("PASS: Invalid status rejected")

        # TEST 7: Foreign-key protection
        print("\n--- TEST 7: Foreign-key protection ---")

        expect_rejection(
            "success",
            100,
            product_id="UNKNOWN999"
        )

        print("PASS: Unknown product ID rejected")

        # TEST 8: Database integrity
        print("\n--- TEST 8: Database integrity ---")

        assert connection.execute(
            "PRAGMA foreign_key_check"
        ).fetchall() == []

        assert connection.execute(
            "PRAGMA integrity_check"
        ).fetchone()[0] == "ok"

        print("PASS: No foreign-key violations")
        print("PASS: SQLite integrity check")

        print("\nALL FDA SCHEMA TESTS PASSED")

    finally:
        connection.close()


if __name__ == "__main__":
    verify()
