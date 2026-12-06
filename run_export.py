
import argparse
import sqlite3

from pathlib import Path

from exporter import (
    DEFAULT_OUTPUT_PATH,
    export_classifications
)


BASE_DIR = Path(__file__).resolve().parent

DB_PATH = BASE_DIR / "campaigns.db"


def main():

    parser = argparse.ArgumentParser(
        description="Export validated comment classifications"
    )

    parser.add_argument(
        "--db",
        type=Path,
        default=DB_PATH,
        help="Path to the SQLite database"
    )

    parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_OUTPUT_PATH,
        help="Path to the generated CSV file"
    )

    args = parser.parse_args()

    if not args.db.is_file():

        parser.error(
            f"Database not found: {args.db}"
        )

    if args.output.suffix.lower() != ".csv":

        parser.error(
            "Output file must have a .csv extension"
        )

    if args.output.resolve() == args.db.resolve():

        parser.error(
            "Output must not overwrite the database"
        )

    connection = sqlite3.connect(
        args.db.resolve().as_uri() + "?mode=ro",
        uri=True
    )

    try:

        print(f"Database: {args.db.resolve()}")

        print("\n--- Export classifications ---")

        export_classifications(
            connection,
            args.output
        )

        print("\nCSV export completed successfully.")

        return 0

    except (ValueError, OSError, sqlite3.Error) as error:

        print(f"\nExport failed: {error}")

        print(
            "No new complete CSV was published. "
            "Any existing CSV may represent an older snapshot."
        )

        return 1

    finally:

        connection.close()


if __name__ == "__main__":
    raise SystemExit(main())
