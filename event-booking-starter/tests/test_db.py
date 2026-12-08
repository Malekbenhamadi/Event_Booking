"""Database tests.

By default they use a temporary SQLite file so they run anywhere.
To run them against PostgreSQL, point TEST_DATABASE_URL at a THROWAWAY database
(the tests delete all rows in events/reservations):

    TEST_DATABASE_URL=postgresql+psycopg2://user:pass@localhost:5432/testdb \
        python -m unittest tests.test_db -v
"""

import os
import tempfile
import threading
import unittest
from datetime import datetime, timezone

from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError

from app import db


class DbTests(unittest.TestCase):
    def setUp(self):
        self._tmp = None
        url = os.environ.get("TEST_DATABASE_URL")
        if not url:
            self._tmp = tempfile.TemporaryDirectory()
            url = "sqlite:///" + os.path.join(self._tmp.name, "test.sqlite3")
        self.engine = db.create_db_engine(url)
        db.init_db(self.engine)
        with self.engine.begin() as c:
            c.execute(delete(db.reservations))
            c.execute(delete(db.events))

    def tearDown(self):
        self.engine.dispose()
        if self._tmp:
            self._tmp.cleanup()

    def _make_event(self, slug="e1", capacity=5):
        with self.engine.begin() as c:
            c.execute(
                db.events.insert().values(
                    slug=slug, title="T", description="D", venue="V",
                    starts_at=datetime(2030, 1, 1, tzinfo=timezone.utc), capacity=capacity,
                )
            )

    def _remaining(self, slug="e1"):
        with self.engine.connect() as c:
            return db.get_event(c, slug)["remaining"]

    def test_init_is_idempotent_and_keeps_data(self):
        self._make_event()
        db.init_db(self.engine)
        db.init_db(self.engine)
        self.assertEqual(self._remaining(), 5)

    def test_seed_is_idempotent(self):
        first = db.seed_db(self.engine)
        second = db.seed_db(self.engine)
        self.assertGreaterEqual(first, 1)
        self.assertEqual(second, 0)
        with self.engine.connect() as c:
            self.assertEqual(len(db.list_events(c)), first)

    def test_seed_does_not_reset_reserved_counts(self):
        db.seed_db(self.engine)
        db.reserve_tickets(self.engine, "vpc-networking-night", 2, None)
        db.seed_db(self.engine)
        self.assertEqual(self._remaining("vpc-networking-night"), 1)

    def test_reserve_reduces_remaining_and_stores_reservation(self):
        self._make_event()
        code = db.reserve_tickets(self.engine, "e1", 2, "Fox")
        self.assertRegex(code, r"^EVT-[0-9A-F]{10}$")
        self.assertEqual(self._remaining(), 3)
        with self.engine.connect() as c:
            r = db.get_reservation(c, code)
        self.assertEqual((r["quantity"], r["alias"]), (2, "Fox"))

    def test_cannot_exceed_capacity_and_nothing_saved_on_failure(self):
        self._make_event(capacity=3)
        db.reserve_tickets(self.engine, "e1", 2, None)
        with self.assertRaises(db.NotEnoughCapacity) as ctx:
            db.reserve_tickets(self.engine, "e1", 2, None)
        self.assertEqual(ctx.exception.remaining, 1)
        self.assertEqual(self._remaining(), 1)
        with self.engine.connect() as c:
            n = c.execute(select(db.reservations.c.id)).all()
        self.assertEqual(len(n), 1)

    def test_exact_fill_then_sold_out(self):
        self._make_event(capacity=2)
        db.reserve_tickets(self.engine, "e1", 2, None)
        self.assertEqual(self._remaining(), 0)
        with self.assertRaises(db.NotEnoughCapacity) as ctx:
            db.reserve_tickets(self.engine, "e1", 1, None)
        self.assertEqual(ctx.exception.remaining, 0)

    def test_unknown_event(self):
        with self.assertRaises(db.EventNotFound):
            db.reserve_tickets(self.engine, "nope", 1, None)

    def test_check_constraint_blocks_overbooking_even_with_raw_update(self):
        self._make_event(capacity=2)
        with self.assertRaises(IntegrityError):
            with self.engine.begin() as c:
                c.execute(db.events.update().values(reserved=3))

    def test_parameterized_query_treats_injection_text_as_data(self):
        self._make_event()
        with self.engine.connect() as c:
            self.assertIsNone(db.get_event(c, "e1' OR '1'='1"))
            self.assertIsNone(db.get_reservation(c, "x' OR 1=1 --"))

    def test_concurrent_reservations_never_overbook(self):
        self._make_event(capacity=5)
        results = []
        lock = threading.Lock()

        def worker():
            try:
                db.reserve_tickets(self.engine, "e1", 1, None)
                outcome = "ok"
            except db.NotEnoughCapacity:
                outcome = "full"
            with lock:
                results.append(outcome)

        threads = [threading.Thread(target=worker) for _ in range(20)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(results.count("ok"), 5)
        self.assertEqual(results.count("full"), 15)
        self.assertEqual(self._remaining(), 0)
        with self.engine.connect() as c:
            total = sum(r.quantity for r in c.execute(select(db.reservations)))
        self.assertEqual(total, 5)

    def test_check_ready(self):
        db.check_ready(self.engine)

    def test_check_ready_fails_when_reservations_table_missing(self):
        db.reservations.drop(self.engine)
        with self.assertRaises(Exception):
            db.check_ready(self.engine)

    def test_check_ready_fails_when_events_table_missing(self):
        db.reservations.drop(self.engine)
        db.events.drop(self.engine)
        with self.assertRaises(Exception):
            db.check_ready(self.engine)


if __name__ == "__main__":
    unittest.main()
