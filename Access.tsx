import Cosmos from "./Cosmos";
import React, { useEffect, useRef, useState } from "react";
import { invoke } from "@tauri-apps/api/core";

type Reply = {
  state: "active" | "lab" | "locked";
  expires?: number;
  message?: string;
};

export default function Access({ children }: { children: React.ReactNode }) {
  const [session, setSession] = useState<Reply | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [key, setKey] = useState("");
  const [remember, setRemember] = useState(true);
  const [retry, setRetry] = useState(0);
  const running = useRef(false);

  async function access(action: "activate" | "renew" | "logout") {
    if (running.current) return;
    running.current = true;
    setBusy(true);
    setError("");
    try {
      const next = await invoke<Reply>("access_session", {
        action,
        key: action === "activate" ? key.trim().toUpperCase() : null,
        remember: action === "activate" ? remember : null,
      });
      setSession(next);
      setError(next.message ?? "");
      setRetry(0);
    } catch (e) {
      setError(String(e));
      setRetry((n) => n + 1);
      if (
        action === "logout" ||
        !session?.expires ||
        session.expires <= Date.now() / 1000
      ) {
        setSession({ state: "locked" });
      }
    } finally {
      setKey("");
      running.current = false;
      setBusy(false);
    }
  }
  useEffect(() => {
    void access("renew");
  }, []);
  useEffect(() => {
    if (session?.state !== "active" || !session.expires) return;
    const until = session.expires * 1000 - Date.now();
    const expire = window.setTimeout(
      () => {
        setSession({ state: "locked" });
        setError("Session expired. Reconnect to renew access.");
        setRetry(1);
        // Explicit disable also works after access expires.
        void invoke("adapter", { path: "", capture: false, mode: null }).catch(
          () => {},
        );
      },
      Math.max(0, until),
    );
    const wait = retry
      ? 30000
      : Math.max(10000, Math.min(120000, until - 60000));
    const timer = window.setTimeout(() => void access("renew"), wait);
    return () => {
      clearTimeout(expire);
      clearTimeout(timer);
    };
  }, [session, retry]);

  if (session?.state === "lab") {
    return (
      <>
        <div className="account-strip">
          <span title="MK Tweaks access service not configured">
            Private lab
          </span>
        </div>
        {children}
      </>
    );
  }
  if (session?.state === "active") {
    return (
      <>
        <div className="account-strip">
          <b>MK Tweaks · Access verified</b>
          {error && <span role="alert">{error} Retrying automatically.</span>}
          <button disabled={busy} onClick={() => void access("logout")}>
            {busy ? "Verifying…" : "Sign out / change code"}
          </button>
        </div>
        {children}
      </>
    );
  }
  return (
    <main className="access">
      <Cosmos/>
      <header>
        <img
          width="38"
          src={
            new URL("./src-tauri/icons/icon.png?no-inline", import.meta.url)
              .href
          }
          alt=""
        />
        <b>
          MK <span>ROUTE</span>
        </b>
        <small>MK TWEAKS</small>
      </header>
      <section>
        <article>
          <span>MK TWEAKS　 /　 DEVICE ACCESS</span>
          <h1>Access MK Route</h1>
          {!session ? (
            <p role="status">Checking saved access…</p>
          ) : (
            <form
              onSubmit={(e) => {
                e.preventDefault();
                void access("activate");
              }}
            >
              <label htmlFor="mk-code">MK access code</label>
              <input
                id="mk-code"
                type="password"
                autoComplete="off"
                spellCheck={false}
                disabled={busy}
                placeholder="MK-XXXX-XXXX-XXXX-XXXX"
                value={key}
                maxLength={22}
                onChange={(e) => setKey(e.target.value)}
                required
              />
              <label>
                <input
                  type="checkbox"
                  checked={remember}
                  disabled={busy}
                  onChange={(e) => setRemember(e.target.checked)}
                />{" "}
                Remember this session on this PC
              </label>
              <p>
                Online verification uses your code and a hashed device
                identifier. Remembered sessions use Windows account encryption.
              </p>
              {error && <p role="alert">{error}</p>}
              <button
                type="submit"
                disabled={busy || !/^MK(-[A-Z0-9]{4}){4}$/i.test(key.trim())}
              >
                {busy ? "Checking access…" : "Verify access"}
              </button>
              {retry > 0 && (
                <div>
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() => void access("renew")}
                  >
                    Retry saved session
                  </button>
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() => void access("logout")}
                  >
                    Clear session
                  </button>
                </div>
              )}
            </form>
          )}
        </article>
      </section>
    </main>
  );
}
