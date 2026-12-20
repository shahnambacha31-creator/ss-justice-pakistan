"""Unit tests for the local-only SS JUSTICE case validator.

Run: python -m unittest discover -s tests -v
No network, database, user credentials, or real case records required.
"""
import unittest
from backend.server import validate_case

class CaseValidationTests(unittest.TestCase):
    def test_accepts_applicant(self):
        self.assertEqual(validate_case({"role":"applicant","title":" Example ","summary":" Fictional facts "}),
                         {"role":"applicant","title":"Example","summary":"Fictional facts"})

    def test_accepts_respondent(self):
        self.assertEqual(validate_case({"role":"respondent","title":"Example","summary":"Fictional"} )["role"], "respondent")

    def test_rejects_non_object(self):
        for value in (None, [], "text"):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    validate_case(value)

    def test_rejects_invalid_role(self):
        for role in ("judge", "admin", "", None):
            with self.subTest(role=role):
                with self.assertRaises(ValueError):
                    validate_case({"role":role,"title":"Example","summary":"Fictional"})

    def test_rejects_empty_or_whitespace(self):
        for field in ("title", "summary"):
            with self.subTest(field=field):
                data={"role":"applicant","title":"Example","summary":"Fictional"}
                data[field]="   "
                with self.assertRaises(ValueError):
                    validate_case(data)

    def test_rejects_oversized_fields(self):
        for field, length in (("title",121),("summary",1501)):
            with self.subTest(field=field):
                data={"role":"applicant","title":"Example","summary":"Fictional"}
                data[field]="x"*length
                with self.assertRaises(ValueError):
                    validate_case(data)

    def test_rejects_non_string_fields(self):
        for field in ("title","summary"):
            with self.subTest(field=field):
                data={"role":"applicant","title":"Example","summary":"Fictional"}
                data[field]=123
                with self.assertRaises(ValueError):
                    validate_case(data)

if __name__ == "__main__":
    unittest.main()
