// For trusted Windows operators. This CLI is never launched by a webview.
import { execFileSync } from "node:child_process";
import { join, resolve } from "node:path";
import {
  readFile,
  open,
  rename,
  rm,
  mkdtemp,
  unlink,
  lstat,
} from "node:fs/promises";
import {
  admission,
  check,
  fetchFile,
  metadata,
  persist,
  validate,
} from "./feed.mjs";

const [action, root, sequence] = process.argv.slice(2);
check(
  root && ["check", "stage", "install", "recover", "confirm"].includes(action),
  "Usage: node release/update.mjs check|stage|install|recover|confirm TRUSTED_DIRECTORY [SEQUENCE]",
);
const dir = resolve(root);
const setup = "MKRoute-Setup.exe";
const read = async (name) =>
  JSON.parse(await readFile(join(dir, name), "utf8"));
const Windows = process.platform === "win32" && process.arch === "x64";
const policy = await read("policy.json");
const lock = join(dir, "update.lock");
check(!(await lstat(dir)).isSymbolicLink(), "Refusing linked directory");
const fd = await open(lock, "wx", 0o600);

function verifyWindows(file, manifest, run) {
  check(Windows, "Requires Windows x64");
  // The only executable launched is the fixed setup filename in a private stage.
  // Deny file writes/deletion through the entire verification and installation.
  const script = `
    $ErrorActionPreference = 'Stop'
    $file = $env:MK_VERIFIED_FILE
    $item = Get-Item -LiteralPath $file -Force
    if ($item.Attributes -band [IO.FileAttributes]::ReparsePoint) {throw 'Linked package'}
    $stream = [IO.File]::Open($file, 'Open', 'Read', 'Read')
    try {
      if ($stream.Length -ne [long]$env:MK_VERIFIED_SIZE) {throw 'Size mismatch'}
      $digest = [Security.Cryptography.SHA256]::Create()
      try { $hex = [BitConverter]::ToString($digest.ComputeHash($stream)).Replace('-', '') }
      finally { $digest.Dispose() }
      if ($hex -ne $env:MK_VERIFIED_HASH) {throw 'Hash mismatch'}
      try { $sig = Get-AuthenticodeSignature -LiteralPath $file }
      catch { [Environment]::Exit(42) }
      if ($sig.Status -ne 'Valid' -or !$sig.TimeStamperCertificate -or !$sig.SignerCertificate) {
        [Environment]::Exit(42)
      }
      $sha = [Security.Cryptography.SHA256]::Create()
      $pin = [BitConverter]::ToString($sha.ComputeHash($sig.SignerCertificate.RawData)).Replace('-', '')
      if ($pin -ne $env:MK_VERIFIED_PUBLISHER) {throw 'Unexpected publisher'}
      if ([DateTimeOffset]::UtcNow.ToUnixTimeSeconds() -ge [long]$env:MK_VERIFIED_EXPIRY) {throw 'Metadata expired'}
      if ($env:MK_VERIFIED_INSTALL -eq 'yes') {
        if (Get-Process -Name MKCapture,mk-route-desktop,MKRoute,mk-route -ErrorAction SilentlyContinue) {
          throw 'Disable forwarding and close MK Route before installing'
        }
        $setup = Start-Process -FilePath $file -WorkingDirectory (Split-Path -LiteralPath $file) -PassThru -Wait
        if ($setup.ExitCode -ne 0) {throw 'Setup exited with an error'}
      }
    } finally { $stream.Dispose() }
  `;
  try {
    execFileSync(
      "C:\\Windows\\System32\\WindowsPowerShell\\v1.0\\powershell.exe",
      ["-NoProfile", "-NonInteractive", "-EncodedCommand", Buffer.from(script, "utf16le").toString("base64")],
      {
        windowsHide: true,
        stdio: ["ignore", "inherit", "pipe"],
        env: {
          ...process.env,
          MK_VERIFIED_FILE: file,
          MK_VERIFIED_SIZE: String(manifest.size),
          MK_VERIFIED_EXPIRY: String(manifest.expires),
          MK_VERIFIED_PUBLISHER: policy.signerSha256,
          MK_VERIFIED_HASH: manifest.sha256,
          MK_VERIFIED_INSTALL: run ? "yes" : "no",
        },
      },
    );
  } catch (error) {
    if (error.status === 42)
      throw Error("Invalid Authenticode signature or missing timestamp");
    if (process.env.MK_UPDATE_TEST === "1") console.error(error.status, error.stderr?.toString().slice(0, 1000));
    throw Error(
      "Windows verification or setup failed. Check the pinned signer, running apps and installer. Inspect recovery state.",
    );
  }
}

async function run() {
  const state = await read("state.json");
  validate(policy, state);
  if (action === "recover") {
    console.log(
      "Confirmed version",
      state.installed.join("."),
      "sequence floor",
      state.sequence,
    );
    if (state.pending) {
      console.log(
        "Unconfirmed version",
        state.pending.version.join("."),
        state.pending.digest,
      );
      console.log(
        "Verify installation and startup before confirming. If broken, stage a newer signed recovery release.",
      );
    } else console.log("No installation pending confirmation.");
    return;
  }
  if (action === "confirm") {
    check(
      state.pending && sequence === String(state.sequence),
      "Pending sequence mismatch",
    );
    // Human confirmation follows independent launch/forwarding/restoration checks.
    await persist(dir, {
      installed: state.pending.version,
      sequence: state.sequence,
    });
    console.log("Recorded operator confirmation");
    return;
  }
  if (action === "install") {
    check(
      /^[1-9][0-9]{0,15}$/.test(sequence),
      "Specify the approved sequence number",
    );
    const stage = join(dir, "stage-" + sequence);
    check(!(await lstat(stage)).isSymbolicLink(), "Linked stage");
    const m = admission(policy, state, await metadata(stage));
    check(String(m.sequence) === sequence, "Mismatched stage");
    const file = join(stage, setup);
    verifyWindows(file, m, false);
    await persist(dir, {
      installed: state.installed,
      sequence: m.sequence,
      pending: { version: m.version, digest: m.sha256 },
    });
    verifyWindows(file, m, true);
    console.log(
      "Check installed version, launch, forwarding and disable before confirming",
      m.sequence,
    );
    return;
  }
  const stage = action === "stage";
  if (stage) check(Windows, "Staging requires Windows x64 Authenticode");
  const temp = stage && (await mkdtemp(join(dir, "incoming-")));
  let keep = false;
  try {
    const m = admission(policy, state, await metadata(temp, policy.feed));
    console.log(
      "Update available",
      m.version.join("."),
      "sequence",
      m.sequence,
      "\n",
      m.notes,
    );
    if (stage) {
      const path = join(temp, setup);
      const digest = await fetchFile(new URL(setup, policy.feed), m.size, path);
      check(m.sha256 === digest, "Installer digest mismatch");
      verifyWindows(path, m, false);
      await rename(temp, join(dir, "stage-" + m.sequence));
      keep = true;
      console.log("Staged. No setup was launched.");
    }
  } finally {
    if (temp && !keep) await rm(temp, { recursive: true, force: true });
  }
}
try {
  await fd.writeFile(String(process.pid));
  await run();
} finally {
  await fd.close();
  await unlink(lock);
}
