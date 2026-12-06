
import sqlite3
import requests

from datetime import datetime, timezone, timedelta
from pathlib import Path

from fda_client import (
    FDA_URL,
    REQUEST_TIMEOUT,
    CACHE_MAX_AGE_DAYS,
    normalize_ingredient,
    build_search_query
)


BASE_DIR = Path(__file__).resolve().parent

REACTION_FIELD = "patient.reaction.reactionmeddrapt.exact"

TOP_REACTIONS = 10


def failed_reaction_result(search_query, error_message):
    """Create a consistent failed reaction result."""

    return {
        "search_query": search_query,
        "source_last_updated": None,
        "status": "failed",
        "error_message": error_message,
        "reactions": []
    }


def fetch_fda_reactions(normalized_ingredient):
    """Retrieve the most-reported FDA reaction terms."""

    search_query = build_search_query(normalized_ingredient)

    params = {
        "search": search_query,
        "count": REACTION_FIELD,
        "limit": TOP_REACTIONS
    }

    try:
        response = requests.get(
            FDA_URL,
            params=params,
            timeout=REQUEST_TIMEOUT
        )

        if response.status_code == 404:

            error = response.json().get("error", {})

            if (
                error.get("code") == "NOT_FOUND"
                and error.get("message") == "No matches found!"
            ):
                return {
                    "search_query": search_query,
                    "source_last_updated": None,
                    "status": "no_results",
                    "error_message": None,
                    "reactions": []
                }

        response.raise_for_status()

        data = response.json()

        raw_reactions = data["results"]
        last_updated = data["meta"]["last_updated"]

        if (
            not isinstance(last_updated, str)
            or not last_updated.strip()
        ):
            raise ValueError("Invalid FDA update date")

        if (
            not isinstance(raw_reactions, list)
            or not raw_reactions
            or len(raw_reactions) > TOP_REACTIONS
        ):
            raise ValueError("Invalid reaction results")

        reactions = []
        seen_terms = set()

        for reaction in raw_reactions:

            term = reaction["term"]
            count = reaction["count"]

            if not isinstance(term, str) or not term.strip():
                raise ValueError("Invalid reaction term")

            term = term.strip()

            if term in seen_terms:
                raise ValueError("Duplicate reaction term")

            if type(count) is not int or count < 0:
                raise ValueError("Invalid reaction count")

            seen_terms.add(term)

            reactions.append({
                "reaction_term": term,
                "reaction_count": count
            })

        # Deterministic ordering, including equal counts.
        reactions.sort(
            key=lambda item: (
                -item["reaction_count"],
                item["reaction_term"]
            )
        )

        for rank, reaction in enumerate(reactions, start=1):
            reaction["reaction_rank"] = rank

        return {
            "search_query": search_query,
            "source_last_updated": last_updated,
            "status": "success",
            "error_message": None,
            "reactions": reactions
        }

    except requests.Timeout:

        return failed_reaction_result(
            search_query,
            "FDA reaction request timed out"
        )

    except requests.HTTPError as error:

        status_code = (
            error.response.status_code
            if error.response is not None
            else "unknown"
        )

        return failed_reaction_result(
            search_query,
            f"FDA HTTP error: {status_code}"
        )

    except requests.RequestException as error:

        return failed_reaction_result(
            search_query,
            f"FDA request failed: {type(error).__name__}"
        )

    except (KeyError, TypeError, ValueError, AttributeError) as error:

        return failed_reaction_result(
            search_query,
            f"Invalid FDA response: {type(error).__name__}"
        )


def save_fda_reactions(
    connection,
    product_id,
    active_ingredient,
    normalized_ingredient,
    result
):
    """Atomically save reaction metadata and reaction rows."""

    fetched_at = datetime.now(timezone.utc).isoformat()

    with connection:

        connection.execute("""
            INSERT INTO fda_reaction_enrichment (
                product_id,
                active_ingredient,
                normalized_ingredient,
                search_query,
                count_field,
                reaction_limit,
                source_last_updated,
                fetched_at,
                status,
                error_message
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)

            ON CONFLICT(product_id) DO UPDATE SET
                active_ingredient = excluded.active_ingredient,
                normalized_ingredient = excluded.normalized_ingredient,
                search_query = excluded.search_query,
                count_field = excluded.count_field,
                reaction_limit = excluded.reaction_limit,
                source_last_updated = excluded.source_last_updated,
                fetched_at = excluded.fetched_at,
                status = excluded.status,
                error_message = excluded.error_message
        """, (
            product_id,
            active_ingredient,
            normalized_ingredient,
            result["search_query"],
            REACTION_FIELD,
            TOP_REACTIONS,
            result["source_last_updated"],
            fetched_at,
            result["status"],
            result["error_message"]
        ))

        # Remove the previous snapshot's reaction rows.
        connection.execute("""
            DELETE FROM fda_reactions
            WHERE product_id = ?
        """, (product_id,))

        if result["status"] == "success":

            connection.executemany("""
                INSERT INTO fda_reactions (
                    product_id,
                    reaction_term,
                    reaction_count,
                    reaction_rank
                )
                VALUES (?, ?, ?, ?)
            """, [
                (
                    product_id,
                    reaction["reaction_term"],
                    reaction["reaction_count"],
                    reaction["reaction_rank"]
                )
                for reaction in result["reactions"]
            ])


