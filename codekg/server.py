import json
import threading
import socket
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from .view import render


def viewer_server(graph, port, prepare):
    page = render(graph, live=True).encode("utf-8")
    query_lock = threading.Lock()

    class Handler(BaseHTTPRequestHandler):
        def reply(self, status, content_type, body):
            try:
                self.send_response(status)
                self.send_header("Content-Type", content_type)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
            except Exception:
                pass

        def do_GET(self):
            if self.path == "/":
                self.reply(200, "text/html; charset=utf-8", page)
            else:
                self.send_error(404)

        def do_POST(self):
            if self.path == "/api/cancel":
                # Cancel any ongoing query execution
                query_lock.acquire(blocking=False)
                query_lock.release()
                self.reply(200, "application/json", b'{"status":"cancelled"}')
                return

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

                if not query_lock.acquire(blocking=False):
                    self.reply(409, "application/json", json.dumps({"error": "Kueri lain sedang berjalan."}).encode())
                    return

                result_container = []
                error_container = []

                def run_query():
                    try:
                        res = graph.query(prepare(query))
                        body = res.serialize(format="json")
                        result_container.append(body)
                    except Exception as exc:
                        error_container.append(exc)
                    finally:
                        try:
                            query_lock.release()
                        except Exception:
                            pass

                t = threading.Thread(target=run_query)
                t.start()

                # Monitor connection / client abort
                self.connection.settimeout(0.2)
                while t.is_alive():
                    t.join(0.2)
                    try:
                        # Test if client disconnected
                        data = self.connection.recv(1, socket.MSG_PEEK)
                        if not data:
                            break
                    except socket.timeout:
                        continue
                    except Exception:
                        break

                if error_container:
                    raise error_container[0]
                if not result_container:
                    raise ValueError("Kueri dibatalkan.")
                body = result_container[0]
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
