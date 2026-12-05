
import csv
import re
from datetime import datetime


def import_products(connection, delivery_folder):
    file_path = delivery_folder / "products.csv"

    if not file_path.exists():
        print("No products.csv found. Using existing products.")
        return

    with file_path.open(
        "r", encoding="utf-8-sig", newline=""
    ) as file:
        reader = csv.DictReader(file)

        for row in reader:
            connection.execute("""
                INSERT INTO products (
                    product_id,
                    product_name,
                    category,
                    form,
                    active_ingredient,
                    launch_date
                )
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(product_id) DO UPDATE SET
                    product_name = excluded.product_name,
                    category = excluded.category,
                    form = excluded.form,
                    active_ingredient = excluded.active_ingredient,
                    launch_date = excluded.launch_date
            """, (
                row["product_id"],
                row["product_name"],
                row["category"],
                row["form"],
                row["active_ingredient"],
                row["launch_date"]
            ))

    print("Products imported successfully.")


def import_campaigns(connection, delivery_folder):
    file_path = delivery_folder / "campaigns.csv"

    processed_rows = 0

    with file_path.open(
        "r", encoding="utf-8-sig", newline=""
    ) as file:
        reader = csv.DictReader(file)

        for row in reader:
            campaign_id = row["campaign_id"].strip()
            product_id = row["product_id"].strip()

            # Correct the known product reference typo
            if campaign_id == "C07" and product_id == "P1":
                product_id = "P01"
                print("Corrected C07: P1 -> P01")

            connection.execute("""
                INSERT INTO campaigns (
                    campaign_id,
                    product_id,
                    campaign_name,
                    start_date,
                    end_date,
                    budget_eur,
                    target_age
                )
                VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(campaign_id) DO UPDATE SET
                    product_id = excluded.product_id,
                    campaign_name = excluded.campaign_name,
                    start_date = excluded.start_date,
                    end_date = excluded.end_date,
                    budget_eur = excluded.budget_eur,
                    target_age = excluded.target_age
            """, (
                campaign_id,
                product_id,
                row["campaign_name"],
                normalize_date(row["start_date"]),
                normalize_date(row["end_date"]),
                normalize_budget(row["budget_eur"]),
                row["target_age"]
            ))

            processed_rows += 1

    print(f"Campaign rows processed: {processed_rows}")


def import_posts(connection, delivery_folder):
    file_path = delivery_folder / "posts.csv"

    processed_rows = 0

    with file_path.open(
        "r", encoding="utf-8-sig", newline=""
    ) as file:
        reader = csv.DictReader(file)

        for row in reader:
            connection.execute("""
                INSERT INTO posts (
                    post_id,
                    campaign_id,
                    platform,
                    published_at,
                    impressions,
                    likes
                )
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(post_id) DO UPDATE SET
                    campaign_id = excluded.campaign_id,
                    platform = excluded.platform,
                    published_at = excluded.published_at,
                    impressions = excluded.impressions,
                    likes = excluded.likes
            """, (
                row["post_id"].strip(),
                row["campaign_id"].strip(),
                normalize_platform(row["platform"]),
                normalize_timestamp(row["published_at"]),
                normalize_integer(row["impressions"]),
                normalize_integer(row["likes"])
            ))

            processed_rows += 1

    print(f"Post rows processed: {processed_rows}")


def normalize_date(value):
    value = value.strip()

    if not value:
        return None

    formats = [
        "%Y-%m-%d",
        "%d.%m.%Y"
    ]

    for date_format in formats:
        try:
            date = datetime.strptime(value, date_format)
            return date.strftime("%Y-%m-%d")
        except ValueError:
            continue

    raise ValueError(f"Unknown date format: {value}")


def normalize_budget(value):
    value = value.strip()

    if not value:
        return None

    # Handle German thousands separators
    if re.fullmatch(r"\d{1,3}(\.\d{3})+", value):
        value = value.replace(".", "")

    return float(value)


def normalize_platform(value):
    value = value.strip().lower()

    platforms = {
        "facebook": "Facebook",
        "fb": "Facebook",
        "instagram": "Instagram",
        "insta": "Instagram",
        "ig": "Instagram",
        "tiktok": "TikTok",
        "youtube": "YouTube"
    }

    return platforms.get(value, value)


def normalize_integer(value):
    value = value.strip()

    if not value:
        return None

    # Handle German thousands separators
    if re.fullmatch(r"\d{1,3}(\.\d{3})+", value):
        value = value.replace(".", "")

    return int(value)


def normalize_timestamp(value):
    value = value.strip()

    if not value:
        return None

    formats = [
        "%Y-%m-%d %H:%M:%S",
        "%Y-%m-%d %H:%M"
    ]

    for timestamp_format in formats:
        try:
            timestamp = datetime.strptime(
                value, timestamp_format
            )

            return timestamp.strftime(
                "%Y-%m-%d %H:%M:%S"
            )

        except ValueError:
            continue

    raise ValueError(f"Unknown timestamp format: {value}")
