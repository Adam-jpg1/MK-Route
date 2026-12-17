// CI-only WebView2 control exercise against the installed executable.
// No CDP option, plugin or test bridge is compiled into the product.
import assert from "node:assert/strict";
import { spawn, execFileSync } from "node:child_process";
import { mkdirSync, unlinkSync, rmdirSync, mkdtempSync, readFileSync, writeFileSync } from "node:fs";
import { randomBytes } from "node:crypto";
import { join, resolve } from "node:path";
import { createSocket } from "node:dgram";
import { once } from "node:events";
import { setTimeout as sleep } from "node:timers/promises";
assert.equal(process.env.GITHUB_ACTIONS, "true");
const home = mkdtempSync(join(process.env.RUNNER_TEMP, "mk-"));
const cli = resolve("target/release/mk-route.exe");
const exe = process.argv[2];
execFileSync(cli, ["init"], { cwd: home });
writeFileSync(join(home, "echo.key"), randomBytes(32));
const env = {
  ...process.env,
  MK_KEY_FILE: join(home, "echo.key"),
  MK_CREDENTIALS: home,
  MK_TARGET: "127.0.0.1:41801",
  MK_RELAY: "127.0.0.1:41802",
  MK_FORWARD: "127.0.0.1:41803",
  MK_CAPTURE_ALLOW: "127.0.0.1:41805,127.0.0.1:41804",
};
const children = [];
function launch(bin, args, extra = {}) {
  const child = spawn(bin, args, {
    env: { ...env, ...extra },
    cwd: home,
    stdio: "inherit",
  });
  children.push(child);
  return child;
}
async function until(f, description) {
  for (let n = 0; n < 180; n++) {
    const result = await f();
    if (result) return result;
    await sleep(150);
  }
  throw Error("Timeout waiting for " + description);
}
let ws,
  app,
  seq = 0;
async function evaluate(expression) {
  const id = ++seq;
  const reply = new Promise((res, rej) => {
    const handler = (e) => {
      const msg = JSON.parse(e.data);
      if (msg.id !== id) return;
      ws.removeEventListener("message", handler);
      if (msg.result?.exceptionDetails || msg.error)
        rej(Error("WebView evaluation failed: " + expression));
      else res(msg.result.result.value);
    };
    ws.addEventListener("message", handler);
  });
  ws.send(
    JSON.stringify({
      id,
      method: "Runtime.evaluate",
      params: { expression, returnByValue: true },
    }),
  );
  return reply;
}
const button = (label) =>
  '[...document.querySelectorAll("button")].find(x=>x.innerText.startsWith(' +
  JSON.stringify(label) +
  "))";
async function click(label) {
  const b = button(label);
  await until(() => evaluate("!!(" + b + " && !" + b + ".disabled)"), label);
  await evaluate(b + ".click()");
}
const shows = (s) =>
  until(
    () =>
      evaluate("document.body.innerText.includes(" + JSON.stringify(s) + ")"),
    s,
  );
