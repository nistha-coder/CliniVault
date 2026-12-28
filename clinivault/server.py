"""Local-only HTTP dashboard and typed, count-only research API.

This demo intentionally binds to loopback; it is not an internet-facing
clinical service. SQLite connections are short lived and read-only.
"""
import json
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from .query import count, QueryError, RESEARCH_QUERY
from .eda import dashboard_profile

HERE=Path(__file__).parent
MAX_BODY=4096  # Small structured query; reject unexpectedly large requests.

def make_handler(db):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,fmt,*args):
            # Avoid logging query URLs, client-supplied values or potentially identifying input.
            pass

        def respond(self, status, payload, content_type="application/json"):
            body=json.dumps(payload,ensure_ascii=False).encode("utf-8") if content_type=="application/json" else payload
            self.send_response(status)
            self.send_header("Content-Type",content_type+"; charset=utf-8")
            self.send_header("Content-Length",str(len(body)))
            self.send_header("Cache-Control","no-store")
            self.send_header("X-Content-Type-Options","nosniff")
            self.send_header("X-Frame-Options","DENY")
            self.send_header("Content-Security-Policy","default-src 'self'; style-src 'self' 'unsafe-inline'; script-src 'self' 'unsafe-inline'; connect-src 'self'; frame-ancestors 'none'")
            self.end_headers()
            self.wfile.write(body)

        def allowed_host(self):
            # Reject altered Host headers and browser requests from other origins.
            # A hostile webpage should not be able to use the user's loopback service.
            host=self.headers.get("Host","")
            origin=self.headers.get("Origin")
            return bool(re.fullmatch(r"(?:localhost|127\.0\.0\.1)(?::\d{1,5})?",host) and
                        (origin is None or origin=="http://"+host))

        def do_GET(self):
            if not self.allowed_host():
                return self.respond(403,{"error":"Local origin required."})
            try:
                if self.path=="/":
                    return self.respond(200,(HERE/"dashboard.html").read_bytes(),"text/html")
                if self.path=="/api/research":
                    return self.respond(200,count(db,RESEARCH_QUERY))
                if self.path=="/api/quality":
                    return self.respond(200,dashboard_profile(db))
                if self.path=="/api/health":
                    return self.respond(200,{"status":"ready"})
                return self.respond(404,{"error":"Not found."})
            except Exception:
                return self.respond(500,{"error":"Pipeline database unavailable or query failed."})

        def do_POST(self):
            if not self.allowed_host():
                return self.respond(403,{"error":"Local origin required."})
            if self.path!="/api/cohort":
                return self.respond(404,{"error":"Not found."})
            try:
                if self.headers.get_content_type()!="application/json":
                    return self.respond(415,{"error":"Content-Type must be application/json."})
                length=int(self.headers.get("Content-Length","0"))
                if not 1<=length<=MAX_BODY:
                    return self.respond(413,{"error":"Invalid request size."})
                q=json.loads(self.rfile.read(length))
                result=count(db,q)
                return self.respond(200,result)
            except (ValueError, UnicodeDecodeError) as e:
                return self.respond(400,{"error":str(e) if isinstance(e,QueryError) else "Invalid JSON request."})
            except Exception:
                return self.respond(500,{"error":"Query failed."})
    return Handler

def serve(db, port=8000):
    if not Path(db).is_file():
        raise ValueError("Database not found. Run build first.")
    if not 1024<=port<=65535:
        raise ValueError("Choose a port between 1024 and 65535.")
    with ThreadingHTTPServer(("127.0.0.1",port),make_handler(db)) as server:
        print(f"CliniVault: http://127.0.0.1:{port} (local only)",flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            print("\nStopped.")
