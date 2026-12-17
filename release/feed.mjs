// Update metadata uses the same Ed25519 signature and installer envelope as src/update.rs.
import { createHash, createPublicKey, verify } from "node:crypto";
import { open, rename, writeFile } from "node:fs/promises";
import { join } from "node:path";
import { randomUUID } from "node:crypto";

export function check(ok, message) {
  if (!ok) throw Error(message);
}
export const sha = (bytes) => createHash("sha256").update(bytes).digest("hex");
const validHash = (v) => typeof v === "string" && /^[0-9a-f]{64}$/.test(v);
const natural = (v) => Number.isSafeInteger(v) && v >= 0;
const version = (v) =>
  Array.isArray(v) &&
  v.length === 3 &&
  v.every((n) => natural(n) && n <= 4294967295);
const compare = (a, b) => a[0] - b[0] || a[1] - b[1] || a[2] - b[2];

export function validate(policy, state) {
  check(["private", "stable"].includes(policy.channel), "Invalid channel");
  check(validHash(policy.signerSha256), "Invalid Authenticode certificate pin");
  const url = new URL(policy.feed);
  check(
    url.protocol === "https:" &&
      !url.username &&
      !url.password &&
      !url.search &&
      !url.hash &&
      url.pathname.endsWith("/"),
    "Invalid feed URL",
  );
  check(
    version(policy.installed) && natural(policy.sequence),
    "Invalid trusted baseline",
  );
  check(
    version(state.installed) &&
      natural(state.sequence) &&
      state.sequence >= policy.sequence &&
      compare(state.installed, policy.installed) >= 0,
    "Invalid local version state",
  );
  if (state.pending !== undefined) {
    check(
      version(state.pending.version) &&
        validHash(state.pending.digest) &&
        compare(state.pending.version, state.installed) > 0,
      "Invalid recovery journal",
    );
  }
  const key = createPublicKey(policy.publicKeyPem);
  check(key.asymmetricKeyType === "ed25519", "Invalid release key");
  return key;
}

function signed(bytes, signature, key, max) {
  check(
    bytes.length <= max &&
      signature.length === 64 &&
      verify(null, bytes, key, signature),
    "Untrusted metadata",
  );
  const object = JSON.parse(bytes.toString("utf8"));
  // The offline tool emits compact JSON. Reject duplicate keys and alternate encodings.
  check(
    bytes.equals(Buffer.from(JSON.stringify(object))),
    "Noncanonical metadata",
  );
  return object;
}

export function admission(
  policy,
  state,
  files,
  now = Math.floor(Date.now() / 1000),
) {
  const key = validate(policy, state);
  const bytes = files["manifest.json"];
  const m = signed(bytes, files["manifest.sig"], key, 4096);
  check(
    Object.keys(m).sort().join() ===
      "channel,expires,issued,platform,product,sequence,sha256,size,version",
    "Unexpected fields",
  );
  check(
    m.product === "com.mktweaks.route" &&
      m.platform === "windows-x86_64-nsis" &&
      m.channel === policy.channel,
    "Unexpected release",
  );
  check(
    natural(m.issued) &&
      natural(m.expires) &&
      m.issued <= now &&
      now < m.expires &&
      m.expires - m.issued <= 604800,
    "Expired or invalid time window",
  );
  check(
    natural(m.size) &&
      m.size > 0 &&
      m.size <= 256 * 1024 * 1024 &&
      validHash(m.sha256),
    "Invalid installer bounds",
  );
  check(
    version(m.version) &&
      natural(m.sequence) &&
      m.sequence > state.sequence &&
      compare(m.version, state.pending?.version ?? state.installed) > 0,
    "No newer release or rollback",
  );
  const notes = signed(files["notes.json"], files["notes.sig"], key, 32768);
  check(
    notes.manifest === sha(bytes) &&
      typeof notes.text === "string" &&
      notes.text.trim() &&
      !/[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f\u202a-\u202e\u2066-\u2069]/u.test(
        notes.text,
      ),
    "Invalid or mismatched release notes",
  );
  return { ...m, notes: notes.text };
}

export const bounds = {
  "manifest.json": 4096,
  "manifest.sig": 64,
  "notes.json": 32768,
  "notes.sig": 64,
};
export async function fetchFile(url, max, save) {
  const response = await fetch(url, {
    redirect: "error",
    credentials: "omit",
    headers: { "Accept-Encoding": "identity" },
    signal: AbortSignal.timeout(save ? 180000 : 15000),
  });
  check(
    response.status === 200 &&
      response.body &&
      ["identity", null].includes(response.headers.get("content-encoding")),
    "Feed request failed",
  );
  const header = response.headers.get("content-length");
  check(
    header === null || (natural(Number(header)) && Number(header) <= max),
    "Oversized response",
  );
  const file = save && (await open(save, "wx", 0o600));
  let size = 0;
  const chunks = [];
  const hash = createHash("sha256");
  try {
    for await (const chunk of response.body) {
      size += chunk.length;
      check(size <= max, "Excess bytes");
      if (file) {
        hash.update(chunk);
        await file.writeFile(chunk);
      } else chunks.push(chunk);
    }
    if (file) {
      check(size === max, "Truncated installer");
      await file.sync();
      return hash.digest("hex");
    }
    return Buffer.concat(chunks);
  } finally {
    if (file) await file.close();
  }
}

export async function metadata(directory, feed) {
  const files = {};
  for (const [name, cap] of Object.entries(bounds)) {
    const file = directory && join(directory, name);
    if (feed) {
      files[name] = await fetchFile(new URL(name, feed), cap);
      if (file) await writeFile(file, files[name], { flag: "wx", mode: 0o600 });
    } else {
      const fd = await open(file, "r");
      try {
        const b = Buffer.alloc(cap + 1);
        const { bytesRead } = await fd.read(b);
        check(bytesRead <= cap, "Oversized staged metadata");
        files[name] = b.subarray(0, bytesRead);
      } finally {
        await fd.close();
      }
    }
  }
  return files;
}

// Consume the sequence BEFORE launching setup. A crash cannot authorize a replay.
export async function persist(directory, data) {
  const temp = join(directory, randomUUID() + ".tmp");
  await writeFile(temp, JSON.stringify(data), {
    mode: 0o600,
    flag: "wx",
    flush: true,
  });
  await rename(temp, join(directory, "state.json"));
}
