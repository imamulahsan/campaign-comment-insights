import hashlib


def calculate_text_hash(comment_text):
    """Return a SHA-256 fingerprint of the exact comment text."""

    return hashlib.sha256(
        comment_text.encode("utf-8")
    ).hexdigest()
