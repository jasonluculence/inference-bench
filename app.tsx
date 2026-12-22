import React, { useEffect, useState, useRef } from "react";
import { Activity, Upload } from "lucide-react";
import { api, Shell, Metric, start, Export, read } from "./common";
import "./bench.css";
type Row = {
  p50_first_ms: number;
  p95_first_ms: number;
  p95_total_ms: number;
  tokens_per_second: number;
  samples: { wait_ms?: number | null; first_ms: number; total_ms: number; tokens: number }[];
};
type Report = {
  max_in_flight?: number | null;
  model: string | null;
  unit: string;
  requests: number;
  runs: Record<string, Row>;
};
type History = {
  port: number | null;
  items: { id: string; created: string; model: string }[];
};
type Result = { baseline: Report; candidate?: Report };
const metrics = {
  p95_first_ms: "P95 first content",
  p95_total_ms: "P95 completion",
  tokens_per_second: "Throughput",
};
type Key = keyof typeof metrics;
const fmt = (n: number) =>
  n.toLocaleString("en-US", { maximumSignificantDigits: 4 });
function App() {
  const [raw, store] = useState<unknown>(),
    [result, set] = useState<Result>(),
    [error, fail] = useState(""),
    [metric, select] = useState<Key>("p95_total_ms"),
    [group, pick] = useState(""),
    [busy, lock] = useState(true);
  const base = useRef<HTMLInputElement>(null),
    other = useRef<HTMLInputElement>(null);
  const dialog = useRef<HTMLDialogElement>(null);
  const [history, setHistory] = useState<History>({ port: null, items: [] });
  const [selected, pickRun] = useState("");
  const [source, label] = useState("");
  const [firstBudget, setFirstBudget] = useState("");
  const [budget, setBudget] = useState("1500");
  const [requests, setRequests] = useState(5);
  const [levels, setLevels] = useState("1, 2");

  async function show(data: unknown, compare: boolean, name: string) {
    if (!data || typeof data !== "object")
      throw Error("Select a benchmark report");
    const next = await api<Result>(
      "compare",
      compare ? { baseline: raw, candidate: data } : { baseline: data },
    );
    set(next);
    if (!compare) store(data);
    pick(Object.keys(next.baseline.runs)[0]);
    label(compare ? name + " vs baseline" : name);
  }

  async function action(fn: () => Promise<void>) {
    lock(true);
    fail("");
    try {
      await fn();
    } catch (e) {
      fail(String(e));
    } finally {
      lock(false);
    }
  }

  async function load(file: File, compare = false) {
    await action(async () =>
      show(JSON.parse(await read(file)), compare, "Imported " + file.name),
    );
  }

  async function updateHistory() {
    const next = await api<History>("history");
    setHistory(next);
    pickRun(next.items[0]?.id || "");
  }

  useEffect(() => {
    void action(updateHistory);
  }, []);

  async function restore(compare: boolean) {
    await action(async () =>
      show(
        await api("history/" + selected),
        compare,
        "Stored run " + selected.slice(0, 8),
      ),
    );
  }

  const parallel = levels
    .trim()
    .split(/[,\s]+/)
    .map(Number);
  const valid =
    Number.isInteger(requests) &&
    requests >= 1 &&
    requests <= 100 &&
    parallel.length <= 4 &&
    new Set(parallel).size === parallel.length &&
    parallel.every(
      (x) => Number.isInteger(x) && x >= 1 && x <= Math.min(8, requests),
    );

  async function run(form: HTMLFormElement) {
    const fields = new FormData(form);
    await action(async () => {
      const report = await api<{ id: string }>("measure", {
        prompt: fields.get("prompt"),
        model: fields.get("model"),
        limit: Number(fields.get("limit")),
        max_in_flight: fields.get("cap") ? Number(fields.get("cap")) : null,
        parallel,
        requests,
      });
      await updateHistory();
      dialog.current?.close();
      await show(report, false, "Live capture " + report.id.slice(0, 8));
    });
  }
  const a = result?.baseline,
    b = result?.candidate;
  const groups = a ? Object.keys(a.runs) : [];
  const max = Math.max(
    0.000001,
    ...groups.flatMap((k) => [a!.runs[k][metric], b?.runs[k][metric] || 0]),
  );
  const unit =
    metric === "tokens_per_second"
      ? a?.unit === "characters"
        ? "char/s"
        : "tok/s"
      : "ms";
  const eligible = groups
    .filter((k) => (b || a)!.runs[k].p95_total_ms <= Number(budget) && (!firstBudget || (b || a)!.runs[k].p95_first_ms <= Number(firstBudget)))
    .sort(
      (x, y) =>
        (b || a)!.runs[y].tokens_per_second -
        (b || a)!.runs[x].tokens_per_second,
    );
  const row = a?.runs[group],
    candidate = b?.runs[group];
  function delta(k: Key | "p50_first_ms") {
    if (!candidate || !row) return "Baseline";
    const diff = candidate[k] - row[k];
    if (!row[k]) return "Zero baseline";
    const good = k === "tokens_per_second" ? diff > 0 : diff < 0;
    return (
      <b className={!diff ? "" : good ? "ok" : "bad"}>
        {diff > 0 ? "+" : ""}
        {((diff / row[k]) * 100).toFixed(1)}% vs baseline
      </b>
    );
  }
  return (
    <Shell
      icon={<Activity />}
      name="Inference Bench"
      area="Report explorer"
      error={error}
      actions={
        <>
          <button
            className="primary"
            disabled={busy}
            onClick={() => {
              fail("");
              dialog.current?.showModal();
            }}
          >
            New benchmark
          </button>
          {[base, other].map((ref, i) => (
            <React.Fragment key={i}>
              <input
                hidden
                ref={ref}
                type="file"
                accept=".json"
                aria-label={i ? "Candidate file" : "Baseline file"}
                onChange={(e) => {
                  if (e.target.files?.[0]) void load(e.target.files[0], !!i);
                  e.target.value = "";
                }}
              />
              <button
                className={i ? "primary" : ""}
                disabled={busy || (!!i && !a)}
                onClick={() => ref.current?.click()}
              >
                <Upload size={15} />
                {i ? "Compare run" : "Load baseline"}
              </button>
            </React.Fragment>
          ))}
        </>
      }
    >
      <dialog
        ref={dialog}
        onCancel={(e) => {
          if (busy) e.preventDefault();
        }}
      >
        <form
          className="stack"
          onSubmit={(e) => {
            e.preventDefault();
            void run(e.currentTarget);
          }}
        >
          <h2>Measure a local model</h2>
          {!history.port ? (
            <p>
              Set BENCH_PORT to the port of your local streaming server and
              restart the API. Imports work without a server.
            </p>
          ) : (
            <>
              <p>Endpoint · 127.0.0.1:{history.port} /v1/chat/completions</p>
              <label>
                Model ID
                <input name="model" maxLength={160} required />
              </label>
              <label>
                Prompt
                <textarea name="prompt" maxLength={8000} required />
              </label>
              <div className="pair">
                <label>
                  Requests per level
                  <input
                    value={requests}
                    onChange={(e) => setRequests(Number(e.target.value))}
                    type="number"
                    min="1"
                    max="100"
                    required
                  />
                </label>
                <label>
                  Token limit
                  <input
                    name="limit"
                    type="number"
                    min="1"
                    max="1024"
                    defaultValue="128"
                    required
                  />
                </label>
              </div>
              <label>
                Active request cap (optional)
                <input type="number" name="cap" min="1" max="8" placeholder="No additional limit" />
              </label>
              <label>
                Concurrency levels
                <input
                  value={levels}
                  onChange={(e) => setLevels(e.target.value)}
                  required
                />
              </label>
              <p className="box">
                {valid
                  ? requests * parallel.length +
                    parallel.reduce((a, b) => a + b, 0) +
                    " calls including warmups. The prompt and metrics will be saved locally."
                  : "Choose up to four distinct levels from 1 to 8, each within the request count."}
              </p>
            </>
          )}
          {error && <p role="alert">{error}</p>}
          <div className="row">
            <button
              type="button"
              disabled={busy}
              onClick={() => dialog.current?.close()}
            >
              Close
            </button>
            {history.port && (
              <button className="primary" disabled={busy || !valid}>
                {busy ? "Measuring…" : "Run benchmark"}
              </button>
            )}
          </div>
        </form>
      </dialog>
      {history.items.length > 0 && (
        <section className="row" style={{ marginBottom: 20 }}>
          <small>Saved runs</small>
          <select
            aria-label="Saved runs"
            value={selected}
            onChange={(e) => pickRun(e.target.value)}
          >
            {history.items.map((item) => (
              <option key={item.id} value={item.id}>
                {item.model} · {new Date(item.created).toLocaleString()} ·{" "}
                {item.id.slice(0, 8)}
              </option>
            ))}
          </select>
          <button disabled={busy} onClick={() => restore(false)}>
            Open run
          </button>
          <button disabled={busy || !raw} onClick={() => restore(true)}>
            Compare to baseline
          </button>
          {raw !== undefined && (
            <Export label="Export baseline" data={raw} file="baseline.json" />
          )}
        </section>
      )}
      {a && row && result ? (
        <>
          <div className="row">
            <div>
              <small>
                {source} / {a.model || "Character demo"}
              </small>
              <h1>Streaming performance</h1>
              <p>
                {a.requests} requests per level · {a.unit} ·{" "}
                {a.model
                  ? "Client observations"
                  : "Harness demo only, no LLM measured"}
              </p>
            </div>
            <div className="end">
              <select
                aria-label="Client concurrency"
                value={group}
                onChange={(e) => pick(e.target.value)}
              >
                {groups.map((k) => (
                  <option value={k} key={k}>
                    {k} concurrent
                  </option>
                ))}
              </select>
              <Export
                label="Export analysis"
                data={result}
                file="analysis.json"
              />
            </div>
          </div>
          <div className="grid">
            {(
              [
                "p50_first_ms",
                "p95_first_ms",
                "p95_total_ms",
                "tokens_per_second",
              ] as const
            ).map((k) => (
              <Metric
                key={k}
                label={
                  k === "p50_first_ms" ? "Median first content" : metrics[k]
                }
                value={
                  <>
                    {fmt((candidate || row)[k])}{" "}
                    <span>
                      {k === "tokens_per_second"
                        ? a.unit === "characters"
                          ? "char/s"
                          : "tok/s"
                        : "ms"}
                    </span>
                  </>
                }
                sub={delta(k)}
              />
            ))}
          </div>
          <article className="pad stack">
            <div className="row">
              <label>
                Completion budget (ms)
                <input
                  type="number"
                  min="1"
                  value={budget}
                  onChange={(e) => setBudget(e.target.value)}
                />
              </label>
              <label>First content budget (ms)
                <input type="number" min="1" placeholder="Optional" value={firstBudget} onChange={e=>setFirstBudget(e.target.value)} />
              </label>
              {Number(budget) < 1 || (firstBudget && Number(firstBudget)<1) ? (
                <span>Enter a positive budget.</span>
              ) : eligible.length ? (
                <button onClick={() => pick(eligible[0])}>
                  Best throughput within budget · {eligible[0]}×
                </button>
              ) : (
                <span>No tested level meets this budget.</span>
              )}
            </div>
            <p>
              Uses {b ? "candidate" : "baseline"} p95 latency including queue wait when capped.{" "}
              {a.requests < 20
                ? "With fewer than 20 requests per level, p95 is the slowest request."
                : "Recheck the selected level on repeated runs."}
            </p>
          </article>
          <article className="pad stack">
            <div className="row">
              <h2>Concurrency sweep</h2>
              <div className="tabs end">
                {(Object.keys(metrics) as Key[]).map((k) => (
                  <button
                    key={k}
                    aria-pressed={metric === k}
                    onClick={() => select(k)}
                  >
                    {metrics[k]}
                  </button>
                ))}
              </div>
            </div>
            <div className="row">
              <span className="tag">Baseline · {a.model || "Demo"} · cap {a.max_in_flight ?? "off"}</span>
              {b && (
                <span className="tag ok">Candidate · {b.model || "Demo"} · cap {b.max_in_flight ?? "off"}</span>
              )}
            </div>
            {groups.map((k) => (
              <div className="bars" key={k}>
                <button
                  aria-pressed={group === k}
                  className={group === k ? "selected" : ""}
                  onClick={() => pick(k)}
                >
                  {k}×
                </button>
                <div className="stack">
                  {[a, b].map(
                    (r, i) =>
                      r && (
                        <div className="graph" key={i}>
                          <div className="track">
                            <div
                              className="bar"
                              style={{
                                width: (100 * r.runs[k][metric]) / max + "%",
                                background: i ? "var(--ok)" : "var(--accent)",
                              }}
                            />
                          </div>
                          <span className="mono">
                            {fmt(r.runs[k][metric])} {unit}
                          </span>
                        </div>
                      ),
                  )}
                </div>
              </div>
            ))}
            <p>
              Bars start at zero.{" "}
              {metric === "tokens_per_second"
                ? "Higher throughput is better."
                : "Lower latency is better."}{" "}
              Select a level to inspect its samples.
            </p>
          </article>
          <article style={{ marginTop: 20 }}>
            <div className="pad row">
              <h2>Request samples · {group}×</h2>
              <span className="end muted">Times in milliseconds</span>
            </div>
            <div className="scroll" style={{ maxHeight: 310 }}>
              <table>
                <thead>
                  <tr>
                    <th>#</th>
                    <th>Queue</th><th>First content</th>
                    <th>Total</th>
                    <th>Output units</th>
                    {candidate && (
                      <>
                        <th>Candidate queue</th><th>Candidate first</th>
                        <th>Candidate total</th>
                        <th>Candidate units</th>
                      </>
                    )}
                  </tr>
                </thead>
                <tbody>
                  {row.samples.map((s, i) => (
                    <tr key={i}>
                      <td>{i + 1}</td>
                      {[s, candidate?.samples[i]].map(
                        (v, j) =>
                          v && (
                            <React.Fragment key={j}>
                              <td>{v.wait_ms==null?"—":fmt(v.wait_ms)}</td><td>{fmt(v.first_ms)}</td>
                              <td>{fmt(v.total_ms)}</td>
                              <td>{v.tokens}</td>
                            </React.Fragment>
                          ),
                      )}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </article>
          <p style={{ marginTop: 16 }}>
            Rows follow submission order. Compare distributions across runs. A
            matching row number does not imply a paired observation.
          </p>
        </>
      ) : (
        <div className="stack">
          <small>Performance workspace</small>
          <h1>Measure streaming performance</h1>
          <p>
            Inspect latency and output rate at different levels of concurrency.
          </p>
          <div className="pair">
            <section className="stack">
              <h2>Run locally</h2>
              <p>
                {history.port
                  ? "Configured endpoint · 127.0.0.1:" + history.port
                  : "Set BENCH_PORT on the API server to enable live measurements."}
              </p>
              <button
                className="primary"
                disabled={busy}
                onClick={() => {
                  fail("");
                  dialog.current?.showModal();
                }}
              >
                {history.port ? "Configure workload" : "View setup"}
              </button>
            </section>
            <section className="stack">
              <h2>Analyze a report</h2>
              <p>
                Choose a CLI report to inspect individual requests and compare a
                second run.
              </p>
              <button disabled={busy} onClick={() => base.current?.click()}>
                Choose JSON file
              </button>
            </section>
          </div>
        </div>
      )}
    </Shell>
  );
}
start(App);
