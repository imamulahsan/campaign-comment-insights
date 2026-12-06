
import requests


FDA_URL = "https://api.fda.gov/drug/event.json"

SEARCH_FIELD = "patient.drug.openfda.substance_name.exact"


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
    ),
    (
        "TEST01",
        "Diphenhydramine base ingredient",
        "DIPHENHYDRAMINE"
    ),
    (
        "TEST02",
        "Nonexistent ingredient",
        "HALVORIA_TEST_UNKNOWN_INGREDIENT"
    )
]


def test_api():

    for product_id, product_name, ingredient in TEST_CASES:

        print("\n" + "=" * 50)

        print(f"Product ID: {product_id}")
        print(f"Product: {product_name}")
        print(f"Ingredient: {ingredient}")

        params = {
            "search": f'{SEARCH_FIELD}:"{ingredient}"',
            "limit": 1
        }

        try:

            response = requests.get(
                FDA_URL,
                params=params,
                timeout=30
            )

            print(f"Request URL: {response.url}")
            print(f"HTTP status: {response.status_code}")

            if response.status_code == 404:

                print("API response:", response.json())
                continue

            response.raise_for_status()

            data = response.json()

            total = data["meta"]["results"]["total"]
            last_updated = data["meta"]["last_updated"]

            print(f"FDA report count: {total:,}")
            print(f"Source last updated: {last_updated}")

        except requests.RequestException as error:

            print(f"Request failed: {error}")

        except (KeyError, TypeError, ValueError) as error:

            print(f"Invalid API response: {error}")

    print("\n" + "=" * 50)
    print("FDA API tests completed.")


if __name__ == "__main__":
    test_api()
