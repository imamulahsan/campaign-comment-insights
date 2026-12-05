
import sqlite3
from pathlib import Path

from importer import (
    import_products,
    import_campaigns,
    import_posts,
    import_comments
)


BASE_DIR = Path(__file__).resolve().parent


def process_delivery(connection, folder):
    import_products(connection, folder)
    import_campaigns(connection, folder)
    import_posts(connection, folder)
    import_comments(connection, folder)

    connection.commit()


def count_comments(connection):
    return connection.execute(
        "SELECT COUNT(*) FROM comments"
    ).fetchone()[0]


def get_comment_texts(connection):
    return dict(connection.execute("""
        SELECT comment_id, comment_text
        FROM comments
    """).fetchall())


def get_comment_snapshot(connection):
    return connection.execute("""
        SELECT *
        FROM comments
        ORDER BY comment_id
    """).fetchall()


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

        # Test 1: Delivery 1
        print("\n--- TEST 1: Delivery 1 ---")
        process_delivery(connection, delivery_1)

        assert count_comments(connection) == 3030

        before = get_comment_texts(connection)

        print("PASS: Delivery 1 contains 3030 comments")

        # Test 2: Delivery 2
        print("\n--- TEST 2: Delivery 2 ---")
        process_delivery(connection, delivery_2)

        assert count_comments(connection) == 3464

        after = get_comment_texts(connection)

        new_ids = after.keys() - before.keys()

        changed_ids = {
            comment_id
            for comment_id in before.keys() & after.keys()
            if before[comment_id] != after[comment_id]
        }

        assert len(new_ids) == 434
        assert len(changed_ids) == 30
        assert before.keys() <= after.keys()

        print("PASS: 434 new comment IDs")
        print("PASS: 30 changed comment texts")
        print("PASS: No existing comment IDs lost")
        print("PASS: 3464 total comments")

        # Verify unchanged incoming comment IDs
        import csv

        with (delivery_2 / "comments.csv").open(
            encoding="utf-8-sig", newline=""
        ) as file:
            incoming_ids = {
                row["comment_id"].strip()
                for row in csv.DictReader(file)
            }

        unchanged_ids = {
            comment_id
            for comment_id in incoming_ids & before.keys()
            if before[comment_id] == after[comment_id]
        }

        assert len(unchanged_ids) == 39

        print("PASS: 39 existing incoming IDs unchanged")

        snapshot = get_comment_snapshot(connection)

        # Test 3: Replay Delivery 2
        print("\n--- TEST 3: Replay Delivery 2 ---")
        process_delivery(connection, delivery_2)

        assert count_comments(connection) == 3464
        assert get_comment_snapshot(connection) == snapshot

        print("PASS: No duplicates or record changes")

        # Test 4: Replay older Delivery 1
        print("\n--- TEST 4: Replay Delivery 1 ---")
        process_delivery(connection, delivery_1)

        assert count_comments(connection) == 3464
        assert get_comment_snapshot(connection) == snapshot

        print("PASS: Older delivery did not revert comments")

        # Test 5: Missing post references
        print("\n--- TEST 5: Missing posts ---")

        missing_posts = connection.execute("""
            SELECT COUNT(*)
            FROM comments
            WHERE post_id IS NULL
        """).fetchone()[0]

        assert missing_posts == 29

        print("PASS: 29 unresolved comments preserved")

        # Test 6: Database integrity
        print("\n--- TEST 6: Database integrity ---")

        assert connection.execute(
            "PRAGMA foreign_key_check"
        ).fetchall() == []

        assert connection.execute(
            "PRAGMA integrity_check"
        ).fetchone()[0] == "ok"

        print("PASS: No foreign-key violations")
        print("PASS: SQLite integrity check")

        print("\nALL IMPORT TESTS PASSED")

    finally:
        connection.close()


if __name__ == "__main__":
    verify()
