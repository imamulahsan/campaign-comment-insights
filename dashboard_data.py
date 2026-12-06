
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


from fda_reactions import is_reaction_cache_valid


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


def load_reactions(connection, products):
    """Load independent reaction snapshots without making external requests."""

    snapshots = pd.read_sql_query("""
        SELECT product_id, active_ingredient, normalized_ingredient,
               search_query, count_field, reaction_limit,
               source_last_updated, fetched_at, status, error_message
        FROM fda_reaction_enrichment
        ORDER BY product_id
    """, connection)

    reactions = pd.read_sql_query("""
        SELECT product_id, reaction_term, reaction_count, reaction_rank
        FROM fda_reactions
        ORDER BY product_id, reaction_rank
    """, connection)

    # Keep one metadata row for every known product, even before enrichment.
    snapshots = products[["product_id", "active_ingredient"]].merge(
        snapshots.rename(columns={"active_ingredient": "stored_ingredient"}),
        on="product_id", how="left", validate="one_to_one"
    )
    snapshots["status"] = snapshots["status"].fillna("missing")
    validity = []

    for _, row in snapshots.iterrows():
        try:
            normalized = normalize_ingredient(row["active_ingredient"])
            valid = is_reaction_cache_valid(
                connection, row["product_id"], row["active_ingredient"],
                normalized, build_search_query(normalized)
            )
        except ValueError:
            valid = False
        validity.append(valid)

    snapshots["reaction_cache_valid"] = pd.Series(
        validity, index=snapshots.index, dtype=bool
    )

    # Only current, successful snapshots contribute to charts.
    valid_ids = snapshots.loc[
        snapshots["reaction_cache_valid"] & snapshots["status"].eq("success"),
        "product_id"
    ]
    reactions = reactions.loc[reactions["product_id"].isin(valid_ids)].copy()
    return snapshots, reactions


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

        reaction_snapshots, reactions = load_reactions(connection, products)

        campaigns = load_campaigns(connection)

        post_count = connection.execute("""
            SELECT COUNT(*)
            FROM posts
        """).fetchone()[0]

        return {
            "comments": comments,
            "products": products,
            "reaction_snapshots": reaction_snapshots,
            "reactions": reactions,
            "campaigns": campaigns,
            "post_count": post_count
        }

    finally:

        connection.close()


def filter_comments(
    comments,
    products=None,
    campaigns=None,
    platforms=None
):
    """Filter comments using selected display labels."""

    filtered = comments.copy()

    if products is not None:

        filtered = filtered.loc[
            filtered["product_name"].isin(products)
        ]

    if campaigns is not None:

        filtered = filtered.loc[
            filtered["campaign_name"].isin(campaigns)
        ]

    if platforms is not None:

        filtered = filtered.loc[
            filtered["platform"].isin(platforms)
        ]

    return filtered.copy()


def get_campaign_sentiment(comments):
    """Calculate sentiment statistics by campaign."""

    valid = comments.loc[
        comments["classification_valid"]
    ].copy()

    sentiment_columns = [
        "positive",
        "neutral",
        "negative"
    ]

    counts = pd.crosstab(
        valid["campaign_name"],
        valid["sentiment"]
    ).reindex(
        columns=sentiment_columns,
        fill_value=0
    )

    # Include campaigns with comments but no
    # currently valid classifications.

    campaign_names = sorted(
        comments["campaign_name"].unique()
    )

    counts = counts.reindex(
        campaign_names,
        fill_value=0
    )

    summary = counts.reset_index()

    summary["classified_comments"] = (
        summary[sentiment_columns].sum(axis=1)
    )

    total_counts = (
        comments.groupby("campaign_name")
        .size()
    )

    summary["total_comments"] = (
        summary["campaign_name"]
        .map(total_counts)
        .fillna(0)
        .astype(int)
    )

    denominators = (
        summary["classified_comments"]
        .replace(0, float("nan"))
    )

    for sentiment in sentiment_columns:

        summary[f"{sentiment}_pct"] = (
            summary[sentiment]
            .div(denominators)
            .mul(100)
        )

    side_effect_counts = (
        comments.groupby("campaign_name")
        ["possible_side_effect"]
        .sum()
    )

    summary["possible_side_effects"] = (
        summary["campaign_name"]
        .map(side_effect_counts)
        .fillna(0)
        .astype(int)
    )

    summary["pending_or_invalid"] = (
        summary["total_comments"]
        - summary["classified_comments"]
    )

    return summary.sort_values(
        "total_comments",
        ascending=False
    ).reset_index(drop=True)


