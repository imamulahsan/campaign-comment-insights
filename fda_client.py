
import requests
from datetime import datetime, timezone, timedelta

FDA_URL = "https://api.fda.gov/drug/event.json"

SEARCH_FIELD = (
    "patient.drug.openfda.substance_name.exact"
)

CACHE_MAX_AGE_DAYS = 7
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


def save_fda_enrichment(
    connection,
    product_id,
    active_ingredient,
    normalized_ingredient,
    result
):
    """Insert or update a product's FDA enrichment result."""

    fetched_at = datetime.now(
        timezone.utc
    ).isoformat()

    connection.execute("""
        INSERT INTO fda_enrichment (
            product_id,
            active_ingredient,
            normalized_ingredient,
            report_count,
            search_query,
            source_last_updated,
            fetched_at,
            status,
            error_message
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)

        ON CONFLICT(product_id) DO UPDATE SET

            active_ingredient =
                excluded.active_ingredient,

            normalized_ingredient =
                excluded.normalized_ingredient,

            report_count =
                excluded.report_count,

            search_query =
                excluded.search_query,

            source_last_updated =
                excluded.source_last_updated,

            fetched_at =
                excluded.fetched_at,

            status =
                excluded.status,

            error_message =
                excluded.error_message
    """, (
        product_id,
        active_ingredient,
        normalized_ingredient,
        result["report_count"],
        result["search_query"],
        result["source_last_updated"],
        fetched_at,
        result["status"],
        result["error_message"]
    ))

    connection.commit()


def is_fda_cache_valid(
    connection,
    product_id,
    active_ingredient,
    normalized_ingredient,
    search_query,
    max_age_days=CACHE_MAX_AGE_DAYS
):
    """Check whether a stored FDA result can be reused."""

    if max_age_days < 0:
        raise ValueError(
            "Cache age must not be negative"
        )

    row = connection.execute("""
        SELECT
            active_ingredient,
            normalized_ingredient,
            search_query,
            fetched_at,
            status
        FROM fda_enrichment
        WHERE product_id = ?
    """, (product_id,)).fetchone()

    if row is None:
        return False

    (
        stored_ingredient,
        stored_normalized,
        stored_query,
        fetched_at,
        status
    ) = row

    # Failed requests must be retried.
    if status not in ("success", "no_results"):
        return False

    # Reject outdated product information.
    if stored_ingredient != active_ingredient:
        return False

    if stored_normalized != normalized_ingredient:
        return False

    if stored_query != search_query:
        return False

    # Check the freshness of the cached result.
    try:

        fetched_time = datetime.fromisoformat(
            fetched_at
        )

        if fetched_time.tzinfo is None:
            return False

        age = (
            datetime.now(timezone.utc)
            - fetched_time
        )

    except (ValueError, TypeError):

        return False

    return (
        timedelta(0)
        <= age
        < timedelta(days=max_age_days)
    )


def enrich_products(
    connection,
    force_refresh=False,
    max_age_days=CACHE_MAX_AGE_DAYS,
    verbose=True
):
    """Retrieve and persist FDA data for all products."""

    if max_age_days < 0:
        raise ValueError(
            "Cache age must not be negative"
        )

    products = connection.execute("""
        SELECT
            product_id,
            product_name,
            active_ingredient
        FROM products
        ORDER BY product_id
    """).fetchall()

    counts = {
        "success": 0,
        "no_results": 0,
        "failed": 0,
        "cached": 0,
        "api_requests": 0
    }

    print(f"Products to check: {len(products)}")

    for (
        product_id,
        product_name,
        active_ingredient
    ) in products:

        # Normalize the ingredient and construct the query.
        try:

            normalized_ingredient = normalize_ingredient(
                active_ingredient
            )

            search_query = build_search_query(
                normalized_ingredient
            )

        except ValueError as error:

            result = failed_result(
                "",
                str(error)
            )

            save_fda_enrichment(
                connection,
                product_id,
                active_ingredient or "",
                "",
                result
            )

            counts["failed"] += 1

            if verbose:
                print(
                    f"{product_name}: "
                    f"failed - {error}"
                )

            continue

        # Reuse an existing valid result.
        if (
            not force_refresh
            and is_fda_cache_valid(
                connection,
                product_id,
                active_ingredient,
                normalized_ingredient,
                search_query,
                max_age_days=max_age_days
            )
        ):

            counts["cached"] += 1

            if verbose:
                print(
                    f"{product_name}: "
                    "cached result reused"
                )

            continue

        # Retrieve current FDA data.
        counts["api_requests"] += 1

        result = fetch_fda_report_count(
            normalized_ingredient
        )

        # Persist the result immediately.
        save_fda_enrichment(
            connection,
            product_id,
            active_ingredient,
            normalized_ingredient,
            result
        )

        status = result["status"]

        counts[status] += 1

        if verbose:

            if status in ("success", "no_results"):

                report_count = result["report_count"]

                print(
                    f"{product_name}: "
                    f"{report_count:,} FDA reports "
                    f"({status})"
                )

            else:

                print(
                    f"{product_name}: failed - "
                    f"{result['error_message']}"
                )

    print("\n--- FDA enrichment summary ---")

    print(f"Successful: {counts['success']}")
    print(f"No results: {counts['no_results']}")
    print(f"Failed: {counts['failed']}")
    print(f"Cached: {counts['cached']}")
    print(f"API requests: {counts['api_requests']}")

    return counts
