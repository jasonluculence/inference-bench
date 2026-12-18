# Inference Bench

Compare client-observed streaming latency and throughput at multiple concurrency levels. The React report explorer lets you inspect individual requests behind the percentiles. The FastAPI comparison endpoint recalculates metrics from raw samples and rejects inconsistent timing, mismatched workloads and mixed units.

**Try it.** Select **4×**, switch to throughput, then use **Compare run** with `example.json`. The same file should show zero change. Modify the output limit in a copy and repeat. The comparison should be rejected.

The bundled data uses a character predictor for testing the measurement pipeline. To evaluate a real endpoint, run the CLI below twice with matched prompts, request counts, concurrency levels and output limits. Redirect each JSON result to a separate UTF-8 file, then load them as baseline and candidate. Each upload must be under 1.8 MB, with both together under 2 MB. The web app analyzes reports in memory. It never starts model requests from uploaded input. Exported analysis is a derived summary with samples, not another CLI input.

Review differences in hardware, caching and model configuration separately. The comparisons are descriptive. No statistical significance or performance advantage is assumed.

![Desktop view using example data](preview.png)

## Run locally

Use Python 3.14 and Node 24. Run these commands from the repository root in an activated virtual environment.

~~~sh
python -m pip install -r requirements.txt
npm ci
npm run build
python -m uvicorn server:app --host 127.0.0.1 --port 8000
~~~

Open [the workspace](http://127.0.0.1:8000). The web UI is for one trusted local operator. Keep it bound to loopback. There is no login or tenant isolation. Use synthetic or redacted inputs. Exports may contain everything you imported.

## Verify

~~~sh
python -m unittest discover -v
npx playwright install chromium
npm test
~~~

CI builds the TypeScript client, runs API and domain tests and exercises the browser flow against a separate local server. The CLI below can also run with the Python standard library alone.

## Under the hood

Measure time to first visible content, full request latency and aggregate output rate at multiple client concurrency levels. Store each sample so percentile calculations are inspectable.

~~~sh
python bench.py --parallel 1 4 --requests 30
python bench.py --model local-model-id --port 8080 --parallel 1 4 --requests 100
~~~

The first command runs a seeded character bigram demo. [example.json](example.json) contains only those harness measurements. The second requires a running local chat server and its actual model ID. It sends the prompt to the configured loopback port at /v1/chat/completions. No model weights are bundled.

~~~mermaid
flowchart TD
 A[Warm up concurrency group] --> B[Timed worker pool]
 B --> C{Backend}
 C --> D[Local streaming endpoint]
 C --> E[Character demo]
 D --> F[First content and usage]
 E --> F
 F --> G[Raw samples and nearest-rank percentiles]
~~~

## Measurement contract

- One group of warmup requests equal to client concurrency precedes each measured run. Queue wait before a worker begins is excluded from individual latency and included in group elapsed time.
- Client-side first-content time ignores role-only messages. It includes HTTP overhead and buffering. A chunk can contain several model tokens.
- The single-line SSE parser expects one choice, final usage with completion_tokens, then [DONE]. Missing usage, empty output or truncated streams abort the run. Provider-reported tokens may include hidden reasoning.
- Aggregate throughput divides total reported completion tokens by wall time for the entire group. The demo uses characters. Percentiles use nearest rank.

## Designing a fair comparison

Record model revision, quantization, hardware, server flags and cache policy alongside each JSON report. Use identical prompts and output caps. Repeat with reversed concurrency order. Repeated prompts may hit prefix caches. Client concurrency does not measure server batch size. No GPU memory sampling or model-quality comparison is included. The output includes the prompt, so use public inputs.
