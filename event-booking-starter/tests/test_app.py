"""End-to-end tests through Flask's test client (needs Flask installed).

They use a temporary SQLite file, not PostgreSQL.
"""

import os
import re
import tempfile
import unittest

try:
    import flask  # noqa: F401
    HAVE_FLASK = True
except ImportError:
    HAVE_FLASK = False

KEY = "k" * 40


@unittest.skipUnless(HAVE_FLASK, "Flask is not installed")
class AppTests(unittest.TestCase):
    def setUp(self):
        from app import create_app, db

        self._tmp = tempfile.TemporaryDirectory()
        self.url = "sqlite:///" + os.path.join(self._tmp.name, "app.sqlite3")
        self.app = create_app({"DATABASE_URL": self.url, "SECRET_KEY": KEY})
        engine = self.app.extensions["db_engine"]
        db.init_db(engine)
        db.seed_db(engine)
        self.client = self.app.test_client()

    def tearDown(self):
        self.app.extensions["db_engine"].dispose()
        self._tmp.cleanup()

    def _token(self, slug):
        html = self.client.get(f"/events/{slug}").get_data(as_text=True)
        return re.search(r'name="csrf_token" value="([^"]+)"', html).group(1)

    def test_list_shows_seeded_events_and_capacity(self):
        html = self.client.get("/").get_data(as_text=True)
        self.assertIn("City Food &amp; Wine Festival", html)
        self.assertIn("40 of 40 tickets left", html)

    def test_unknown_event_404(self):
        self.assertEqual(self.client.get("/events/nope").status_code, 404)
        self.assertEqual(self.client.get("/reservations/EVT-0000000000").status_code, 404)
        self.assertEqual(self.client.get("/reservations/not-a-code").status_code, 404)

    def test_full_booking_flow(self):
        slug = "seasonal-supper-club"
        token = self._token(slug)
        r = self.client.post(f"/events/{slug}/reserve", data={"csrf_token": token, "quantity": "2", "alias": "Sky"})
        self.assertEqual(r.status_code, 303)
        page = self.client.get(r.headers["Location"])
        self.assertEqual(page.status_code, 200)
        html = page.get_data(as_text=True)
        self.assertIn("Reservation confirmed", html)
        self.assertIn("Sky", html)
        self.assertIn("6 of 8 tickets left", self.client.get("/").get_data(as_text=True))

    def test_overbooking_returns_409(self):
        slug = "seasonal-supper-club"
        token = self._token(slug)
        self.assertEqual(self.client.post(f"/events/{slug}/reserve", data={"csrf_token": token, "quantity": "5"}).status_code, 303)
        r = self.client.post(f"/events/{slug}/reserve", data={"csrf_token": token, "quantity": "4"})
        self.assertEqual(r.status_code, 409)
        self.assertIn("Only 3 ticket(s) left", r.get_data(as_text=True))

    def test_missing_or_bad_csrf_is_403(self):
        slug = "city-food-wine-festival"
        self.assertEqual(self.client.post(f"/events/{slug}/reserve", data={"quantity": "1"}).status_code, 403)
        self._token(slug)
        r = self.client.post(f"/events/{slug}/reserve", data={"csrf_token": "forged", "quantity": "1"})
        self.assertEqual(r.status_code, 403)
        self.assertIn("40 of 40", self.client.get("/").get_data(as_text=True))

    def test_validation_errors_are_400(self):
        slug = "city-food-wine-festival"
        token = self._token(slug)
        for data in ({"quantity": "0"}, {"quantity": "abc"}, {"quantity": "1", "alias": "a@b.com"}):
            data["csrf_token"] = token
            self.assertEqual(self.client.post(f"/events/{slug}/reserve", data=data).status_code, 400)

    def test_request_logs_use_route_pattern_not_reservation_url(self):
        slug = "seasonal-supper-club"
        token = self._token(slug)
        r = self.client.post(f"/events/{slug}/reserve", data={"csrf_token": token, "quantity": "1"})
        code_path = r.headers["Location"]
        code = code_path.rsplit("/", 1)[1]
        with self.assertLogs("app", level="INFO") as cm:
            self.client.get(code_path)
        text = " ".join(str(rec.__dict__) for rec in cm.records)
        self.assertNotIn(code, text)
        self.assertIn("/reservations/<code>", text)

    def test_uncaught_error_log_hides_path_code_and_exception_message(self):
        from unittest import mock

        from app import db
        from app.logging_config import JsonFormatter

        slug = "seasonal-supper-club"
        token = self._token(slug)
        r = self.client.post(f"/events/{slug}/reserve", data={"csrf_token": token, "quantity": "1"})
        path = r.headers["Location"]
        code = path.rsplit("/", 1)[1]
        boom = RuntimeError("secret-detail postgresql://user:pw@db.internal/x")
        with mock.patch.object(db, "get_reservation", side_effect=boom):
            with self.assertLogs("app", level="DEBUG") as cm:
                resp = self.client.get(path)
        self.assertEqual(resp.status_code, 500)
        out = "\n".join(JsonFormatter().format(rec) for rec in cm.records)
        self.assertIn("unhandled_exception", out)
        self.assertIn("RuntimeError", out)
        for forbidden in (code, path, "secret-detail", "db.internal", "Traceback"):
            self.assertNotIn(forbidden, out)
        self.assertNotIn(code, resp.get_data(as_text=True))

    def test_readyz_503_when_reservations_table_missing(self):
        from app import db

        db.reservations.drop(self.app.extensions["db_engine"])
        self.assertEqual(self.client.get("/readyz").status_code, 503)
        self.assertEqual(self.client.get("/healthz").status_code, 200)

    def test_health_endpoints(self):
        self.assertEqual(self.client.get("/healthz").status_code, 200)
        r = self.client.get("/readyz")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.get_json()["database"], "up")

    def test_readyz_503_but_healthz_200_when_db_not_initialised(self):
        from app import create_app

        other = create_app({"DATABASE_URL": "sqlite:///" + os.path.join(self._tmp.name, "empty.sqlite3"), "SECRET_KEY": KEY})
        try:
            c = other.test_client()
            self.assertEqual(c.get("/healthz").status_code, 200)
            self.assertEqual(c.get("/readyz").status_code, 503)
            self.assertEqual(c.get("/").status_code, 503)
        finally:
            other.extensions["db_engine"].dispose()

    def test_placeholder_secret_refuses_to_start(self):
        from app.config import ConfigError, load_config

        with self.assertRaises(ConfigError):
            load_config({"DATABASE_URL": "sqlite://", "SECRET_KEY": "CHANGE_ME_" + "x" * 40})


if __name__ == "__main__":
    unittest.main()
