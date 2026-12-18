import React, { useState, useEffect } from "react";

const shapes = {
  panel: "M3 4h18v16H3zM9 4v16",
  route:
    "M3 6a3 3 0 1 0 6 0 3 3 0 1 0-6 0M15 18a3 3 0 1 0 6 0 3 3 0 1 0-6 0M9 6h8a3 3 0 0 1 0 6H7a3 3 0 0 0 0 6h8",
  settings:
    "M3 7h4m4 0h10M3 17h10m4 0h4M7 7a2 2 0 1 0 4 0 2 2 0 1 0-4 0M13 17a2 2 0 1 0 4 0 2 2 0 1 0-4 0",
  history: "M3 5v5h5M3 10a9 9 0 1 1 2 8M12 7v6l3 2",
  pulse: "M2 12h5l3-8 4 16 3-8h5",
  folder: "M2 6q0-2 2-2h6l2 3h8q2 0 2 2v9q0 2-2 2H4q-2 0-2-2z",
  search: "M4 10a6.5 6.5 0 1 0 13 0 6.5 6.5 0 1 0-13 0M15 15l6 6",
  graph:
    "M4 16a2 2 0 1 0 4 0 2 2 0 1 0-4 0M16 15a2 2 0 1 0 4 0 2 2 0 1 0-4 0M10 6a2 2 0 1 0 4 0 2 2 0 1 0-4 0M7 14l4-6m2 0 4 5m-9 3 8-1",
  expand: "M3 9V3h6m6 0h6v6m0 6v6h-6m-6 0H3v-6",
  app: "M3 5h18v14H3zM3 9h18",
};
function Icon({ name }: { name: keyof typeof shapes }) {
  return (
    <svg
      className="glyph"
      aria-hidden="true"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.65"
      strokeLinecap="round"
      strokeLinejoin="round"
    >
      <path d={shapes[name]} />
    </svg>
  );
}
const links = [
  ["routing", "graph", "Overview"],
  ["preferences", "settings", "Route settings"],
  ["benchmark", "pulse", "Benchmark"],
  ["history", "history", "History"],
] as const;
export default function Workspace({
  profiles,
  select,
  disabled,
}: {
  profiles: string[];
  select: (app: string) => void;
  disabled: boolean;
}) {
  const [closed, toggle] = useState(() => innerWidth <= 940);
  const [focus, expand] = useState(false);
  const [active, set] = useState("routing");
  useEffect(() => {
    function escape(e: KeyboardEvent) {
      if (e.key === "Escape") expand(false);
    }
    function locate() {
      const bottom =
        innerHeight + scrollY >= document.documentElement.scrollHeight - 3;
      set(
        bottom
          ? "history"
          : ([...links]
              .reverse()
              .find(
                ([id]) =>
                  (document.getElementById(id)?.getBoundingClientRect().top ??
                    Infinity) <= 110,
              )?.[0] ?? "routing"),
      );
    }
    window.addEventListener("keydown", escape);
    window.addEventListener("scroll", locate);
    locate();
    return () => {
      window.removeEventListener("keydown", escape);
      window.removeEventListener("scroll", locate);
    };
  }, []);
  function jump(id: string) {
    if (innerWidth <= 940) toggle(true);
    document.getElementById(id)?.scrollIntoView({ block: "start" });
    set(id);
  }
  function find() {
    jump("routing");
    document
      .querySelector<HTMLInputElement>(".picker input")
      ?.focus({ preventScroll: true });
  }
  const current = links.find(([id]) => id === active) ?? links[0];
  return (
    <div
      className={
        "workspace" + (closed ? " folded" : "") + (focus ? " immersive" : "")
      }
    >
      <aside className="rail">
        <img
          alt="MK Tweaks"
          src={
            new URL("./src-tauri/icons/icon.png?no-inline", import.meta.url)
              .href
          }
        />
        <button
          title="Toggle sidebar"
          aria-expanded={!closed}
          onClick={() => toggle(!closed)}
        >
          <Icon name="panel" />
        </button>
        <button title="Choose application" disabled={disabled} onClick={find}>
          <Icon name="search" />
        </button>
        {links.map(([id, glyph, label]) => (
          <button
            key={id}
            className={active === id ? "current" : ""}
            title={label}
            onClick={() => jump(id)}
          >
            <Icon name={glyph} />
          </button>
        ))}
      </aside>
      <aside className="explorer">
        <strong>
          MK <em>Route</em>
        </strong>
        <small>Workspace</small>
        {links.map(([id, glyph, label]) => (
          <button
            key={id}
            className={active === id ? "current" : ""}
            onClick={() => jump(id)}
          >
            <Icon name={glyph} />
            {label}
          </button>
        ))}
        <small>Profiles</small>
        <details open>
          <summary>
            <Icon name="folder" />
            Saved apps
          </summary>
          {profiles.map((app) => (
            <button
              key={app}
              title={app}
              disabled={disabled}
              onClick={() => {
                select(app);
                find();
              }}
            >
              <Icon name="app" />
              {app.split(/[\\/]/).pop()}
            </button>
          ))}
          <button disabled={disabled} onClick={find}>
            <Icon name="search" />
            Choose app
          </button>
        </details>
        <footer>
          MK Tweaks <small>v0.5 RC</small>
        </footer>
      </aside>
      <div className="tabs">
        <div>
          <Icon name={current[1]} />
          {current[2]}
        </div>
      </div>
      <button
        className="expand"
        aria-pressed={focus}
        title={focus ? "Return to workspace (Esc)" : "Expand galaxy"}
        onClick={() => {
          window.scrollTo(0, 0);
          expand(!focus);
        }}
      >
        <Icon name="expand" />
      </button>
    </div>
  );
}
