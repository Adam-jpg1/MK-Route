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
type Live = {
  app: string;
  capture: boolean;
  confirmed: boolean;
  stats: {
    route: string;
    switches: number;
    rejoins: number;
    copies: number;
    paths: null | {
      active: number;
      paths: ({
        healthy: boolean;
        score: number | null;
        quality: { avg: number | null; jitter: number | null; loss: number };
      } | null)[];
    };
    active: number;
    bytes: number;
    units: number;
    udp: number;
    errors: number;
    rejected: number;
    measurements: null | {
      direct: { avg: number | null; jitter: number | null; loss: number };
      relay: { avg: number | null; jitter: number | null; loss: number };
    };
  };
};
function Adapter() {
  const [pending, wait] = useState(false);
  const [apps, list] = useState<string[]>([]),
    [children, related] = useState<string[]>([]),
    [games, detected] = useState<string[]>([]),
    [profiles, save] = useState<string[]>(() => {
      try {
        const p = JSON.parse(localStorage.getItem("profiles") || "[]");
        return Array.isArray(p)
          ? p.filter((x) => typeof x === "string").slice(0, 32)
          : [];
      } catch {
        return [];
      }
    }),
    [capture, transparent] = useState(false),
    [path, choose] = useState(""),
    [live, show] = useState<Live | null>(null),
    [message, notify] = useState("");
  function poll() {
    return invoke<Live | null>("status")
      .then(show)
      .catch((e) => {
        show(null);
        notify(String(e));
      });
  }
  function refresh() {
    invoke<string[]>("installed")
      .then(detected)
      .catch((e) => notify(String(e)));
    invoke<string[]>("applications")
      .then(list)
      .catch((e) => notify(String(e)));
  }
  useEffect(() => {
    refresh();
    poll();
    let id = setInterval(poll, 1000);
    return () => clearInterval(id);
  }, []);
  async function toggle() {
    if (pending) return;
    wait(true);
    notify("");
    try {
      await invoke("adapter", { path: live ? "" : path, capture });
      if (!live) {
        let updated = [...new Set([path, ...profiles])].slice(0, 32);
        save(updated);
        localStorage.setItem("profiles", JSON.stringify(updated));
      }
      await poll();
    } catch (e) {
      notify(String(e));
    } finally {
      wait(false);
    }
  }
  const stats = live?.stats,
    measure = stats?.measurements;
  return (
    <div className="adapter">
      <h3>
        Application routing　<small>UDP + TCP　 /　 127.0.0.1:41402</small>
      </h3>
      <label>
        <input
          type="checkbox"
          disabled={!!live}
          checked={live?.capture ?? capture}
          onChange={(e) => transparent(e.target.checked)}
        />{" "}
        Transparent capture · Windows administrator consent required
      </label>
      <p>
        {(live?.capture ?? capture)
          ? "Experimental · only new connections to the approved destination reported by the relay. No game verified. Use only with publisher permission. Disabling may interrupt the session."
          : "Configure the application to use 127.0.0.1:41402. Restore its original server before disabling."}
      </p>
      {games.length > 0 && (
        <details>
          <summary>Installation hints · compatibility unverified</summary>
          {games.map((x) => (
            <p key={x}>{x}</p>
          ))}
        </details>
      )}
      <input
        disabled={!!live}
        list="apps"
        value={live?.app || path}
        onChange={(e) => {
          choose(e.target.value);
          related([]);
          notify("");
        }}
        placeholder="Choose a running app or enter its full .exe path"
      />
      <datalist id="apps">
        {[...new Set([...profiles, ...apps])].map((x) => (
          <option key={x} value={x}>
            {profiles.includes(x) ? "Saved" : "Running"}
          </option>
        ))}
      </datalist>
      <button onClick={refresh}>Refresh</button>
      <button
        disabled={!!live || !path}
        onClick={() =>
          invoke<string[]>("children", { parent: path })
            .then((x) => {
              related(x);
              notify(
                x.length
                  ? "Select a child explicitly."
                  : "No accessible child process detected.",
              );
            })
            .catch((e) => notify(String(e)))
        }
      >
        Find children
      </button>
      {!live &&
        children.map((x) => (
          <button
            key={x}
            onClick={() => {
              choose(x);
              related([]);
              notify("");
            }}
          >
            {x}
          </button>
        ))}
      <button disabled={pending || (!live && !path)} onClick={toggle}>
        {live ? "Disable" : "Save & arm"}
      </button>
      <p>
        {message && (
          <span role="status">
            {message}
            <br />
          </span>
        )}{" "}
        {(live?.capture && !live.confirmed
          ? "Waiting for relay verification and Windows helper…"
          : null) ||
          stats?.route ||
          (live ? "Starting…" : "Disabled • no local forwarding")}
      </p>
      {stats && (
        <>
          {stats.paths && (
            <p>
              {stats.switches} switches · {stats.rejoins} rejoined paths ·{" "}
              {stats.copies} additional UDP copies
            </p>
          )}
          <b>
            {stats.active} active flows　 {stats.bytes.toLocaleString()} payload
            bytes　 {stats.udp} UDP packets · {stats.units - stats.udp} stream
            chunks　 {stats.errors} errors　 {stats.rejected} rejected
          </b>
          <p>
            <button
              onClick={() =>
                invoke<string>("export_report")
                  .then((p) => notify("Saved " + p))
                  .catch((e) => notify(String(e)))
              }
            >
              Export diagnostics
            </button>
            {live?.capture && live.confirmed
              ? "Capture armed · " + live.app
              : ""}
          </p>
          {stats.paths?.paths.map((p, i) => (
            <p key={i}>
              Path {i + 1}{" "}
              {stats.paths?.active === i ? "· Active" : "· Standby"} ·{" "}
              {p?.healthy ? "Available" : "Unavailable / testing"} · egress RTT{" "}
              {p?.quality.avg?.toFixed(2) ?? "—"} ms · jitter{" "}
              {p?.quality.jitter?.toFixed(2) ?? "—"} ms · missed{" "}
              {p?.quality.loss?.toFixed(1) ?? "—"}%
            </p>
          ))}
          {measure && (
            <p>
              {(["direct", "relay"] as const).map((k) => (
                <span key={k}>
                  Destination echo via {k} · {measure[k].avg?.toFixed(2) ?? "—"}{" "}
                  ms mean · {measure[k].jitter?.toFixed(2) ?? "—"} ms jitter ·{" "}
                  {measure[k].loss.toFixed(1)}% missed
                  <br />
                </span>
              ))}
            </p>
          )}
        </>
      )}
    </div>
  );
}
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
      set([JSON.parse(x), ...runs].slice(0, 50));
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
        <small>NETWORK LAB　 /　 0.4</small>
      </header>
      <section>
        <div className="hole" />
        <div className="planet" />
        <article>
          <span>●　INDEPENDENT ECHO TEST</span>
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
            : "Configure the same echo endpoint for both paths. These probes are independent of the app adapter.")}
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
      <Adapter />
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
