
import hashlib


def calculate_text_hash(comment_text):
    """Return a SHA-256 fingerprint of the exact comment text."""

    return hashlib.sha256(
        comment_text.encode("utf-8")
    ).hexdigest()


def get_pending_comments(connection):
    """Return comments that need classification."""

    rows = connection.execute("""
        SELECT
            c.comment_id,
            c.comment_text,
            c.post_id,
            cl.text_hash,
            cl.status
        FROM comments AS c
        LEFT JOIN classifications AS cl
            ON c.comment_id = cl.comment_id
        ORDER BY c.comment_id
    """).fetchall()

    pending_comments = []

    for row in rows:
        comment_id, comment_text, post_id, stored_hash, status = row

        current_hash = calculate_text_hash(comment_text)

        # Reuse completed classifications for unchanged text
        if (
            stored_hash == current_hash
            and status in ("success", "blank")
        ):
            continue

        pending_comments.append({
            "comment_id": comment_id,
            "comment_text": comment_text,
            "text_hash": current_hash,
            "post_id": post_id
        })

    return pending_comments
