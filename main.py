
import argparse
import sqlite3
from pathlib import Path

from importer import (
    import_products,
    import_campaigns,
    import_posts,
    import_comments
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

    args = parser.parse_args()
    delivery_folder = args.delivery

    if not delivery_folder.is_dir():
        parser.error(f"Delivery folder not found: {delivery_folder}")

    connection = sqlite3.connect(DB_PATH)

    try:
        connection.execute("PRAGMA foreign_keys = ON")

        schema = SCHEMA_PATH.read_text(encoding="utf-8")
        connection.executescript(schema)

        print("Database initialized successfully.")
        print(f"Processing: {delivery_folder}")

        import_products(connection, delivery_folder)
        import_campaigns(connection, delivery_folder)
        import_posts(connection, delivery_folder)
        import_comments(connection, delivery_folder)

        connection.commit()

        print("Delivery processing completed.")

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()


if __name__ == "__main__":
    main()
