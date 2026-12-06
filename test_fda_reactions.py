
import requests

from fda_client import (
    FDA_URL,
    REQUEST_TIMEOUT,
    build_search_query
)


REACTION_FIELD = "patient.reaction.reactionmeddrapt.exact"

TOP_REACTIONS = 10

TEST_CASES = [
    (
        "P01",
        "Calmeryn Night",
        "DIPHENHYDRAMINE HYDROCHLORIDE"
    ),
    (
        "P02",
        "Gastrelle",
        "CALCIUM CARBONATE"
    ),
    (
        "P03",
        "Dermolyx",
        "HYDROCORTISONE"
    )
]


def test_reactions():

    for product_id, product_name, ingredient in TEST_CASES:

        print("\n" + "=" * 60)

        print(f"Product ID: {product_id}")
        print(f"Product: {product_name}")
        print(f"Ingredient: {ingredient}")

        params = {
            "search": build_search_query(ingredient),
            "count": REACTION_FIELD,
            "limit": TOP_REACTIONS
        }

        try:

            response = requests.get(
                FDA_URL,
                params=params,
                timeout=REQUEST_TIMEOUT
            )

            print(f"HTTP status: {response.status_code}")
            print(f"Request URL: {response.url}")

            response.raise_for_status()

            data = response.json()

            reactions = data["results"]

            last_updated = data["meta"]["last_updated"]

            print(f"Source last updated: {last_updated}")
            print(f"Reaction results returned: {len(reactions)}")

            print("\nMost-reported reactions:")

            for rank, reaction in enumerate(
                reactions[:TOP_REACTIONS],
                start=1
            ):

                term = reaction["term"]
                count = reaction["count"]

                print(
                    f"{rank:>2}. {term:<40} {count:>10,}"
                )

        except requests.RequestException as error:

            print(f"Request failed: {error}")

        except (KeyError, TypeError, ValueError) as error:

            print(f"Invalid API response: {error}")

    print("\n" + "=" * 60)
    print("FDA reaction exploration completed.")


if __name__ == "__main__":
    test_reactions()
