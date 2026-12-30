"""Public, synthetic-only dashboard. Keep the local HTTP server loopback-only."""
import json
import os
from http import HTTPStatus

from .eda import dashboard_profile
from .query import count, QueryError
from .render_build import DB
from .server import HERE, MAX_BODY


def create_app(db, hostname):
    quality = dashboard_profile(db)
    page = (HERE / "dashboard.html").read_text(encoding="utf-8")
    page = page.replace("Local workspace", "Live workspace").replace(
        "This local hackathon prototype", "This research demo").replace("the local API", "the API")
    page = page.replace("</main>", (
        '<p>Adapted from <a href="https://registry.opendata.aws/synthea-coherent-data/">'
        'Synthea Coherent</a> &copy; 2021 The MITRE Corporation, '
        '<a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a>. '
        'Records normalized, pseudonymized and date-shifted.</p></main>'))

    def app(env, start_response):
        def send(status, data, mime="application/json"):
            body = (json.dumps(data) if mime == "application/json" else data).encode()
            start_response(f"{status} {HTTPStatus(status).phrase}", [
                ("Content-Type", mime + "; charset=utf-8"),
                ("Content-Length", str(len(body))),
                ("Cache-Control", "no-store"),
                ("X-Content-Type-Options", "nosniff"),
                ("Content-Security-Policy", "default-src 'self'; style-src 'self' 'unsafe-inline'; "
                 "script-src 'self' 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'"),
            ])
            return [body]

        path, method = env["PATH_INFO"], env["REQUEST_METHOD"]
        if method == "GET":
            if path == "/":
                return send(200, page, "text/html")
            if path == "/api/health":
                return send(200, {"status": "ready"})
            if path == "/api/quality":
                return send(200, quality)
            if path == "/api/research":
                return send(200, quality["research_result"])
        if path != "/api/cohort" or method != "POST":
            return send(404, {"error": "Not found."})
        if env.get("HTTP_ORIGIN") not in (None, "https://" + hostname):
            return send(403, {"error": "Same origin required."})
        if env.get("CONTENT_TYPE", "").split(";")[0].strip().lower() != "application/json":
            return send(415, {"error": "Expected application/json."})
        try:
            size = int(env.get("CONTENT_LENGTH") or 0)
            if not 1 <= size <= MAX_BODY:
                return send(413, {"error": "Invalid request size."})
            query = json.loads(env["wsgi.input"].read(size))
            return send(200, count(db, query))
        except QueryError as exc:
            return send(400, {"error": str(exc)})
        except (ValueError, RecursionError):
            return send(400, {"error": "Invalid JSON request."})

    return app


if __name__ == "__main__":
    from waitress import serve
    serve(create_app(DB, os.environ["RENDER_EXTERNAL_HOSTNAME"]),
          host="0.0.0.0", port=int(os.environ["PORT"]), threads=3,
          max_request_body_size=MAX_BODY + 1, expose_tracebacks=False)
