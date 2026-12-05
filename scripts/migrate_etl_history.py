from pathlib import Path

from app.database.connection import get_connection


PROJECT_ROOT = Path(__file__).resolve().parents[1]
SCHEMA_FILE = PROJECT_ROOT / "app" / "etl" / "etl_history.sql"


def main():
    connection = get_connection()

    try:
        sql = SCHEMA_FILE.read_text(encoding="utf-8")

        with connection:
            connection.executescript(sql)

        print("\nETL HISTORY MIGRATION")
        print("=" * 45)

        for table_name in ("etl_runs", "etl_run_items"):
            result = connection.execute(
                """
                SELECT name
                FROM sqlite_master
                WHERE type = 'table' AND name = ?
                """,
                (table_name,),
            ).fetchone()

            print(
                f"{table_name}: "
                f"{'CREATED' if result else 'NOT FOUND'}"
            )

        print("\nMIGRATION COMPLETED SUCCESSFULLY")

    finally:
        connection.close()


if __name__ == "__main__":
    main()
