
import hashlib
from pathlib import Path


BASE_DIR = Path(__file__).resolve().parent
PROMPT_PATH = BASE_DIR / "prompt.txt"

ALLOWED_TOPICS = {
    "effect",
    "side_effect",
    "price_availability",
    "usage_question",
    "other",
    "spam"
}

ALLOWED_SENTIMENTS = {
    "positive",
    "neutral",
    "negative"
}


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


def load_prompt():
    """Load classification instructions from a separate file."""

    return PROMPT_PATH.read_text(encoding="utf-8")


def validate_classification(result):
    """Validate an LLM classification and enforce safety rules."""

    if not isinstance(result, dict):
        raise ValueError("Classification must be a dictionary")

    required_fields = {
        "topic",
        "sentiment",
        "side_effect_flag",
        "reason"
    }

    if set(result.keys()) != required_fields:
        raise ValueError("Invalid classification fields")

    topic = result["topic"]
    sentiment = result["sentiment"]
    side_effect_flag = result["side_effect_flag"]
    reason = result["reason"]

    if not isinstance(topic, str) or topic not in ALLOWED_TOPICS:
        raise ValueError(f"Invalid topic: {topic}")

    if (
        not isinstance(sentiment, str)
        or sentiment not in ALLOWED_SENTIMENTS
    ):
        raise ValueError(f"Invalid sentiment: {sentiment}")

    if type(side_effect_flag) is not bool:
        raise ValueError("side_effect_flag must be a boolean")

    if not isinstance(reason, str) or not reason.strip():
        raise ValueError("Reason must be a non-empty string")

    # Prioritise safety when the model produces
    # contradictory topic and flag values.
    if topic == "side_effect" or side_effect_flag:
        topic = "side_effect"
        side_effect_flag = True

    return {
        "topic": topic,
        "sentiment": sentiment,
        "side_effect_flag": side_effect_flag,
        "reason": reason.strip()
    }
