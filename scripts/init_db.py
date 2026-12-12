import sqlite3

from app.config import DATABASE_PATH, PROJECT_ROOT

SCHEMA_PATH = PROJECT_ROOT / "app" / "database" / "schema.sql"


def initialize_database():
    connection = sqlite3.connect(DATABASE_PATH)

    try:
        connection.execute("PRAGMA foreign_keys = ON")

        schema = SCHEMA_PATH.read_text(encoding="utf-8")

        connection.executescript(schema)

        connection.commit()

        print("Database created successfully!")

    except sqlite3.Error as error:
        connection.rollback()
        print(f"Database error: {error}")

    finally:
        connection.close()


if __name__ == "__main__":
    initialize_database()
