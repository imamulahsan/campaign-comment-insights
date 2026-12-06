
import argparse
import sqlite3

from pathlib import Path

from importer import (
    import_products,
    import_campaigns,
    import_posts,
    import_comments
)

from classifier import (
    create_gemini_client,
    load_batch_prompt,
    get_pending_comments,
    classify_pending_batches,
    refresh_review_flags
)

from fda_client import (
    CACHE_MAX_AGE_DAYS,
    enrich_products
)


BASE_DIR = Path(__file__).resolve().parent

DB_PATH = BASE_DIR / "campaigns.db"

SCHEMA_PATH = BASE_DIR / "schema.sql"


def main():

    parser = argparse.ArgumentParser(
        description="Campaign Comment Insights Pipeline"
    )

    parser.add_argument(
        "delivery",
        type=Path,
        help="Path to the delivery folder"
    )

    parser.add_argument(
        "--import-only",
        action="store_true",
        help="Import data without external API processing"
    )

    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Maximum number of pending comments to process"
    )

    parser.add_argument(
        "--db",
        type=Path,
        default=DB_PATH,
        help="Path to the SQLite database"
    )

    parser.add_argument(
        "--batch-size",
        type=int,
        default=10,
        help="Number of comments per API request"
    )

    parser.add_argument(
        "--request-interval",
        type=float,
        default=5.0,
        help="Minimum seconds between API request starts"
    )

    parser.add_argument(
        "--skip-fda",
        action="store_true",
        help="Skip openFDA enrichment"
    )

    parser.add_argument(
        "--refresh-fda",
        action="store_true",
        help="Refresh FDA results even if the cache is valid"
    )

    parser.add_argument(
        "--fda-max-age-days",
        type=int,
        default=CACHE_MAX_AGE_DAYS,
        help="Maximum age of cached FDA results in days"
    )

    args = parser.parse_args()

    delivery_folder = args.delivery

    # Validate command-line arguments.

    if not delivery_folder.is_dir():

        parser.error(
            f"Delivery folder not found: {delivery_folder}"
        )

    if args.limit is not None and args.limit < 1:

        parser.error(
            "--limit must be greater than zero"
        )

    if args.import_only and args.limit is not None:

        parser.error(
            "--limit cannot be used with --import-only"
        )

    if args.batch_size < 1:

        parser.error(
            "--batch-size must be greater than zero"
        )

    if not 5.0 <= args.request_interval < float("inf"):

        parser.error(
            "--request-interval must be finite "
            "and at least 5 seconds"
        )

    if args.fda_max_age_days < 0:

        parser.error(
            "--fda-max-age-days cannot be negative"
        )

    if args.skip_fda and args.refresh_fda:

        parser.error(
            "--skip-fda cannot be combined "
            "with --refresh-fda"
        )

    if args.import_only and args.refresh_fda:

        parser.error(
            "--refresh-fda cannot be used "
            "with --import-only"
        )

    connection = sqlite3.connect(args.db)

    try:

        connection.execute("PRAGMA foreign_keys = ON")

        schema = SCHEMA_PATH.read_text(
            encoding="utf-8"
        )

        connection.executescript(schema)

        print("Database initialized successfully.")
        print(f"Database: {args.db}")
        print(f"Processing: {delivery_folder}")

        # -----------------------------------------
        # PHASE 1: IMPORT DATA
        # -----------------------------------------

        print("\n--- Phase 1: Import data ---")

        import_products(
            connection,
            delivery_folder
        )

        import_campaigns(
            connection,
            delivery_folder
        )

        import_posts(
            connection,
            delivery_folder
        )

        import_comments(
            connection,
            delivery_folder
        )

        connection.commit()

        print("Import completed successfully.")

        refresh_review_flags(connection)

        if args.import_only:

            print(
                "\nClassification skipped (--import-only)."
            )

            print(
                "FDA enrichment skipped (--import-only)."
            )

            return 0

        # -----------------------------------------
        # PHASE 2: LLM CLASSIFICATION
        # -----------------------------------------

        print("\n--- Phase 2: Classify comments ---")

        pending = get_pending_comments(connection)

        selected = pending

        if args.limit is not None:

            selected = pending[:args.limit]

        client = None
        model = None

        prompt = load_batch_prompt()

        try:

            if any(
                comment["comment_text"].strip()
                for comment in selected
            ):

                client, model = create_gemini_client()

            classification_counts = classify_pending_batches(
                connection,
                client,
                model,
                prompt,
                limit=args.limit,
                batch_size=args.batch_size,
                request_interval=args.request_interval
            )

        finally:

            if client is not None:
                client.close()

        # -----------------------------------------
        # PHASE 3: OPENFDA ENRICHMENT
        # -----------------------------------------

        fda_failed = 0

        if args.skip_fda:

            print(
                "\nFDA enrichment skipped (--skip-fda)."
            )

        else:

            print("\n--- Phase 3: FDA enrichment ---")

            fda_counts = enrich_products(
                connection,
                force_refresh=args.refresh_fda,
                max_age_days=args.fda_max_age_days
            )

            fda_failed = fda_counts["failed"]

        # -----------------------------------------
        # FINAL PIPELINE SUMMARY
        # -----------------------------------------

        remaining = len(
            get_pending_comments(connection)
        )

        print("\n--- Final pipeline summary ---")

        print(
            "Pending classifications:",
            remaining
        )

        print(
            "Classification failures in this run:",
            classification_counts["failed"]
        )

        if args.skip_fda:

            print("FDA enrichment: Skipped")

        else:

            print(
                "FDA enrichment failures:",
                fda_failed
            )

        if (
            classification_counts["failed"] > 0
            or fda_failed > 0
        ):

            print(
                "\nPipeline completed with failures."
            )

            print(
                "Imported data and completed results "
                "were preserved."
            )

            print(
                "Run the command again to retry "
                "failed processing."
            )

            return 1

        if remaining > 0:

            print(
                f"\nPartial processing completed. "
                f"{remaining} comments remain pending."
            )

        elif args.skip_fda:

            print(
                "\nDelivery processing completed "
                "with FDA enrichment skipped."
            )

        else:

            print("\nDelivery processing completed.")

        return 0

    except Exception:

        connection.rollback()
        raise

    finally:

        connection.close()


if __name__ == "__main__":
    raise SystemExit(main())
