
import sqlite3
from pathlib import Path
from unittest.mock import patch

from classifier import (
    calculate_text_hash,
    get_pending_comments,
    load_prompt,
    classify_pending_comments
)

from verify_import import process_delivery


BASE_DIR = Path(__file__).resolve().parent

FAKE_RESULT = {
    "topic": "other",
    "sentiment": "neutral",
    "side_effect_flag": False,
    "reason": "Simulated classification for pipeline testing."
}


def count_classifications(connection):
    return connection.execute("""
        SELECT COUNT(*)
        FROM classifications
    """).fetchone()[0]


def verify_current_fingerprints(connection):
    """Ensure every saved result matches the current text."""

    rows = connection.execute("""
        SELECT
            c.comment_text,
            cl.text_hash,
            cl.status
        FROM comments AS c
        LEFT JOIN classifications AS cl
            ON c.comment_id = cl.comment_id
    """).fetchall()

    for comment_text, text_hash, status in rows:
        assert text_hash == calculate_text_hash(comment_text)
        assert status in ("success", "blank")


def run_classification(connection, limit=None):
    """Run the real processing loop without a real API."""

    return classify_pending_comments(
        connection,
        client=None,
        model="test-model",
        prompt=load_prompt(),
        limit=limit,
        verbose=False
    )


