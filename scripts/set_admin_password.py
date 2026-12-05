from __future__ import annotations

import argparse
import getpass
import sqlite3
import sys
import time
from pathlib import Path

from werkzeug.security import generate_password_hash


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DATABASE = PROJECT_ROOT / "local-data" / "jobs.sqlite3"
MIN_PASSWORD_LENGTH = 12
MAX_PASSWORD_LENGTH = 1024


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Set or change the SQLite admin password."
    )
    parser.add_argument(
        "--database",
        type=Path,
        default=DEFAULT_DATABASE,
        help="Path to the app SQLite database.",
    )
    args = parser.parse_args()
    database = args.database.expanduser().resolve()
    if not database.is_file():
        parser.error(f"Database does not exist: {database}")

    password = getpass.getpass("New admin password: ")
    confirmation = getpass.getpass("Confirm new admin password: ")
    if password != confirmation:
        parser.error("The entered passwords do not match.")
    if len(password) < MIN_PASSWORD_LENGTH:
        parser.error(
            f"Password must contain at least {MIN_PASSWORD_LENGTH} characters."
        )
    if len(password) > MAX_PASSWORD_LENGTH:
        parser.error(
            f"Password must contain no more than {MAX_PASSWORD_LENGTH} characters."
        )

    connection = sqlite3.connect(database, timeout=30)
    try:
        with connection:
            cursor = connection.execute(
                """
                UPDATE users
                SET password_hash = ?, updated_at = ?,
                    session_version = session_version + 1
                WHERE username = ? COLLATE NOCASE
                """,
                (generate_password_hash(password), time.time(), "admin"),
            )
            if cursor.rowcount != 1:
                parser.error("Admin account does not exist in this database.")
    finally:
        connection.close()

    print("Admin password updated. Existing admin sessions have been revoked.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
