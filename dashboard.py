
import sqlite3

import pandas as pd
import plotly.express as px
import streamlit as st

from dashboard_data import (
    DB_PATH,
    load_dashboard_data
)


st.set_page_config(
    page_title="Campaign Comment Insights",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="expanded"
)


# -----------------------------------------
# APPLICATION CONSTANTS
# -----------------------------------------

PRIMARY_COLOR = "#176B87"

SENTIMENT_COLORS = {
    "Positive": "#16A34A",
    "Neutral": "#94A3B8",
    "Negative": "#DC2626"
}

TOPIC_LABELS = {
    "effect": "Effect",
    "side_effect": "Side effect",
    "price_availability": "Price / availability",
    "usage_question": "Usage question",
    "other": "Other",
    "spam": "Spam"
}

SENTIMENT_ORDER = [
    "Positive",
    "Neutral",
    "Negative"
]


# -----------------------------------------
# SHARED COMPONENTS
# -----------------------------------------

def format_number(value):
    """Format integer values for display."""

    return f"{int(value):,}"


def format_percentage(value, total):
    """Calculate a percentage safely."""

    if total == 0:
        return "—"

    return f"{value / total * 100:.1f}%"


def render_sidebar(data):
    """Render application navigation and database status."""

    with st.sidebar:

        st.title("Halvoria Pharma")

        st.caption("Campaign Comment Insights")

        st.divider()

        page = st.radio(
            "WORKSPACE",
            [
                "Overview",
                "Campaigns",
                "Product safety",
                "Human review"
            ]
        )

        st.divider()

        st.caption("DATA STATUS")

        st.success("Database connected")

        st.write(
            f"Comments: "
            f"{len(data['comments']):,}"
        )

        st.write(
            f"Campaigns: "
            f"{len(data['campaigns']):,}"
        )

        st.write(
            f"Products: "
            f"{len(data['products']):,}"
        )

        st.button(
            "Refresh data",
            width="stretch"
        )

        st.caption(
            "Read-only analytics workspace. "
            "No external API calls."
        )

    return page


# -----------------------------------------
# OVERVIEW PAGE
# -----------------------------------------

