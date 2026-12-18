# Inference bench | Streaming latency and throughput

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

## Verification

Use Python 3.12–3.14 and the standard library. From the repository root run `python -m unittest discover -v`. The GitHub Actions workflow targets Python 3.12 and 3.14 on Ubuntu.
