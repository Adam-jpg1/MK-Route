# Operator-managed updates

No production keys, trusted server or active update feed ship with MK Route. The desktop does not silently check for updates or run setup. These Node 24 tools support controlled Windows x64 deployments. Keep rollout paused until signed staging, publisher identity, interrupted installation and recovery have passed on supported builds.

## Sign on isolated release infrastructure

1. Provision an Authenticode code-signing certificate through an approved provider with a protected key and timestamp service. Use a restricted release identity and Windows SDK signtool. Keep signing credentials out of source, pull request jobs, app resources and the Cloudflare Worker.
2. Build the shipping configuration without the CI automation argument. Sign the app, CLI and helper **before** building their installer or checksum manifests. Configure Tauri's Windows signing integration in the protected release build so repackaging cannot overwrite the signed executable. Sign the final NSIS installer, verify each artifact independently, then validate the installed executable's signature on a clean VM. Preserve upstream driver signatures.
3. Example for a signing identity already in the release account's Windows certificate store, with the approved timestamp URL and certificate thumbprint supplied by that environment. The SHA-1 thumbprint selects a certificate. Signing uses SHA-256.

```powershell
signtool sign /sha1 $env:MK_CERT_THUMBPRINT /fd SHA256 /tr $env:MK_TIMESTAMP_URL /td SHA256 MKRoute-Setup.exe
if ($LASTEXITCODE) { throw 'Signing failed' }
signtool verify /pa /all /v MKRoute-Setup.exe
if ($LASTEXITCODE) { throw 'Verification failed' }
$cert = (Get-AuthenticodeSignature -LiteralPath .\MKRoute-Setup.exe).SignerCertificate
[BitConverter]::ToString([Security.Cryptography.SHA256]::Create().ComputeHash($cert.RawData)).Replace('-','').ToLowerInvariant()
```

4. Use an independent Ed25519 release key on the offline signing host. Protect its PKCS#8 PEM with restricted storage. Export only the SPKI public PEM. Compare the publisher certificate SHA-256 above against an independently approved pin. A public key supplied by the update origin is never sufficient to establish trust.
5. In a fresh private directory containing only the verified installer and UTF-8 release notes, run the following with a new version and strictly increasing integer sequence. Substitute the tool and key paths. Never reuse a sequence, even after withdrawing a release.

```sh
node /trusted/release/sign.mjs MKRoute-Setup.exe 0.4.1 2 private /offline/release.pem NOTES.txt
```

6. Verify all outputs before publishing atomically under one approved HTTPS path. The feed consists of MKRoute-Setup.exe, manifest.json, manifest.sig, notes.json and notes.sig. Both signatures are detached raw Ed25519. The existing Rust admission format stays unchanged. Notes bind to SHA-256 of the exact signed manifest bytes. Three-day metadata validity requires regular issuance as appropriate. Never edit a signed JSON file. Upload no secrets. Rotate pinned keys through an independently trusted operator channel. No infrastructure is deployed by this command.

## Enroll a trusted operator

Run from a verified checkout using a trusted Node 24 x64 installation in a clean Windows environment. Use a dedicated local operator account. Restrict the directory, ancestors, scripts and interpreter against untrusted writes. Do not use a shared folder, junction, network share, unverified script copy or untrusted policy. Only an administrator using independent installation records should provision the following two files. Pin the release origin and keys before contacting the feed.

Example policy.json structure, using deliberately unusable placeholders. Replace the baseline with the actual installed version and last accepted sequence. The public key value is a PEM string with JSON-escaped newlines. The certificate pin is 64 lowercase hexadecimal characters.

```json
{
  "feed": "https://updates.invalid/route/private/",
  "channel": "private",
  "publicKeyPem": "REPLACE_WITH_TRUSTED_SPKI_PEM",
  "signerSha256": "REPLACE_WITH_TRUSTED_CERTIFICATE_SHA256",
  "installed": [0, 4, 0],
  "sequence": 1
}
```

Initialize state.json **once** beside policy.json with the same baseline. Preserve it on upgrades. Missing or malformed files block the operation. Never recreate the counter from downloaded data.

```json
{"installed":[0,4,0],"sequence":1}
```

## Check, stage and recover

Use PowerShell on Windows x64. Commands below illustrate separate decisions and are not a script to run unattended.

```powershell
$root = 'C:\MKRouteTrusted'
node release/update.mjs check $root
node release/update.mjs stage $root
```

Check verifies signed metadata and release notes. Stage also downloads a bounded installer without redirects and verifies its exact digest, trusted Authenticode status, timestamp presence and signer pin. Inspect the notes and sequence. Disable forwarding, close MK Route and preserve local settings before approving a version. Only the explicit install command launches interactive setup. It verifies the staged files again and locks the executable against writes and deletion during execution.

```powershell
node release/update.mjs install $root 2
node release/update.mjs recover $root
```

If startup, version, direct connectivity, capture disable and restoration have been verified independently, record the operator decision.

```powershell
node release/update.mjs confirm $root 2
```

**Interruption policy.** Recover only inspects the journal. It never launches a program. A pending record consumes its sequence even if setup was canceled. Confirm only after independent verification. For a broken install, publish a known-good source revision rebuilt with a higher version and sequence and fresh signatures. Repeat check, stage and install. Never downgrade the stored floor. A stale update.lock requires manual review of its PID, live Node and installer processes and staged files before removing that specific lock. Keep backups and audit records outside the update directory. This is operator-assisted forward recovery. Automatic rollback, power-loss guarantees and resistance to tampering by the trusted operator remain unverified.

## Tests

Run `node release/test-sign.mjs` with disposable keys. It covers signing, metadata, channel, replay, expiry, release-note substitution, mocked HTTP response limits, failed unsigned installation and pending-state confirmation. Windows runners exercise the Authenticode rejection branch. Real HTTPS hosting, successful Authenticode installation, key rollover and power interruption require signed private release fixtures.
