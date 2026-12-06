
import sqlite3

from pathlib import Path

import pandas as pd
import streamlit as st


BASE_DIR = Path(__file__).resolve().parent

DB_PATH = BASE_DIR / "campaigns.db"


st.set_page_config(
    page_title="Campaign Comment Insights",
    page_icon="📊",
    layout="wide"
)


def load_database_counts():

    connection = sqlite3.connect(
        DB_PATH.as_uri() + "?mode=ro",
        uri=True
    )

    try:

        query = """
            SELECT 'Products' AS entity,
                   COUNT(*) AS total
            FROM products

            UNION ALL

            SELECT 'Campaigns',
                   COUNT(*)
            FROM campaigns

            UNION ALL

            SELECT 'Posts',
                   COUNT(*)
            FROM posts

            UNION ALL

            SELECT 'Comments',
                   COUNT(*)
            FROM comments

            UNION ALL

            SELECT 'Classifications',
                   COUNT(*)
            FROM classifications

            UNION ALL

            SELECT 'FDA records',
                   COUNT(*)
            FROM fda_enrichment
        """

        return pd.read_sql_query(
            query,
            connection
        )

    finally:

        connection.close()


st.title("Campaign Comment Insights")

st.caption(
    "Halvoria Pharma | Campaign Intelligence Dashboard"
)


if not DB_PATH.is_file():

    st.error(
        "Database not found. "
        "Process the input deliveries first."
    )

    st.code(
        "python main.py data/delivery_1\n"
        "python main.py data/delivery_2"
    )

    st.stop()


try:

    counts = load_database_counts()

except (sqlite3.Error, pd.errors.DatabaseError) as error:

    st.error(
        f"Unable to read the database: {error}"
    )

    st.stop()


st.success("Database connection established.")


metrics = dict(
    zip(
        counts["entity"],
        counts["total"]
    )
)


col1, col2, col3, col4 = st.columns(4)


col1.metric(
    "Products",
    f"{metrics['Products']:,}"
)

col2.metric(
    "Campaigns",
    f"{metrics['Campaigns']:,}"
)

col3.metric(
    "Posts",
    f"{metrics['Posts']:,}"
)

col4.metric(
    "Comments",
    f"{metrics['Comments']:,}"
)


st.divider()


st.subheader("Database overview")


st.dataframe(
    counts,
    hide_index=True
)


st.caption(
    "Dashboard initialization test. "
    "Full analytics will be added in the next steps."
)
