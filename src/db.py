"""
db.py — Database access layer for the two simulated ERP systems.

Business role: each ERP (customer = SAP MM side, supplier = SAP SD side)
owns its own SQLite database. No system ever reads the other's database:
they only communicate through EDI messages, like two real SAP S/4HANA systems.

Usage (from the project root):
    python src/db.py          -> creates both databases if they do not exist
    python src/db.py --reset  -> deletes and recreates both databases
"""

import sqlite3
import sys
from contextlib import contextmanager

from config import DATA_DIR, SYSTEMS


def get_connection(system: str) -> sqlite3.Connection:
    """
    Open a connection to the database of one ERP system.

    :param system: "customer" (ERP A) or "supplier" (ERP B)
    :return: an open SQLite connection with foreign keys enabled
    """
    if system not in SYSTEMS:
        raise ValueError(f"Unknown system '{system}'. Expected: {list(SYSTEMS)}")

    DATA_DIR.mkdir(exist_ok=True)                    # create data/ if missing
    connection = sqlite3.connect(SYSTEMS[system]["db_file"])
    connection.row_factory = sqlite3.Row             # access columns by name: row["po_number"]
    connection.execute("PRAGMA foreign_keys = ON")   # SQLite disables FK checks by default
    return connection


@contextmanager
def transaction(system: str):
    """
    Open a connection for a unit of work, then always close it.

    - success   -> COMMIT (all changes are saved together)
    - exception -> ROLLBACK (nothing is saved: no half-created document)

    Usage:
        with transaction("customer") as connection:
            connection.execute(...)
    """
    connection = get_connection(system)
    try:
        with connection:          # commit on success, rollback on error
            yield connection
    finally:
        connection.close()        # always release the .db file (important on Windows)


def run_sql_script(connection: sqlite3.Connection, script_path) -> None:
    """Execute a complete .sql file (several statements) on a connection."""
    # encoding="utf-8" is required on Windows: the scripts contain accents (é, µ, Ø)
    sql = script_path.read_text(encoding="utf-8")
    connection.executescript(sql)


def init_database(system: str, reset: bool = False) -> None:
    """
    Create the tables and load the master data of one ERP system.

    :param system: "customer" or "supplier"
    :param reset:  True = delete the existing database first (clean test start)
    """
    config = SYSTEMS[system]
    db_file = config["db_file"]

    if reset and db_file.exists():
        db_file.unlink()                             # delete the .db file
        print(f"  [reset] {db_file.name} deleted")

    already_exists = db_file.exists()

    with transaction(system) as connection:
        run_sql_script(connection, config["schema"])        # tables (CREATE TABLE IF NOT EXISTS)
        if not already_exists:
            run_sql_script(connection, config["seed"])      # master data only on first creation

    state = "already existed (master data unchanged)" if already_exists else "created with master data"
    print(f"  [ok] {db_file.name} {state}")


def print_summary(system: str) -> None:
    """Display every table of a system with its number of rows."""
    with transaction(system) as connection:
        tables = connection.execute(
            "SELECT name FROM sqlite_master "
            "WHERE type = 'table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
        ).fetchall()

        print(f"\n{SYSTEMS[system]['label']}")
        print("-" * 60)
        for table in tables:
            name = table["name"]
            count = connection.execute(f"SELECT COUNT(*) FROM {name}").fetchone()[0]
            print(f"  {name:<25} {count:>5} row(s)")


if __name__ == "__main__":
    reset_requested = "--reset" in sys.argv

    print("Initialising ERP databases...")
    for system_name in SYSTEMS:
        init_database(system_name, reset=reset_requested)

    for system_name in SYSTEMS:
        print_summary(system_name)

    print("\nDatabases ready in the 'data' folder.")