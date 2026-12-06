
import argparse
import sqlite3

from pathlib import Path

from fda_client import (
    CACHE_MAX_AGE_DAYS,
    enrich_products
)

from fda_reactions import enrich_product_reactions


BASE_DIR = Path(__file__).resolve().parent

DB_PATH = BASE_DIR / "campaigns.db"

SCHEMA_PATH = BASE_DIR / "schema.sql"


def main():

    parser = argparse.ArgumentParser(
        description="Refresh openFDA product enrichment"
    )

    parser.add_argument(
        "--db",
        type=Path,
        default=DB_PATH,
        help="Path to the SQLite database"
    )

    parser.add_argument(
        "--force-refresh",
        action="store_true",
        help="Refresh FDA results even if the cache is valid"
    )

    parser.add_argument(
        "--max-age-days",
        type=int,
        default=CACHE_MAX_AGE_DAYS,
        help="Maximum age of cached FDA results in days"
    )

    args = parser.parse_args()

    if args.max_age_days < 0:
        parser.error(
            "--max-age-days cannot be negative"
        )

    if not args.db.is_file():
        parser.error(
            f"Database not found: {args.db}"
        )

    connection = sqlite3.connect(args.db)

    try:

        connection.execute("PRAGMA foreign_keys = ON")

        connection.executescript(
            SCHEMA_PATH.read_text(encoding="utf-8")
        )

        product_count = connection.execute("""
            SELECT COUNT(*)
            FROM products
        """).fetchone()[0]

        if product_count == 0:
            print("No products found. Import a delivery first.")
            return 1

        print(f"Database: {args.db}")

        # -----------------------------------------
        # FDA REPORT COUNTS
        # -----------------------------------------

        print("\n--- FDA report counts ---")

        counts = enrich_products(
            connection,
            force_refresh=args.force_refresh,
            max_age_days=args.max_age_days
        )

        # -----------------------------------------
        # FDA REACTION ENRICHMENT
        # -----------------------------------------

        print("\n--- FDA most-reported reactions ---")

        reaction_counts = enrich_product_reactions(
            connection,
            force_refresh=args.force_refresh,
            max_age_days=args.max_age_days
        )

        # -----------------------------------------
        # COMBINED SUMMARY
        # -----------------------------------------

        total_failed = (
            counts["failed"]
            + reaction_counts["failed"]
        )

        total_requests = (
            counts["api_requests"]
            + reaction_counts["api_requests"]
        )

        total_cached = (
            counts["cached"]
            + reaction_counts["cached"]
        )

        print("\n--- Combined FDA enrichment summary ---")

        print(f"Products: {product_count}")

        print(
            f"Report-count failures: "
            f"{counts['failed']}"
        )

        print(
            f"Reaction enrichment failures: "
            f"{reaction_counts['failed']}"
        )

        print(f"Total failures: {total_failed}")
        print(f"Total cached results: {total_cached}")
        print(f"Total API requests: {total_requests}")

        if total_failed > 0:

            print(
                "\nFDA enrichment completed "
                "with failures."
            )

            print(
                "Successful results were preserved. "
                "Failed products can be retried."
            )

            return 1

        print("\nFDA enrichment completed successfully.")

        return 0

    except Exception:

        connection.rollback()
        raise

    finally:

        connection.close()


if __name__ == "__main__":
    raise SystemExit(main())
