"""
api/copy_to_postgres.py
-----------------------
Copies the accounts, logs, history and audit log of this computer's SQLite file into an EMPTY hosted database, once, before going live:
    DATABASE_URL=... PYTHONPATH=src python -m api.copy_to_postgres
The local file is only read. Nothing is written if the hosted database already holds an account.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

from api import store


def copy() -> dict[str, int]:
    if not store.database_url():
        raise SystemExit("Set DATABASE_URL to the hosted database first.")
    source = store.data_dir() / "replay.db"
    if not source.exists():
        raise SystemExit(f"There is no local database at {source}.")
    local = sqlite3.connect(f"{source.resolve().as_uri()}?mode=ro", uri=True)
    local.row_factory = sqlite3.Row
    counts = {}
    try:
        with store._db() as con:  # one transaction: all of it or none
            if con.execute("SELECT 1 AS n FROM users LIMIT 1").fetchone():
                raise SystemExit("The hosted database already holds accounts; nothing was copied.")
            for table in ("users", "logs", "actions", "audit"):
                # a file last used before the audit log existed has no such table
                found = local.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?", (table,)).fetchone()
                rows = [dict(r) for r in local.execute(f"SELECT * FROM {table}")] if found else []
                for r in rows:
                    con.execute(f"INSERT INTO {table} ({', '.join(r)}) VALUES ({', '.join('?' * len(r))})", tuple(r.values()))
                    if table == "logs" and r["path"] and r["source"] != "sample" and Path(r["path"]).exists():
                        store.keep_file(con, r["id"], Path(r["path"]))
                if table != "users":  # new rows must carry on after the copied numbers
                    con.execute(f"SELECT setval(pg_get_serial_sequence('{table}', 'id'), COALESCE((SELECT MAX(id) FROM {table}), 0) + 1, false)")
                counts[table] = len(rows)
    finally:
        local.close()
    return counts


if __name__ == "__main__":
    print("Copied", ", ".join(f"{n} {t}" for t, n in copy().items()))
