
import requests


FDA_URL = "https://api.fda.gov/drug/event.json"

SEARCH_FIELD = (
    "patient.drug.openfda.substance_name.exact"
)

REQUEST_TIMEOUT = 30


INGREDIENT_MAPPING = {
    "diphenhydramine hcl 50 mg":
        "DIPHENHYDRAMINE HYDROCHLORIDE",

    "calcium carbonate 680mg":
        "CALCIUM CARBONATE",

    "hydrocortisone 1%":
        "HYDROCORTISONE"
}


def normalize_ingredient(active_ingredient):
    """Convert a stored ingredient into an FDA search term."""

    if not isinstance(active_ingredient, str):
        raise ValueError("Active ingredient must be a string")

    normalized_key = " ".join(
        active_ingredient.strip().lower().split()
    )

    if normalized_key not in INGREDIENT_MAPPING:
        raise ValueError(
            f"Unsupported active ingredient: {active_ingredient}"
        )

    return INGREDIENT_MAPPING[normalized_key]


def build_search_query(normalized_ingredient):
    """Build an exact openFDA ingredient search query."""

    if not isinstance(normalized_ingredient, str):
        raise ValueError("Ingredient must be a string")

    ingredient = normalized_ingredient.strip()

    if not ingredient:
        raise ValueError("Ingredient must not be empty")

    # Prevent unexpected search syntax in ingredient names.
    if not all(
        character.isalnum() or character in " -"
        for character in ingredient
    ):
        raise ValueError("Invalid ingredient search term")

    return f'{SEARCH_FIELD}:"{ingredient}"'


def failed_result(search_query, error_message):
    """Create a consistent result for failed requests."""

    return {
        "report_count": None,
        "search_query": search_query,
        "source_last_updated": None,
        "status": "failed",
        "error_message": error_message
    }


def fetch_fda_report_count(normalized_ingredient):
    """Retrieve the matching FDA adverse-event report count."""

    search_query = build_search_query(
        normalized_ingredient
    )

    params = {
        "search": search_query,
        "limit": 1
    }

    try:

        response = requests.get(
            FDA_URL,
            params=params,
            timeout=REQUEST_TIMEOUT
        )

        # A confirmed no-matches response is not a failure.
        if response.status_code == 404:

            data = response.json()

            error = data.get("error", {})

            if (
                error.get("code") == "NOT_FOUND"
                and error.get("message") == "No matches found!"
            ):

                return {
                    "report_count": 0,
                    "search_query": search_query,
                    "source_last_updated": None,
                    "status": "no_results",
                    "error_message": None
                }

        # Reject all other unsuccessful HTTP responses.
        response.raise_for_status()

        data = response.json()

        total = data["meta"]["results"]["total"]

        last_updated = data["meta"]["last_updated"]

        # bool is a subclass of int in Python, so check
        # the exact type rather than using isinstance().
        if type(total) is not int or total < 0:
            raise ValueError("Invalid FDA report count")

        if (
            not isinstance(last_updated, str)
            or not last_updated.strip()
        ):
            raise ValueError("Invalid FDA update date")

        return {
            "report_count": total,
            "search_query": search_query,
            "source_last_updated": last_updated,
            "status": "success",
            "error_message": None
        }

    except requests.Timeout:

        return failed_result(
            search_query,
            "FDA request timed out"
        )

    except requests.HTTPError as error:

        status_code = (
            error.response.status_code
            if error.response is not None
            else "unknown"
        )

        return failed_result(
            search_query,
            f"FDA HTTP error: {status_code}"
        )

    except requests.RequestException as error:

        return failed_result(
            search_query,
            f"FDA request failed: {type(error).__name__}"
        )

    except (
        KeyError,
        TypeError,
        ValueError,
        AttributeError
    ) as error:

        return failed_result(
            search_query,
            f"Invalid FDA response: {type(error).__name__}"
        )
