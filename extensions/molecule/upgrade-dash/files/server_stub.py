"""Stand-in for axon-server on 127.0.0.1:8080: axon-dash starts to listen only once it reaches
axon-server. Answers every request with an empty JSON object and logs the paths."""
import http.server


class Handler(http.server.BaseHTTPRequestHandler):
    def answer(self):
        body = b"{}"
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    do_GET = do_POST = do_HEAD = answer

    def log_message(self, fmt, *args):
        with open("/var/log/server-stub.log", "a") as log:
            log.write(f"{self.command} {self.path}\n")


http.server.ThreadingHTTPServer(("127.0.0.1", 8080), Handler).serve_forever()
