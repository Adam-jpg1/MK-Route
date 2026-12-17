# MK Route • network lab 0.1

Phase 1 benchmark mode for a private test network. Measures UDP echo traffic only. No game packets are routed. No game, region or performance improvement is certified.

## Reproduce

Use stable Rust with a C compiler for bundled SQLite. Run `cargo test --locked` then `bash smoke.sh` on Linux with Python 3. The script creates an ephemeral test key and starts two loopback processes. For manual testing, build with `cargo build --release --locked` and run the following from the repository in one shell.

```sh
umask 077
export MK_KEY_FILE="$PWD/lab.key"
openssl rand 32 > "$MK_KEY_FILE"
export MK_TARGET=127.0.0.1:40551 MK_RELAY=127.0.0.1:40552
target/release/mk-route echo "$MK_TARGET" &
echo_pid=$!
target/release/mk-route relay "$MK_RELAY" "$MK_TARGET" &
relay_pid=$!
target/release/mk-route bench
kill "$echo_pid" "$relay_pid"
```

For separate hosts, bind to private interface addresses. Restrict UDP ingress to test peers and provision identical raw keys through a protected channel with user-only read access. Use numeric IP:port pairs (bracket IPv6). Synchronize clocks. The relay target must match MK_TARGET. To test containers, build with `docker build -t mk-route .` and run each role with the same CLI arguments, a read-only key mount readable by UID 65532, MK_KEY_FILE set to its container path, private networking and CPU/memory limits. Leave keys outside the build context.

## Windows desktop

Install Rust MSVC x64, Visual Studio C++ build tools, WebView2 and Node 24. Run `npm ci`, `npm run build`, then `npx tauri build --bundles nsis`. Actions targets unsigned MKRoute-Setup.exe and MKRoute.exe. The latter still needs WebView2. Launch from PowerShell with the lab running and environment inherited, for example

```powershell
$env:MK_KEY_FILE = "C:\Private\lab.key"
$env:MK_TARGET = "192.168.1.20:40551"
$env:MK_RELAY = "192.168.1.21:40552"
.\MKRoute.exe
```

No driver or elevation needed for measurements. No network settings changed. SQLite stores timing data without payloads in route.db under the working directory for CLI or local app data/com.mktweaks.route for desktop. History shows the latest 50 runs. Delete the database while closed to clear all records. No automatic updates.

## Architecture and limits

React → two argument-free Tauri commands → Rust UDP probes and SQLite. Two threads sample concurrently at 100 ms after each response or timeout. Each probe has a random 64-byte challenge. XChaCha20-Poly1305 protects message type, timestamp and contents with random 192-bit nonces. The relay unwraps a fixed-size request and forwards the inner encrypted echo to its configured endpoint. All three peers share trust. Servers reject stale frames outside ±10 seconds and cache accepted nonces in memory. A restart loses replay state. The 100 accepted frames/sec global cap and serial relay are for one lab client. No forward secrecy, durable replay store, per-client isolation, automatic key rotation or public deployment.

Missed probes include invalid responses, socket failures and 500 ms timeouts. Jitter means mean absolute delta between successful RTTs. Percentiles use nearest rank. Relay candidacy requires 32 of 40 ordinal pairs faster by over 5 ms, at least 38 relay responses, no higher miss rate and lower mean, p95 and EWMA (α=0.2). Version 0.2 synchronizes sample starts and ignores late replies until timeout. It also requires a lower median and limits additional jitter to 2 ms. This heuristic has no calibrated confidence. No switch is performed.
