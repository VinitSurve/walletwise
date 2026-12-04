
CREATE TABLE IF NOT EXISTS customers (
    customer_id INTEGER PRIMARY KEY AUTOINCREMENT,
    full_name TEXT NOT NULL,
    email TEXT NOT NULL UNIQUE,
    phone TEXT NOT NULL UNIQUE,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);


CREATE TABLE IF NOT EXISTS accounts (
    account_id INTEGER PRIMARY KEY AUTOINCREMENT,
    account_type TEXT NOT NULL
        CHECK (account_type IN ('SAVINGS', 'BUSINESS')),
    balance_paise INTEGER NOT NULL DEFAULT 0
        CHECK (balance_paise >= 0),
    currency TEXT NOT NULL DEFAULT 'INR'
        CHECK (currency = 'INR'),
    status TEXT NOT NULL DEFAULT 'ACTIVE'
        CHECK (status IN ('ACTIVE', 'FROZEN', 'CLOSED')),
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);


CREATE TABLE IF NOT EXISTS customer_accounts (
    customer_id INTEGER NOT NULL,
    account_id INTEGER NOT NULL,

    PRIMARY KEY (customer_id, account_id),

    FOREIGN KEY (customer_id)
        REFERENCES customers(customer_id)
        ON DELETE RESTRICT,

    FOREIGN KEY (account_id)
        REFERENCES accounts(account_id)
        ON DELETE RESTRICT
);


CREATE TABLE IF NOT EXISTS merchants (
    merchant_id INTEGER PRIMARY KEY AUTOINCREMENT,
    merchant_name TEXT NOT NULL,
    category TEXT NOT NULL,
    email TEXT UNIQUE,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);


CREATE TABLE IF NOT EXISTS transactions (
    transaction_id INTEGER PRIMARY KEY AUTOINCREMENT,
    external_reference TEXT NOT NULL UNIQUE,

    transaction_type TEXT NOT NULL
        CHECK (
            transaction_type IN (
                'PAYMENT',
                'TRANSFER',
                'REFUND',
                'DEPOSIT',
                'WITHDRAWAL'
            )
        ),

    source_account_id INTEGER NOT NULL,
    destination_account_id INTEGER,
    merchant_id INTEGER,

    amount_minor INTEGER NOT NULL
        CHECK (amount_minor > 0),

    currency TEXT NOT NULL
        CHECK (currency IN ('INR', 'USD', 'EUR', 'GBP')),

    exchange_rate REAL,
    amount_inr_paise INTEGER,

    status TEXT NOT NULL
        CHECK (
            status IN (
                'PENDING',
                'SUCCESS',
                'FAILED',
                'REVERSED',
                'CANCELLED'
            )
        ),

    transaction_date TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,

    FOREIGN KEY (source_account_id)
        REFERENCES accounts(account_id),

    FOREIGN KEY (destination_account_id)
        REFERENCES accounts(account_id),

    FOREIGN KEY (merchant_id)
        REFERENCES merchants(merchant_id),

    CHECK (
        (
            transaction_type = 'PAYMENT'
            AND merchant_id IS NOT NULL
            AND destination_account_id IS NULL
        )
        OR
        (
            transaction_type = 'TRANSFER'
            AND merchant_id IS NULL
            AND destination_account_id IS NOT NULL
            AND destination_account_id != source_account_id
        )
        OR
        (
            transaction_type = 'REFUND'
            AND merchant_id IS NOT NULL
            AND destination_account_id IS NULL
        )
        OR
        (
            transaction_type IN ('DEPOSIT', 'WITHDRAWAL')
            AND merchant_id IS NULL
            AND destination_account_id IS NULL
        )
    ),

    CHECK (
        (
            currency = 'INR'
            AND exchange_rate IS NULL
            AND amount_inr_paise = amount_minor
        )
        OR
        (
            currency != 'INR'
            AND exchange_rate > 0
            AND amount_inr_paise > 0
        )
    )
);


CREATE TABLE IF NOT EXISTS fraud_alerts (
    alert_id INTEGER PRIMARY KEY AUTOINCREMENT,
    transaction_id INTEGER NOT NULL,
    alert_type TEXT NOT NULL,
    description TEXT NOT NULL,

    severity TEXT NOT NULL
        CHECK (
            severity IN ('LOW', 'MEDIUM', 'HIGH', 'CRITICAL')
        ),

    status TEXT NOT NULL DEFAULT 'OPEN'
        CHECK (
            status IN (
                'OPEN',
                'INVESTIGATING',
                'RESOLVED',
                'DISMISSED'
            )
        ),

    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,

    FOREIGN KEY (transaction_id)
        REFERENCES transactions(transaction_id)
        ON DELETE RESTRICT
);
