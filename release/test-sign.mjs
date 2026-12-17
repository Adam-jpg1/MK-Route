import { generateKeyPairSync, verify } from "node:crypto";
import { mkdtempSync, writeFileSync, readFileSync, rmSync } from "node:fs";
import { join } from "node:path";
import { tmpdir } from "node:os";
import { execFileSync } from "node:child_process";
import { fileURLToPath } from "node:url";
import assert from "node:assert/strict";
const { publicKey, privateKey } = generateKeyPairSync("ed25519");
const dir = mkdtempSync(join(tmpdir(), "mk-test-"));
try {
  writeFileSync(join(dir, "MKRoute-Setup.exe"), "abc");
  writeFileSync(
    join(dir, "test.pem"),
    privateKey.export({ type: "pkcs8", format: "pem" }),
    { mode: 0o600 },
  );
  execFileSync(
    process.execPath,
    [
      fileURLToPath(new URL("./sign.mjs", import.meta.url)),
      "MKRoute-Setup.exe",
      "0.4.1",
      "2",
      "private",
      "test.pem",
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
  m[0] ^= 1;
  assert(!verify(null, m, publicKey, sig));
} finally {
  rmSync(dir, { recursive: true, force: true });
}
