import unittest

from app.security import generate_csrf_token, is_token_valid, verify_csrf

SECRET = "s" * 40


class CsrfTests(unittest.TestCase):
    def test_roundtrip(self):
        t = generate_csrf_token(SECRET, now=1000)
        self.assertTrue(verify_csrf(SECRET, t, t, 3600, now=1100))

    def test_missing_values(self):
        t = generate_csrf_token(SECRET, now=1000)
        self.assertFalse(verify_csrf(SECRET, None, t, 3600, now=1001))
        self.assertFalse(verify_csrf(SECRET, t, None, 3600, now=1001))
        self.assertFalse(verify_csrf(SECRET, "", "", 3600, now=1001))

    def test_cookie_form_mismatch(self):
        a = generate_csrf_token(SECRET, now=1000)
        b = generate_csrf_token(SECRET, now=1000)
        self.assertFalse(verify_csrf(SECRET, a, b, 3600, now=1001))

    def test_wrong_secret_rejected(self):
        t = generate_csrf_token(SECRET, now=1000)
        self.assertFalse(verify_csrf("o" * 40, t, t, 3600, now=1001))

    def test_forged_token_rejected(self):
        forged = "abc.1000." + "0" * 64
        self.assertFalse(verify_csrf(SECRET, forged, forged, 3600, now=1001))
        self.assertFalse(is_token_valid(SECRET, "not-a-token", 3600, now=1001))
        self.assertFalse(is_token_valid(SECRET, "\u00e9.1.\u00e9", 3600, now=2))

    def test_expired_and_future(self):
        t = generate_csrf_token(SECRET, now=1000)
        self.assertFalse(verify_csrf(SECRET, t, t, 60, now=1061))
        self.assertFalse(verify_csrf(SECRET, t, t, 60, now=900))


if __name__ == "__main__":
    unittest.main()
