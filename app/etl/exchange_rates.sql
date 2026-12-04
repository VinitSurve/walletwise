
CREATE TABLE IF NOT EXISTS exchange_rates (
    exchange_rate_id INTEGER PRIMARY KEY AUTOINCREMENT,

    base_currency TEXT NOT NULL
        CHECK (length(base_currency) = 3),

    quote_currency TEXT NOT NULL
        CHECK (length(quote_currency) = 3),

    requested_date TEXT NOT NULL
        CHECK (length(requested_date) = 10),

    rate_date TEXT NOT NULL
        CHECK (length(rate_date) = 10),

    exchange_rate REAL NOT NULL
        CHECK (exchange_rate > 0),

    provider TEXT NOT NULL DEFAULT 'Frankfurter',

    fetched_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,

    UNIQUE (
        base_currency,
        quote_currency,
        requested_date
    )
);
