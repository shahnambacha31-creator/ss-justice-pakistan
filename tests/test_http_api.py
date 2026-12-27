"""HTTP handler contract tests using in-memory streams; no network or real records."""
import io
import json
import unittest
from backend.server import Handler, MAX_BODY


class HTTPContractTests(unittest.TestCase):
    def request(self, method, path, body=b"", content_type="application/json", length=None):
        request = (f"{method} {path} HTTP/1.0\r\n"
                   f"Content-Type: {content_type}\r\n"
                   f"Content-Length: {len(body) if length is None else length}\r\n\r\n").encode() + body
        output = io.BytesIO()

        class InMemoryHandler(Handler):
            def setup(self):
                self.rfile = io.BytesIO(request)
                self.wfile = output

            def finish(self):
                pass

            def log_message(self, *args):
                pass

        InMemoryHandler(None, ("127.0.0.1", 0), None)
        headers, payload = output.getvalue().split(b"\r\n\r\n", 1)
        return int(headers.split()[1]), headers.lower(), json.loads(payload)

    def test_health(self):
        status, headers, data = self.request("GET", "/health")
        self.assertEqual(status, 200)
        self.assertEqual(data["storage"], "disabled")
        self.assertIn(b"cache-control: no-store", headers)
        self.assertIn(b"x-content-type-options: nosniff", headers)

    def test_valid_case_not_saved(self):
        status, _, data = self.request("POST", "/cases/validate",
            b'{"role":"applicant","title":"Synthetic example","summary":"Fictional facts"}')
        self.assertEqual(status, 200)
        self.assertTrue(data["valid"])
        self.assertFalse(data["saved"])
        self.assertNotIn("Synthetic example", json.dumps(data))

    def test_invalid_json(self):
        self.assertEqual(self.request("POST", "/cases/validate", b"{")[0], 400)

    def test_wrong_media_type(self):
        self.assertEqual(self.request("POST", "/cases/validate", b"{}", "text/plain")[0], 415)

    def test_oversized_body(self):
        self.assertEqual(self.request("POST", "/cases/validate", length=MAX_BODY+1)[0], 413)

    def test_unknown_route(self):
        for method in ("GET", "POST"):
            with self.subTest(method=method):
                self.assertEqual(self.request(method, "/unknown")[0], 404)
