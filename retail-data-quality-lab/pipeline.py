"""Synthetic retail ELT demonstration. No client data or proprietary code."""
import argparse
import json
import sqlite3
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS batches (batch_id TEXT PRIMARY KEY);
CREATE TABLE IF NOT EXISTS sales (
  event_id TEXT PRIMARY KEY, day TEXT NOT NULL, store TEXT NOT NULL,
  sku TEXT NOT NULL, units INTEGER NOT NULL CHECK(units > 0),
  unit_price_cents INTEGER NOT NULL CHECK(unit_price_cents >= 0)
);
CREATE TABLE IF NOT EXISTS quarantine (
  batch_id TEXT NOT NULL, row_no INTEGER NOT NULL, event_id TEXT,
  reason TEXT NOT NULL, payload TEXT NOT NULL, PRIMARY KEY(batch_id,row_no)
);
"""

REPORT = """
SELECT day, store, COUNT(*) AS transactions, SUM(units) AS units,
       SUM(units * unit_price_cents) AS revenue_cents
FROM sales GROUP BY day, store ORDER BY day, store
"""

def connect(path=":memory:"):
    conn = sqlite3.connect(path)
    conn.executescript(SCHEMA)
    return conn

def demo_rows():
    rows = [
        {"event_id": f"sale-{i:04}", "day": f"2026-01-{i % 7 + 1:02}",
         "store": f"store-{i % 4 + 1}", "sku": f"sku-{i % 20 + 1}",
         "units": i % 5 + 1, "unit_price_cents": 100 + i % 20 * 25}
        for i in range(1000)
    ]
    duplicates = [dict(r) for r in rows[:100]]
    bad = [dict(rows[i], event_id=f"bad-{i}", units=-1) for i in range(25)]
    bad += [dict(rows[i], event_id=f"missing-{i}", sku="") for i in range(25)]
    return rows + duplicates + bad

def validate(row):
    from datetime import date
    if any(not isinstance(row.get(k), str) or not row[k].strip()
           for k in ("event_id", "day", "store", "sku")):
        return "missing_key"
    try:
        if date.fromisoformat(row["day"]).isoformat() != row["day"]:
            return "invalid_date"
    except ValueError:
        return "invalid_date"
    if type(row.get("units")) is not int or not 0 < row["units"] <= 10000:
        return "invalid_units"
    if (type(row.get("unit_price_cents")) is not int
            or not 0 <= row["unit_price_cents"] <= 100000000):
        return "invalid_price"
    return None

def ingest(conn, batch_id, rows):
    """Atomic batch load. Duplicate IDs are quarantined; replay is a no-op."""
    with conn:
        if not conn.execute("INSERT OR IGNORE INTO batches VALUES (?)",
                            (batch_id,)).rowcount:
            return {"status": "already_processed", "accepted": 0, "rejected": 0}
        accepted = rejected = 0
        for n, row in enumerate(rows, 1):
            reason = validate(row)
            if not reason:
                values = tuple(row[k] for k in (
                    "event_id", "day", "store", "sku", "units", "unit_price_cents"))
                result = conn.execute(
                    "INSERT OR IGNORE INTO sales VALUES (?,?,?,?,?,?)", values)
                if result.rowcount:
                    accepted += 1
                    continue
                existing = conn.execute("SELECT * FROM sales WHERE event_id=?",
                                        (row["event_id"],)).fetchone()
                reason = "duplicate" if existing == values else "conflicting_event"
            conn.execute("INSERT INTO quarantine VALUES (?,?,?,?,?)",
                         (batch_id, n, row.get("event_id"), reason, json.dumps(row)))
            rejected += 1
    return {"status": "processed", "accepted": accepted, "rejected": rejected}

def demo():
    conn = connect()
    try:
        rows = demo_rows()
        load = ingest(conn, "demo-001", rows)
        replay = ingest(conn, "demo-001", rows)
        counts = dict(conn.execute(
            "SELECT reason,COUNT(*) FROM quarantine GROUP BY reason"))
        daily = conn.execute(REPORT).fetchall()
        expected = sum(r["units"] * r["unit_price_cents"] for r in rows[:1000])
        actual = sum(r[4] for r in daily)
        return {"raw_rows": len(rows), "load": load, "replay": replay,
                "quarantine_by_reason": counts, "report_groups": len(daily),
                "revenue_cents": actual, "expected_revenue_cents": expected,
                "reconciliation_passed": actual == expected,
                "row_reconciliation_passed": len(rows) == load["accepted"] + load["rejected"]}
    finally:
        conn.close()

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    output = json.dumps(demo(), indent=2, sort_keys=True) + "\n"
    if args.output:
        args.output.write_text(output)
    print(output, end="")
