import React, { useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import { invoke } from "@tauri-apps/api/core";
import "./style.css";
type Run = {
  time: number;
  candidate: boolean;
  direct: Record<string, number | null>;
  relay: Record<string, number | null>;
  samples: (number | null)[][];
};
function App() {
  const [runs, set] = useState<Run[]>([]),
    [i, select] = useState(0),
    [busy, start] = useState(false),
    [error, warn] = useState("");
  useEffect(() => {
    invoke<string[]>("history")
      .then((rows) => set(rows.map((r) => JSON.parse(r))))
      .catch(() =>
        warn("Open the Windows desktop app to access local measurements."),
      );
  }, []);
  async function test() {
    start(true);
    warn("");
    try {
      let x = await invoke<string>("benchmark");
      set([JSON.parse(x), ...runs]);
      select(0);
    } catch {
      warn("Check MK_TARGET, MK_RELAY, MK_KEY_FILE and local database access.");
    } finally {
      start(false);
    }
  }
  const r = runs[i],
    max = Math.max(1, ...(r?.samples.flat().map((x) => x ?? 0) ?? []));
  return (
    <>
      <header>
        <img width="36" src={new URL("./orbit.svg", import.meta.url).href} />{" "}
        <b>
          MK <span>ROUTE</span>
        </b>
        <small>NETWORK LAB　 /　 0.2</small>
      </header>
      <section>
        <div className="hole" />
        <div className="planet" />
        <article>
          <span>●　DIRECT　 /　 MONITOR ONLY</span>
          <h1>Path comparison</h1>Authenticated UDP echo · 40 probes per path
          <p>
            <button disabled={busy} onClick={test}>
              {busy ? "Measuring…" : "Run benchmark　 →"}
            </button>
          </p>
        </article>
      </section>
      <p>
        {error ||
          (r
            ? r.candidate
              ? "Relay candidate for further testing. No traffic changed."
              : "No reliable relay advantage established. Keep direct."
            : "Configure the same echo endpoint for both paths. Game traffic stays direct.")}
      </p>
      <table>
        <thead>
          <tr>
            {["Path", "Mean", "Median", "P95", "P99", "Jitter", "Missed"].map(
              (h) => (
                <th key={h}>{h}</th>
              ),
            )}
          </tr>
        </thead>
        <tbody>
          {(["direct", "relay"] as const).map((k) => (
            <tr key={k}>
              <td style={{ color: k == "relay" ? "#429aff" : "white" }}>{k}</td>
              {["avg", "median", "p95", "p99", "jitter", "loss"].map((m) => (
                <td key={m}>
                  {r?.[k][m] == null
                    ? "—"
                    : r[k][m].toFixed(2) + (m == "loss" ? "%" : " ms")}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
      <h3>
        Round trip　
        <small>{r ? max.toFixed(2) + " ms peak" : "No samples"}</small>
      </h3>
      <svg viewBox="0 0 800 96">
        {r?.samples.map((s, j) =>
          s.map(
            (x, n) =>
              x != null && (
                <circle
                  key={n}
                  cx={10 + n * 20}
                  cy={90 - (84 * x) / max}
                  r="3"
                  fill={j ? "#429aff" : "white"}
                />
              ),
          ),
        )}
      </svg>
      <h3>Local history</h3>
      {runs.map((x, n) => (
        <button key={n} onClick={() => select(n)} disabled={n === i}>
          {new Date(x.time * 1000).toLocaleString()}
        </button>
      ))}
    </>
  );
}
createRoot(document.getElementById("root")!).render(<App />);
