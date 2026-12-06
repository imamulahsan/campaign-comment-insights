
import sqlite3

from pathlib import Path

import pandas as pd

from classifier import (
    calculate_text_hash,
    validate_classification
)

from fda_client import (
    normalize_ingredient,
    build_search_query,
    is_fda_cache_valid
)


BASE_DIR = Path(__file__).resolve().parent

DB_PATH = BASE_DIR / "campaigns.db"

UNKNOWN = "Unknown"


def open_database(db_path=DB_PATH):
    """Open a read-only SQLite connection."""

    db_path = Path(db_path).resolve()

    if not db_path.is_file():
        raise FileNotFoundError(
            f"Database not found: {db_path}"
        )

    return sqlite3.connect(
        db_path.as_uri() + "?mode=ro",
        uri=True
    )


def load_comments(connection):
    """Load comments with their complete available context."""

    query = """
        SELECT
            c.comment_id,
            c.comment_text,
            c.original_post_id,
            c.post_id,
            c.author_handle,
            c.created_at,
            c.edited_at,
            c.likes AS comment_likes,

            p.platform,
            p.published_at AS post_published_at,

            ca.campaign_id,
            ca.campaign_name,

            pr.product_id,
            pr.product_name,
            pr.active_ingredient,

            cl.text_hash,
            cl.topic,
            cl.sentiment,
            cl.side_effect_flag,
            cl.reason,
            cl.status AS classification_status,
            cl.needs_review,
            cl.error_message,
            cl.classified_at

        FROM comments AS c

        LEFT JOIN posts AS p
            ON c.post_id = p.post_id

        LEFT JOIN campaigns AS ca
            ON p.campaign_id = ca.campaign_id

        LEFT JOIN products AS pr
            ON ca.product_id = pr.product_id

        LEFT JOIN classifications AS cl
            ON c.comment_id = cl.comment_id

        ORDER BY c.comment_id
    """

    comments = pd.read_sql_query(
        query,
        connection
    )

    # Validate that classifications describe
    # the current comment text.

    comments["current_hash"] = (
        comments["comment_text"]
        .map(calculate_text_hash)
    )

    comments["classification_valid"] = (
        comments["classification_status"]
        .isin(["success", "blank"])
        &
        comments["text_hash"]
        .eq(comments["current_hash"])
    ).fillna(False)

    # Reject invalid or inconsistent stored labels.

    for index, row in comments.loc[
        comments["classification_valid"]
    ].iterrows():

        flag = row["side_effect_flag"]

        if pd.isna(flag) or flag not in (0, 1):

            comments.at[
                index,
                "classification_valid"
            ] = False

            continue

        try:

            validated = validate_classification({
                "topic": row["topic"],
                "sentiment": row["sentiment"],
                "side_effect_flag": bool(flag),
                "reason": row["reason"]
            })

        except ValueError:

            comments.at[
                index,
                "classification_valid"
            ] = False

            continue

        if (
            validated["topic"] != row["topic"]
            or validated["side_effect_flag"] != bool(flag)
        ):

            comments.at[
                index,
                "classification_valid"
            ] = False

    # Identify missing relationships before
    # replacing missing display labels.

    comments["unresolved_post"] = (
        comments["post_id"].isna()
    )

    comments["possible_side_effect"] = (
        comments["classification_valid"]
        &
        comments["side_effect_flag"].eq(1)
    ).fillna(False)

    # Compute review requirements dynamically.

    comments["requires_review"] = (
        comments["possible_side_effect"]
        |
        comments["unresolved_post"]
        |
        ~comments["classification_valid"]
        |
        comments["needs_review"].eq(1).fillna(False)
    )

    # Provide readable labels for unresolved context.

    for column in (
        "product_name",
        "campaign_name",
        "platform"
    ):

        comments[column] = (
            comments[column].fillna(UNKNOWN)
        )

    # Keep dates usable for future dashboard filters.

    comments["comment_date"] = pd.to_datetime(
        comments["created_at"],
        errors="coerce",
        utc=True,
        format="mixed"
    )

    return comments


def load_products(connection):
    """Load product metadata and stored FDA enrichment."""

    query = """
        SELECT
            p.product_id,
            p.product_name,
            p.category,
            p.form,
            p.active_ingredient,

            f.active_ingredient
                AS fda_active_ingredient,

            f.normalized_ingredient,
            f.report_count,
            f.search_query,
            f.source_last_updated,
            f.fetched_at,
            f.status AS fda_status,
            f.error_message AS fda_error

        FROM products AS p

        LEFT JOIN fda_enrichment AS f
            ON p.product_id = f.product_id

        ORDER BY p.product_id
    """

    products = pd.read_sql_query(
        query,
        connection
    )

    cache_validity = []

    for _, row in products.iterrows():

        try:

            normalized = normalize_ingredient(
                row["active_ingredient"]
            )

            search_query = build_search_query(
                normalized
            )

            valid = is_fda_cache_valid(
                connection,
                row["product_id"],
                row["active_ingredient"],
                normalized,
                search_query
            )

        except ValueError:

            valid = False

        cache_validity.append(valid)

    products["fda_cache_valid"] = cache_validity

    products["fda_status"] = (
        products["fda_status"].fillna("missing")
    )

    return products


def load_campaigns(connection):
    """Load campaign metadata, including campaigns without comments."""

    query = """
        SELECT
            ca.campaign_id,
            ca.campaign_name,
            ca.product_id,
            ca.start_date,
            ca.end_date,
            ca.budget_eur,
            ca.target_age,
            pr.product_name

        FROM campaigns AS ca

        JOIN products AS pr
            ON ca.product_id = pr.product_id

        ORDER BY ca.campaign_id
    """

    return pd.read_sql_query(
        query,
        connection
    )


def load_dashboard_data(db_path=DB_PATH):
    """Load a consistent dashboard database snapshot."""

    connection = open_database(db_path)

    try:

        connection.execute("BEGIN")

        comments = load_comments(connection)

        products = load_products(connection)

        campaigns = load_campaigns(connection)

        post_count = connection.execute("""
            SELECT COUNT(*)
            FROM posts
        """).fetchone()[0]

        return {
            "comments": comments,
            "products": products,
            "campaigns": campaigns,
            "post_count": post_count
        }

    finally:

        connection.close()
