import unittest

from app.validation import validate_reservation


class ValidationTests(unittest.TestCase):
    def test_valid_with_alias(self):
        c, e = validate_reservation({"quantity": "2", "alias": " O'Connor "}, 5)
        self.assertEqual(e, {})
        self.assertEqual(c, {"quantity": 2, "alias": "O'Connor"})

    def test_alias_optional(self):
        for form in (
            {"quantity": "1", "alias": ""},
            {"quantity": "1", "alias": "   "},
            {"quantity": "1"},
        ):
            with self.subTest(form=form):
                c, e = validate_reservation(form, 5)
                self.assertEqual(e, {})
                self.assertIsNone(c["alias"])

    def test_bad_quantities(self):
        for bad in ["", "0", "-1", "6", "abc", "1.5", "1e2", " ", "\u0663", "9999"]:
            c, e = validate_reservation({"quantity": bad}, 5)
            self.assertIn("quantity", e, bad)
            self.assertNotIn("quantity", c)

    def test_missing_quantity(self):
        _, e = validate_reservation({}, 5)
        self.assertIn("quantity", e)

    def test_bad_alias(self):
        for bad in ["a@b.com", "<script>", "x" * 31, "semi;colon", "emoji\U0001F600", "_underscore"]:
            _, e = validate_reservation({"quantity": "1", "alias": bad}, 5)
            self.assertIn("alias", e, bad)


if __name__ == "__main__":
    unittest.main()
