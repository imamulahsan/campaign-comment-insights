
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
    load_prompt,
    get_pending_comments,
    classify_pending_comments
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

    args = parser.parse_args()
    delivery_folder = args.delivery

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

        # Phase 2: Classify comments
        if args.import_only:
            print("\nClassification skipped (--import-only).")
            return 0

        print("\n--- Phase 2: Classify comments ---")

        pending = get_pending_comments(connection)

        selected = pending

        if args.limit is not None:
            selected = pending[:args.limit]

        # Create an API client only when a nonblank
        # comment actually needs LLM classification.
        client = None
        model = None

        if any(
            comment["comment_text"].strip()
            for comment in selected
        ):
            client, model = create_gemini_client()

        prompt = load_prompt()

        try:
            counts = classify_pending_comments(
                connection,
                client,
                model,
                prompt,
                limit=args.limit
            )

        finally:
            if client is not None:
                client.close()

        if counts["failed"] > 0:
            print(
                "\nPipeline stopped with a classification failure."
            )
            print(
                "Imported data and completed results were preserved."
            )

            return 1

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
