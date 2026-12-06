
import sqlite3
from pathlib import Path

from classifier import get_pending_comments


BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "campaigns.db"


def inspect():

    connection = sqlite3.connect(
        DB_PATH.as_uri() + "?mode=ro",
        uri=True
    )

    try:

        print("\n--- DATABASE OVERVIEW ---")

        tables = [
            "products",
            "campaigns",
            "posts",
            "comments",
            "classifications"
        ]

        for table in tables:

            count = connection.execute(
                f"SELECT COUNT(*) FROM {table}"
            ).fetchone()[0]

            print(f"{table}: {count}")

        print("\n--- CLASSIFICATION STATUS ---")

        rows = connection.execute("""
            SELECT status, COUNT(*)
            FROM classifications
            GROUP BY status
            ORDER BY status
        """).fetchall()

        for status, count in rows:
            print(f"{status}: {count}")

        print("\n--- TOPIC DISTRIBUTION ---")

        rows = connection.execute("""
            SELECT topic, COUNT(*)
            FROM classifications
            WHERE status IN ('success', 'blank')
            GROUP BY topic
            ORDER BY COUNT(*) DESC
        """).fetchall()

        for topic, count in rows:
            print(f"{topic}: {count}")

        print("\n--- SENTIMENT DISTRIBUTION ---")

        rows = connection.execute("""
            SELECT sentiment, COUNT(*)
            FROM classifications
            WHERE status IN ('success', 'blank')
            GROUP BY sentiment
            ORDER BY COUNT(*) DESC
        """).fetchall()

        for sentiment, count in rows:
            print(f"{sentiment}: {count}")

        print("\n--- SAFETY AND HUMAN REVIEW ---")

        flagged = connection.execute("""
            SELECT COUNT(*)
            FROM classifications
            WHERE side_effect_flag = 1
        """).fetchone()[0]

        review = connection.execute("""
            SELECT COUNT(*)
            FROM classifications
            WHERE needs_review = 1
        """).fetchone()[0]

        unresolved = connection.execute("""
            SELECT COUNT(*)
            FROM comments
            WHERE post_id IS NULL
        """).fetchone()[0]

        print(f"Possible side effects: {flagged}")
        print(f"Comments requiring review: {review}")
        print(f"Unresolved post references: {unresolved}")

        print("\n--- SIDE EFFECTS BY PRODUCT ---")

        rows = connection.execute("""
            SELECT
                COALESCE(
                    pr.product_name,
                    'Unknown product'
                ),
                COUNT(*)
            FROM classifications AS cl
            JOIN comments AS c
                ON cl.comment_id = c.comment_id
            LEFT JOIN posts AS p
                ON c.post_id = p.post_id
            LEFT JOIN campaigns AS ca
                ON p.campaign_id = ca.campaign_id
            LEFT JOIN products AS pr
                ON ca.product_id = pr.product_id
            WHERE cl.side_effect_flag = 1
            AND cl.status = 'success'
            GROUP BY pr.product_id, pr.product_name
            ORDER BY COUNT(*) DESC
        """).fetchall()

        for product, count in rows:
            print(f"{product}: {count}")

        print("\n--- SAMPLE FLAGGED COMMENTS ---")

        rows = connection.execute("""
            SELECT
                c.comment_id,
                c.comment_text,
                cl.sentiment,
                cl.reason
            FROM comments AS c
            JOIN classifications AS cl
                ON c.comment_id = cl.comment_id
            WHERE cl.side_effect_flag = 1
            AND cl.status = 'success'
            ORDER BY c.comment_id
            LIMIT 10
        """).fetchall()

        for comment_id, text, sentiment, reason in rows:

            print(f"\nComment: {comment_id}")
            print(f"Text: {text}")
            print(f"Sentiment: {sentiment}")
            print(f"Reason: {reason}")

        print("\n--- FINAL INTEGRITY CHECK ---")

        pending = get_pending_comments(connection)

        foreign_key_violations = connection.execute(
            "PRAGMA foreign_key_check"
        ).fetchall()

        integrity = connection.execute(
            "PRAGMA integrity_check"
        ).fetchone()[0]

        inconsistent_flags = connection.execute("""
            SELECT COUNT(*)
            FROM classifications
            WHERE status IN ('success', 'blank')
            AND (
                (topic = 'side_effect'
                 AND side_effect_flag != 1)
                OR
                (topic != 'side_effect'
                 AND side_effect_flag = 1)
                OR
                (side_effect_flag = 1
                 AND needs_review != 1)
            )
        """).fetchone()[0]

        unresolved_without_review = connection.execute("""
            SELECT COUNT(*)
            FROM comments AS c
            LEFT JOIN classifications AS cl
                ON c.comment_id = cl.comment_id
            WHERE c.post_id IS NULL
            AND COALESCE(cl.needs_review, 0) != 1
        """).fetchone()[0]

        print(f"Pending classifications: {len(pending)}")

        print(
            "Foreign-key violations:",
            len(foreign_key_violations)
        )

        print(f"SQLite integrity: {integrity}")

        print(
            "Inconsistent side-effect flags:",
            inconsistent_flags
        )

        print(
            "Unresolved comments without review:",
            unresolved_without_review
        )

        assert len(pending) == 0
        assert not foreign_key_violations
        assert integrity == "ok"
        assert inconsistent_flags == 0
        assert unresolved_without_review == 0

        print("\nALL FINAL INTEGRITY CHECKS PASSED")

    finally:
        connection.close()


if __name__ == "__main__":
    inspect()
