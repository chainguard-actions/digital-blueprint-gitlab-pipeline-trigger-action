#!/usr/bin/env python3
"""Minimal mock of the GitLab v4 API endpoints used by the action.

Usage: mock_gitlab.py PORT MODE
MODE: success | failed | notfound
All requests are appended (as JSON lines) to /tmp/mock-gitlab-requests.log
"""
import io
import json
import sys
import zipfile
from http.server import BaseHTTPRequestHandler, HTTPServer

PORT = int(sys.argv[1])
MODE = sys.argv[2] if len(sys.argv) > 2 else "success"
LOG = "/tmp/mock-gitlab-requests.log"
PIPELINE_ID = 123


def make_zip():
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("result.txt", "artifact-content-42\n")
    return buf.getvalue()


class Handler(BaseHTTPRequestHandler):
    def log_request_entry(self, body):
        with open(LOG, "a") as f:
            f.write(json.dumps({
                "method": self.command,
                "path": self.path,
                "private_token": self.headers.get("PRIVATE-TOKEN"),
                "body": body,
            }) + "\n")

    def send(self, code, payload, ctype="application/json"):
        if isinstance(payload, (dict, list)):
            data = json.dumps(payload).encode()
        elif isinstance(payload, str):
            data = payload.encode()
        else:
            data = payload
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def web_url(self):
        return "http://127.0.0.1:%d/group/project/-/pipelines/%d" % (PORT, PIPELINE_ID)

    def do_POST(self):
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length).decode() if length else ""
        self.log_request_entry(raw)
        if self.path.endswith("/trigger/pipeline"):
            if MODE == "notfound":
                return self.send(404, {"message": "404 Not Found"})
            return self.send(201, {"id": PIPELINE_ID, "status": "pending", "web_url": self.web_url()})
        self.send(404, {"message": "unknown"})

    def do_GET(self):
        self.log_request_entry("")
        p = self.path
        if p == "/health":
            return self.send(200, {"ok": True})
        if p.endswith("/pipelines/%d" % PIPELINE_ID):
            status = "failed" if MODE == "failed" else "success"
            return self.send(200, {"id": PIPELINE_ID, "status": status, "web_url": self.web_url()})
        if p.endswith("/pipelines/%d/jobs" % PIPELINE_ID):
            return self.send(200, [
                {"id": 1001, "name": "build job", "artifacts_file": {"filename": "artifacts.zip"}},
                {"id": 1002, "name": "test"},
            ])
        if p.endswith("/jobs/1001/artifacts"):
            return self.send(200, make_zip(), "application/octet-stream")
        if p.endswith("/trace"):
            return self.send(200, "log output for %s\n" % p, "text/plain")
        self.send(404, {"message": "unknown"})

    def log_message(self, fmt, *args):
        sys.stderr.write("mock-gitlab: " + (fmt % args) + "\n")


if __name__ == "__main__":
    HTTPServer(("127.0.0.1", PORT), Handler).serve_forever()
