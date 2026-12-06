
import math
import sqlite3

from pathlib import Path
from unittest.mock import patch

from classifier import (
    calculate_text_hash,
    get_pending_comments,
    load_batch_prompt,
    classify_pending_batches
)

from verify_import import process_delivery


BASE_DIR = Path(__file__).resolve().parent

FAKE_RESULT = {
    "topic": "other",
    "sentiment": "neutral",
    "side_effect_flag": False,
    "reason": "Simulated batch classification."
}


def fake_batch(client, model, comments, prompt):
    """Return one simulated result per comment."""

    return {
        comment["comment_id"]: FAKE_RESULT.copy()
        for comment in comments
    }


def run_batches(connection, limit=None):
    """Run batch processing without real API requests."""

    return classify_pending_batches(
        connection,
        client=None,
        model="test-model",
        prompt=load_batch_prompt(),
        limit=limit,
        batch_size=10,
        request_interval=0,
        verbose=False
    )


def verify():

    connection = sqlite3.connect(":memory:")

    try:

        connection.execute("PRAGMA foreign_keys = ON")

        connection.executescript(
            (BASE_DIR / "schema.sql").read_text(
                encoding="utf-8"
            )
        )

        delivery_1 = BASE_DIR / "data" / "delivery_1"
        delivery_2 = BASE_DIR / "data" / "delivery_2"

        # TEST 1: Initial batch classification
        print("\n--- TEST 1: Initial batch pipeline ---")

        process_delivery(connection, delivery_1)

        with patch(
            "classifier.classify_batch",
            side_effect=fake_batch
        ) as mock_batch:

            counts = run_batches(connection)

            assert mock_batch.call_count == 302

        assert counts["success"] == 3012
        assert counts["blank"] == 18
        assert counts["failed"] == 0
        assert counts["api_requests"] == 302

        assert len(get_pending_comments(connection)) == 0

        print("PASS: All 3030 comments processed")
        print("PASS: Only 302 simulated API requests")

        # TEST 2: Incremental Delivery 2
        print("\n--- TEST 2: Incremental batch pipeline ---")

        process_delivery(connection, delivery_2)

        assert len(get_pending_comments(connection)) == 464

        with patch(
            "classifier.classify_batch",
            side_effect=fake_batch
        ) as mock_batch:

            counts = run_batches(connection)

            assert mock_batch.call_count == 47

        assert counts["success"] == 462
        assert counts["blank"] == 2
        assert counts["failed"] == 0
        assert counts["api_requests"] == 47

        assert len(get_pending_comments(connection)) == 0

        print("PASS: Exactly 464 comments processed")
        print("PASS: Only 47 simulated API requests")

        # TEST 3: Replay delivery
        print("\n--- TEST 3: Replay delivery ---")

        process_delivery(connection, delivery_2)

        with patch(
            "classifier.classify_batch",
            side_effect=fake_batch
        ) as mock_batch:

            counts = run_batches(connection)

            mock_batch.assert_not_called()

        assert counts["api_requests"] == 0

        print("PASS: Replay requires zero API requests")

        # TEST 4: Database integrity
        print("\n--- TEST 4: Classification integrity ---")

        rows = connection.execute("""
            SELECT
                c.comment_text,
                cl.text_hash,
                cl.status
            FROM comments AS c
            LEFT JOIN classifications AS cl
                ON c.comment_id = cl.comment_id
        """).fetchall()

        assert len(rows) == 3464

        for comment_text, text_hash, status in rows:

            assert text_hash == calculate_text_hash(
                comment_text
            )

            assert status in ("success", "blank")

        print("PASS: All 3464 fingerprints match")

        # TEST 5: Batch failure and recovery
        print("\n--- TEST 5: Batch failure and recovery ---")

        comment_ids = [
            row[0]
            for row in connection.execute("""
                SELECT comment_id
                FROM comments
                ORDER BY comment_id
                LIMIT 23
            """)
        ]

        for comment_id in comment_ids:

            connection.execute("""
                UPDATE comments
                SET comment_text = ?
                WHERE comment_id = ?
            """, (
                "Edited comment for batch recovery testing.",
                comment_id
            ))

        connection.commit()

        assert len(get_pending_comments(connection)) == 23

        attempts = 0

        def failing_batch(client, model, comments, prompt):

            nonlocal attempts

            attempts += 1

            if attempts == 2:
                raise TimeoutError("Simulated API timeout")

            return fake_batch(
                client,
                model,
                comments,
                prompt
            )

        with patch(
            "classifier.classify_batch",
            side_effect=failing_batch
        ):

            counts = run_batches(connection)

        assert counts["success"] == 10
        assert counts["failed"] == 10
        assert counts["api_requests"] == 2

        assert len(get_pending_comments(connection)) == 13

        failed_count = connection.execute("""
            SELECT COUNT(*)
            FROM classifications
            WHERE status = 'failed'
            AND needs_review = 1
        """).fetchone()[0]

        assert failed_count == 10

        print("PASS: First batch preserved")
        print("PASS: Failed batch recorded")
        print("PASS: 13 comments remain pending")

        stale_count = connection.execute("""
            SELECT COUNT(*)
            FROM classifications
            WHERE comment_id IN (?, ?, ?)
            AND needs_review = 1
        """, tuple(comment_ids[-3:])).fetchone()[0]

        assert stale_count == 3

        print("PASS: Unprocessed edited results require review")

        with patch(
            "classifier.classify_batch",
            side_effect=fake_batch
        ) as mock_batch:

            counts = run_batches(connection)

            assert mock_batch.call_count == 2

        assert counts["success"] == 13
        assert counts["failed"] == 0

        assert len(get_pending_comments(connection)) == 0

        print("PASS: Remaining 13 comments processed")
        print("PASS: Previously completed batch reused")

        # TEST 6: Processing limit
        print("\n--- TEST 6: Processing limit ---")

        for comment_id in comment_ids:

            connection.execute("""
                UPDATE comments
                SET comment_text = ?
                WHERE comment_id = ?
            """, (
                "Another edit for limit testing.",
                comment_id
            ))

        connection.commit()

        with patch(
            "classifier.classify_batch",
            side_effect=fake_batch
        ) as mock_batch:

            counts = run_batches(connection, limit=12)

            assert mock_batch.call_count == 2

        assert counts["success"] == 12

        assert len(get_pending_comments(connection)) == 11

        print("PASS: Processing limit respected")
        print("PASS: 11 comments remain pending")

        with patch(
            "classifier.classify_batch",
            side_effect=fake_batch
        ):

            counts = run_batches(connection)

        assert counts["success"] == 11

        assert len(get_pending_comments(connection)) == 0

        # TEST 7: Missing post references
        print("\n--- TEST 7: Human review ---")

        unresolved = connection.execute("""
            SELECT COUNT(*)
            FROM comments AS c
            JOIN classifications AS cl
                ON c.comment_id = cl.comment_id
            WHERE c.post_id IS NULL
            AND cl.needs_review = 1
        """).fetchone()[0]

        assert unresolved == 29

        print("PASS: All 29 unresolved comments require review")

        # TEST 8: Final integrity
        print("\n--- TEST 8: Final database integrity ---")

        assert connection.execute("""
            SELECT COUNT(*)
            FROM classifications
        """).fetchone()[0] == 3464

        assert connection.execute(
            "PRAGMA foreign_key_check"
        ).fetchall() == []

        assert connection.execute(
            "PRAGMA integrity_check"
        ).fetchone()[0] == "ok"

        print("PASS: No duplicate classification records")
        print("PASS: No foreign-key violations")
        print("PASS: SQLite integrity check")

        print("\nALL BATCH PIPELINE TESTS PASSED")

    finally:

        connection.close()


if __name__ == "__main__":
    verify()
