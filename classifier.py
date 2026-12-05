
import hashlib
import json
import os
from pathlib import Path

from dotenv import load_dotenv
from google import genai
from google.genai import types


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

RESPONSE_SCHEMA = {
    "type": "object",
    "properties": {
        "topic": {
            "type": "string",
            "enum": sorted(ALLOWED_TOPICS)
        },
        "sentiment": {
            "type": "string",
            "enum": sorted(ALLOWED_SENTIMENTS)
        },
        "side_effect_flag": {
            "type": "boolean"
        },
        "reason": {
            "type": "string"
        }
    },
    "required": [
        "topic",
        "sentiment",
        "side_effect_flag",
        "reason"
    ],
    "additionalProperties": False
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

    # Preserve possible side-effect signals
    if topic == "side_effect" or side_effect_flag:
        topic = "side_effect"
        side_effect_flag = True

    return {
        "topic": topic,
        "sentiment": sentiment,
        "side_effect_flag": side_effect_flag,
        "reason": reason.strip()
    }


def create_gemini_client():
    """Create an authenticated Gemini API client."""

    load_dotenv(BASE_DIR / ".env", override=True)

    api_key = os.getenv("GEMINI_API_KEY")
    model = os.getenv(
        "GEMINI_MODEL",
        "gemini-3.1-flash-lite"
    )

    if not api_key or not api_key.strip():
        raise ValueError("GEMINI_API_KEY is missing")

    client = genai.Client(api_key=api_key)

    return client, model


def classify_comment(client, model, comment_text, prompt):
    """Classify a single comment using Gemini."""

    if not comment_text.strip():
        raise ValueError("Blank comments must be handled locally")

    response = client.models.generate_content(
        model=model,
        contents=comment_text,
        config=types.GenerateContentConfig(
            system_instruction=prompt,
            response_mime_type="application/json",
            response_json_schema=RESPONSE_SCHEMA,
            temperature=0
        )
    )

    if not response.text:
        raise ValueError("LLM returned an empty response")

    result = json.loads(response.text)

    return validate_classification(result)