def verify():
    connection = sqlite3.connect(":memory:")

    try:
        connection.execute("PRAGMA foreign_keys = ON")

        schema = (BASE_DIR / "schema.sql").read_text(
            encoding="utf-8"
        )
        connection.executescript(schema)

        delivery_1 = BASE_DIR / "data" / "delivery_1"
        delivery_2 = BASE_DIR / "data" / "delivery_2"

        # TEST 1: Full initial classification
        print("\n--- TEST 1: Initial pipeline ---")

        process_delivery(connection, delivery_1)

        pending = get_pending_comments(connection)

        assert len(pending) == 3030

        expected_calls = sum(
            bool(comment["comment_text"].strip())
            for comment in pending
        )

        with patch(
            "classifier.classify_comment",
            return_value=FAKE_RESULT
        ) as mock_classifier:

            counts = run_classification(connection)

            assert mock_classifier.call_count == expected_calls

        assert counts["success"] == expected_calls
        assert counts["blank"] == 3030 - expected_calls
        assert counts["failed"] == 0

        assert count_classifications(connection) == 3030
        assert len(get_pending_comments(connection)) == 0

        verify_current_fingerprints(connection)

        print("PASS: All 3030 comments processed")
        print(f"PASS: {expected_calls} simulated LLM calls")
        print("PASS: Blank comments handled locally")

        # TEST 2: Reuse existing classifications
        print("\n--- TEST 2: Reuse classifications ---")

        with patch(
            "classifier.classify_comment",
            return_value=FAKE_RESULT
        ) as mock_classifier:

            counts = run_classification(connection)

            mock_classifier.assert_not_called()

        assert sum(counts.values()) == 0

        print("PASS: Zero additional LLM calls")

        # TEST 3: Incremental Delivery 2
        print("\n--- TEST 3: Incremental delivery ---")

        process_delivery(connection, delivery_2)

        pending = get_pending_comments(connection)

        assert len(pending) == 464

        expected_calls = sum(
            bool(comment["comment_text"].strip())
            for comment in pending
        )

        with patch(
            "classifier.classify_comment",
            return_value=FAKE_RESULT
        ) as mock_classifier:

            counts = run_classification(connection)

            assert mock_classifier.call_count == expected_calls

        assert counts["success"] == expected_calls
        assert counts["blank"] == 464 - expected_calls
        assert counts["failed"] == 0

        assert count_classifications(connection) == 3464
        assert len(get_pending_comments(connection)) == 0

        verify_current_fingerprints(connection)

        print("PASS: Exactly 464 comments processed")
        print(f"PASS: {expected_calls} simulated LLM calls")
        print("PASS: 3464 classification records")
        print("PASS: All fingerprints match current texts")

        # TEST 4: Replay both deliveries
        print("\n--- TEST 4: Replay deliveries ---")

        with patch(
            "classifier.classify_comment",
            return_value=FAKE_RESULT
        ) as mock_classifier:

            process_delivery(connection, delivery_2)
            counts = run_classification(connection)

            assert sum(counts.values()) == 0

            process_delivery(connection, delivery_1)
            counts = run_classification(connection)

            assert sum(counts.values()) == 0

            mock_classifier.assert_not_called()

        assert count_classifications(connection) == 3464

        verify_current_fingerprints(connection)

        print("PASS: Replay Delivery 2 requires zero LLM calls")
        print("PASS: Replay Delivery 1 requires zero LLM calls")

        # TEST 5: Missing post references
        print("\n--- TEST 5: Unresolved comments ---")

        unresolved = connection.execute("""
            SELECT COUNT(*)
            FROM comments AS c
            JOIN classifications AS cl
                ON c.comment_id = cl.comment_id
            WHERE c.post_id IS NULL
            AND cl.needs_review = 1
        """).fetchone()[0]

        assert unresolved == 29

        print("PASS: All 29 unresolved comments classified")
        print("PASS: All 29 require human review")

        # TEST 6: Interruption and recovery
        print("\n--- TEST 6: Failure and recovery ---")

        comment_ids = [
            row[0]
            for row in connection.execute("""
                SELECT comment_id
                FROM comments
                WHERE TRIM(comment_text) != ''
                ORDER BY comment_id
                LIMIT 3
            """)
        ]

        assert len(comment_ids) == 3

        for comment_id in comment_ids:
            connection.execute("""
                UPDATE comments
                SET comment_text = ?
                WHERE comment_id = ?
            """, (
                "Edited text for recovery testing.",
                comment_id
            ))

        connection.commit()

        assert len(get_pending_comments(connection)) == 3

        with patch(
            "classifier.classify_comment",
            side_effect=[
                FAKE_RESULT,
                TimeoutError("Simulated connection failure")
            ]
        ) as mock_classifier:

            counts = run_classification(connection)

            assert mock_classifier.call_count == 2

        assert counts["success"] == 1
        assert counts["failed"] == 1

        remaining = get_pending_comments(connection)

        assert len(remaining) == 2

        failed = connection.execute("""
            SELECT COUNT(*)
            FROM classifications
            WHERE status = 'failed'
            AND needs_review = 1
        """).fetchone()[0]

        assert failed == 1

        print("PASS: Processing stopped after failure")
        print("PASS: Successful result preserved")
        print("PASS: Failed result recorded")
        print("PASS: Two comments remain pending")

        with patch(
            "classifier.classify_comment",
            return_value=FAKE_RESULT
        ) as mock_classifier:

            counts = run_classification(connection)

            assert mock_classifier.call_count == 2

        assert counts["success"] == 2
        assert len(get_pending_comments(connection)) == 0

        verify_current_fingerprints(connection)

        print("PASS: Processing resumed successfully")
        print("PASS: Completed comments were not reprocessed")

        # TEST 7: Repaired post relationship
        print("\n--- TEST 7: Repaired post relationship ---")

        comment_id = connection.execute("""
            SELECT comment_id
            FROM comments
            WHERE post_id IS NULL
            LIMIT 1
        """).fetchone()[0]

        valid_post_id = connection.execute("""
            SELECT post_id
            FROM posts
            LIMIT 1
        """).fetchone()[0]

        connection.execute("""
            UPDATE comments
            SET post_id = ?
            WHERE comment_id = ?
        """, (valid_post_id, comment_id))

        connection.commit()

        with patch(
            "classifier.classify_comment",
            return_value=FAKE_RESULT
        ) as mock_classifier:

            counts = run_classification(connection)

            mock_classifier.assert_not_called()

        assert sum(counts.values()) == 0

        needs_review = connection.execute("""
            SELECT needs_review
            FROM classifications
            WHERE comment_id = ?
        """, (comment_id,)).fetchone()[0]

        assert needs_review == 0

        print("PASS: Review flag updated")
        print("PASS: No unnecessary LLM call")

        # TEST 8: Final database integrity
        print("\n--- TEST 8: Database integrity ---")

        assert count_classifications(connection) == 3464

        assert connection.execute(
            "PRAGMA foreign_key_check"
        ).fetchall() == []

        assert connection.execute(
            "PRAGMA integrity_check"
        ).fetchone()[0] == "ok"

        print("PASS: No duplicate classification records")
        print("PASS: No foreign-key violations")
        print("PASS: SQLite integrity check")

        print("\nALL PIPELINE TESTS PASSED")

    finally:
        connection.close()


if __name__ == "__main__":
    verify()
