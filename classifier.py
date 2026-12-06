
import hashlib
import json
import os
import time
from pathlib import Path
from datetime import datetime, timezone

from dotenv import load_dotenv
from google import genai
from google.genai import types


BASE_DIR = Path(__file__).resolve().parent
PROMPT_PATH = BASE_DIR / "prompt.txt"
BATCH_PROMPT_PATH = BASE_DIR / "batch_instructions.txt"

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

BATCH_RESPONSE_SCHEMA = {
    "type": "array",
    "items": {
        "type": "object",
        "properties": {
            "comment_id": {
                "type": "string"
            },
            **RESPONSE_SCHEMA["properties"]
        },
        "required": [
            "comment_id",
            *RESPONSE_SCHEMA["required"]
        ],
        "additionalProperties": False
    }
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


def save_classification(
    connection,
    comment,
    result,
    status,
    model=None,
    prompt_version=None,
    error_message=None
):
    """Save or update a comment classification."""

    needs_review = (
        status == "failed"
        or comment["post_id"] is None
        or (
            result is not None
            and result["side_effect_flag"]
        )
    )

    classified_at = datetime.now(timezone.utc).isoformat()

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
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(comment_id) DO UPDATE SET
            text_hash = excluded.text_hash,
            topic = excluded.topic,
            sentiment = excluded.sentiment,
            side_effect_flag = excluded.side_effect_flag,
            reason = excluded.reason,
            status = excluded.status,
            error_message = excluded.error_message,
            needs_review = excluded.needs_review,
            model = excluded.model,
            prompt_version = excluded.prompt_version,
            classified_at = excluded.classified_at
    """, (
        comment["comment_id"],
        comment["text_hash"],
        result["topic"] if result is not None else None,
        result["sentiment"] if result is not None else None,
        result["side_effect_flag"] if result is not None else None,
        result["reason"] if result is not None else None,
        status,
        error_message,
        int(needs_review),
        model,
        prompt_version,
        classified_at
    ))

    connection.commit()


def process_comment(
    connection,
    comment,
    client,
    model,
    prompt
):
    """Classify and save one comment."""

    comment_text = comment["comment_text"]
    prompt_version = calculate_text_hash(prompt)

    # Handle blank comments without calling Gemini
    if not comment_text.strip():

        result = {
            "topic": "other",
            "sentiment": "neutral",
            "side_effect_flag": False,
            "reason": "Empty or whitespace-only comment."
        }

        save_classification(
            connection,
            comment,
            result,
            status="blank"
        )

        return "blank"

    # Classify nonblank comments using Gemini
    try:
        result = classify_comment(
            client,
            model,
            comment_text,
            prompt
        )

    except Exception as error:

        save_classification(
            connection,
            comment,
            result=None,
            status="failed",
            model=model,
            prompt_version=prompt_version,
            error_message=type(error).__name__
        )

        return "failed"

    # Save a successfully validated classification
    save_classification(
        connection,
        comment,
        result,
        status="success",
        model=model,
        prompt_version=prompt_version
    )

    return "success"


def classify_pending_comments(
    connection,
    client,
    model,
    prompt,
    limit=None,
    verbose=True
):
    """Process comments requiring classification."""

    if limit is not None and limit < 1:
        raise ValueError("Limit must be greater than zero")

    pending_comments = get_pending_comments(connection)

    total_pending = len(pending_comments)

    if limit is not None:
        pending_comments = pending_comments[:limit]

    total = len(pending_comments)

    counts = {
        "success": 0,
        "blank": 0,
        "failed": 0
    }

    print(f"Total pending comments: {total_pending}")
    print(f"Selected for processing: {total}")

    for index, comment in enumerate(
        pending_comments,
        start=1
    ):
        status = process_comment(
            connection,
            comment,
            client,
            model,
            prompt
        )

        counts[status] += 1

        if verbose and (
            index == 1
            or index % 100 == 0
            or index == total
            or status == "failed"
        ):
            print(
                f"[{index}/{total}] "
                f"{comment['comment_id']}: {status}"
            )

        # Stop on failure to avoid repeatedly calling
        # an unavailable API or exhausted quota.
        if status == "failed":
            print("Classification stopped. Failed comment saved.")
            break

    # Update review flags when post relationships change.
    connection.execute("""
        UPDATE classifications
        SET needs_review = CASE
            WHEN status = 'failed' THEN 1
            WHEN side_effect_flag = 1 THEN 1
            WHEN EXISTS (
                SELECT 1
                FROM comments
                WHERE comments.comment_id =
                    classifications.comment_id
                AND comments.post_id IS NULL
            ) THEN 1
            ELSE 0
        END
    """)

    connection.commit()

    remaining = len(get_pending_comments(connection))

    print("\n--- Classification summary ---")
    print(f"Successful: {counts['success']}")
    print(f"Blank: {counts['blank']}")
    print(f"Failed: {counts['failed']}")
    print(f"Still pending: {remaining}")

    return counts


def load_batch_prompt():
    """Combine the classification and batch instructions."""

    return (
        load_prompt()
        + "\n\n"
        + BATCH_PROMPT_PATH.read_text(encoding="utf-8")
    )


def validate_batch_classification(results, comments):
    """Validate all results and match them by comment ID."""

    if not isinstance(results, list):
        raise ValueError("Batch response must be a list")

    expected_ids = {
        comment["comment_id"]
        for comment in comments
    }

    if len(expected_ids) != len(comments):
        raise ValueError("Duplicate input comment IDs")

    validated_results = {}

    for result in results:

        if not isinstance(result, dict):
            raise ValueError("Invalid batch result")

        comment_id = result.get("comment_id")

        if not isinstance(comment_id, str):
            raise ValueError("Invalid comment ID")

        if comment_id not in expected_ids:
            raise ValueError(
                f"Unexpected comment ID: {comment_id}"
            )

        if comment_id in validated_results:
            raise ValueError(
                f"Duplicate comment ID: {comment_id}"
            )

        classification = {
            key: value
            for key, value in result.items()
            if key != "comment_id"
        }

        validated_results[comment_id] = (
            validate_classification(classification)
        )

    missing_ids = (
        expected_ids - validated_results.keys()
    )

    if missing_ids:
        raise ValueError(
            f"Missing comment IDs: {sorted(missing_ids)}"
        )

    return validated_results


def classify_batch(client, model, comments, prompt):
    """Classify multiple comments in one Gemini request."""

    if not comments:
        raise ValueError("Batch must not be empty")

    payload = []

    for comment in comments:

        if not comment["comment_text"].strip():
            raise ValueError(
                "Blank comments must be handled locally"
            )

        payload.append({
            "comment_id": comment["comment_id"],
            "comment_text": comment["comment_text"]
        })

    response = client.models.generate_content(
        model=model,
        contents=json.dumps(
            payload,
            ensure_ascii=False
        ),
        config=types.GenerateContentConfig(
            system_instruction=prompt,
            response_mime_type="application/json",
            response_json_schema=BATCH_RESPONSE_SCHEMA,
            temperature=0
        )
    )

    if not response.text:
        raise ValueError("LLM returned an empty batch")

    results = json.loads(response.text)

    return validate_batch_classification(
        results,
        comments
    )


def process_batch(
    connection,
    comments,
    client,
    model,
    prompt
):
    """Classify and save one batch of nonblank comments."""

    if not comments:
        raise ValueError("Batch must not be empty")

    prompt_version = calculate_text_hash(prompt)

    try:
        results = classify_batch(
            client,
            model,
            comments,
            prompt
        )

    except Exception as error:

        for comment in comments:
            save_classification(
                connection,
                comment,
                result=None,
                status="failed",
                model=model,
                prompt_version=prompt_version,
                error_message=type(error).__name__
            )

        print(f"Batch failed: {type(error).__name__}")

        return "failed"

    for comment in comments:

        result = results[comment["comment_id"]]

        save_classification(
            connection,
            comment,
            result,
            status="success",
            model=model,
            prompt_version=prompt_version
        )

    return "success"


def refresh_review_flags(connection):
    """Refresh review flags using current comment data."""

    pending_ids = {
        comment["comment_id"]
        for comment in get_pending_comments(connection)
    }

    connection.execute("""
        UPDATE classifications
        SET needs_review = CASE
            WHEN status = 'failed' THEN 1
            WHEN side_effect_flag = 1 THEN 1
            WHEN EXISTS (
                SELECT 1
                FROM comments
                WHERE comments.comment_id =
                    classifications.comment_id
                AND comments.post_id IS NULL
            ) THEN 1
            ELSE 0
        END
    """)

    connection.executemany("""
        UPDATE classifications
        SET needs_review = 1
        WHERE comment_id = ?
    """, [(comment_id,) for comment_id in pending_ids])

    connection.commit()


def classify_pending_batches(
    connection,
    client,
    model,
    prompt,
    limit=None,
    batch_size=10,
    request_interval=5.0,
    verbose=True
):
    """Process pending comments in rate-limited batches."""

    if batch_size < 1:
        raise ValueError("Batch size must be greater than zero")

    if request_interval < 0:
        raise ValueError("Request interval cannot be negative")

    if limit is not None and limit < 1:
        raise ValueError("Limit must be greater than zero")

    pending = get_pending_comments(connection)

    total_pending = len(pending)

    if limit is not None:
        pending = pending[:limit]

    counts = {
        "success": 0,
        "blank": 0,
        "failed": 0,
        "api_requests": 0
    }

    print(f"Total pending comments: {total_pending}")
    print(f"Selected for processing: {len(pending)}")
    print(f"Batch size: {batch_size}")

    # Separate blank and nonblank comments
    blank_comments = [
        comment for comment in pending
        if not comment["comment_text"].strip()
    ]

    nonblank_comments = [
        comment for comment in pending
        if comment["comment_text"].strip()
    ]

    # Handle blank comments locally
    for comment in blank_comments:

        status = process_comment(
            connection,
            comment,
            client,
            model,
            prompt
        )

        counts[status] += 1

    # Process nonblank comments in batches
    last_request_started = None

    total_batches = (
        len(nonblank_comments) + batch_size - 1
    ) // batch_size

    for start in range(
        0,
        len(nonblank_comments),
        batch_size
    ):

        batch = nonblank_comments[
            start:start + batch_size
        ]

        batch_number = start // batch_size + 1

        # Respect the interval between API request starts
        if last_request_started is not None:

            elapsed = (
                time.monotonic() - last_request_started
            )

            wait_time = request_interval - elapsed

            if wait_time > 0:
                time.sleep(wait_time)

        last_request_started = time.monotonic()

        counts["api_requests"] += 1

        status = process_batch(
            connection,
            batch,
            client,
            model,
            prompt
        )

        counts[status] += len(batch)

        if verbose:
            print(
                f"Batch {batch_number}/{total_batches}: "
                f"{len(batch)} comments - {status}"
            )

        if status == "failed":
            print(
                "Processing stopped. "
                "Failed batch saved for retry."
            )
            break

    refresh_review_flags(connection)

    remaining = len(get_pending_comments(connection))

    print("\n--- Batch classification summary ---")
    print(f"Successful: {counts['success']}")
    print(f"Blank: {counts['blank']}")
    print(f"Failed: {counts['failed']}")
    print(f"API requests: {counts['api_requests']}")
    print(f"Still pending: {remaining}")

    return counts
