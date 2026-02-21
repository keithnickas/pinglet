from http.server import BaseHTTPRequestHandler, HTTPServer
import json
from urllib.parse import urlparse, parse_qs
from app import db

HOST = "127.0.0.1"
PORT = 8765

class Handler(BaseHTTPRequestHandler):
    def _send_json(self, obj, code=200):
        data = json.dumps(obj, default=str)
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data.encode())

    def do_GET(self):
        p = urlparse(self.path)
        if p.path == "/retry_events":
            qs = parse_qs(p.query)
            limit = int(qs.get("limit", [20])[0])
            con = db._con()
            try:
                rows = con.execute(
                    "SELECT id, job_id, event_ts, op, message, context_json, substr(stack,1,1000) as stack FROM retry_events ORDER BY event_ts DESC LIMIT ?",
                    (limit,),
                ).fetchall()
                out = [dict(r) for r in rows]
            finally:
                con.close()
            self._send_json({"retry_events": out})
            return

        if p.path == "/retry_top":
            qs = parse_qs(p.query)
            limit = int(qs.get("limit", [20])[0])
            con = db._con()
            try:
                rows = con.execute(
                    "SELECT id, url, retry_count FROM jobs WHERE retry_count IS NOT NULL AND retry_count>0 ORDER BY retry_count DESC LIMIT ?",
                    (limit,),
                ).fetchall()
                out = [dict(r) for r in rows]
            finally:
                con.close()
            self._send_json({"retry_top": out})
            return

        # default
        self._send_json({"ok": True, "paths": ["/retry_events", "/retry_top"]})


if __name__ == '__main__':
    print(f"Starting retry endpoint at http://{HOST}:{PORT}")
    server = HTTPServer((HOST, PORT), Handler)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        server.server_close()
        print("stopped")
