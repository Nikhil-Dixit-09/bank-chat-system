"""Fetch everything the SQLite database holds about one customer, as JSON.

The database is built by notebooks/03_sqlite_customer_data.ipynb.
"""

import json
import sqlite3
from contextlib import closing
from pathlib import Path

DB_PATH = Path(__file__).resolve().parents[1] / "data" / "sqlite" / "bank.db"

# Stored as 0/1 in SQLite, returned as true/false in the JSON
BOOLEAN_COLUMNS = {
    "atm_enabled",
    "pos_enabled",
    "online_enabled",
    "contactless_enabled",
    "international_enabled",
    "sms_alerts",
    "email_alerts",
    "login_alerts",
}


def _fetch_all(conn: sqlite3.Connection, sql: str, customer_id: str) -> list[dict]:
    rows = conn.execute(sql, (customer_id,)).fetchall()
    return [
        {key: bool(row[key]) if key in BOOLEAN_COLUMNS else row[key] for key in row.keys()}
        for row in rows
    ]


def _fetch_one(conn: sqlite3.Connection, sql: str, customer_id: str) -> dict | None:
    rows = _fetch_all(conn, sql, customer_id)
    return rows[0] if rows else None


def get_customer_details(customer_id: str) -> str:
    """Return all of one customer's data as a JSON string. Ids look like "ACC1".

    Tables with one row per customer become an object (or null), tables with many rows become a
    list (empty if there are none). Each debit card includes its variant's maximum limits and fee.
    An unknown customer id gives {"customer_id": ..., "found": false}.
    """
    # mode=ro: read only, and fails if the file is missing instead of creating an empty database
    with closing(sqlite3.connect(f"{DB_PATH.as_uri()}?mode=ro", uri=True)) as conn:
        conn.row_factory = sqlite3.Row
        conn.execute("BEGIN")  # every table is read from the same snapshot

        profile = _fetch_one(conn, "SELECT * FROM customers WHERE customer_id = ?", customer_id)
        if profile is None:
            return json.dumps({"customer_id": customer_id, "found": False}, indent=2)
        del profile["customer_id"]  # already at the top level

        debit_cards = _fetch_all(conn, """
            SELECT d.*, v.max_atm_limit, v.max_pos_online_limit, v.max_international_limit, v.annual_fee
            FROM debit_cards d JOIN card_variants v ON v.variant = d.variant
            WHERE d.customer_id = ? ORDER BY d.card_id""", customer_id)

        details = {
            "customer_id": customer_id,
            "found": True,
            "profile": profile,
            "accounts": _fetch_all(
                conn, "SELECT * FROM accounts WHERE customer_id = ? ORDER BY account_id", customer_id),
            "debit_cards": debit_cards,
            "credit_cards": _fetch_all(
                conn, "SELECT * FROM credit_cards WHERE customer_id = ? ORDER BY card_id", customer_id),
            "loans": _fetch_all(
                conn, "SELECT * FROM loans WHERE customer_id = ? ORDER BY loan_id", customer_id),
            "transfer_settings": _fetch_one(
                conn, "SELECT * FROM transfer_settings WHERE customer_id = ?", customer_id),
            "security_settings": _fetch_one(
                conn, "SELECT * FROM security_settings WHERE customer_id = ?", customer_id),
            "service_requests": _fetch_all(
                conn, "SELECT * FROM service_requests WHERE customer_id = ? ORDER BY created_at DESC",
                customer_id),
        }

    # customer_id is repeated on every row in the database; keep it only at the top level
    for value in details.values():
        for row in value if isinstance(value, list) else [value]:
            if isinstance(row, dict):
                row.pop("customer_id", None)

    return json.dumps(details, indent=2)


if __name__ == "__main__":
    import sys

    print(get_customer_details(sys.argv[1] if len(sys.argv) > 1 else "ACC1"))
