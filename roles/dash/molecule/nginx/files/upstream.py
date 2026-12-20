"""Stand-in for axon-dash that returns the request headers it received."""
import http.server
import json


class Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        body = json.dumps({"page": "axon-dash stub", "headers": dict(self.headers)}).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        # axon-dash sends this header too.
        self.send_header("Strict-Transport-Security", "max-age=63072000; includeSubDomains")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


http.server.ThreadingHTTPServer(("127.0.0.1", 3000), Handler).serve_forever()
