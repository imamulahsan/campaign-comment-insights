
import csv
import sqlite3

from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from classifier import (
    classify_pending_batches,
    calculate_text_hash,
    load_batch_prompt
)

from exporter import (
    CSV_COLUMNS,
    get_export_rows,
    export_classifications
)

from verify_import import process_delivery


BASE_DIR = Path(__file__).resolve().parent


def fake_classify_batch(
    client,
    model,
    comments,
    prompt
):
    """Simulate valid LLM classifications."""

    return {
        comment["comment_id"]: {
            "topic": "other",
            "sentiment": "neutral",
            "side_effect_flag": False,
            "reason": "Simulated classification."
        }
        for comment in comments
    }


def expect_value_error(function, *args):

    try:
        function(*args)

    except ValueError:
        return

    raise AssertionError("Expected ValueError")


def read_csv(path):

    with path.open(
        encoding="utf-8",
        newline=""
    ) as file:

        reader = csv.DictReader(file)

        return reader.fieldnames, list(reader)


def verify():

    connection = sqlite3.connect(":memory:")

    try:

        connection.execute("PRAGMA foreign_keys = ON")

        connection.executescript(
            (BASE_DIR / "schema.sql").read_text(
                encoding="utf-8"
            )
        )

        # Import both deliveries.

        process_delivery(
            connection,
            BASE_DIR / "data" / "delivery_1"
        )

        process_delivery(
            connection,
            BASE_DIR / "data" / "delivery_2"
        )

        # Simulate classification without API requests.

        with patch(
            "classifier.classify_batch",
            side_effect=fake_classify_batch
        ):

            counts = classify_pending_batches(
                connection,
                client=None,
                model="test-model",
                prompt=load_batch_prompt(),
                request_interval=0,
                verbose=False
            )

        assert counts["failed"] == 0

        # Create a known side-effect classification.

        connection.execute("""
            UPDATE classifications
            SET
                topic = 'side_effect',
                sentiment = 'negative',
                side_effect_flag = 1,
                needs_review = 1,
                reason = ?
            WHERE comment_id = 'CM000001'
        """, (
            'Reports dizziness, itching and "Übelkeit".',
        ))

        connection.commit()

        with TemporaryDirectory() as directory:

            output_path = (
                Path(directory)
                / "output"
                / "classified_comments.csv"
            )

            # TEST 1: Valid export rows
            print("\n--- TEST 1: Exportable rows ---")

            rows = get_export_rows(connection)

            assert len(rows) == 3464

            print("PASS: All 3464 classifications retrieved")

            # TEST 2: CSV creation
            print("\n--- TEST 2: CSV file creation ---")

            summary = export_classifications(
                connection,
                output_path
            )

            assert output_path.is_file()
            assert summary["exported"] == 3464

            headers, csv_rows = read_csv(output_path)

            assert headers == CSV_COLUMNS
            assert len(csv_rows) == 3464

            print("PASS: CSV created successfully")
            print("PASS: Exact required column names")
            print("PASS: All 3464 rows exported")

            # TEST 3: IDs and ordering
            print("\n--- TEST 3: Unique IDs and ordering ---")

            ids = [
                row["comment_id"]
                for row in csv_rows
            ]

            assert len(set(ids)) == 3464
            assert ids == sorted(ids)

            print("PASS: No duplicate comment IDs")
            print("PASS: Rows sorted by comment ID")

            # TEST 4: Boolean formatting
            print("\n--- TEST 4: Boolean formatting ---")

            flags = {
                row["side_effect_flag"]
                for row in csv_rows
            }

            assert flags == {"true", "false"}

            assert sum(
                row["side_effect_flag"] == "true"
                for row in csv_rows
            ) == 1

            assert summary["side_effects"] == 1

            print("PASS: Lowercase boolean values")
            print("PASS: Correct side-effect count")

            # TEST 5: UTF-8 and CSV escaping
            print("\n--- TEST 5: UTF-8 and CSV escaping ---")

            first_row = csv_rows[0]

            assert first_row["reason"] == (
                'Reports dizziness, itching and "Übelkeit".'
            )

            assert first_row["topic"] == "side_effect"

            print("PASS: German characters preserved")
            print("PASS: Commas and quotation marks preserved")

            # Save the original classification for restoration.

            original = connection.execute("""
                SELECT *
                FROM classifications
                WHERE comment_id = 'CM000001'
            """).fetchone()

            def restore_classification():

                connection.execute("""
                    DELETE FROM classifications
                    WHERE comment_id = 'CM000001'
                """)

                connection.execute("""
                    INSERT INTO classifications (
                        comment_id,
                        text_hash,
                        topic,
                        sentiment,
                        side_effect_flag,
                        reason,
                        status,
                        error_message,
                        needs_review,
                        model,
                        prompt_version,
                        classified_at
                    )
                    VALUES (
                        ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?
                    )
                """, original)

                connection.commit()

            # TEST 6: Missing classification
            print("\n--- TEST 6: Missing classification ---")

            connection.execute("""
                DELETE FROM classifications
                WHERE comment_id = 'CM000001'
            """)

            connection.commit()

            expect_value_error(
                get_export_rows,
                connection
            )

            restore_classification()

            print("PASS: Missing classification rejected")

            # TEST 7: Failed classification
            print("\n--- TEST 7: Failed classification ---")

            connection.execute("""
                UPDATE classifications
                SET
                    status = 'failed',
                    topic = NULL,
                    sentiment = NULL,
                    side_effect_flag = NULL,
                    reason = NULL,
                    error_message = 'Simulated failure'
                WHERE comment_id = 'CM000001'
            """)

            connection.commit()

            expect_value_error(
                get_export_rows,
                connection
            )

            restore_classification()

            print("PASS: Failed classification rejected")

            # TEST 8: Edited comment
            print("\n--- TEST 8: Outdated classification ---")

            original_text = connection.execute("""
                SELECT comment_text
                FROM comments
                WHERE comment_id = 'CM000001'
            """).fetchone()[0]

            edited_text = (
                original_text + " Edited comment."
            )

            connection.execute("""
                UPDATE comments
                SET comment_text = ?
                WHERE comment_id = 'CM000001'
            """, (edited_text,))

            connection.commit()

            expect_value_error(
                get_export_rows,
                connection
            )

            connection.execute("""
                UPDATE comments
                SET comment_text = ?
                WHERE comment_id = 'CM000001'
            """, (original_text,))

            connection.commit()

            print("PASS: Outdated classification rejected")

            # TEST 9: Inconsistent side-effect values
            print("\n--- TEST 9: Inconsistent classification ---")

            connection.execute("""
                UPDATE classifications
                SET
                    topic = 'effect',
                    side_effect_flag = 1
                WHERE comment_id = 'CM000001'
            """)

            connection.commit()

            expect_value_error(
                get_export_rows,
                connection
            )

            restore_classification()

            print("PASS: Conflicting side-effect values rejected")

            # TEST 10: Safe replacement
            print("\n--- TEST 10: Replace existing CSV ---")

            connection.execute("""
                UPDATE classifications
                SET reason = ?
                WHERE comment_id = 'CM000001'
            """, ("Updated classification reason.",))

            connection.commit()

            export_classifications(
                connection,
                output_path
            )

            headers, updated_rows = read_csv(
                output_path
            )

            assert len(updated_rows) == 3464

            assert updated_rows[0]["reason"] == (
                "Updated classification reason."
            )

            print("PASS: Existing CSV replaced")
            print("PASS: Updated classification exported")
            print("PASS: No duplicate rows")

            # TEST 11: Preserve output after failure
            print("\n--- TEST 11: Preserve existing CSV ---")

            previous_content = output_path.read_bytes()

            connection.execute("""
                UPDATE classifications
                SET text_hash = 'outdated-hash'
                WHERE comment_id = 'CM000001'
            """)

            connection.commit()

            expect_value_error(
                export_classifications,
                connection,
                output_path
            )

            assert output_path.read_bytes() == (
                previous_content
            )

            connection.execute("""
                UPDATE classifications
                SET text_hash = ?
                WHERE comment_id = 'CM000001'
            """, (
                calculate_text_hash(original_text),
            ))

            connection.commit()

            assert list(
                output_path.parent.glob(
                    ".classifications_*.tmp"
                )
            ) == []

            print("PASS: Existing CSV preserved")
            print("PASS: No temporary files left behind")

            # TEST 12: Empty database
            print("\n--- TEST 12: Empty database ---")

            empty_connection = sqlite3.connect(
                ":memory:"
            )

            try:

                empty_connection.executescript(
                    (BASE_DIR / "schema.sql").read_text(
                        encoding="utf-8"
                    )
                )

                empty_path = (
                    Path(directory) / "empty.csv"
                )

                expect_value_error(
                    export_classifications,
                    empty_connection,
                    empty_path
                )

                assert not empty_path.exists()

            finally:

                empty_connection.close()

            print("PASS: Empty export rejected")

            # TEST 13: Database integrity
            print("\n--- TEST 13: Database integrity ---")

            assert connection.execute("""
                SELECT COUNT(*) FROM comments
            """).fetchone()[0] == 3464

            assert connection.execute("""
                SELECT COUNT(*) FROM classifications
            """).fetchone()[0] == 3464

            assert len(
                get_export_rows(connection)
            ) == 3464

            assert connection.execute(
                "PRAGMA foreign_key_check"
            ).fetchall() == []

            assert connection.execute(
                "PRAGMA integrity_check"
            ).fetchone()[0] == "ok"

            print("PASS: All comments preserved")
            print("PASS: All classifications preserved")
            print("PASS: No foreign-key violations")
            print("PASS: SQLite integrity check")

        print("\nALL EXPORT TESTS PASSED")

    finally:

        connection.close()


if __name__ == "__main__":
    verify()