def is_reaction_cache_valid(
    connection,
    product_id,
    active_ingredient,
    normalized_ingredient,
    search_query,
    max_age_days=CACHE_MAX_AGE_DAYS
):
    """Check whether an existing reaction snapshot is reusable."""

    if max_age_days < 0:
        raise ValueError("Cache age must not be negative")

    row = connection.execute("""
        SELECT
            active_ingredient,
            normalized_ingredient,
            search_query,
            count_field,
            reaction_limit,
            fetched_at,
            status
        FROM fda_reaction_enrichment
        WHERE product_id = ?
    """, (product_id,)).fetchone()

    if row is None:
        return False

    (
        stored_ingredient,
        stored_normalized,
        stored_query,
        stored_count_field,
        stored_limit,
        fetched_at,
        status
    ) = row

    if status not in ("success", "no_results"):
        return False

    if stored_ingredient != active_ingredient:
        return False

    if stored_normalized != normalized_ingredient:
        return False

    if stored_query != search_query:
        return False

    if stored_count_field != REACTION_FIELD:
        return False

    if stored_limit != TOP_REACTIONS:
        return False

    ranks = connection.execute("""
        SELECT reaction_rank
        FROM fda_reactions
        WHERE product_id = ?
        ORDER BY reaction_rank
    """, (product_id,)).fetchall()

    if status == "success":

        if not 1 <= len(ranks) <= TOP_REACTIONS:
            return False

        if [row[0] for row in ranks] != list(
            range(1, len(ranks) + 1)
        ):
            return False

    elif ranks:
        return False

    try:

        fetched_time = datetime.fromisoformat(fetched_at)

        if fetched_time.tzinfo is None:
            return False

        age = datetime.now(timezone.utc) - fetched_time

    except (ValueError, TypeError):
        return False

    return (
        timedelta(0)
        <= age
        < timedelta(days=max_age_days)
    )


def enrich_product_reactions(
    connection,
    force_refresh=False,
    max_age_days=CACHE_MAX_AGE_DAYS,
    verbose=True
):
    """Retrieve and persist ranked reactions for all products."""

    if max_age_days < 0:
        raise ValueError("Cache age must not be negative")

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

    for product_id, product_name, active_ingredient in products:

        try:
            normalized_ingredient = normalize_ingredient(
                active_ingredient
            )

            search_query = build_search_query(
                normalized_ingredient
            )

        except ValueError as error:

            result = failed_reaction_result("", str(error))

            save_fda_reactions(
                connection,
                product_id,
                active_ingredient or "",
                "",
                result
            )

            counts["failed"] += 1

            if verbose:
                print(f"{product_name}: failed - {error}")

            continue

        if (
            not force_refresh
            and is_reaction_cache_valid(
                connection,
                product_id,
                active_ingredient,
                normalized_ingredient,
                search_query,
                max_age_days
            )
        ):
            counts["cached"] += 1

            if verbose:
                print(f"{product_name}: cached reactions reused")

            continue

        counts["api_requests"] += 1

        result = fetch_fda_reactions(normalized_ingredient)

        save_fda_reactions(
            connection,
            product_id,
            active_ingredient,
            normalized_ingredient,
            result
        )

        counts[result["status"]] += 1

        if verbose:

            if result["status"] == "success":

                print(
                    f"{product_name}: "
                    f"{len(result['reactions'])} reactions saved"
                )

            elif result["status"] == "no_results":

                print(f"{product_name}: no reactions found")

            else:

                print(
                    f"{product_name}: failed - "
                    f"{result['error_message']}"
                )

    if verbose:

        print("\n--- FDA reaction enrichment summary ---")

        print(f"Successful: {counts['success']}")
        print(f"No results: {counts['no_results']}")
        print(f"Failed: {counts['failed']}")
        print(f"Cached: {counts['cached']}")
        print(f"API requests: {counts['api_requests']}")

    return counts


if __name__ == "__main__":

    db_path = BASE_DIR / "campaigns.db"

    if not db_path.is_file():
        raise SystemExit("Database not found. Import data first.")

    connection = sqlite3.connect(db_path)

    try:

        connection.execute("PRAGMA foreign_keys=ON")

        connection.executescript(
            (BASE_DIR / "schema.sql").read_text(
                encoding="utf-8"
            )
        )

        counts = enrich_product_reactions(connection)

    finally:

        connection.close()

    raise SystemExit(1 if counts["failed"] else 0)
