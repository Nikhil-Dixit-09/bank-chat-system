"""Fetch the whole card_variants table as JSON. It is reference data, not tied to any customer."""

import json
import sqlite3
from contextlib import closing

from customer_data import DB_PATH


def get_card_variants() -> str:
    """Return every row of card_variants as a JSON string."""
    with closing(sqlite3.connect(f"{DB_PATH.as_uri()}?mode=ro", uri=True)) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute("SELECT * FROM card_variants").fetchall()

    return json.dumps({"card_variants": [dict(row) for row in rows]}, indent=2)


if __name__ == "__main__":
    print(get_card_variants())
