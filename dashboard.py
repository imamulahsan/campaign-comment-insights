
import sqlite3

import pandas as pd
import plotly.express as px
import streamlit as st

from dashboard_data import (
    DB_PATH,
    load_dashboard_data,
    filter_comments,
    get_campaign_sentiment,
    get_product_safety_summary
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
    """Render campaign-level sentiment analytics."""

    comments = data["comments"]

    st.title("Campaign performance")

    st.caption(
        "Compare customer sentiment and feedback "
        "across marketing campaigns."
    )

    # -------------------------------------
    # INTERACTIVE FILTERS
    # -------------------------------------

    st.subheader("Filters")

    col1, col2, col3 = st.columns(3)

    product_options = sorted(
        comments["product_name"].unique()
    )

    with col1:

        selected_products = st.multiselect(
            "Products",
            options=product_options,
            placeholder="All products",
            key="campaign_products"
        )

    product_filtered = filter_comments(
        comments,
        products=selected_products or None
    )

    campaign_options = sorted(
        product_filtered["campaign_name"].unique()
    )

    with col2:

        selected_campaigns = st.multiselect(
            "Campaigns",
            options=campaign_options,
            placeholder="All campaigns",
            key="campaign_names"
        )

    campaign_filtered = filter_comments(
        product_filtered,
        campaigns=selected_campaigns or None
    )

    platform_options = sorted(
        campaign_filtered["platform"].unique()
    )

    with col3:

        selected_platforms = st.multiselect(
            "Platforms",
            options=platform_options,
            placeholder="All platforms",
            key="campaign_platforms"
        )

    filtered = filter_comments(
        campaign_filtered,
        platforms=selected_platforms or None
    )

    st.caption(
        f"Showing {len(filtered):,} of "
        f"{len(comments):,} comments."
    )

    if filtered.empty:

        st.warning(
            "No comments match the selected filters."
        )

        return

    valid = filtered.loc[
        filtered["classification_valid"]
    ]

    total = len(filtered)

    valid_count = len(valid)

    positive = int(
        valid["sentiment"].eq("positive").sum()
    )

    negative = int(
        valid["sentiment"].eq("negative").sum()
    )

    campaign_count = int(
        filtered["campaign_id"].nunique()
    )

    # -------------------------------------
    # CAMPAIGN METRICS
    # -------------------------------------

    col1, col2, col3, col4 = st.columns(4)

    col1.metric(
        "Total comments",
        format_number(total)
    )

    col2.metric(
        "Identified campaigns",
        format_number(campaign_count)
    )

    col3.metric(
        "Positive sentiment",
        format_percentage(
            positive,
            valid_count
        )
    )

    col4.metric(
        "Negative sentiment",
        format_percentage(
            negative,
            valid_count
        )
    )

    st.caption(
        "Sentiment percentages are calculated "
        "from valid classifications only."
    )

    if total > valid_count:

        st.warning(
            f"{total - valid_count:,} comments "
            "have pending or invalid classifications."
        )

    st.divider()

    # -------------------------------------
    # CAMPAIGN SENTIMENT CHART
    # -------------------------------------

    st.subheader("Sentiment by campaign")

    summary = get_campaign_sentiment(
        filtered
    )

    display_mode = st.radio(
        "Chart display",
        ["Percentage", "Comment count"],
        horizontal=True,
        key="campaign_chart_mode"
    )

    chart_data = summary.melt(
        id_vars=[
            "campaign_name",
            "classified_comments"
        ],
        value_vars=[
            "positive",
            "neutral",
            "negative"
        ],
        var_name="sentiment",
        value_name="comments"
    )

    chart_data["percentage"] = (
        chart_data["comments"]
        .div(
            chart_data["classified_comments"]
            .replace(0, float("nan"))
        )
        .mul(100)
    )

    chart_data["sentiment"] = (
        chart_data["sentiment"]
        .str.capitalize()
    )

    if valid.empty:

        st.info(
            "No valid classifications are available "
            "for the selected filters."
        )

    else:

        if display_mode == "Percentage":

            x_column = "percentage"

            x_title = "Sentiment share (%)"

        else:

            x_column = "comments"

            x_title = "Number of comments"

        fig = px.bar(
            chart_data,
            x=x_column,
            y="campaign_name",
            color="sentiment",
            orientation="h",
            barmode="stack",
            color_discrete_map=SENTIMENT_COLORS,
            category_orders={
                "sentiment": SENTIMENT_ORDER,
                "campaign_name": (
                    summary["campaign_name"].tolist()
                )
            },
            hover_data={
                "comments": True,
                "percentage": ":.1f",
                "classified_comments": True
            },
            labels={
                "campaign_name": "Campaign",
                "sentiment": "Sentiment",
                "comments": "Comments",
                "percentage": "Share (%)",
                "classified_comments":
                    "Classified comments"
            }
        )

        fig.update_layout(
            height=max(
                350,
                90 + len(summary) * 40
            ),
            margin=dict(
                l=10, r=20, t=10, b=20
            ),
            xaxis_title=x_title,
            yaxis_title="",
            yaxis=dict(
                autorange="reversed"
            ),
            legend_title_text="",
            legend=dict(
                orientation="h",
                x=0,
                y=1.08
            )
        )

        if display_mode == "Percentage":

            fig.update_xaxes(
                range=[0, 100],
                ticksuffix="%"
            )

        st.plotly_chart(
            fig,
            width="stretch"
        )

    st.divider()

    # -------------------------------------
    # CAMPAIGN SUMMARY TABLE
    # -------------------------------------

    st.subheader("Campaign summary")

    table = summary[
        [
            "campaign_name",
            "total_comments",
            "classified_comments",
            "positive",
            "neutral",
            "negative",
            "positive_pct",
            "possible_side_effects",
            "pending_or_invalid"
        ]
    ].copy()

    table = table.rename(
        columns={
            "campaign_name": "Campaign",
            "total_comments": "Comments",
            "classified_comments": "Classified",
            "positive": "Positive",
            "neutral": "Neutral",
            "negative": "Negative",
            "positive_pct": "Positive %",
            "possible_side_effects":
                "Safety signals",
            "pending_or_invalid":
                "Pending / invalid"
        }
    )

    st.dataframe(
        table,
        hide_index=True,
        width="stretch",
        column_config={
            "Positive %":
                st.column_config.NumberColumn(
                    format="%.1f%%"
                )
        }
    )

    # -------------------------------------
    # DATA QUALITY NOTICE
    # -------------------------------------

    unresolved = int(
        filtered["unresolved_post"].sum()
    )

    if unresolved > 0:

        st.info(
            f"{unresolved:,} comments have unresolved "
            "post references and are shown under "
            "the Unknown campaign category."
        )

    st.caption(
        "Comment sentiment describes observed "
        "customer feedback. It does not establish "
        "campaign effectiveness or causal impact."
    )


def render_product_safety(data):
    """Display campaign safety signals and FDA context."""

    comments = data["comments"]
    products = data["products"]

    st.title("Product safety monitoring")

    st.caption(
        "Explore possible side-effect signals from "
        "campaign comments alongside external FDA "
        "ingredient report counts."
    )

    summary = get_product_safety_summary(
        comments,
        products
    )

    # -------------------------------------
    # SAFETY METRICS
    # -------------------------------------

    total_signals = int(
        comments["possible_side_effect"].sum()
    )

    unknown_signals = int(
        comments.loc[
            comments["product_id"].isna(),
            "possible_side_effect"
        ].sum()
    )

    identified_signals = (
        total_signals - unknown_signals
    )

    fresh_fda = int(
        products["fda_cache_valid"].sum()
    )

    col1, col2, col3, col4 = st.columns(4)

    col1.metric(
        "Possible side effects",
        format_number(total_signals)
    )

    col2.metric(
        "Identified product signals",
        format_number(identified_signals)
    )

    col3.metric(
        "Unknown product signals",
        format_number(unknown_signals)
    )

    col4.metric(
        "Fresh FDA records",
        f"{fresh_fda}/{len(products)}"
    )

    st.divider()

    # -------------------------------------
    # PRODUCT FILTER
    # -------------------------------------

    selected_products = st.multiselect(
        "Filter products",
        options=summary["product_name"].tolist(),
        placeholder="All products",
        key="safety_products"
    )

    filtered = summary.copy()

    if selected_products:

        filtered = filtered.loc[
            filtered["product_name"]
            .isin(selected_products)
        ]

    if filtered.empty:

        st.info("No products available.")

        return

    # -------------------------------------
    # CAMPAIGN SAFETY CHART
    # -------------------------------------

    st.subheader("Campaign side-effect signals")

    chart_mode = st.radio(
        "Display",
        [
            "Comment count",
            "Percentage of classified comments"
        ],
        horizontal=True,
        key="safety_chart_mode"
    )

    if chart_mode == "Comment count":

        x_column = "possible_side_effects"
        x_title = "Flagged comments"
        text_format = "%{x:,}"

    else:

        x_column = "signal_percentage"
        x_title = "Flagged classified comments (%)"
        text_format = "%{x:.1f}%"

    chart_data = filtered.sort_values(
        x_column,
        ascending=True
    )

    fig = px.bar(
        chart_data,
        x=x_column,
        y="product_name",
        orientation="h",
        color_discrete_sequence=["#D97706"],
        hover_data={
            "total_comments": True,
            "classified_comments": True,
            "possible_side_effects": True,
            "signal_percentage": ":.1f"
        },
        labels={
            "product_name": "Product",
            "total_comments": "Total comments",
            "classified_comments":
                "Classified comments",
            "possible_side_effects":
                "Possible side effects",
            "signal_percentage":
                "Flagged comments (%)"
        }
    )

    fig.update_traces(
        texttemplate=text_format,
        textposition="outside",
        cliponaxis=False
    )

    fig.update_layout(
        height=320,
        margin=dict(
            l=10, r=55, t=10, b=20
        ),
        xaxis_title=x_title,
        yaxis_title=""
    )

    st.plotly_chart(
        fig,
        width="stretch"
    )

    st.caption(
        "Percentages describe the share of classified "
        "campaign comments flagged by the model. "
        "They are not adverse-reaction incidence rates."
    )

    st.divider()

    # -------------------------------------
    # PRODUCT SAFETY SUMMARY TABLE
    # -------------------------------------

    st.subheader("Product safety summary")

    table = filtered[
        [
            "product_name",
            "total_comments",
            "classified_comments",
            "possible_side_effects",
            "signal_percentage",
            "requires_review",
            "display_fda_count"
        ]
    ].copy()

    table = table.rename(
        columns={
            "product_name": "Product",
            "total_comments": "Comments",
            "classified_comments": "Classified",
            "possible_side_effects": "Safety signals",
            "signal_percentage": "Flagged comments %",
            "requires_review": "Requires review",
            "display_fda_count": "FDA reports"
        }
    )

    st.dataframe(
        table,
        hide_index=True,
        width="stretch",
        column_config={
            "Flagged comments %":
                st.column_config.NumberColumn(
                    format="%.1f%%"
                ),
            "FDA reports":
                st.column_config.NumberColumn(
                    format="%d"
                )
        }
    )

    st.caption(
        "Missing FDA values indicate unavailable, "
        "outdated or not applicable enrichment."
    )

    st.divider()

    # -------------------------------------
    # INDIVIDUAL PRODUCT FDA DETAILS
    # -------------------------------------

    st.subheader("External FDA context")

    for _, row in filtered.iterrows():

        with st.container(border=True):

            st.subheader(row["product_name"])

            if pd.isna(row["product_id"]):

                st.metric(
                    "Campaign safety signals",
                    format_number(
                        row["possible_side_effects"]
                    )
                )

                st.warning(
                    "These comments could not be linked "
                    "to a known product. FDA enrichment "
                    "is not applicable."
                )

                continue

            st.caption(
                f"Active ingredient: "
                f"{row['active_ingredient']}"
            )

            col1, col2, col3 = st.columns(3)

            col1.metric(
                "Campaign comments",
                format_number(
                    row["total_comments"]
                )
            )

            col2.metric(
                "Possible side effects",
                format_number(
                    row["possible_side_effects"]
                )
            )

            fda_count = row["display_fda_count"]

            if pd.notna(fda_count):

                col3.metric(
                    "FDA ingredient reports",
                    format_number(fda_count)
                )

            else:

                col3.metric(
                    "FDA ingredient reports",
                    "Unavailable"
                )

            status = row["fda_status"]

            if status == "failed":

                error = row["fda_error"]

                st.error(
                    f"FDA retrieval failed: "
                    f"{error}"
                )

            elif status == "missing":

                st.warning(
                    "No FDA enrichment has been "
                    "retrieved for this product."
                )

            elif not row["fda_cache_valid"]:

                st.warning(
                    "FDA enrichment is outdated or "
                    "does not match the current ingredient."
                )

            elif status == "no_results":

                st.info(
                    "The FDA query returned "
                    "no matching reports."
                )

            else:

                st.success(
                    "FDA enrichment available — "
                    "cache is fresh."
                )

            with st.expander(
                "FDA source and retrieval details"
            ):

                def display_value(value):

                    if pd.isna(value):
                        return "Unavailable"

                    return str(value)

                st.write(
                    "**Normalized ingredient:**",
                    display_value(
                        row["normalized_ingredient"]
                    )
                )

                st.write(
                    "**Source last updated:**",
                    display_value(
                        row["source_last_updated"]
                    )
                )

                st.write(
                    "**Retrieved at (UTC):**",
                    display_value(
                        row["fetched_at"]
                    )
                )

                st.write(
                    "**Stored report count:**",
                    display_value(
                        row["report_count"]
                    )
                )

                st.write(
                    "**Retrieval status:**",
                    status
                )

                st.code(
                    display_value(
                        row["search_query"]
                    ),
                    language="text"
                )

                st.markdown(
                    "[openFDA drug adverse-event API]"
                    "(https://open.fda.gov/apis/drug/event/)"
                )

    # -------------------------------------
    # INTERPRETATION AND LIMITATIONS
    # -------------------------------------

    st.divider()

    st.subheader("Interpretation and limitations")

    st.info(
        "Campaign side-effect flags are possible safety "
        "signals identified by an LLM and require human "
        "assessment. FDA counts represent reports "
        "matching an active ingredient, not confirmed "
        "adverse reactions caused by these products. "
        "The two data sources have different reporting "
        "populations, time periods and methodologies. "
        "Their counts must not be interpreted as "
        "comparable safety rates."
    )

    st.caption(
        "FDA searches are not restricted by country, "
        "dosage, administration route or reporting period."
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
