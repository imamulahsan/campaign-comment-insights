
import sqlite3
from pathlib import Path

from classifier import (
    calculate_text_hash,
    get_pending_comments,
    load_prompt,
    validate_classification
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


def verify_response_validation():

    # Test 5: Prompt loading
    print("\n--- TEST 5: Prompt loading ---")

    prompt = load_prompt()

    assert prompt.strip()
    assert "side_effect" in prompt

    print("PASS: Classification prompt loaded")

    # Test 6: Valid response
    print("\n--- TEST 6: Valid response ---")

    valid_result = {
        "topic": "effect",
        "sentiment": "positive",
        "side_effect_flag": False,
        "reason": "Reports a positive product experience."
    }

    assert validate_classification(valid_result) == valid_result

    print("PASS: Valid response accepted")

    # Test 7: Invalid responses
    print("\n--- TEST 7: Invalid responses ---")

    invalid_results = [
        {**valid_result, "topic": "unknown"},
        {**valid_result, "sentiment": "happy"},
        {**valid_result, "side_effect_flag": "false"},
        {**valid_result, "side_effect_flag": 1},
        {**valid_result, "reason": ""},
        {**valid_result, "reason": "   "},
        {**valid_result, "reason": None},
        {**valid_result, "extra_field": "unexpected"},
        {"topic": "effect"},
        "This is not a dictionary"
    ]

    for invalid_result in invalid_results:
        try:
            validate_classification(invalid_result)
        except ValueError:
            continue

        raise AssertionError(
            f"Invalid response accepted: {invalid_result}"
        )

    print("PASS: All 10 invalid responses rejected")

    # Test 8: Side-effect safety rules
    print("\n--- TEST 8: Side-effect safety rules ---")

    conflicting_result_1 = {
        **valid_result,
        "side_effect_flag": True
    }

    corrected_1 = validate_classification(
        conflicting_result_1
    )

    assert corrected_1["topic"] == "side_effect"
    assert corrected_1["side_effect_flag"] is True

    print("PASS: True flag overrides conflicting topic")

    conflicting_result_2 = {
        **valid_result,
        "topic": "side_effect",
        "side_effect_flag": False
    }

    corrected_2 = validate_classification(
        conflicting_result_2
    )

    assert corrected_2["topic"] == "side_effect"
    assert corrected_2["side_effect_flag"] is True

    print("PASS: Side-effect topic overrides false flag")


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

        # Execute tests 5-8
        verify_response_validation()

        print("\nALL CLASSIFICATION TESTS PASSED")

    finally:
        connection.close()


if __name__ == "__main__":
    verify()
