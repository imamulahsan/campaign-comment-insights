
import json
from types import SimpleNamespace
from unittest.mock import Mock

from classifier import (
    load_batch_prompt,
    validate_batch_classification,
    classify_batch
)


TEST_COMMENTS = [
    {
        "comment_id": "TEST001",
        "comment_text": "Hilft sehr gut."
    },
    {
        "comment_id": "TEST002",
        "comment_text": "Mir ist seitdem schwindelig."
    },
    {
        "comment_id": "TEST003",
        "comment_text": "How much does this cost?"
    }
]


VALID_RESULTS = [
    {
        "comment_id": "TEST001",
        "topic": "effect",
        "sentiment": "positive",
        "side_effect_flag": False,
        "reason": "Reports a positive product experience."
    },
    {
        "comment_id": "TEST002",
        "topic": "side_effect",
        "sentiment": "negative",
        "side_effect_flag": True,
        "reason": "Reports possible dizziness after use."
    },
    {
        "comment_id": "TEST003",
        "topic": "price_availability",
        "sentiment": "neutral",
        "side_effect_flag": False,
        "reason": "Asks about the product price."
    }
]


def expect_value_error(function, *args):
    """Check that invalid input raises ValueError."""

    try:
        function(*args)

    except ValueError:
        return

    raise AssertionError("Expected ValueError was not raised")


