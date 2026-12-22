"""Compare a preselected two-slot cap to four unbounded clients on the same host."""
import json
import os
from pathlib import Path
import threading
from http.server import ThreadingHTTPServer
from study import handler, MODEL, PROMPT, LIMIT, load_model
from bench import remote, run

if __name__ == "__main__":
    os.environ["MODEL_REVISION"]="12fd25f77366fa6b3b4b768ec3050bf629380bac"
    tokenizer, model, system = load_model()
    trials = []
    with ThreadingHTTPServer(("127.0.0.1", 0), handler(tokenizer, model)) as server:
        threading.Thread(target=server.serve_forever, daemon=True).start()

        def generate():
            return remote(server.server_port, MODEL, PROMPT, LIMIT)

        for n, order in enumerate([[None,2],[2,None],[2,None],[None,2]],1):
            for cap in order:
                result = run(generate, 4, 24, cap)
                print(n,cap,result["tokens_per_second"],result["p95_total_ms"],flush=True)
                trials.append(dict(backend="chat-sse",unit="reported completion tokens",
                                   environment=system,trial=n,
                                   config=dict(model=MODEL,prompt=PROMPT,limit=LIMIT,
                                               requests=24,parallel=[4],max_in_flight=cap),
                                   runs={"4":result}))
        server.shutdown()
    Path("measurement.json").write_text(json.dumps(trials,indent=2)+"\n")
