import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Lock

from .view import render


def viewer_server(graph, port, prepare):
    page = render(graph, live=True).encode("utf-8")
    query_lock = Lock()

    class Handler(BaseHTTPRequestHandler):
        def reply(self, status, content_type, body):
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if self.path == "/":
                self.reply(200, "text/html; charset=utf-8", page)
            else:
                self.send_error(404)

        def do_POST(self):
            if self.path != "/api/query":
                self.send_error(404)
                return
            if self.headers.get_content_type() != "application/sparql-query":
                self.send_error(415)
                return
            try:
                size = int(self.headers.get("Content-Length", "0"))
                if size <= 0:
                    raise ValueError("Kueri kosong.")
                query = self.rfile.read(size).decode("utf-8")
                with query_lock:
                    result = graph.query(prepare(query))
                    body = result.serialize(format="json")
            except Exception as exc:
                self.reply(400, "application/json", json.dumps({"error": str(exc)}).encode())
                return
            self.reply(200, "application/sparql-results+json", body)

    return ThreadingHTTPServer(("127.0.0.1", port), Handler)


def serve(graph, port, prepare):
    with viewer_server(graph, port, prepare) as server:
        print(f"CodeKG: http://127.0.0.1:{server.server_port}/", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