def verify():

    # TEST 1: Batch prompt loading
    print("\n--- TEST 1: Batch prompt loading ---")

    prompt = load_batch_prompt()

    assert prompt.strip()
    assert "BATCH CLASSIFICATION MODE" in prompt
    assert "side_effect" in prompt

    print("PASS: Combined batch prompt loaded")

    # TEST 2: Valid batch response
    print("\n--- TEST 2: Valid batch response ---")

    results = validate_batch_classification(
        VALID_RESULTS,
        TEST_COMMENTS
    )

    assert len(results) == 3

    assert results["TEST001"]["topic"] == "effect"

    assert results["TEST002"]["side_effect_flag"] is True

    assert results["TEST003"]["topic"] == "price_availability"

    print("PASS: All three classifications accepted")
    print("PASS: Results matched by comment ID")

    # TEST 3: Response order
    print("\n--- TEST 3: Reordered response ---")

    reordered = list(reversed(VALID_RESULTS))

    results = validate_batch_classification(
        reordered,
        TEST_COMMENTS
    )

    assert results["TEST001"]["topic"] == "effect"

    assert results["TEST002"]["topic"] == "side_effect"

    assert results["TEST003"]["topic"] == "price_availability"

    print("PASS: Response order does not affect matching")

    # TEST 4: Missing comment
    print("\n--- TEST 4: Missing comment ---")

    expect_value_error(
        validate_batch_classification,
        VALID_RESULTS[:2],
        TEST_COMMENTS
    )

    print("PASS: Missing comment rejected")

    # TEST 5: Duplicate comment
    print("\n--- TEST 5: Duplicate comment ID ---")

    duplicate_results = [
        VALID_RESULTS[0],
        VALID_RESULTS[1],
        VALID_RESULTS[1]
    ]

    expect_value_error(
        validate_batch_classification,
        duplicate_results,
        TEST_COMMENTS
    )

    print("PASS: Duplicate response ID rejected")

    # TEST 6: Unexpected comment ID
    print("\n--- TEST 6: Unexpected comment ID ---")

    unknown_results = [
        VALID_RESULTS[0],
        VALID_RESULTS[1],
        {
            **VALID_RESULTS[2],
            "comment_id": "UNKNOWN999"
        }
    ]

    expect_value_error(
        validate_batch_classification,
        unknown_results,
        TEST_COMMENTS
    )

    print("PASS: Unknown comment ID rejected")

    # TEST 7: Invalid classification labels
    print("\n--- TEST 7: Invalid classification values ---")

    invalid_results = [
        VALID_RESULTS[0],
        {
            **VALID_RESULTS[1],
            "topic": "unknown"
        },
        VALID_RESULTS[2]
    ]

    expect_value_error(
        validate_batch_classification,
        invalid_results,
        TEST_COMMENTS
    )

    print("PASS: Invalid topic rejected")

    # TEST 8: Side-effect safety
    print("\n--- TEST 8: Side-effect safety ---")

    conflicting_results = [
        {
            **VALID_RESULTS[0],
            "side_effect_flag": True
        },
        {
            **VALID_RESULTS[1],
            "side_effect_flag": False
        },
        VALID_RESULTS[2]
    ]

    results = validate_batch_classification(
        conflicting_results,
        TEST_COMMENTS
    )

    assert results["TEST001"]["topic"] == "side_effect"
    assert results["TEST001"]["side_effect_flag"] is True

    assert results["TEST002"]["topic"] == "side_effect"
    assert results["TEST002"]["side_effect_flag"] is True

    print("PASS: Conflicting side-effect signals preserved")

    # TEST 9: Invalid response structure
    print("\n--- TEST 9: Invalid response structure ---")

    expect_value_error(
        validate_batch_classification,
        {"unexpected": "object"},
        TEST_COMMENTS
    )

    expect_value_error(
        validate_batch_classification,
        ["invalid result"],
        TEST_COMMENTS
    )

    print("PASS: Invalid response structures rejected")

    # TEST 10: Duplicate input IDs
    print("\n--- TEST 10: Duplicate input IDs ---")

    duplicate_comments = [
        TEST_COMMENTS[0],
        TEST_COMMENTS[0],
        TEST_COMMENTS[2]
    ]

    expect_value_error(
        validate_batch_classification,
        VALID_RESULTS,
        duplicate_comments
    )

    print("PASS: Duplicate input IDs rejected")

    # TEST 11: Mocked Gemini batch request
    print("\n--- TEST 11: Batch API request ---")

    client = Mock()

    client.models.generate_content.return_value = (
        SimpleNamespace(
            text=json.dumps(VALID_RESULTS)
        )
    )

    results = classify_batch(
        client,
        "test-model",
        TEST_COMMENTS,
        prompt
    )

    client.models.generate_content.assert_called_once()

    request = client.models.generate_content.call_args.kwargs

    assert json.loads(request["contents"]) == TEST_COMMENTS

    assert len(results) == 3

    print("PASS: One request classified three comments")
    print("PASS: Correct comment IDs and texts sent")

    # TEST 12: Blank and empty batch handling
    print("\n--- TEST 12: Blank and empty batches ---")

    client = Mock()

    expect_value_error(
        classify_batch,
        client,
        "test-model",
        [],
        prompt
    )

    blank_comments = [
        {
            "comment_id": "BLANK001",
            "comment_text": "   "
        }
    ]

    expect_value_error(
        classify_batch,
        client,
        "test-model",
        blank_comments,
        prompt
    )

    client.models.generate_content.assert_not_called()

    print("PASS: Empty batch rejected")
    print("PASS: Blank comment rejected before API request")

    # TEST 13: Malformed JSON
    print("\n--- TEST 13: Malformed JSON response ---")

    client = Mock()

    client.models.generate_content.return_value = (
        SimpleNamespace(text="This is not valid JSON")
    )

    expect_value_error(
        classify_batch,
        client,
        "test-model",
        TEST_COMMENTS,
        prompt
    )

    print("PASS: Malformed JSON rejected")

    # TEST 14: Empty API response
    print("\n--- TEST 14: Empty API response ---")

    client = Mock()

    client.models.generate_content.return_value = (
        SimpleNamespace(text="")
    )

    expect_value_error(
        classify_batch,
        client,
        "test-model",
        TEST_COMMENTS,
        prompt
    )

    print("PASS: Empty API response rejected")

    print("\nALL BATCH TESTS PASSED")


if __name__ == "__main__":
    verify()
