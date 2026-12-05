
import csv
import re
from datetime import datetime, timezone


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

    # Unix timestamp
    if value.isdigit():
        timestamp = datetime.fromtimestamp(
            int(value), tz=timezone.utc
        )

        return timestamp.strftime("%Y-%m-%d %H:%M:%S")

    formats = [
        "%Y-%m-%d %H:%M:%S",
        "%Y-%m-%d %H:%M",
        "%Y-%m-%dT%H:%M:%SZ",
        "%d.%m.%Y %H:%M",
        "%m/%d/%Y %I:%M %p"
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


def prepare_comment(row, existing_posts):
    original_post_id = row["post_id"].strip()

    if original_post_id in existing_posts:
        post_id = original_post_id
    else:
        post_id = None

    created_at = normalize_timestamp(row["created_at"])
    edited_at = normalize_timestamp(row["edited_at"])

    return {
        "comment_id": row["comment_id"].strip(),
        "post_id": post_id,
        "original_post_id": original_post_id,
        "author_handle": row["author_handle"],
        "created_at": created_at,
        "edited_at": edited_at,
        "comment_text": row["comment_text"],
        "likes": normalize_integer(row["likes"]),
        "version_at": edited_at or created_at
    }


def import_comments(connection, delivery_folder):
    file_path = delivery_folder / "comments.csv"

    # Load valid post IDs from SQLite
    existing_posts = {
        row[0]
        for row in connection.execute(
            "SELECT post_id FROM posts"
        )
    }

    newest_comments = {}
    processed_rows = 0

    with file_path.open(
        "r", encoding="utf-8-sig", newline=""
    ) as file:
        reader = csv.DictReader(file)

        for row in reader:
            comment = prepare_comment(row, existing_posts)
            comment_id = comment["comment_id"]

            if not comment_id or not comment["created_at"]:
                raise ValueError("Missing comment ID or timestamp")

            previous = newest_comments.get(comment_id)

            # Keep the newest version within the CSV
            if previous is None:
                newest_comments[comment_id] = comment

            elif comment["version_at"] > previous["version_at"]:
                newest_comments[comment_id] = comment

            elif (
                comment["version_at"] == previous["version_at"]
                and comment["comment_text"] != previous["comment_text"]
            ):
                raise ValueError(
                    f"Conflicting comment versions: {comment_id}"
                )

            processed_rows += 1

    new_count = 0
    changed_count = 0
    unchanged_count = 0
    older_skipped = 0

    for comment in newest_comments.values():
        existing = connection.execute("""
            SELECT version_at, comment_text
            FROM comments
            WHERE comment_id = ?
        """, (comment["comment_id"],)).fetchone()

        if existing is None:
            new_count += 1

        else:
            old_version, old_text = existing

            if comment["version_at"] < old_version:
                older_skipped += 1
                continue

            if comment["comment_text"] != old_text:
                if comment["version_at"] == old_version:
                    raise ValueError(
                        f"Conflicting text: {comment['comment_id']}"
                    )

                changed_count += 1
            else:
                unchanged_count += 1

        connection.execute("""
            INSERT INTO comments (
                comment_id,
                post_id,
                original_post_id,
                author_handle,
                created_at,
                edited_at,
                comment_text,
                likes,
                version_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(comment_id) DO UPDATE SET
                post_id = excluded.post_id,
                original_post_id = excluded.original_post_id,
                author_handle = excluded.author_handle,
                created_at = excluded.created_at,
                edited_at = excluded.edited_at,
                comment_text = excluded.comment_text,
                likes = excluded.likes,
                version_at = excluded.version_at
        """, (
            comment["comment_id"],
            comment["post_id"],
            comment["original_post_id"],
            comment["author_handle"],
            comment["created_at"],
            comment["edited_at"],
            comment["comment_text"],
            comment["likes"],
            comment["version_at"]
        ))

    # Repair relationships if a missing post arrives later
    connection.execute("""
        UPDATE comments
        SET post_id = original_post_id
        WHERE post_id IS NULL
        AND original_post_id IN (
            SELECT post_id FROM posts
        )
    """)

    print(f"Comment rows processed: {processed_rows}")
    print(f"Unique incoming IDs: {len(newest_comments)}")
    print(f"New comments: {new_count}")
    print(f"Changed comment texts: {changed_count}")
    print(f"Unchanged comment texts: {unchanged_count}")
    print(f"Older versions skipped: {older_skipped}")
