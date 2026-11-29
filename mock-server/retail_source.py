"""Fixed two-week aggregates for the retail Chat workflow."""

import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from retail_metrics import main as calculate_metrics


PORT = 18770
ROUTE = "/retail/aggregate"


def create_server(host, port):
    class Handler(BaseHTTPRequestHandler):
        def reply(self, body):
            encoded = body.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Content-Length", str(len(encoded)))
            self.end_headers()
            self.wfile.write(encoded)

        def do_GET(self):
            if self.path == "/health":
                self.reply("ok")
            else:
                self.send_error(404)

        def do_POST(self):
            if self.path != ROUTE:
                self.send_error(404)
                return
            try:
                size = int(self.headers.get("Content-Length") or 0)
                if not 0 < size <= 8192:
                    raise ValueError
                self.connection.settimeout(5)
                payload = json.loads(self.rfile.read(size))
                question = payload["question"]
                if not isinstance(question, str) or not 0 < len(question) <= 1000:
                    raise ValueError
            except (KeyError, TypeError, ValueError, TimeoutError):
                self.send_error(400)
                return
            result = calculate_metrics(question)
            self.reply(
                f"{result['summary']}\n\n供本地材料接力的指标 JSON\n\n"
                f"```json\n{result['metrics_json']}\n```"
            )

    return ThreadingHTTPServer((host, port), Handler)
