// Offline release metadata generator. Never exports a private key.
import {
  createHash,
  createPrivateKey,
  sign,
  verify,
  createPublicKey,
} from "node:crypto";
import { readFileSync, writeFileSync, statSync } from "node:fs";
import { basename } from "node:path";
const [file, tag, sequence, channel, keyPath] = process.argv.slice(2);
if (
  !file ||
  basename(file) !== "MKRoute-Setup.exe" ||
  !/^\d+\.\d+\.\d+$/.test(tag) ||
  !["private", "stable"].includes(channel)
)
  throw Error(
    "Usage: node release/sign.mjs MKRoute-Setup.exe X.Y.Z SEQUENCE private|stable OFFLINE_KEY.pem [NOTES.txt]",
  );
const version = tag.split(".").map(Number);
const seq = Number(sequence);
if (
  !Number.isSafeInteger(seq) ||
  seq < 1 ||
  version.some((n) => n > 4294967295)
)
  throw Error("Invalid version or sequence");
const key = createPrivateKey(readFileSync(keyPath));
if (key.asymmetricKeyType !== "ed25519") throw Error("Expected Ed25519 key");
const size = statSync(file).size;
if (size < 1 || size > 256 * 1024 * 1024)
  throw Error("Installer size out of range");
const issued = Math.floor(Date.now() / 1000);
const bytes = Buffer.from(
  JSON.stringify({
    product: "com.mktweaks.route",
    channel,
    platform: "windows-x86_64-nsis",
    version,
    sequence: seq,
    issued,
    expires: issued + 3 * 86400,
    size,
    sha256: createHash("sha256").update(readFileSync(file)).digest("hex"),
  }),
);
const sig = sign(null, bytes, key);
if (!verify(null, bytes, createPublicKey(key), sig))
  throw Error("Self-verification failed");
writeFileSync("manifest.json", bytes, { flag: "wx" });
writeFileSync("manifest.sig", sig, { flag: "wx" });
// Optional detached notes leave the Rust manifest schema unchanged.
if (process.argv[7]) {
  const text = readFileSync(process.argv[7], "utf8");
  const notes = Buffer.from(
    JSON.stringify({
      manifest: createHash("sha256").update(bytes).digest("hex"),
      text,
    }),
  );
  if (
    !text.trim() ||
    notes.length > 32768 ||
    /[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f\u202a-\u202e\u2066-\u2069]/u.test(
      text,
    )
  )
    throw Error("Invalid release notes");
  writeFileSync("notes.json", notes, { flag: "wx" });
  writeFileSync("notes.sig", sign(null, notes, key), { flag: "wx" });
}