def get_product_safety_summary(comments, products):
    """Combine campaign safety signals and FDA enrichment."""

    comment_summary = (
        comments.groupby(
            "product_name",
            as_index=False
        )
        .agg(
            total_comments=(
                "comment_id", "count"
            ),
            classified_comments=(
                "classification_valid", "sum"
            ),
            possible_side_effects=(
                "possible_side_effect", "sum"
            ),
            requires_review=(
                "requires_review", "sum"
            )
        )
    )

    # Outer join preserves products without comments
    # and comments with unresolved product references.

    summary = products.merge(
        comment_summary,
        on="product_name",
        how="outer"
    )

    count_columns = [
        "total_comments",
        "classified_comments",
        "possible_side_effects",
        "requires_review"
    ]

    for column in count_columns:

        summary[column] = (
            summary[column]
            .fillna(0)
            .astype(int)
        )

    summary["signal_percentage"] = (
        summary["possible_side_effects"]
        .div(
            summary["classified_comments"]
            .replace(0, float("nan"))
        )
        .mul(100)
    )

    summary["fda_status"] = (
        summary["fda_status"]
        .fillna("not_applicable")
    )

    summary["fda_cache_valid"] = (
        summary["fda_cache_valid"].eq(True)
    )

    # Missing, failed or outdated FDA records must
    # not appear as current report counts.

    summary["display_fda_count"] = (
        summary["report_count"].where(
            summary["fda_cache_valid"]
        )
    )

    return summary.sort_values(
        "possible_side_effects",
        ascending=False
    ).reset_index(drop=True)


def get_review_queue(
    comments,
    category="All review reasons",
    search=None
):
    """Return comments requiring human assessment."""

    queue = comments.loc[
        comments["requires_review"]
    ].copy()

    if category == "Possible side effects":

        queue = queue.loc[
            queue["possible_side_effect"]
        ]

    elif category == "Unresolved post references":

        queue = queue.loc[
            queue["unresolved_post"]
        ]

    elif category == "Pending or invalid classifications":

        queue = queue.loc[
            ~queue["classification_valid"]
        ]

    elif category != "All review reasons":

        raise ValueError(
            f"Unknown review category: {category}"
        )

    if search and search.strip():

        search = search.strip()

        searchable_columns = [
            "comment_id",
            "comment_text",
            "reason",
            "product_name",
            "campaign_name",
            "original_post_id"
        ]

        matches = pd.Series(
            False,
            index=queue.index
        )

        for column in searchable_columns:

            matches = matches | (
                queue[column]
                .fillna("")
                .astype(str)
                .str.contains(
                    search,
                    case=False,
                    regex=False,
                    na=False
                )
            )

        queue = queue.loc[matches].copy()

    queue["review_reason"] = queue.apply(
        describe_review_reason,
        axis=1
    )

    return queue.sort_values(
        [
            "possible_side_effect",
            "comment_date",
            "comment_id"
        ],
        ascending=[
            False,
            False,
            True
        ],
        na_position="last"
    ).reset_index(drop=True)


def describe_review_reason(row):
    """Explain why a comment needs human review."""

    reasons = []

    if row["possible_side_effect"]:

        reasons.append(
            "Possible side effect"
        )

    if row["unresolved_post"]:

        reasons.append(
            "Unresolved post reference"
        )

    if not row["classification_valid"]:

        reasons.append(
            "Pending or invalid classification"
        )

    if not reasons:

        reasons.append(
            "Stored review requirement"
        )

    return " | ".join(reasons)
