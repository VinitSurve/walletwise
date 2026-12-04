CREATE TABLE IF NOT EXISTS etl_runs (
    run_id INTEGER PRIMARY KEY AUTOINCREMENT,
    source_file TEXT NOT NULL,
    started_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    completed_at TEXT,
    status TEXT NOT NULL
        CHECK (
            status IN ('RUNNING', 'SUCCESS', 'PARTIAL', 'FAILED')
        ),
    total_rows INTEGER NOT NULL DEFAULT 0
        CHECK (total_rows >= 0),
    imported_rows INTEGER NOT NULL DEFAULT 0
        CHECK (imported_rows >= 0),
    skipped_rows INTEGER NOT NULL DEFAULT 0
        CHECK (skipped_rows >= 0),
    failed_rows INTEGER NOT NULL DEFAULT 0
        CHECK (failed_rows >= 0),
    error_summary TEXT
);

CREATE TABLE IF NOT EXISTS etl_run_items (
    item_id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id INTEGER NOT NULL,
    row_number INTEGER NOT NULL,
    external_reference TEXT,
    outcome TEXT NOT NULL
        CHECK (outcome IN ('IMPORTED', 'SKIPPED', 'FAILED')),
    message TEXT,
    processed_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,

    FOREIGN KEY (run_id)
        REFERENCES etl_runs(run_id)
        ON DELETE CASCADE,

    UNIQUE (run_id, row_number)
);

CREATE INDEX IF NOT EXISTS idx_etl_runs_started_at
ON etl_runs(started_at);

CREATE INDEX IF NOT EXISTS idx_etl_run_items_run_id
ON etl_run_items(run_id);