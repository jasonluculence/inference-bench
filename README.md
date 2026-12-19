# Inference Bench

Compare client-observed streaming latency and throughput at multiple concurrency levels. The React report explorer lets you inspect individual requests behind the percentiles. The FastAPI comparison endpoint recalculates metrics from raw samples and rejects inconsistent timing, mismatched workloads and mixed units.

The workspace opens with no data selected. Use **New benchmark** with a configured local endpoint, **Load baseline** with a CLI file or **Open run** for a stored capture. Choose a second run to compare matched workloads. Changing the model is allowed. Changing the prompt, concurrency levels, output limit or request count is rejected.

## Live measurements

Set `BENCH_PORT` on the FastAPI process to the port of an existing local streaming model server, for example `export BENCH_PORT=8080` or `$env:BENCH_PORT="8080"` in PowerShell. Start the workspace below. The browser cannot redirect the backend to arbitrary hosts. Each run sends the displayed number of requests to `http://127.0.0.1:<port>/v1/chat/completions`. Use a trusted local endpoint with final usage reporting. Your endpoint controls any onward requests or charges.

The dashboard allows one sweep per API process, up to four distinct concurrency levels (1–8), 100 measured requests per level and 1,024 output tokens per request. Each request has a 60-second deadline. The complete sweep has three minutes. A failed or incomplete sweep saves no report. Previously completed requests cannot be undone.

Successful live reports, including prompts and timings, are stored in `local/bench.db` (override with `APP_DB`). The picker shows the latest 100. Uploaded reports stay in browser memory and are sent to the API for validation without being persisted. Keep each upload under 1.8 MB and combined requests under 2 MB. Export the raw baseline to reimport it later. The analysis export contains derived metrics.

Review differences in hardware, caching and model configuration separately. The comparisons are descriptive. No statistical significance or performance advantage is assumed.

The Actions browser check uses a test-only streaming HTTP fixture and includes a screenshot. Its timings do not measure a model.

![Report from a streaming protocol test](preview.png)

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
python bench.py --self-test --parallel 1 4 --requests 30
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
