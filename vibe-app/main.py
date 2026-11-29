"""Serve the read-only dashboard with the BISHENG app bundle runtime contract."""

import argparse
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import ProxyHandler, build_opener


ROOT = Path(__file__).resolve().parent
ASSETS = {"/view.css": "text/css", "/view.js": "application/javascript"}


def serve(host, port, source, base_path):
    target = urlsplit(source)
    if target.scheme not in {"http", "https"} or not target.hostname or target.username or target.password:
        raise ValueError("REPORTS_DATA_URL must be an HTTP(S) URL without embedded credentials")
    opener = build_opener(ProxyHandler({})) if target.hostname in {"127.0.0.1", "::1", "localhost"} else build_opener()
    page = (ROOT / "index.html").read_text().replace("{{base_path}}", escape(base_path, quote=True)).encode()

    class Handler(BaseHTTPRequestHandler):
        def deliver(self, code, body, mime):
            self.send_response(code)
            self.send_header("Content-Type", f"{mime}; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(body)

        def send_json(self, code, data):
            self.deliver(code, json.dumps(data, ensure_ascii=False).encode(), "application/json")

        def do_GET(self):
            route = urlsplit(self.path).path
            if base_path and (route == base_path or route.startswith(base_path + "/")):
                route = route[len(base_path):] or "/"
            if route == "/":
                self.deliver(200, page, "text/html")
            elif route in ASSETS:
                self.deliver(200, (ROOT / route.lstrip("/")).read_bytes(), ASSETS[route])
            elif route == "/healthz":
                self.send_json(200, {"status": "ok"})
            elif route in ("/download/RPT-HN-20261116-F.docx", "/download/RPT-HN-20261116-P.docx"):
                from urllib.error import HTTPError
                from urllib.parse import urljoin
                try:
                    with opener.open(urljoin(source, "/reports/" + route.split("/")[-1]), timeout=5) as response:
                        data = response.read()
                    self.send_response(200)
                    self.send_header("Content-Type", "application/vnd.openxmlformats-officedocument.wordprocessingml.document")
                    self.send_header("Content-Disposition", "attachment; filename=" + route.split("/")[-1])
                    self.send_header("Content-Length", str(len(data)))
                    self.end_headers()
                    self.wfile.write(data)
                except HTTPError as error:
                    self.send_json(404 if error.code == 404 else 502, {"message": "报告暂不可下载"})
                except OSError:
                    self.send_json(502, {"message": "报告源暂不可用"})
            elif route == "/api/dashboard":
                try:
                    with opener.open(source, timeout=5) as response:
                        snapshot = json.load(response)
                    if not isinstance(snapshot, dict) or not isinstance(snapshot.get("cases"), list):
                        raise ValueError("invalid returns dashboard payload")
                except (OSError, ValueError):
                    self.send_json(502, {"message": "报告阅知数据暂不可用，请稍后刷新。"})
                    return
                self.send_json(200, snapshot)
            else:
                self.send_error(404)

    ThreadingHTTPServer((host, port), Handler).serve_forever()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument("--port", type=int, default=int(os.getenv("PORT") or os.getenv("BISHENG_APP_PORT") or 8080))
    parser.add_argument(
        "--reports-data-url",
        default=os.getenv("REPORTS_DATA_URL", "http://127.0.0.1:18781/dashboard"),
        help="看板数据源地址，可通过 REPORTS_DATA_URL 设置",
    )
    options = parser.parse_args()
    serve(
        options.host,
        options.port,
        options.reports_data_url,
        os.getenv("BISHENG_APP_BASE_PATH", "").rstrip("/"),
    )
