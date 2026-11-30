"""BiSheng review inbox backed by a simulated OA API."""

import json
import os
import threading
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlencode, urlsplit
from urllib.request import ProxyHandler, build_opener

from mock_oa import start_mock_oa


ROOT = Path(__file__).resolve().parent
BASE_PATH = os.getenv("BISHENG_APP_BASE_PATH", "").rstrip("/")
PORT = int(os.getenv("PORT") or os.getenv("BISHENG_APP_PORT") or 8080)
IS_DEV = os.getenv("BISHENG_APP_VERSION") == "dev"
ASSETS = {
    "/review.css": ("review.css", "text/css"),
    "/review.js": ("review.js", "application/javascript"),
}


def serve(oa_url):
    page = (ROOT / "index.html").read_text(encoding="utf-8")
    page = page.replace("{{base_path}}", escape(BASE_PATH, quote=True)).encode("utf-8")

    class InboxHandler(BaseHTTPRequestHandler):
        def send_content(self, status, body, mime):
            self.send_response(status)
            self.send_header("Content-Type", f"{mime}; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header(
                "Content-Security-Policy",
                "default-src 'self'; object-src 'none'; base-uri 'none'",
            )
            self.end_headers()
            self.wfile.write(body)

        def send_json(self, status, data):
            self.send_content(status, json.dumps(data, ensure_ascii=False).encode(), "application/json")

        def send_inbox(self):
            viewer_id = self.headers.get("X-BiSheng-User-Id")
            tenant_id = self.headers.get("X-BiSheng-Tenant-Id")
            viewer_kind = self.headers.get("X-BiSheng-Subject-Kind")
            if not viewer_id or not tenant_id or viewer_kind not in {"human", "service_account"}:
                self.send_json(401, {"message": "请从毕昇应用入口打开，以读取你的待阅事项。"})
                return
            if viewer_kind == "service_account" and not IS_DEV:
                self.send_json(403, {"message": "请使用毕昇用户账号查看待阅事项。"})
                return

            # The CLI's local proxy uses the login service account. Preview the
            # demo recipient's fixture only in BiSheng's local dev mode.
            demo = IS_DEV and viewer_kind == "service_account"
            query = urlencode({
                "assignee_id": "1" if demo else viewer_id,
                "tenant_id": "1" if demo else tenant_id,
            })
            try:
                opener = build_opener(ProxyHandler({}))
                with opener.open(f"{oa_url}?{query}", timeout=3) as response:
                    items = json.load(response)["items"]
            except (OSError, ValueError, KeyError):
                self.send_json(502, {"message": "模拟 OA 暂时无法响应，请稍后刷新。"})
                return

            name = unquote(self.headers.get("X-BiSheng-User-Name", "")) or "当前用户"
            self.send_json(200, {"viewer": name, "demo": demo, "items": items})

        def do_GET(self):
            path = urlsplit(self.path).path
            if path == "/":
                self.send_content(200, page, "text/html")
            elif path in ASSETS:
                filename, mime = ASSETS[path]
                self.send_content(200, (ROOT / filename).read_bytes(), mime)
            elif path == "/api/reviews":
                self.send_inbox()
            else:
                self.send_json(404, {"message": "找不到此页面。"})

    with ThreadingHTTPServer(("0.0.0.0", PORT), InboxHandler) as web:
        web.serve_forever()


if __name__ == "__main__":
    with start_mock_oa() as oa:
        threading.Thread(target=oa.serve_forever, daemon=True).start()
        try:
            serve(f"http://127.0.0.1:{oa.server_port}/oa/v1/reviews/pending")
        finally:
            oa.shutdown()
