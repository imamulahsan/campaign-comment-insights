
-- Products table
CREATE TABLE IF NOT EXISTS products (
    product_id TEXT PRIMARY KEY NOT NULL,
    product_name TEXT NOT NULL,
    category TEXT,
    form TEXT,
    active_ingredient TEXT,
    launch_date TEXT
);

-- Campaigns table
CREATE TABLE IF NOT EXISTS campaigns (
    campaign_id TEXT PRIMARY KEY NOT NULL,
    product_id TEXT NOT NULL,
    campaign_name TEXT NOT NULL,
    start_date TEXT,
    end_date TEXT,
    budget_eur REAL,
    target_age TEXT,

    FOREIGN KEY (product_id)
        REFERENCES products(product_id)
);

-- Posts table
CREATE TABLE IF NOT EXISTS posts (
    post_id TEXT PRIMARY KEY NOT NULL,
    campaign_id TEXT NOT NULL,
    platform TEXT,
    published_at TEXT,
    impressions INTEGER,
    likes INTEGER,

    FOREIGN KEY (campaign_id)
        REFERENCES campaigns(campaign_id)
);

-- Comments table
CREATE TABLE IF NOT EXISTS comments (
    comment_id TEXT PRIMARY KEY NOT NULL,
    post_id TEXT,
    original_post_id TEXT NOT NULL,
    author_handle TEXT,
    created_at TEXT NOT NULL,
    edited_at TEXT,
    comment_text TEXT NOT NULL,
    likes INTEGER,
    version_at TEXT NOT NULL,

    FOREIGN KEY (post_id)
        REFERENCES posts(post_id)
);