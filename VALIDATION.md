# 0.5 private release candidate f515ac5

[Windows installer and portable ZIP](https://github.com/Adam-jpg1/MK-Route/actions/runs/50187214067/artifacts/17179065078) · [Relay source](https://github.com/Adam-jpg1/MK-Route/actions/runs/50187214067/artifacts/17176853829) · [Build evidence](https://github.com/Adam-jpg1/MK-Route/actions/runs/50187214067) · [Capture evidence](https://github.com/Adam-jpg1/MK-Route/actions/runs/50187214111)

The Windows-only ZIP SHA-256 is `bc7d61bf0c13673656ba299d10d5de8817d5d347786d2cf5118d8cd9265cf3ce`. Artifacts require GitHub access and expire. These are unsigned testing builds. Authenticate the workflow and compare archive hashes before extracting.

## Development log and acceptance

- 6b54b9d introduced MK Tweaks entitlement integration, short-lived grants, operator controls, desktop access and modes, deployment and release tools. f515ac5 corrected Windows rejection reporting for unsigned packages after the first CI failure. No production deployment, payment changes or public release.
- Passed locally and on hosted Linux with real Worker logic, a SQLite D1 substitute, simulated throttling, Python synchronization and encrypted Rust forwarding. Invalid, legacy, over-limit and revoked traffic failed as expected. This fixture exercised UDP. The Windows licensed path against a live Worker remains pending.
- Passed on Windows Server 2022 and 2025 with live WinDivert, selected and control traffic, TCP and UDP, IPv4 and IPv6, repeated operations and crash recovery in a lab. The stock installer completed three launch/uninstall cycles. A separate automation package completed three cycles and tested the installed UI, saved activation, history, restart, discovery and provisioned login lock. DPAPI round trip and cross-origin rejection used an offline response fixture.
- Passed 15 engine tests, container exercise, stability suite, both Cargo audits and npm dependency checks. See [security review](SECURITY-REVIEW.md). No independently certified security audit.
- [0.5 measurements and raw trials](benchmarks/RC05.md) include 30 faults, four randomized runs and 12,000 streams. Results vary under load. [Prior synthetic matrix](benchmarks/REPORT.md) and [concurrency evidence](benchmarks/load.md) remain separate. No competitor or gameplay measurements.
- Pending engineering includes safe multi-destination game discovery and ownership across process reuse, global license quotas and usage, customer relay provisioning, integrated signed update recovery, startup/tray preferences and complete diagnostics. Current admin tools are terminal based. Treat manually approved endpoints as the capture boundary.
- Before public release, authorize [isolated Worker staging](cloud/README.md), then [test hosts](ops/README.md) with [licensed ingress](control/README.md). Use [desktop provisioning](START-HERE.md), test revocation and network outage, then verify actual WAN performance and costs. Complete [signing and update tests](release/README.md), driver distribution review, disposable Windows 10/11 hardware acceptance via Validate.cmd, sleep, reboot and network changes. Obtain [game clearance and evidence](GAMES.md) and review [launch drafts](launch/README.md). No personal PC is required now.

[Combined kit with capture helper and validation utility](https://github.com/Adam-jpg1/MK-Route/actions/runs/50187214067/artifacts/17177464169) has workflow-reported archive SHA-256 `8525473d94bdcc12d96346263bbe56fbb798a478abcd32beb4d7dc057e7503f0`. All seven jobs passed. The following results are historical.

---

# Private engineering beta f4a25e8

[Download the combined private kit](https://github.com/Adam-jpg1/MK-Route/actions/runs/50149443913/artifacts/17160419024) · [Build and checksums](https://github.com/Adam-jpg1/MK-Route/actions/runs/50149443913) · [Windows capture evidence](https://github.com/Adam-jpg1/MK-Route/actions/runs/50149443969)

The uploaded archive SHA-256 is `6b6f79ebc1f49c4372504bcf8da4df31ae7423910010568e3d24b10b68c5169f`. GitHub artifacts expire. Verify the trusted run before extracting. This unsigned private build has no public release approval. See [setup, troubleshooting and privacy](START-HERE.md).

All five build jobs and both capture jobs passed. The stock installer completed three install, launch and uninstall cycles. A separate automation build completed three cycles, including a desktop run with relay checks, saved activation, crash recovery, restart and profile removal. The kit includes only the stock build. The helper used live WinDivert on Windows Server 2022 and 2025, with five clean activation cycles per address family, crash and removal tests. Thirteen Rust tests passed, both Cargo audits passed, and npm reported zero vulnerabilities. [Security findings](SECURITY-REVIEW.md) remain applicable.

The [controlled transport report and raw data](benchmarks/OBSERVATIONS.md) cover the comparable 30-failure trials and additional seeded faults. Continuous delivery and request-response tests use different sampling. The hosted stop-and-wait test recorded 266 ms to the first successful reply. The continuous test recorded 147 ms median and 219 ms p95. Healthy hosted p95 loopback RTTs were 0.130 ms direct, 0.383 ms single relay and 0.410 ms with a standby path. These measurements exclude Windows interception. [Load tests](benchmarks/load.md) expose substantial scheduling shortfall and loss at high concurrency. [Synthetic policies](benchmarks/REPORT.md) do not establish competitor performance.

The latest report supplements the earlier results below. No external infrastructure, Windows client hardware or live games were used. Require individual credentials, full destination support, protected signing and updates, physical Windows 10/11 verification, real WAN capacity tests and authorized game trials before reconsidering distribution.

---

# Private validation report for 03dbc82

The [packaging workflow](https://github.com/Adam-jpg1/MK-Route/actions/runs/50000453109) and [capture workflow](https://github.com/Adam-jpg1/MK-Route/actions/runs/50000452968) passed all six jobs. The unsigned [desktop package](https://github.com/Adam-jpg1/MK-Route/actions/runs/50000453109/artifacts/17090738177) and [capture kit](https://github.com/Adam-jpg1/MK-Route/actions/runs/50000452968/artifacts/17090677430) are temporary GitHub Actions artifacts.

## Controlled Windows results

The stock installer passed installation, launch, uninstall and reinstall. A separate disposable automation build exercised the controls, including relay discovery against a two-entry local approval list, status, authenticated history, diagnostics, explicit and transparent forwarding, abnormal exit, restoration and restart. Windows Server 2022 and 2025 VMs exercised live WinDivert handles, UDP and TCP, IPv4 and IPv6, selected and unrelated traffic, helper shutdown and removal. Rust tests passed 10 of 10. Both Rust audit steps passed and npm reported zero vulnerabilities.

## Linux fault injection

For each build run the following concurrently on an isolated Linux host from the project root. The earlier run used the previous transport before 03dbc82. Each used real local QUIC processes, synthetic wire faults and 30 alternating ingress kills and blackholes.

```sh
cargo build --locked --release
MK_STREAMS=12000 python3 benchmarks/cycles.py > streams.log 2>&1 &
streams=$!
MK_CYCLES=30 python3 benchmarks/soak.py > recovery.log 2>&1
recovery=$?
wait "$streams" && test "$recovery" = 0
```

| Observed over 393.4 s | Earlier run | 03dbc82 |
| --- | ---: | ---: |
| Sent | 38,731 | 38,720 |
| Delivered | 33,757 | 37,284 |
| Missing at final sample | 12.84% | 3.71% |
| Rejoins | 30 | 30 |
| Switches | 34 | 37 |
| Extra application datagram copies | 52 | 72 |
| Destination-visible source sockets | 1 | 1 |
| Duplicate or out-of-order deliveries | 0 | 0 |

The newer run observed fewer missing packets with more copies and switches. Each build had one trial. Timing, packet counts and injected faults differed, so these results cannot establish a general improvement. Both restart guards passed. In the separate hosted paths_test.py scenario, the first successful reply arrived 527 ms after terminating the primary. Loss and interruptions remain possible.

The new TCP run showed 9 adapter and 7 relay descriptors at both 100 and 12,000 streams. RSS in KiB changed from 5,296 to 5,536 and 5,464 to 5,848 respectively. Active streams returned to zero. Longer allocator profiling is still required.

Hosted Linux loopback p95 round-trip times over 1,000 packets per mode were 0.281 ms direct, 1.018 ms single relay and 1.199 ms with a standby path and common egress. These exclude Windows interception. Neither a physical processing budget nor a WAN gaming benefit has been verified.

## Release decision

Keep the build private. [Endpoint approval](BETA.md#approved-destination-discovery) pins one destination per activation. Automatic game server discovery and multi-destination forwarding remain open. Complete [release gates](RELEASE.md), including individual credential revocation, signing, protected updates, physical Windows lifecycle checks, private WAN trials and approved game testing before public distribution.

---

# Development status • 0.2

## Audit and fixes

The original 0.1 build passed all four unit tests, both 40-packet echo paths, TypeScript/Vite and npm audit before editing. Source and configuration review found a fixed-size challenge protocol with a shared key, timestamp window, in-memory replay cache and serial relay. It could not forward arbitrary application payloads, provide flow identity or account for sessions. Echo latency includes encryption and endpoint processing. It says nothing about the latency of a different destination. Late replies could consume subsequent samples and loss could desynchronize ordinal comparisons. Updated the timeout loops to match challenges and paired starts. Phase 1 remains restricted to a trusted lab. The QUIC adapter is a separate path.

## Observed

* Linux release loopback with transformed destination payloads, 128-byte sequential messages. In one run direct p95 was 0.049 ms (100 requests) and tunneled p95 was 0.178 ms (300 requests). No missing replies in those samples. Same host, no Windows classification. This is whole round-trip time, not a measurement of production processing cost.
* Native Windows GitHub runner, initial 0.2 engine a160407, direct p95 0.037 ms vs 0.246 ms through QUIC. The pipeline assertions passed, then teardown failed due to the Windows working-directory lock. The harness now changes back before removing its temporary directory.
* Linux application-layer emulation, 40 pairs each. Healthy direct mean 0.80 ms vs 0.99 ms relay, chose direct. With 18 ms injected on the direct leg, direct mean 18.94 ms vs 1.08 ms relay, chose relay. Follow-up application payload returned on each selected path. No WAN or competitor inference.
* Tests include invalid authentication, malformed ingress, restricted IPs, capacity limits, loss/spike simulations, two UDP mappings, legitimate duplicated and reverse-numbered messages, 1100/1101 byte boundary, 64 KiB TCP half-close, relay kill, direct-path continuity and fresh-flow recovery. Test sizes are engineering samples. No sustained saturation claim.
* Docker runtime-only image built locally and ran credential initialization as a non-root user without networking. The full local multi-stage build exceeded ephemeral disk while copying the Rust layer. No VPS or public relay was launched.

## Outstanding

Check the latest GitHub Actions run for packaging and audit outcomes. Windows hosted CI does not cover physical Windows 10/11 clients, manual WebView control use, real games, anti-cheat, installed-game coverage, long sessions, PID/port reuse races, interface transitions, suspend/resume, interrupted setup or uninstall, or all WebView2 installation states. No driver/service exists to restore. Active connections may stall or close on outage. The adapter cannot redirect arbitrary destinations or change an app's configured server back automatically.

Before public beta, validate WFP flow classification and signing requirements for transparent per-game routing, test OS and game compatibility, invest in credential isolation, independent security review, per-client quotas, relay fleet health and failover, and measure CPU, memory, packet replay, congestion, tail latency and real-world benefit on multiple networks. The sub-millisecond target remains unverified under representative load.

## 0.3 controlled engineering trials

The optional capture helper changes the scope of the 0.2 adapter. See [the private integration guide](BETA.md) for test instructions. The new driver-based test uses fresh UDP and TCP sockets to the normal test endpoint on Windows, then compares the client's port with the destination's observation. The IPv6 trial uses IPv6 endpoints over IPv4 QUIC. Both runs also check an 1100-byte UDP round trip, rejection at 1101, normal disable and crash recovery. An independent PowerShell process checks direct UDP isolation on IPv4. The report from the authenticated relay contains aggregate bytes and UDP counts. No commercial game traffic was sent.

In the three-process relay test, killing the active ingress yielded 84/90 responses, a 1.57-second gap before the first successful response and one observed egress socket. Killing the second ingress did not cause direct fallback. This is a failure recovery measurement with losses. The timer includes a 200 ms test timeout and 60 ms sleep between attempts. No reconnect or continuity guarantee follows from this result.

### Paced transport cost

Run `cargo build --release --locked`, then `python3 benchmarks/hops.py` three times on Linux. The checked-in [measurements](benchmarks/loopback.jsonl) record real 128-byte loopback UDP requests at 100/s after 10 warm-up packets per trial. No artificial delays. All responses matched over three trials of 1000 measured requests per mode. Ranges below are across trials. CPU is summed process time as percent of one core. RSS is summed at the end and can count shared pages more than once. These figures include the adapter and all active and standby relay processes, excluding the test generator, destination, Windows classification and UI.

| Path | Median ms | p95 ms | p99 ms | CPU | RSS MiB |
|---|---:|---:|---:|---:|---:|
| Direct | 0.077–0.089 | 0.215–0.242 | 0.608–1.338 | n/a | n/a |
| Single relay | 0.480–0.566 | 1.511–1.932 | 2.830–3.641 | 5.1–5.5% | 8.8–9.3 |
| Ingress and stable egress with standby | 0.554–0.626 | 1.327–1.805 | 2.840–3.225 | 5.6–6.9% | 18.8–19.7 |

The second relay plus multipath transport increased median RTT by 0.060–0.078 ms across paired trials. Scheduling noise, path setup, frame handling and host load confound this comparison. The relay p95 minus direct p95 exceeded 1 ms. Local CPU-only processing latency was not isolated. The target remains open. No country, game or provider conclusions are justified.
