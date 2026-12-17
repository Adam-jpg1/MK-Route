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
