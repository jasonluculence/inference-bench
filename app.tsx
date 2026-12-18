import React, { useEffect, useState, useRef } from "react";
import { Activity, Upload } from "lucide-react";
import { api, Shell, Metric, start, Export, read } from "./common";
import "./bench.css";
type Row = {
  p50_first_ms: number;
  p95_first_ms: number;
  p95_total_ms: number;
  tokens_per_second: number;
  samples: { first_ms: number; total_ms: number; tokens: number }[];
};
type Report = {
  model: string | null;
  unit: string;
  requests: number;
  runs: Record<string, Row>;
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
  async function load(file?: File, compare = false) {
    lock(true);
    fail("");
    try {
      const data = file ? JSON.parse(await read(file)) : await api("sample");
      if (!data || typeof data !== "object")
        throw Error("Select a benchmark report");
      const next = await api<Result>(
        "compare",
        compare ? { baseline: raw, candidate: data } : { baseline: data },
      );
      set(next);
      if (!compare) store(data);
      pick(Object.keys(next.baseline.runs)[0]);
    } catch (e) {
      fail(String(e));
    } finally {
      lock(false);
    }
  }
  useEffect(() => {
    void load();
  }, []);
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
          <button disabled={busy} onClick={() => load()}>
            Sample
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
      {a && row && result ? (
        <>
          <div className="row">
            <div>
              <small>Performance / {a.model || "Character demo"}</small>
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
              <Export data={result} file="analysis.json" />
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
              <span className="tag">Baseline · {a.model || "Demo"}</span>
              {b && (
                <span className="tag ok">Candidate · {b.model || "Demo"}</span>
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
                    <th>First content</th>
                    <th>Total</th>
                    <th>Output units</th>
                    {candidate && (
                      <>
                        <th>Candidate first</th>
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
                              <td>{fmt(v.first_ms)}</td>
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
        <p>{busy ? "Reading samples…" : "Load a CLI report to begin."}</p>
      )}
    </Shell>
  );
}
start(App);