async function open(port, expected = "Save & arm") {
  app = launch(exe, [], {});
  let attempts = 0;
  const target = await until(async () => {
    if (app.exitCode !== null)
      throw Error("Desktop exited before navigation: " + app.exitCode);
    attempts++;
    if (attempts === 40)
      console.log(
        execFileSync(
          "powershell.exe",
          [
            "-NoProfile",
            "-Command",
            "Get-CimInstance Win32_Process -Filter \"Name='msedgewebview2.exe'\" | ForEach-Object { @($_.ProcessId,$_.ParentProcessId,($_.CommandLine -match 'remote-debugging-port')) -join ' ' }; Get-Process -Id " +
              app.pid +
              " | Format-List MainWindowTitle,Responding; Get-NetTCPConnection -LocalPort " +
              port +
              " -ErrorAction SilentlyContinue; exit 0",
          ],
          { encoding: "utf8" },
        ),
      );
    try {
      const pages = await (
        await fetch("http://127.0.0.1:" + port + "/json/list")
      ).json();
      if (attempts % 20 === 0)
        console.log(
          "WebView2 discovery",
          pages.map((x) => [x.type, x.url]),
        );
      return pages.find(
        (t) =>
          /^https?:\/\/tauri\.localhost(\/|$)/.test(t.url) &&
          t.webSocketDebuggerUrl,
      );
    } catch (e) {
      if (attempts % 30 === 0)
        console.log("WebView2 discovery", e.message, e.cause?.code);
      return null;
    }
  }, "local WebView2");
  console.log("Attached to installed WebView", target.type, target.url);
  ws = new WebSocket(target.webSocketDebuggerUrl);
  await once(ws, "open");
  await shows(expected);
  console.log("Installed app rendered");
}
async function end() {
  const done = once(app, "exit");
  ws.close();
  app.kill();
  await done;
  await sleep(1500);
}
const destination = createSocket("udp4");
destination.on("message", (data, src) =>
  destination.send(
    Buffer.concat([Buffer.from(src.port + ":"), data]),
    src.port,
    src.address,
  ),
);
destination.bind(41804, "127.0.0.1");
async function exercise(port, via) {
  const s = createSocket("udp4");
  try {
    s.bind(0, "127.0.0.1");
    await once(s, "listening");
    const nonce = randomBytes(24);
    const result = once(s, "message", { signal: AbortSignal.timeout(5000) });
    s.send(nonce, port, "127.0.0.1");
    const [response] = await result;
    const split = response.indexOf(58);
    assert(response.subarray(split + 1).equals(nonce));
    assert.equal(
      Number(response.subarray(0, split).toString()) !== s.address().port,
      via,
    );
  } finally {
    s.close();
  }
}
async function choose() {
  await click("Refresh");
  await until(
    () =>
      evaluate(
        '[...document.querySelectorAll("option")].some(o=>o.value.toLowerCase().endsWith("node.exe"))',
      ),
    "running Node",
  );
  await evaluate(
    '(()=>{let el=document.querySelector("input[list]");Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,"value").set.call(el,' +
      JSON.stringify(process.execPath) +
      ');el.dispatchEvent(new Event("input",{bubbles:true}))})()',
  );
  await click("Find children");
  await shows("Select a child explicitly");
}
try {
  launch(cli, ["echo", env.MK_TARGET]);
  launch(cli, ["relay", env.MK_RELAY, env.MK_TARGET]);
  launch(cli, ["forward", env.MK_FORWARD, "127.0.0.1:41804"]);
  await open(43891);
  await click("Check relay");
  await shows("Primary accepting sessions");
  await shows("Relay destination 127.0.0.1:41804");
  await click("Run benchmark");
  await shows("ms peak");
  assert.equal(
    await evaluate('document.querySelectorAll("svg circle").length'),
    80,
  );
  await click("Run benchmark");
  await until(
    () =>
      evaluate(
        'document.querySelectorAll("h3:last-of-type ~ button").length>=2',
      ),
    "two local reports",
  );
  await evaluate(
    'document.querySelectorAll("h3:last-of-type ~ button")[1].click()',
  );
  assert(
    await evaluate(
      'document.querySelectorAll("h3:last-of-type ~ button")[1].disabled',
    ),
  );
  console.log("Authenticated 40-pair benchmark and history selection passed");
  await choose();
  await click("Save & arm");
  await shows("Manual relay");
  await exercise(41402, true);
  await shows("2 UDP packets");
  await click("Export diagnostics");
  await shows("diagnostics.json");
  const report = JSON.parse(
    readFileSync(
      join(process.env.LOCALAPPDATA, "com.mktweaks.route", "diagnostics.json"),
    ),
  );
  assert(
    report.udp >= 2 &&
      !("route" in report) &&
      !JSON.stringify(report).includes("node.exe"),
  );
  await click("Disable");
  await shows("Disabled •");
  await exercise(41804, false);
  console.log(
    "App discovery, children, explicit forwarding, diagnostics and disable passed",
  );
  await evaluate('document.querySelector("input[type=checkbox]").click()');
  await click("Enable saved capture");
  await shows("Capture armed");
  await shows("Authorized destination 127.0.0.1:41804");
  await exercise(41804, true);
  await end();
  await exercise(41804, false);
  await open(43891);
  await shows("Disabled •");
  await until(
    () =>
      evaluate(
        'document.querySelectorAll("h3:last-of-type ~ button").length>=2',
      ),
    "history after restart",
  );
  assert(
    await evaluate(
      '[...document.querySelectorAll("option")].some(o=>o.value.toLowerCase().endsWith("node.exe")&&o.textContent==="Saved")',
    ),
  );
  await click("Forget");
  assert(
    await evaluate(
      '![...document.querySelectorAll("option")].some(o=>o.textContent==="Saved")',
    ),
  );
  await exercise(41804, false);
  await end();
  console.log(
    "Transparent UI activation, crash, restoration and restart passed",
  );
  // Disposable hosted runner only. Exclusive creation protects existing config.
  const directory = String.raw`C:\Program Files\MK Route Access`;
  const origin = join(directory, "origin.txt");
  mkdirSync(directory);
  try {
    writeFileSync(origin, "https://route.invalid", {flag:"wx"});
    await open(43891, "Verify access");
    assert(await evaluate('document.querySelector("#mk-code")?.type==="password" && document.querySelector("button[type=submit]").disabled && !document.querySelector(".adapter")'));
    await end();
    console.log("Provisioned access screen and locked dashboard passed");
  } finally {
    unlinkSync(origin);
    rmdirSync(directory);
  }
} catch (e) {
  if (ws?.readyState === 1)
    console.error(
      await evaluate(
        'document.querySelector(".adapter")?.innerText.slice(0,800)',
      ),
    );
  throw e;
} finally {
  ws?.close();
  destination.close();
  for (const child of children) if (child.exitCode === null) child.kill();
}
