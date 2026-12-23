"""A stub AxonOps version service for molecule tests.

It answers every GET with the same JSON body on each port given, and writes each
request to a log file as one JSON object per line. A port given as PORT:slow
waits 10 seconds before it answers. The stub exits by itself after 30 minutes,
so a scenario that never runs its cleanup does not leave it behind.

usage: version_stub.py LOG PIDFILE BODY PORT[:slow] [PORT[:slow] ...]
"""
import json
import os
import socketserver
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer

LOCK = threading.Lock()
LIFETIME = 1800


class Server(socketserver.ThreadingMixIn, HTTPServer):
    daemon_threads = True
    allow_reuse_address = True


def handler(log, body, slow):
    class Handler(BaseHTTPRequestHandler):
        def _answer(self):
            length = int(self.headers.get("Content-Length") or 0)
            entry = {
                "port": self.server.server_port,
                "method": self.command,
                "path": self.path,
                "headers": dict(self.headers),
                "body": self.rfile.read(length).decode("utf-8", "replace") if length else "",
            }
            with LOCK, open(log, "a") as out:
                out.write(json.dumps(entry) + "\n")
            if slow:
                time.sleep(10)
            answer = body.encode()
            try:
                self.send_response(200)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(answer)))
                self.end_headers()
                self.wfile.write(answer)
            except OSError:
                pass

        do_GET = do_POST = do_PUT = do_DELETE = do_HEAD = _answer

        def log_message(self, *args):
            pass

    return Handler


def main():
    log, pidfile, body = sys.argv[1:4]
    servers = []
    for spec in sys.argv[4:]:
        port, _, mode = spec.partition(":")
        server = Server(("127.0.0.1", int(port)), handler(log, body, mode == "slow"))
        servers.append(server)
        threading.Thread(target=server.serve_forever, daemon=True).start()
    lifetime = threading.Timer(LIFETIME, os._exit, args=(0,))
    lifetime.daemon = True
    lifetime.start()
    open(log, "a").close()
    with open(pidfile, "w") as out:
        out.write(str(os.getpid()))
    while True:
        time.sleep(60)


if __name__ == "__main__":
    main()
