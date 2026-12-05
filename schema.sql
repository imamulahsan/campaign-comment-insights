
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

-- Comment classifications table
CREATE TABLE IF NOT EXISTS classifications (
    comment_id TEXT PRIMARY KEY NOT NULL,
    text_hash TEXT NOT NULL,

    topic TEXT CHECK (
        topic IN (
            'effect',
            'side_effect',
            'price_availability',
            'usage_question',
            'other',
            'spam'
        )
    ),

    sentiment TEXT CHECK (
        sentiment IN (
            'positive',
            'neutral',
            'negative'
        )
    ),

    side_effect_flag INTEGER CHECK (
        side_effect_flag IN (0, 1)
    ),

    reason TEXT,

    status TEXT NOT NULL CHECK (
        status IN ('success', 'blank', 'failed')
    ),

    error_message TEXT,

    needs_review INTEGER NOT NULL DEFAULT 1 CHECK (
        needs_review IN (0, 1)
    ),

    model TEXT,
    prompt_version TEXT,
    classified_at TEXT,

    FOREIGN KEY (comment_id)
        REFERENCES comments(comment_id)
);