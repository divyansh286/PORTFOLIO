import unittest
from pipeline import connect, demo, demo_rows, ingest, validate

class PipelineTests(unittest.TestCase):
    def test_reconciliation_and_seeded_issues(self):
        result = demo()
        self.assertEqual(result["raw_rows"], 1150)
        self.assertEqual(result["load"]["accepted"], 1000)
        self.assertEqual(result["quarantine_by_reason"],
                         {"duplicate": 100, "invalid_units": 25, "missing_key": 25})
        self.assertTrue(result["reconciliation_passed"])
        self.assertTrue(result["row_reconciliation_passed"])

    def test_batch_replay(self):
        conn = connect()
        try:
            ingest(conn, "batch-1", demo_rows())
            self.assertEqual(ingest(conn, "batch-1", demo_rows())["status"],
                             "already_processed")
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM sales").fetchone()[0], 1000)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM quarantine").fetchone()[0], 150)
        finally:
            conn.close()

    def test_conflicting_events_in_new_batch(self):
        conn = connect()
        row = demo_rows()[0]
        ingest(conn, "first", [row])
        ingest(conn, "second", [dict(row, units=2)])
        self.assertEqual(conn.execute("SELECT reason FROM quarantine").fetchone()[0],
                         "conflicting_event")
        self.assertEqual(conn.execute("SELECT units FROM sales").fetchone()[0], 1)
        conn.close()

    def test_type_and_date_validation(self):
        row = demo_rows()[0]
        self.assertEqual(validate(dict(row, day="not-a-date")), "invalid_date")
        self.assertEqual(validate(dict(row, unit_price_cents=1.5)), "invalid_price")
        self.assertEqual(validate(dict(row, units=True)), "invalid_units")

    def test_rollback_on_unexpected_failure(self):
        conn = connect()
        def broken():
            yield demo_rows()[0]
            raise RuntimeError("source failure")
        with self.assertRaises(RuntimeError):
            ingest(conn, "broken", broken())
        self.assertEqual(conn.execute("SELECT COUNT(*) FROM sales").fetchone()[0], 0)
        self.assertEqual(conn.execute("SELECT COUNT(*) FROM batches").fetchone()[0], 0)
        conn.close()

if __name__ == "__main__":
    unittest.main()
