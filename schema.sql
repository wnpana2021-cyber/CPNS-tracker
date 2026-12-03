CREATE TABLE IF NOT EXISTS announcements(id TEXT PRIMARY KEY, title TEXT NOT NULL, url TEXT NOT NULL, source TEXT NOT NULL, fetched_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS formations(id TEXT PRIMARY KEY, agency TEXT NOT NULL, job TEXT NOT NULL, education TEXT NOT NULL, major TEXT NOT NULL, location TEXT NOT NULL, quota INTEGER CHECK(quota>=0), deadline TEXT, source_url TEXT NOT NULL, document_page TEXT, verified_at TEXT NOT NULL, min_age INTEGER, max_age INTEGER);
CREATE TABLE IF NOT EXISTS sync_log(source TEXT PRIMARY KEY, status TEXT NOT NULL, checked_at TEXT NOT NULL, detail TEXT);
