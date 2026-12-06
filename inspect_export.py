
import csv
import sqlite3

from pathlib import Path
from collections import Counter

from exporter import (
    CSV_COLUMNS,
    DEFAULT_OUTPUT_PATH,
    get_export_rows
)


BASE_DIR = Path(__file__).resolve().parent

DB_PATH = BASE_DIR / "campaigns.db"


def inspect():

    print("\n--- CSV FILE VERIFICATION ---")

    assert DEFAULT_OUTPUT_PATH.is_file(), (
        "CSV file does not exist"
    )

    with DEFAULT_OUTPUT_PATH.open(
        encoding="utf-8",
        newline=""
    ) as file:

        reader = csv.DictReader(file)

        headers = reader.fieldnames

        rows = list(reader)

    assert headers == CSV_COLUMNS

    print("PASS: Exact required column names")

    assert len(rows) == 3464

    print(f"CSV rows: {len(rows)}")

    ids = [
        row["comment_id"]
        for row in rows
    ]

    assert len(set(ids)) == len(rows)

    print(f"Unique comment IDs: {len(set(ids))}")

    assert ids == sorted(ids)

    print("PASS: Deterministic comment ID ordering")

    flags = Counter(
        row["side_effect_flag"]
        for row in rows
    )

    assert set(flags) <= {"true", "false"}

    assert flags["true"] == 234
    assert flags["false"] == 3230

    print("\n--- SIDE-EFFECT FLAGS ---")

    print(f"True: {flags['true']}")
    print(f"False: {flags['false']}")

    print("\n--- TOPIC DISTRIBUTION ---")

    topics = Counter(
        row["topic"]
        for row in rows
    )

    for topic, count in topics.most_common():

        print(f"{topic}: {count}")

    print("\n--- SENTIMENT DISTRIBUTION ---")

    sentiments = Counter(
        row["sentiment"]
        for row in rows
    )

    for sentiment, count in sentiments.most_common():

        print(f"{sentiment}: {count}")

    print("\n--- DATABASE COMPARISON ---")

    connection = sqlite3.connect(
        DB_PATH.as_uri() + "?mode=ro",
        uri=True
    )

    try:

        database_rows = get_export_rows(
            connection
        )

        assert rows == database_rows, (
            "CSV does not match the current database"
        )

        print(
            "PASS: Every CSV row matches "
            "the current database"
        )

    finally:

        connection.close()

    print("\n--- FILE INFORMATION ---")

    print(f"File: {DEFAULT_OUTPUT_PATH}")

    print(
        f"Size: "
        f"{DEFAULT_OUTPUT_PATH.stat().st_size:,} bytes"
    )

    print("\nALL CSV INTEGRITY CHECKS PASSED")


if __name__ == "__main__":
    inspect()
