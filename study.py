"""CPU loopback experiment. Run separately from the FastAPI app."""
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from bench import remote, run
from model_setup import MODEL, load_model, publish, torch

PROMPT = "Write a short paragraph about a rainy day at the library."
LIMIT = 16
REQUESTS = 12


def handler(tok, model):
    class Local(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def event(self, obj):
            self.wfile.write(("data: " + json.dumps(obj) + "\n\n").encode())
            self.wfile.flush()

        @torch.inference_mode()
        def do_POST(self):
            size = int(self.headers.get("Content-Length", 0))
            if self.path != "/v1/chat/completions" or not 0 < size <= 4096:
                return self.send_error(400)
            data = json.loads(self.rfile.read(size))
            if data["model"] != MODEL or data["messages"] != [{"role":"user","content":PROMPT}]:
                return self.send_error(400)
            ids = tok.apply_chat_template(data["messages"], add_generation_prompt=True,
                                          return_tensors="pt")
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.end_headers()
            past, count = None, 0
            for _ in range(LIMIT):
                out = model(input_ids=ids, past_key_values=past, use_cache=True)
                past = out.past_key_values
                ids = out.logits[:, -1].argmax(-1, keepdim=True)
                count += 1
                if ids.item() == tok.eos_token_id:
                    break
                self.event({"choices":[{"delta":{"content":tok.decode(ids[0])}}]})
            self.event({"choices":[], "usage":{"completion_tokens":count}})
            self.wfile.write(b"data: [DONE]\n\n")
    return Local


if __name__ == "__main__":
    tokenizer, network, system = load_model()
    with ThreadingHTTPServer(("127.0.0.1", 0), handler(tokenizer, network)) as server:
        threading.Thread(target=server.serve_forever, daemon=True).start()

        def generate():
            return remote(server.server_port, MODEL, PROMPT, LIMIT)

        for trial, order in enumerate(([1, 2, 4], [2, 4, 1], [4, 1, 2]), 1):
            results = {p:run(generate, p, REQUESTS) for p in order}
            publish(f"measured-{trial}.json", dict(
                backend="chat-sse", unit="reported completion tokens", environment=system,
                config=dict(model=MODEL, prompt=PROMPT, limit=LIMIT, requests=REQUESTS,
                            parallel=order), runs=results))
        server.shutdown()
