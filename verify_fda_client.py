
from unittest.mock import Mock, patch

import requests

from fda_client import (
    FDA_URL,
    REQUEST_TIMEOUT,
    normalize_ingredient,
    build_search_query,
    fetch_fda_report_count
)


def expect_value_error(function, *args):

    try:
        function(*args)

    except ValueError:
        return

    raise AssertionError("Expected ValueError")


def mock_response(status_code, data):

    response = Mock()

    response.status_code = status_code

    response.json.return_value = data

    if status_code >= 400:

        response.raise_for_status.side_effect = (
            requests.HTTPError(
                f"HTTP {status_code}",
                response=response
            )
        )

    return response


def verify():

    # TEST 1: Known ingredients
    print("\n--- TEST 1: Ingredient normalization ---")

    assert normalize_ingredient(
        "Diphenhydramine HCl 50 mg"
    ) == "DIPHENHYDRAMINE HYDROCHLORIDE"

    assert normalize_ingredient(
        "Calcium Carbonate 680mg"
    ) == "CALCIUM CARBONATE"

    assert normalize_ingredient(
        "hydrocortisone 1%"
    ) == "HYDROCORTISONE"

    print("PASS: All three ingredients normalized")

    # TEST 2: Capitalization and whitespace
    print("\n--- TEST 2: Whitespace and capitalization ---")

    assert normalize_ingredient(
        "  HYDROCORTISONE   1%  "
    ) == "HYDROCORTISONE"

    print("PASS: Formatting differences handled")

    # TEST 3: Unsupported ingredients
    print("\n--- TEST 3: Unsupported ingredients ---")

    expect_value_error(
        normalize_ingredient,
        "Unknown ingredient"
    )

    expect_value_error(
        normalize_ingredient,
        ""
    )

    expect_value_error(
        normalize_ingredient,
        None
    )

    print("PASS: Unsupported ingredients rejected")

    # TEST 4: Query construction
    print("\n--- TEST 4: Query construction ---")

    query = build_search_query("CALCIUM CARBONATE")

    expected_query = (
        "patient.drug.openfda.substance_name.exact:"
        '"CALCIUM CARBONATE"'
    )

    assert query == expected_query

    expect_value_error(build_search_query, "")

    expect_value_error(
        build_search_query,
        'CALCIUM" OR "*"'
    )

    print("PASS: Exact search query generated")
    print("PASS: Invalid search expressions rejected")

    # TEST 5: Successful FDA response
    print("\n--- TEST 5: Successful response ---")

    response = mock_response(200, {
        "meta": {
            "last_updated": "2026-10-28",
            "results": {
                "total": 359787
            }
        }
    })

    with patch(
        "fda_client.requests.get",
        return_value=response
    ) as mock_get:

        result = fetch_fda_report_count(
            "CALCIUM CARBONATE"
        )

        mock_get.assert_called_once_with(
            FDA_URL,
            params={
                "search": expected_query,
                "limit": 1
            },
            timeout=REQUEST_TIMEOUT
        )

    assert result["status"] == "success"
    assert result["report_count"] == 359787

    assert (
        result["source_last_updated"]
        == "2026-10-28"
    )

    assert result["error_message"] is None

    print("PASS: Report count extracted")
    print("PASS: Correct request parameters")

    # TEST 6: Confirmed no results
    print("\n--- TEST 6: No matching reports ---")

    response = mock_response(404, {
        "error": {
            "code": "NOT_FOUND",
            "message": "No matches found!"
        }
    })

    with patch(
        "fda_client.requests.get",
        return_value=response
    ):

        result = fetch_fda_report_count(
            "UNKNOWN INGREDIENT"
        )

    assert result["status"] == "no_results"
    assert result["report_count"] == 0
    assert result["error_message"] is None

    print("PASS: Confirmed no-results response stored as zero")

    # TEST 7: Unexpected 404
    print("\n--- TEST 7: Unexpected HTTP 404 ---")

    response = mock_response(404, {
        "error": {
            "code": "NOT_FOUND",
            "message": "Endpoint not found"
        }
    })

    with patch(
        "fda_client.requests.get",
        return_value=response
    ):

        result = fetch_fda_report_count(
            "HYDROCORTISONE"
        )

    assert result["status"] == "failed"
    assert result["report_count"] is None

    print("PASS: Unexpected 404 not treated as zero")

    # TEST 8: Timeout
    print("\n--- TEST 8: Request timeout ---")

    with patch(
        "fda_client.requests.get",
        side_effect=requests.Timeout()
    ):

        result = fetch_fda_report_count(
            "HYDROCORTISONE"
        )

    assert result["status"] == "failed"
    assert result["report_count"] is None

    assert (
        result["error_message"]
        == "FDA request timed out"
    )

    print("PASS: Timeout handled safely")

    # TEST 9: HTTP failures
    print("\n--- TEST 9: HTTP failures ---")

    for status_code in (400, 429, 500, 503):

        response = mock_response(
            status_code,
            {"error": "Simulated failure"}
        )

        with patch(
            "fda_client.requests.get",
            return_value=response
        ):

            result = fetch_fda_report_count(
                "HYDROCORTISONE"
            )

        assert result["status"] == "failed"

        assert result["report_count"] is None

        assert (
            result["error_message"]
            == f"FDA HTTP error: {status_code}"
        )

    print("PASS: HTTP 400, 429, 500 and 503 handled")

    # TEST 10: Missing response fields
    print("\n--- TEST 10: Invalid response structure ---")

    response = mock_response(200, {
        "unexpected": "response"
    })

    with patch(
        "fda_client.requests.get",
        return_value=response
    ):

        result = fetch_fda_report_count(
            "HYDROCORTISONE"
        )

    assert result["status"] == "failed"
    assert result["report_count"] is None

    print("PASS: Missing response fields rejected")

    # TEST 11: Invalid report counts
    print("\n--- TEST 11: Invalid report counts ---")

    for invalid_count in (
        -1,
        None,
        "100",
        12.5,
        True
    ):

        response = mock_response(200, {
            "meta": {
                "last_updated": "2026-10-28",
                "results": {
                    "total": invalid_count
                }
            }
        })

        with patch(
            "fda_client.requests.get",
            return_value=response
        ):

            result = fetch_fda_report_count(
                "HYDROCORTISONE"
            )

        assert result["status"] == "failed"
        assert result["report_count"] is None

    print("PASS: All invalid report counts rejected")

    # TEST 12: Malformed JSON
    print("\n--- TEST 12: Malformed JSON ---")

    response = mock_response(200, None)

    response.json.side_effect = ValueError(
        "Invalid JSON"
    )

    with patch(
        "fda_client.requests.get",
        return_value=response
    ):

        result = fetch_fda_report_count(
            "HYDROCORTISONE"
        )

    assert result["status"] == "failed"
    assert result["report_count"] is None

    print("PASS: Malformed JSON handled safely")

    # TEST 13: Connection failure
    print("\n--- TEST 13: Connection failure ---")

    with patch(
        "fda_client.requests.get",
        side_effect=requests.ConnectionError()
    ):

        result = fetch_fda_report_count(
            "HYDROCORTISONE"
        )

    assert result["status"] == "failed"
    assert result["report_count"] is None

    print("PASS: Connection failure handled safely")

    print("\nALL FDA CLIENT TESTS PASSED")


if __name__ == "__main__":
    verify()
