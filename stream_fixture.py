"""Only used by the isolated browser test. No model weights or network dependencies."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json

class Handler(BaseHTTPRequestHandler):
    def do_POST(self):
        req = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if self.path != "/v1/chat/completions" or req["model"] != "protocol-test":
            return self.send_error(400)
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.end_headers()
        self.wfile.write(b'data: {"choices":[{"delta":{"content":"test"}}]}\n\n')
        self.wfile.write(b'data: {"choices":[],"usage":{"completion_tokens":3}}\n\n')
        self.wfile.write(b'data: [DONE]\n\n')

if __name__ == "__main__":
    with ThreadingHTTPServer(("127.0.0.1",8963), Handler) as server:
        server.serve_forever()
