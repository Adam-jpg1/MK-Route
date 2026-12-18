import React, { useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import { invoke } from "@tauri-apps/api/core";
import "./style.css";
import "./vault.css";
import Workspace from "./Workspace";
import Cosmos from "./Cosmos";
import Access from "./Access";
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
type RelayCheck = {
  primary: string;
  target: string;
  available: boolean;
  helper: boolean;
  setup: number;
};
const basename = (s: string) => s.split(/[\\/]/).pop() || s;
const gameImage =
  /^(FortniteClient-Win64-Shipping|cs2|r5apex|RocketLeague|Overwatch|TslGame|GTA5(?:_Enhanced)?|cod|VALORANT-Win64-Shipping|League of Legends|RainbowSix(?:_DX11|_Vulkan)?|Marvel(?:Rivals)?-Win64-Shipping|RobloxPlayerBeta|Minecraft\.Windows|EscapeFromTarkov|bf(?:1|4|5|6|v|2042))\.exe$/i;
function Adapter() {
  const [checking, checkingRelay] = useState(false);
  const [relay, recordRelay] = useState<RelayCheck | null>(null);
  const [checked, describeCheck] = useState("");
  async function checkRelay() {
    checkingRelay(true);
    recordRelay(null);
    describeCheck("");
    try {
      recordRelay(await invoke<RelayCheck>("relay_check"));
      describeCheck("Checked " + new Date().toLocaleTimeString());
    } catch (e) {
      describeCheck(String(e));
    } finally {
      checkingRelay(false);
    }
  }
  const [mode, pickMode] = useState(() => {
    try {
      const stored = localStorage.getItem("mode");
      if (
        stored &&
        ["automatic", "latency", "competitive", "stability", "manual"].includes(
          stored,
        )
      )
        return stored;
    } catch {}
    return "";
  });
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
    scan();
  }
  function scan() {
    invoke<string[]>("applications")
      .then(list)
      .catch((e) => notify(String(e)));
  }
  useEffect(() => {
    refresh();
    checkRelay();
    poll();
    let id = setInterval(poll, 1000);
    return () => clearInterval(id);
  }, []);
  useEffect(() => {
    if (live) return;
    const timer = setInterval(() => {
      if (!document.hidden) scan();
    }, 15000);
    return () => clearInterval(timer);
  }, [!!live]);
  useEffect(() => {
    if (live) document.body.dataset.routing = "active";
    return () => {
      delete document.body.dataset.routing;
    };
  }, [!!live]);
  function selectProfile(x: string) {
    choose(x);
    related([]);
    notify("");
  }
  function remember(updated: string[]) {
    try {
      localStorage.setItem("profiles", JSON.stringify(updated));
      save(updated);
    } catch {
      notify("Could not update saved profiles on this device.");
    }
  }
  async function toggle(selected = path) {
    if (pending) return;
    wait(true);
    notify("");
    try {
      await invoke("adapter", {
        path: live ? "" : selected,
        capture,
        mode: mode || null,
      });
      if (!live) {
        choose(selected);
        remember([...new Set([selected, ...profiles])].slice(0, 32));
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
    <>
      <Workspace
        profiles={profiles}
        select={selectProfile}
        disabled={pending || !!live}
      />
      <div id="routing" className="hero">
        <div className="sky-window">
          <Cosmos />
        </div>
        <div className="console">
          <div className="eyebrow">
            <i /> APPLICATION ROUTING
          </div>
          <h1>
            {live
              ? live.capture
                ? live.confirmed
                  ? "Capture armed"
                  : "Connecting…"
                : "Adapter on"
              : "Routing off"}
          </h1>
          <div className="sub">
            {live
              ? basename(live.app)
              : "Select an executable to configure forwarding."}
          </div>
          <div className="picker">
            {" "}
            <input
              disabled={!!live || pending}
              list="apps"
              value={live?.app || path}
              onChange={(e) => {
                selectProfile(e.target.value);
              }}
              aria-label="Application executable"
              placeholder="Select app or enter .exe path"
            />
            <datalist id="apps">
              {[...new Set([...profiles, ...apps])].map((x) => (
                <option key={x} value={x}>
                  {profiles.includes(x) ? "Saved" : "Running"}
                </option>
              ))}
            </datalist>
          </div>
          <div className="actions">
            {" "}
            <button
              disabled={pending || (!live && !path)}
              className="activate"
              onClick={() => toggle()}
            >
              {live ? "Disable" : "Save & arm"}
            </button>
            <button onClick={refresh}>Refresh</button>
            <button
              disabled={!!live || pending || !path}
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
          </div>
          {(live?.capture ?? capture) && (
            <span className="feedback">
              Experimental capture · Approved destinations only. Disabling may
              interrupt play.
            </span>
          )}
          {message && (
            <span className="feedback" role="status">
              {message}
            </span>
          )}
        </div>
      </div>
      <div className="telemetry">
        {[
          ["Active flows", stats?.active],
          ["UDP packets", stats?.udp],
          ["Payload", stats ? (stats.bytes / 1024).toFixed(1) + " KiB" : null],
          ["Errors", stats?.errors],
        ].map(([label, value]) => (
          <div key={label}>
            <small>{label}</small>
            <b>{value?.toLocaleString() ?? "—"}</b>
          </div>
        ))}
      </div>
      <div className="adapter" id="preferences">
        <h3>
          Route settings　<small>UDP + TCP　 /　 127.0.0.1:41402</small>
        </h3>
        <div className="preflight">
          <button disabled={checking} onClick={checkRelay}>
            {checking ? "Checking…" : "Check relay"}
          </button>
          <div role="status">
            {relay && (
              <>
                <strong>
                  {relay.available
                    ? "Primary accepting sessions"
                    : "Primary at capacity"}
                </strong>{" "}
                · {relay.primary} · {relay.setup.toFixed(1)} ms setup
                <br />
                Relay destination {relay.target} ·{" "}
                {relay.helper ? "Helper installed" : "Optional helper missing"}{" "}
                ·{" "}
              </>
            )}
            {checked}
          </div>
        </div>
        <label className="mode">
          Routing preference
          <select
            aria-label="Routing preference"
            value={mode}
            disabled={pending || !!live}
            onChange={(e) => {
              pickMode(e.target.value);
              try {
                localStorage.setItem("mode", e.target.value);
              } catch {
                notify("Preference applies until the app closes.");
              }
            }}
          >
            <option value="">Operator default</option>
            <option value="automatic">Automatic</option>
            <option value="latency">Lowest latency</option>
            <option value="competitive">Competitive</option>
            <option value="stability">Maximum stability</option>
            <option value="manual">Manual · primary only</option>
          </select>
          <span>
            {mode === "manual"
              ? "Uses the configured primary relay."
              : "Adaptive preferences require two configured UDP paths."}
          </span>
        </label>
        <label>
          <input
            type="checkbox"
            disabled={!!live || pending}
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
        {!live && profiles.length > 0 && (
          <div className="saved">
            {profiles.map((x) => (
              <div key={x}>
                <button
                  disabled={pending}
                  onClick={() => selectProfile(x)}
                  title={x}
                >
                  {basename(x)} ·{" "}
                  {apps.some((y) => y.toLowerCase() === x.toLowerCase())
                    ? "running"
                    : "saved"}
                </button>
                <code>{x}</code>
                {capture && (
                  <button
                    className="activate"
                    disabled={pending || /valorant/i.test(x)}
                    onClick={() => {
                      selectProfile(x);
                      toggle(x);
                    }}
                  >
                    Enable saved capture
                  </button>
                )}
                <button
                  disabled={pending}
                  onClick={() => remember(profiles.filter((y) => y !== x))}
                >
                  Forget
                </button>
              </div>
            ))}
          </div>
        )}
        {!live &&
          (games.length > 0 ||
            apps.some((x) => gameImage.test(basename(x)))) && (
            <details open>
              <summary>
                Game hints · unverified · check publisher policy before use
              </summary>
              {[
                ...new Set([
                  ...apps.filter((x) => gameImage.test(basename(x))),
                  ...games,
                ]),
              ].map((x) => (
                <button
                  key={x}
                  title={x}
                  disabled={pending || /valorant/i.test(x)}
                  onClick={() => selectProfile(x)}
                >
                  {basename(x)} ·{" "}
                  {/valorant/i.test(x)
                    ? "Policy hold"
                    : apps.includes(x)
                      ? "Running"
                      : "Installed"}
                </button>
              ))}
            </details>
          )}
        {/^(java|javaw)\.exe$/i.test(basename(path)) && (
          <p role="alert">
            Shared Java runtimes can include unrelated applications. Select an
            isolated executable before using capture.
          </p>
        )}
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
        <p>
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
              {stats.active} active flows　 {stats.bytes.toLocaleString()}{" "}
              payload bytes　 {stats.udp} UDP packets ·{" "}
              {stats.units - stats.udp} stream chunks　 {stats.errors} errors　{" "}
              {stats.rejected} rejected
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
                {p?.healthy ? "Available" : "Unavailable / testing"} · egress
                RTT {p?.quality.avg?.toFixed(2) ?? "—"} ms · jitter{" "}
                {p?.quality.jitter?.toFixed(2) ?? "—"} ms · missed{" "}
                {p?.quality.loss?.toFixed(1) ?? "—"}%
              </p>
            ))}
            {measure && (
              <p>
                {(["direct", "relay"] as const).map((k) => (
                  <span key={k}>
                    Destination echo via {k} ·{" "}
                    {measure[k].avg?.toFixed(2) ?? "—"} ms mean ·{" "}
                    {measure[k].jitter?.toFixed(2) ?? "—"} ms jitter ·{" "}
                    {measure[k].loss.toFixed(1)}% missed
                    <br />
                  </span>
                ))}
              </p>
            )}
          </>
        )}
      </div>
    </>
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
      <Adapter />
      <section id="benchmark">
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
      {r && r.direct.avg != null && r.relay.avg != null && (
        <p>
          Selected echo report · {new Date(r.time * 1000).toLocaleString()} ·
          mean relay RTT{" "}
          {r.relay.avg === r.direct.avg
            ? "unchanged"
            : Math.abs(r.relay.avg - r.direct.avg).toFixed(2) +
              " ms " +
              (r.relay.avg < r.direct.avg ? "lower" : "higher")}{" "}
          than direct. Game latency remains unmeasured.
        </p>
      )}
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
      <h3 id="history">Local history</h3>
      {!runs.length && (
        <p>No measurements saved. Run a benchmark to start a local history.</p>
      )}
      {runs.map((x, n) => (
        <button key={n} onClick={() => select(n)} disabled={n === i}>
          {new Date(x.time * 1000).toLocaleString()}
        </button>
      ))}
    </>
  );
}
createRoot(document.getElementById("root")!).render(
  <>
    <Access>
      <App />
    </Access>
  </>,
);
