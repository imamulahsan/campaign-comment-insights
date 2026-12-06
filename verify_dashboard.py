
import pandas as pd

from dashboard_data import (
    DB_PATH,
    open_database,
    load_dashboard_data,
    filter_comments,
    get_campaign_sentiment,
    get_product_safety_summary,
    get_review_queue
)


def verify():

    data = load_dashboard_data()

    comments = data["comments"]
    products = data["products"]
    campaigns = data["campaigns"]

    # TEST 1: Database counts

    print("\n--- TEST 1: Database counts ---")

    assert len(comments) == 3464
    assert len(products) == 3
    assert len(campaigns) == 10
    assert data["post_count"] == 86

    print("PASS: Database counts correct")

    # TEST 2: Unique comment IDs

    print("\n--- TEST 2: Unique comment IDs ---")

    assert comments["comment_id"].is_unique

    print("PASS: No duplicate comments")

    # TEST 3: Classification validity

    print("\n--- TEST 3: Classification validity ---")

    assert comments["classification_valid"].sum() == 3464

    assert comments["possible_side_effect"].sum() == 234

    assert comments["unresolved_post"].sum() == 29

    print("PASS: Classification validity correct")

    # TEST 4: Sentiment totals

    print("\n--- TEST 4: Sentiment totals ---")

    valid = comments.loc[
        comments["classification_valid"]
    ]

    assert valid["sentiment"].value_counts().to_dict() == {
        "positive": 1366,
        "neutral": 1269,
        "negative": 829
    }

    print("PASS: Sentiment totals correct")

    # TEST 5: Topic totals

    print("\n--- TEST 5: Topic totals ---")

    assert valid["topic"].value_counts().to_dict() == {
        "effect": 1389,
        "other": 659,
        "usage_question": 471,
        "price_availability": 438,
        "spam": 273,
        "side_effect": 234
    }

    print("PASS: Topic totals correct")

    # TEST 6: Product filtering

    print("\n--- TEST 6: Product filtering ---")

    filtered = filter_comments(
        comments,
        products=["Dermolyx"]
    )

    assert not filtered.empty

    assert filtered["product_name"].eq(
        "Dermolyx"
    ).all()

    assert filtered["possible_side_effect"].sum() == 92

    print("PASS: Product filtering correct")

    # TEST 7: Campaign filtering

    print("\n--- TEST 7: Campaign filtering ---")

    filtered = filter_comments(
        comments,
        campaigns=["Dermolyx Launch"]
    )

    assert len(filtered) == 526

    assert filtered["campaign_name"].eq(
        "Dermolyx Launch"
    ).all()

    print("PASS: Campaign filtering correct")

    # TEST 8: Platform filtering

    print("\n--- TEST 8: Platform filtering ---")

    platform = comments.loc[
        comments["platform"].ne("Unknown"),
        "platform"
    ].iloc[0]

    filtered = filter_comments(
        comments,
        platforms=[platform]
    )

    assert not filtered.empty

    assert filtered["platform"].eq(
        platform
    ).all()

    print("PASS: Platform filtering correct")

    # TEST 9: Empty filter results

    print("\n--- TEST 9: Empty filter results ---")

    filtered = filter_comments(
        comments,
        products=["NONEXISTENT_PRODUCT"]
    )

    assert filtered.empty

    assert get_campaign_sentiment(
        filtered
    ).empty

    assert get_review_queue(
        filtered
    ).empty

    print("PASS: Empty results handled correctly")

    # TEST 10: Campaign aggregation

    print("\n--- TEST 10: Campaign aggregation ---")

    summary = get_campaign_sentiment(comments)

    assert len(summary) == 11

    assert summary["total_comments"].sum() == 3464

    assert summary["classified_comments"].sum() == 3464

    assert summary["positive"].sum() == 1366
    assert summary["neutral"].sum() == 1269
    assert summary["negative"].sum() == 829

    assert summary["possible_side_effects"].sum() == 234

    unknown = summary.loc[
        summary["campaign_name"].eq("Unknown")
    ].iloc[0]

    assert unknown["total_comments"] == 29

    print("PASS: Campaign aggregation correct")
    print("PASS: Unknown campaign preserved")

    # TEST 11: Product safety aggregation

    print("\n--- TEST 11: Product safety aggregation ---")

    safety = get_product_safety_summary(
        comments,
        products
    )

    assert len(safety) == 4

    assert safety["total_comments"].sum() == 3464

    assert safety["possible_side_effects"].sum() == 234

    assert safety["requires_review"].sum() == 261

    actual = safety.set_index(
        "product_name"
    )["possible_side_effects"].to_dict()

    assert actual == {
        "Dermolyx": 92,
        "Gastrelle": 87,
        "Calmeryn Night": 53,
        "Unknown": 2
    }

    print("PASS: Product safety aggregation correct")

    # TEST 12: FDA cache consistency

    print("\n--- TEST 12: FDA cache consistency ---")

    for _, row in safety.iterrows():

        if row["fda_cache_valid"]:

            assert pd.notna(
                row["display_fda_count"]
            )

            assert (
                row["display_fda_count"]
                == row["report_count"]
            )

            assert row["display_fda_count"] >= 0

        else:

            assert pd.isna(
                row["display_fda_count"]
            )

    print("PASS: FDA counts respect cache validity")

    # TEST 13: Expired FDA records

    print("\n--- TEST 13: Expired FDA records ---")

    modified_products = products.copy()

    modified_products.loc[
        modified_products["product_id"].eq("P01"),
        "fda_cache_valid"
    ] = False

    expired = get_product_safety_summary(
        comments,
        modified_products
    )

    row = expired.loc[
        expired["product_id"].eq("P01")
    ].iloc[0]

    assert pd.isna(row["display_fda_count"])

    print("PASS: Expired FDA count hidden")

    # TEST 14: Human review queue

    print("\n--- TEST 14: Human review queue ---")

    queue = get_review_queue(comments)

    assert len(queue) == 261

    assert queue["comment_id"].is_unique

    assert len(get_review_queue(
        comments,
        category="Possible side effects"
    )) == 234

    assert len(get_review_queue(
        comments,
        category="Unresolved post references"
    )) == 29

    assert get_review_queue(
        comments,
        category="Pending or invalid classifications"
    ).empty

    print("PASS: Review queue totals correct")

    # TEST 15: Overlapping review reasons

    print("\n--- TEST 15: Overlapping review reasons ---")

    overlap = queue.loc[
        queue["possible_side_effect"]
        & queue["unresolved_post"]
    ]

    assert len(overlap) == 2

    assert overlap["review_reason"].str.contains(
        "Possible side effect",
        regex=False
    ).all()

    assert overlap["review_reason"].str.contains(
        "Unresolved post reference",
        regex=False
    ).all()

    print("PASS: Multiple review reasons preserved")

    # TEST 16: Comment search

    print("\n--- TEST 16: Comment search ---")

    result = get_review_queue(
        comments,
        search="cm000059"
    )

    assert len(result) == 1

    assert result.iloc[0]["comment_id"] == "CM000059"

    assert get_review_queue(
        comments,
        search="NONEXISTENT_TEST_COMMENT"
    ).empty

    print("PASS: Case-insensitive search")
    print("PASS: Missing search results handled")

    # TEST 17: Invalid classification aggregation

    print("\n--- TEST 17: Invalid classification ---")

    modified_comments = comments.copy()

    mask = modified_comments["comment_id"].eq(
        "CM000001"
    )

    modified_comments.loc[
        mask,
        "classification_valid"
    ] = False

    modified_comments.loc[
        mask,
        "requires_review"
    ] = True

    modified_comments.loc[
        mask,
        "possible_side_effect"
    ] = False

    summary = get_campaign_sentiment(
        modified_comments
    )

    assert summary["total_comments"].sum() == 3464

    assert summary["classified_comments"].sum() == 3463

    assert summary["pending_or_invalid"].sum() == 1

    pending = get_review_queue(
        modified_comments,
        category="Pending or invalid classifications"
    )

    assert len(pending) == 1

    assert pending.iloc[0]["comment_id"] == "CM000001"

    print("PASS: Invalid classification excluded from analytics")
    print("PASS: Invalid classification included in review")

    # TEST 18: Database integrity

    print("\n--- TEST 18: Database integrity ---")

    connection = open_database(DB_PATH)

    try:

        assert connection.execute(
            "PRAGMA foreign_key_check"
        ).fetchall() == []

        assert connection.execute(
            "PRAGMA integrity_check"
        ).fetchone()[0] == "ok"

        assert connection.execute(
            "SELECT COUNT(*) FROM comments"
        ).fetchone()[0] == 3464

    finally:

        connection.close()

    print("PASS: No foreign-key violations")
    print("PASS: SQLite integrity check")
    print("PASS: Production comments preserved")

    print("\nALL 18 DASHBOARD TESTS PASSED")


if __name__ == "__main__":
    verify()
