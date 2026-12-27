CREATE TABLE articles (
    id INTEGER PRIMARY KEY,
    source_id INTEGER NOT NULL REFERENCES article_sources (id),
    url TEXT NOT NULL,
    canonical_url TEXT,
    title TEXT NOT NULL,
    excerpt TEXT,
    published_at TEXT,
    published_is_date_only INTEGER,
    updated_at TEXT,
    updated_is_date_only INTEGER,
    author TEXT,
    section TEXT,
    tags TEXT NOT NULL,
    image_url TEXT,
    custom TEXT NOT NULL,
    first_seen_at TEXT NOT NULL,
    sort_time TEXT NOT NULL
) STRICT;

CREATE INDEX articles_newest_first ON articles (sort_time DESC, id DESC);

CREATE TABLE article_raw_metadata (
    article_id INTEGER PRIMARY KEY REFERENCES articles (id),
    raw_metadata TEXT NOT NULL
) STRICT;
