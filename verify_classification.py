
import sqlite3
from pathlib import Path

from classifier import (
    calculate_text_hash,
    get_pending_comments
)

from verify_import import process_delivery


BASE_DIR = Path(__file__).resolve().parent


def simulate_classifications(connection, comments):
    """Store fake successful results for testing only."""

    for comment in comments:
        status = (
            "blank"
            if not comment["comment_text"].strip()
            else "success"
        )

        connection.execute("""
            INSERT INTO classifications (
                comment_id,
                text_hash,
                topic,
                sentiment,
                side_effect_flag,
                reason,
                status
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(comment_id) DO UPDATE SET
                text_hash = excluded.text_hash,
                status = excluded.status
        """, (
            comment["comment_id"],
            comment["text_hash"],
            "other",
            "neutral",
            0,
            "Simulated classification for testing.",
            status
        ))

    connection.commit()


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

        # Test 1: Initial classification
        print("\n--- TEST 1: Initial classification ---")

        process_delivery(connection, delivery_1)

        pending = get_pending_comments(connection)

        assert len(pending) == 3030

        print("PASS: 3030 comments require processing")

        simulate_classifications(connection, pending)

        # Test 2: Reuse completed classifications
        print("\n--- TEST 2: Reuse classifications ---")

        pending = get_pending_comments(connection)

        assert len(pending) == 0

        print("PASS: No unchanged comments require processing")

        # Test 3: Incremental classification
        print("\n--- TEST 3: Delivery 2 ---")

        process_delivery(connection, delivery_2)

        pending = get_pending_comments(connection)

        assert len(pending) == 464

        print("PASS: Exactly 464 comments require processing")

        simulate_classifications(connection, pending)

        # Test 4: Replay Delivery 2
        print("\n--- TEST 4: Replay Delivery 2 ---")

        process_delivery(connection, delivery_2)

        pending = get_pending_comments(connection)

        assert len(pending) == 0

        print("PASS: Zero additional classifications required")

        print("\nALL CLASSIFICATION TESTS PASSED")

    finally:
        connection.close()


if __name__ == "__main__":
    verify()
