"""SS JUSTICE local-only case API prototype.

Development only. No public deployment, authentication, or real client data.
Run: python -m unittest discover -s tests
Run local server: python -m backend.server
"""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse
import json
import os

HOST = "127.0.0.1"
PORT = 8765
MAX_BODY = 16_384

def validate_case(data):
    if not isinstance(data, dict):
        raise ValueError("Expected JSON object")
    if data.get("role") not in ("applicant", "respondent"):
        raise ValueError("role must be applicant or respondent")
    title = data.get("title")
    summary = data.get("summary")
    if not isinstance(title, str) or not 1 <= len(title.strip()) <= 120:
        raise ValueError("title must be 1-120 characters")
    if not isinstance(summary, str) or not 1 <= len(summary.strip()) <= 1500:
        raise ValueError("summary must be 1-1500 characters")
    return {"role": data["role"], "title": title.strip(), "summary": summary.strip()}

class Handler(BaseHTTPRequestHandler):
    def send_json(self, status, body):
        payload = json.dumps(body).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def do_GET(self):
        if urlparse(self.path).path == "/health":
            self.send_json(200, {"status": "ok", "service": "ss-justice-local-prototype", "storage": "disabled"})
        else:
            self.send_json(404, {"error": "not_found"})

    def do_POST(self):
        if urlparse(self.path).path != "/cases/validate":
            return self.send_json(404, {"error": "not_found"})
        try:
            length = int(self.headers.get("Content-Length", "-1"))
            if not 0 <= length <= MAX_BODY:
                return self.send_json(413, {"error": "invalid_body_size"})
            if self.headers.get("Content-Type", "").split(";")[0].strip().lower() != "application/json":
                return self.send_json(415, {"error": "json_required"})
            data = json.loads(self.rfile.read(length))
            validated = validate_case(data)
        except (ValueError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            return self.send_json(400, {"error": "invalid_case", "detail": str(exc)})
        # No user input is persisted, logged, or echoed in the response.
        self.send_json(200, {"valid": True, "saved": False, "notice": "Validation only. Authentication and persistence are not implemented."})

if __name__ == "__main__":
    # Never bind to public interfaces until auth, authorization, TLS, CSRF and security review.
    if os.environ.get("SSJ_ALLOW_PUBLIC_BIND"):
        raise SystemExit("Public binding is disabled in this prototype")
    print(f"Local prototype at http://{HOST}:{PORT}")
    ThreadingHTTPServer((HOST, PORT), Handler).serve_forever()
