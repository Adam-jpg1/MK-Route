import { generateKeyPairSync, verify, sign } from "node:crypto";
import {
  mkdtempSync,
  mkdirSync,
  writeFileSync,
  readFileSync,
  rmSync,
} from "node:fs";
import { join } from "node:path";
import { tmpdir } from "node:os";
import { execFileSync } from "node:child_process";
import { fileURLToPath } from "node:url";
import assert from "node:assert/strict";
import { admission, fetchFile, metadata, persist, sha } from "./feed.mjs";
const { publicKey, privateKey } = generateKeyPairSync("ed25519");
const dir = mkdtempSync(join(tmpdir(), "mk-test-"));
try {
  writeFileSync(join(dir, "MKRoute-Setup.exe"), "abc");
  writeFileSync(
    join(dir, "test.pem"),
    privateKey.export({ type: "pkcs8", format: "pem" }),
    { mode: 0o600 },
  );
  writeFileSync(join(dir, "release.txt"), "Release notes");
  execFileSync(
    process.execPath,
    [
      fileURLToPath(new URL("./sign.mjs", import.meta.url)),
      "MKRoute-Setup.exe",
      "0.4.1",
      "2",
      "private",
      "test.pem",
      "release.txt",
    ],
    { cwd: dir },
  );
  const m = readFileSync(join(dir, "manifest.json"));
  const sig = readFileSync(join(dir, "manifest.sig"));
  assert(verify(null, m, publicKey, sig));
  assert.equal(
    JSON.parse(m).sha256,
    "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad",
  );
  const files = await metadata(dir);
  const policy = {
    channel: "private",
    installed: [0, 4, 0],
    sequence: 1,
    signerSha256: "a".repeat(64),
    feed: "https://updates.invalid/private/",
    publicKeyPem: publicKey.export({ type: "spki", format: "pem" }),
  };
  const result = admission(policy, policy, files);
  assert.equal(result.notes, "Release notes");
  assert.equal(result.sequence, 2);
  for (const change of [
    { channel: "stable" },
    { installed: [0, 4, 1] },
    { sequence: 2 },
    { feed: "http://updates.invalid/" },
  ])
    assert.throws(() =>
      admission({ ...policy, ...change }, { ...policy, ...change }, files),
    );
  for (const [name, bytes] of Object.entries(files)) {
    const tampered = Buffer.from(bytes);
    tampered[0] ^= 1;
    assert.throws(() =>
      admission(policy, policy, { ...files, [name]: tampered }),
    );
  }
  const badNotes = Buffer.from(
    JSON.stringify({ manifest: "f".repeat(64), text: "Other release" }),
  );
  assert.throws(
    () =>
      admission(policy, policy, {
        ...files,
        "notes.json": badNotes,
        "notes.sig": sign(null, badNotes, privateKey),
      }),
    /mismatched/,
  );
  for (const when of [result.issued - 1, result.expires])
    assert.throws(() => admission(policy, policy, files, when), /time window/);

  const originalFetch = globalThis.fetch;
  try {
    globalThis.fetch = async (url, options) => {
      assert.equal(options.redirect, "error");
      return new Response(files[url.pathname.split("/").at(-1)] ?? "abc");
    };
    const downloaded = await metadata(null, policy.feed);
    assert.equal(admission(policy, policy, downloaded).sequence, 2);
    assert.equal(
      await fetchFile(new URL("setup", policy.feed), 3, join(dir, "staged")),
      result.sha256,
    );
    assert.equal(sha(readFileSync(join(dir, "staged"))), result.sha256);
    await assert.rejects(
      fetchFile(new URL("setup", policy.feed), 4, join(dir, "short")),
      /Truncated/,
    );
    await assert.rejects(fetchFile(new URL("setup", policy.feed), 2), /Excess/);
    globalThis.fetch = async () => new Response(null, { status: 302 });
    await assert.rejects(metadata(null, policy.feed), /request failed/);
  } finally {
    globalThis.fetch = originalFetch;
  }
  writeFileSync(join(dir, "policy.json"), JSON.stringify(policy));
  const pending = {
    installed: policy.installed,
    sequence: 2,
    pending: { version: result.version, digest: result.sha256 },
  };
  await persist(dir, {
    installed: policy.installed,
    sequence: policy.sequence,
  });
  const stage = join(dir, "stage-2");
  mkdirSync(stage);
  for (const [name, bytes] of Object.entries(files))
    writeFileSync(join(stage, name), bytes);
  writeFileSync(join(stage, "MKRoute-Setup.exe"), "abc");
  assert.throws(() => admission(policy, pending, files), /rollback/);
  const cli = fileURLToPath(new URL("./update.mjs", import.meta.url));
  const run = (...args) =>
    execFileSync(process.execPath, [cli, args[0], dir, ...args.slice(1)], {
      encoding: "utf8",
      env: { ...process.env, MK_UPDATE_TEST: "1" },
      stdio: "pipe",
    });
  assert.throws(
    () => run("install", "2"),
    (error) => {
      const msg = error.stderr.toString();
      if (process.platform === "win32" && process.arch === "x64")
        return msg.includes("Invalid Authenticode signature");
      return msg.includes("Requires Windows x64");
    },
  );
  assert.equal(JSON.parse(readFileSync(join(dir, "state.json"))).sequence, 1);
  await persist(dir, pending);
  assert.match(run("recover"), /Unconfirmed version/);
  assert.throws(() => run("confirm", "3"));
  assert.match(run("confirm", "2"), /Recorded/);
  assert.match(run("recover"), /No installation pending/);
  assert.deepEqual(JSON.parse(readFileSync(join(dir, "state.json"))), {
    installed: [0, 4, 1],
    sequence: 2,
  });
  assert.throws(() => run("confirm", "2"));
  m[0] ^= 1;
  assert(!verify(null, m, publicKey, sig));
} finally {
  rmSync(dir, { recursive: true, force: true });
}
