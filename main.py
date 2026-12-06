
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
        help="Import data without LLM classification"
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

    args = parser.parse_args()
    delivery_folder = args.delivery

    # Validate command-line arguments
    if not delivery_folder.is_dir():
        parser.error(
            f"Delivery folder not found: {delivery_folder}"
        )

    if args.limit is not None and args.limit < 1:
        parser.error("--limit must be greater than zero")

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

    connection = sqlite3.connect(args.db)

    try:
        connection.execute("PRAGMA foreign_keys = ON")

        schema = SCHEMA_PATH.read_text(encoding="utf-8")
        connection.executescript(schema)

        print("Database initialized successfully.")
        print(f"Database: {args.db}")
        print(f"Processing: {delivery_folder}")

        # Phase 1: Import data
        print("\n--- Phase 1: Import data ---")

        import_products(connection, delivery_folder)
        import_campaigns(connection, delivery_folder)
        import_posts(connection, delivery_folder)
        import_comments(connection, delivery_folder)

        connection.commit()

        print("Import completed successfully.")

        # Mark stale classifications and unresolved
        # post relationships for human review.
        refresh_review_flags(connection)

        # Phase 2: Classify comments
        if args.import_only:
            print("\nClassification skipped (--import-only).")
            return 0

        print("\n--- Phase 2: Classify comments ---")

        pending = get_pending_comments(connection)

        selected = pending

        if args.limit is not None:
            selected = pending[:args.limit]

        client = None
        model = None

        # Load the combined classification prompt
        prompt = load_batch_prompt()

        try:
            # Create an API client only when nonblank
            # comments require LLM classification.
            if any(
                comment["comment_text"].strip()
                for comment in selected
            ):
                client, model = create_gemini_client()

            # Process comments in rate-limited batches
            counts = classify_pending_batches(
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

        # Handle classification failures
        if counts["failed"] > 0:
            print(
                "\nPipeline stopped with a classification failure."
            )
            print(
                "Imported data and completed results were preserved."
            )

            return 1

        # Check whether any comments remain pending
        remaining = len(get_pending_comments(connection))

        if remaining > 0:
            print(
                f"\nPartial processing completed. "
                f"{remaining} comments remain pending."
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
