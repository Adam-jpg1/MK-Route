**Private beta** · [Start here](START-HERE.md) · [Live results](benchmarks/OBSERVATIONS.md) · [Benchmark methods](benchmarks/REPORT.md) · [Security review](SECURITY-REVIEW.md)

> **Current version 0.5 RC** · [Windows capture, test harness and routing](BETA.md) · [Relay operations](ops/README.md) · [Compatibility](GAMES.md). The following guide covers the preserved explicit-adapter mode. [Private release gates](RELEASE.md) [Latest validation](VALIDATION.md)

# MK Route • explicit application adapter

Experimental Windows x64 adapter for controlled applications with a configurable server endpoint. Private lab mode requires no account. Licensed ingress requires an [access code](START-HERE.md). No ads, purchases or subscriptions are active. **No game has been validated.** This mode requires an application to connect to the local adapter. See the separate capture guide above for the 0.5 integration. [Original measurement lab and SQLite history](PHASE1.md) remain independent of application traffic.

## First test on Windows

Get the MKRoute-0.5-RC-x64 artifact from a successful [Actions build](https://github.com/Adam-jpg1/MK-Route/actions). Extract it. MKRoute-Setup.exe installs the UI, MKRoute.exe runs it directly with WebView2, and target/release/mk-route.exe is the separate operator CLI. Use a private folder accessible only to your user for credentials. For a local exercise run the following in PowerShell from the extracted folder. This creates keys only once per empty directory.

```powershell
$cli = (Resolve-Path .\target\release\mk-route.exe).Path
$env:MK_CREDENTIALS = "$env:LOCALAPPDATA\MKRouteLab"
New-Item -ItemType Directory -Path $env:MK_CREDENTIALS
Push-Location $env:MK_CREDENTIALS
& $cli init
Pop-Location
$env:MK_FORWARD = "127.0.0.1:41403"
$relay = Start-Process $cli -ArgumentList "forward 127.0.0.1:41403 127.0.0.1:41401" -PassThru
.\MKRoute.exe
```

Start a test destination in another terminal with Python 3. It capitalizes each message.

```powershell
python -c "import socket as s; u=s.socket(2,2); u.bind(('127.0.0.1',41401)); exec('while True:\n d,a=u.recvfrom(2000); u.sendto(d.upper(),a)')"
```

Refresh the application list. Select the full path of the Python interpreter (`python -c "import sys; print(sys.executable)"`). Click **Save & arm**. Run this client with that same executable.

```powershell
python -c "import socket as s; u=s.socket(2,2); u.settimeout(5); u.sendto(b'mk route',('127.0.0.1',41402)); print(u.recv(2000))"
```

Expect MK ROUTE and two UDP transfers. This manual example has no speed claim. A profile matches all instances of that executable. Avoid general-purpose interpreters outside testing. Paths persist locally in WebView storage, with a maximum of 32. Re-arm after restarting MK Route. While armed, matching launches are admitted on first traffic. Default-folder game hints indicate file presence only.

Restore the original destination in the client before disabling. Click **Disable**, exit the echo process and use `Stop-Process -Id $relay.Id`. No routes, DNS, firewall settings, drivers or services are changed. An app still pointed at loopback cannot connect after shutdown. Reconnect after failure or sleep. A fresh flow can use a restarted relay. Public source IP or port changes may break active sessions. No silent mid-session failover.

## Transport and selection

The local listener accepts IPv4 127.0.0.1 only, via TCP and UDP on one port. Windows IP Helper GetExtendedTcpTable/GetExtendedUdpTable provides owning PID. TCP checks the tuple at accept. UDP checks unique local port ownership on both send and return, plus the original PID. QueryFullProcessImageNameW matches the executable path. Ambiguous ownership fails closed. Table snapshots race port reuse, cannot attest file authenticity and are not a security boundary against hostile local software. IPv6 works at the QUIC and destination socket layers by design, pending validation. The Linux adapter accepts only a loopback test peer with the literal profile local-test-only and lacks PID isolation.

[WFP redirection](https://learn.microsoft.com/en-us/windows-hardware/drivers/network/using-bind-or-connect-redirection) is the candidate for broader support after signed kernel callout and privileged-service work. [WinDivert](https://reqrypt.org/windivert-doc.html) needs admin, a signed driver, LGPL/GPL compliance and separate flow correlation. [Wintun](https://www.wintun.net/) is a layer-3 adapter needing separate per-app policy and review of binary redistribution terms. This version ships none of them. No elevated packet capture, injection or anti-cheat interaction. Table lookups and per-flow handshakes have measurable cost.

Each accepted flow gets a distinct [Quinn](https://docs.rs/quinn/) QUIC connection over UDP with TLS 1.3, a private trust root and a random 32-byte client credential inside the encrypted stream. Address validation precedes handshake admission. No 0-RTT. QUIC handles packet replay and ordered stream bytes. UDP uses unreliable DATAGRAM frames and preserves application duplicates and potential reordering. Maximum application datagram 1100 bytes. Larger packets are rejected, without fragmentation support. A connected destination socket per flow supplies return mapping. TCP is split into two connections bridged by a bidirectional stream. No original source identity at the server.

Manual mode explicitly requests the configured relay. **Only for a controlled UDP byte-echo destination**, set MK_AUTO_ECHO to its numeric IP:port before starting the UI. Never enable it on arbitrary services. The relay confirms the configured target and checks capacity. The client compares 40 random byte echoes over synchronized direct and tunneled paths, including transport processing. Admission requires at least 38 relay replies, no higher loss, lower median/mean/p95/EWMA, jitter within 2 ms, and at least 16 wins by over 5 ms in each half. Failure or insufficient evidence keeps direct via the local adapter. Direct TCP in this mode uses the same destination based on UDP evidence only. Selection is pinned for the entire armed interval. Re-arm to measure again. This is conservative entry hysteresis with a session-long hold, without continuous prediction, historical scoring or fleet discovery. The dashboard's separate Phase 1 report is never used to switch traffic.

## Private Linux deployment

Build with `docker build -t mk-route:dev .` on a build host. Alternatively run `cargo build --release --locked` on compatible x86-64 Linux, copy target/release/mk-route into an empty directory with Dockerfile.runtime and build there using `docker build -f Dockerfile.runtime -t mk-route:dev .`. Use a small VPS only after validation. No paid infrastructure was provisioned.

1. Run `mk-route init` in a dedicated empty directory with restrictive permissions. Mount the directory read-only with UID 65532 able to read it. Only share relay.der and client.key via a secure channel with the authorized client. Never transfer server.key to a client. Configure MK_CREDENTIALS as the absolute client directory and MK_FORWARD as the relay IP:port. Rotate all credentials on exposure by replacing the set and restarting.
2. Set DEST to one operator-approved public IP:port where you have permission to forward **both UDP and TCP**. The client cannot supply destinations. Block access to private networks, cloud service ranges, metadata and all other destinations at the host firewall as defense in depth. Allow UDP ingress only from trusted client addresses. Never publish the Phase 1 echo lab.
3. Run the example below after setting KEYS and DEST. Use a dedicated relay instance per trust group. Monitor stderr JSON every ten seconds for bytes, active flows, errors and rejections. Remove unhealthy hosts manually and restart clients. No public control endpoint exists.

```sh
docker run -d --name mk-route --restart on-failure:5 --read-only --cap-drop ALL \
  --security-opt no-new-privileges --memory 256m --cpus 1 --pids-limit 64 \
  -p 41403:41403/udp -v "${KEYS:?}:/keys:ro" -e MK_CREDENTIALS=/keys \
  mk-route:dev forward 0.0.0.0:41403 "${DEST:?}"
```

One shared client secret per instance. No individual revocation. Admission limit 64 verified-address attempts/sec, 32 concurrent flows, 6 s handshake/auth deadline, 15 s QUIC idle, 30 s application idle in relay mode. Aggregate fixed-window ceiling 2 MB/s and 5000 transfers/s across both directions, exceeding either closes affected flows. Counts are application payload, excluding headers, retransmissions and probes. UDP outbound queue 64 per local mapping. No automatic IP migration. The listener cannot defend against volumetric attack. Keep it private. Secrets are files protected by OS permissions, without OS vault integration.

**Cost model** at 100 kb/s combined application traffic per player, 20 average concurrent players per VPS, 30 days, 20% assumed transport allowance and one billed outbound copy, estimate 778 GB outbound/month/VPS. At an illustrative $6–10/month with 1 TB outbound included, two cost $12–20/month, three $18–30/month. Excludes tax, IPv4 fees, monitoring, overages and regional premiums. Capacity and pricing are assumptions. Check actual billing and load before deployment.

## Reproduction and release gates

Run `cargo test --locked`, `bash smoke.sh`, `cargo build --release --locked`, `python pipeline.py` and on Linux `timeout 50 python3 emulate.py`. Windows tests also use Node.js. Emulation uses real sockets with application-layer delay, seeded loss and serialization delay. Set DELAY_MS, JITTER_MS, LOSS (fraction), KBPS to vary conditions. Assertions expect defaults. It does not model a shared queue. CI builds the UI and NSIS installer, tests the engine on Windows and Linux, checks Windows install/start/uninstall and audits both Rust lockfiles and npm. See [validation notes](VALIDATION.md).

Unsigned development software may trigger SmartScreen. Verify provenance and organization policy before installing. Do not disable protections. Before distribution obtain a trusted Authenticode signing identity in a hardware or hosted signing service, sign and timestamp executables before packaging, sign the NSIS installer and verify signatures with SignTool /pa. No signed update system yet.