def render_overview(data):

    comments = data["comments"]

    products = data["products"]

    campaigns = data["campaigns"]

    valid = comments.loc[
        comments["classification_valid"]
    ].copy()

    total_comments = len(comments)

    valid_count = len(valid)

    positive_count = int(
        valid["sentiment"].eq("positive").sum()
    )

    side_effect_count = int(
        comments["possible_side_effect"].sum()
    )

    review_count = int(
        comments["requires_review"].sum()
    )

    st.title("Campaign overview")

    st.caption(
        "Monitor customer feedback, sentiment "
        "and potential product safety signals."
    )

    # -------------------------------------
    # KPI METRICS
    # -------------------------------------

    col1, col2, col3, col4 = st.columns(4)

    col1.metric(
        "Total comments",
        format_number(total_comments)
    )

    col2.metric(
        "Positive sentiment",
        format_percentage(
            positive_count,
            valid_count
        )
    )

    col3.metric(
        "Possible side effects",
        format_number(side_effect_count)
    )

    col4.metric(
        "Requires human review",
        format_number(review_count)
    )

    st.caption(
        f"{valid_count:,} valid classifications "
        f"across {len(campaigns)} campaigns "
        f"and {len(products)} products."
    )

    st.divider()

    # -------------------------------------
    # SENTIMENT DISTRIBUTION
    # -------------------------------------

    left, right = st.columns(2)

    with left:

        st.subheader("Sentiment distribution")

        if valid.empty:

            st.info(
                "No valid classifications available."
            )

        else:

            sentiment_counts = (
                valid["sentiment"]
                .value_counts()
                .reindex(
                    ["positive", "neutral", "negative"],
                    fill_value=0
                )
                .rename_axis("sentiment")
                .reset_index(name="comments")
            )

            sentiment_counts["sentiment"] = (
                sentiment_counts["sentiment"]
                .str.capitalize()
            )

            fig = px.pie(
                sentiment_counts,
                names="sentiment",
                values="comments",
                hole=0.65,
                color="sentiment",
                color_discrete_map=SENTIMENT_COLORS,
                category_orders={
                    "sentiment": SENTIMENT_ORDER
                }
            )

            fig.update_traces(
                textposition="inside",
                textinfo="percent"
            )

            fig.update_layout(
                height=350,
                margin=dict(
                    l=10, r=10, t=10, b=10
                ),
                legend_title_text="",
                legend=dict(
                    orientation="h",
                    x=0.5,
                    xanchor="center",
                    y=-0.1
                ),
                annotations=[
                    dict(
                        text=f"{valid_count:,}",
                        x=0.5,
                        y=0.5,
                        font_size=23,
                        showarrow=False
                    )
                ]
            )

            st.plotly_chart(
                fig,
                width="stretch"
            )

    # -------------------------------------
    # TOPIC DISTRIBUTION
    # -------------------------------------

    with right:

        st.subheader("Comment topics")

        if valid.empty:

            st.info(
                "No valid classifications available."
            )

        else:

            topic_counts = (
                valid["topic"]
                .value_counts()
                .rename_axis("topic")
                .reset_index(name="comments")
            )

            topic_counts["label"] = (
                topic_counts["topic"]
                .map(TOPIC_LABELS)
            )

            topic_counts["group"] = (
                topic_counts["topic"].map(
                    lambda topic:
                    "Safety signal"
                    if topic == "side_effect"
                    else "General feedback"
                )
            )

            fig = px.bar(
                topic_counts,
                x="comments",
                y="label",
                orientation="h",
                text="comments",
                color="group",
                color_discrete_map={
                    "Safety signal": "#D97706",
                    "General feedback": PRIMARY_COLOR
                }
            )

            fig.update_traces(
                textposition="outside",
                cliponaxis=False
            )

            fig.update_layout(
                height=350,
                showlegend=False,
                margin=dict(
                    l=10, r=45, t=10, b=10
                ),
                xaxis_title="Number of comments",
                yaxis_title="",
                yaxis=dict(
                    categoryorder="total ascending"
                )
            )

            st.plotly_chart(
                fig,
                width="stretch"
            )

    st.divider()

    # -------------------------------------
    # DATA QUALITY
    # -------------------------------------

    st.subheader("Data quality")

    unresolved = int(
        comments["unresolved_post"].sum()
    )

    invalid = total_comments - valid_count

    blank = int(
        comments["classification_status"]
        .eq("blank")
        .sum()
    )

    fresh_fda = int(
        products["fda_cache_valid"].sum()
    )

    col1, col2, col3, col4 = st.columns(4)

    col1.metric(
        "Classification coverage",
        format_percentage(
            valid_count,
            total_comments
        )
    )

    col2.metric(
        "Unresolved post references",
        format_number(unresolved)
    )

    col3.metric(
        "Blank comments",
        format_number(blank)
    )

    col4.metric(
        "Fresh FDA records",
        f"{fresh_fda}/{len(products)}"
    )

    if invalid > 0:

        st.warning(
            f"{invalid:,} comments have missing, "
            "failed, outdated or invalid classifications."
        )

    if unresolved > 0:

        st.info(
            f"{unresolved:,} comments have unresolved "
            "post references. These comments are preserved "
            "and included in the human review queue."
        )

    if fresh_fda < len(products):

        st.warning(
            "Some FDA enrichment records are missing, "
            "failed or outdated."
        )

    st.divider()

    # -------------------------------------
    # CSV DOWNLOAD
    # -------------------------------------

    st.subheader("Classification export")

    if invalid > 0 or comments.empty:

        st.warning(
            "A complete CSV cannot be generated "
            "until all classifications are valid."
        )

    else:

        export_columns = [
            "comment_id",
            "topic",
            "sentiment",
            "side_effect_flag",
            "reason"
        ]

        export_data = valid[
            export_columns
        ].copy()

        export_data["side_effect_flag"] = (
            export_data["side_effect_flag"]
            .map({
                1: "true",
                0: "false"
            })
        )

        export_data = export_data.sort_values(
            "comment_id"
        )

        csv_content = export_data.to_csv(
            index=False,
            lineterminator="\r\n"
        ).encode("utf-8")

        st.download_button(
            label="Download classifications CSV",
            data=csv_content,
            file_name="classifications.csv",
            mime="text/csv"
        )

        st.caption(
            f"Download all {valid_count:,} current "
            "classifications in the required CSV format."
        )

    st.caption(
        "AI-classified safety signals require human "
        "assessment and do not establish medical causality."
    )


# -----------------------------------------
# REMAINING PAGE PLACEHOLDERS
# -----------------------------------------

def render_campaigns(data):

    st.title("Campaign performance")

    st.info(
        "Campaign-level sentiment analysis "
        "will be implemented in Step 5.6."
    )


def render_product_safety(data):

    st.title("Product safety")

    st.info(
        "Product-level safety signals and FDA enrichment "
        "will be implemented in Step 5.7."
    )


def render_human_review(data):

    st.title("Human review")

    st.info(
        "The human review queue "
        "will be implemented in Step 5.8."
    )


# -----------------------------------------
# MAIN APPLICATION
# -----------------------------------------

def main():

    try:

        data = load_dashboard_data(DB_PATH)

    except (
        FileNotFoundError,
        sqlite3.Error,
        pd.errors.DatabaseError
    ) as error:

        st.error(
            f"Unable to load dashboard data: {error}"
        )

        st.code(
            "python main.py data/delivery_1\n"
            "python main.py data/delivery_2"
        )

        st.stop()

    page = render_sidebar(data)

    if page == "Overview":

        render_overview(data)

    elif page == "Campaigns":

        render_campaigns(data)

    elif page == "Product safety":

        render_product_safety(data)

    elif page == "Human review":

        render_human_review(data)


if __name__ == "__main__":
    main()
