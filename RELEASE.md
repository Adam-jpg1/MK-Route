# MK Route 0.5 RC private engineering build

Free development build. Keep distribution private. Check both Actions workflows for the exact commit before using an artifact. A build is uploaded before installation tests run. A downloadable file alone proves nothing about runtime behavior.

## Review scope and constraints

* The CLI, desktop and helper are separate trust boundaries. Review the [controlled capture procedure](BETA.md). Only one authorized numeric destination is supported per configuration. Match the executable explicitly, including a child if needed. Process and socket ownership snapshots can race port reuse. Do not enable broad capture, run against protected games or assume a launcher authorizes all its children.
* Use matching client and relay versions. The client binds the configured destination to each captured flow. Unauthenticated users must never receive forwarding access. Use separate private credentials per trial, revoke after testing and restrict network access as described in [operations](ops/README.md). Shared lab credentials lack individual revocation and fair-use accounting. Run `bash ops/test-container.sh` on a Linux Docker host to test isolated startup and health before provisioning. This does not establish Internet reachability.
* Adaptive routing covers UDP via a common egress. It cannot preserve a session through loss of that egress. Reconnect explicitly after address changes. Direct fallback can change the public IP. Capture and alternate paths cannot use the controlled automatic echo comparison. No arbitrary game endpoint discovery or seamless TCP migration.
* Test the installed desktop using the Windows workflow. Automation uses a second NSIS build with a CI-only WebView2 argument. Only the original installer is uploaded and checked twice for launch and uninstall. Do not enable debugging on a user machine. Keep diagnostic exports and validation logs private. Inspect for identifying paths, local ports and timestamps before sharing. No remote crash collector.
* Exercise both Windows Server jobs using the real WinDivert handle and separate selected and control sockets. Record physical Windows 10/11 x64 results separately later with Validate.cmd. Repeat stop, abnormal exit, reinstall, reboot, sleep, Wi-Fi change and interrupted uninstall on a disposable system. Check driver service state, route table, DNS and unselected connectivity before and after. Never disable security controls.
* Compare [publisher requirements](GAMES.md) before authorized physical gameplay trials. A successful controlled test cannot prove game compatibility.

## Driver and signing gates

[WinDivert documentation](https://reqrypt.org/windivert-doc.html) describes filtering, elevation and driver loading. The validation bootstrap downloads a pinned archive and checks its digest and driver signature. Keep the vendor driver unchanged. Review the [upstream license](https://github.com/basil00/WinDivert/blob/v2.2.2/LICENSE) and each shipped component, headers and import library before redistribution. Resolve LGPLv3 or GPLv2 obligations including notices, corresponding source and relinking rights as applicable. Separate download alone does not settle licensing. Check [Microsoft kernel signing policy](https://learn.microsoft.com/en-us/windows-hardware/drivers/install/kernel-mode-code-signing-policy--windows-vista-and-later-) and compatibility with Secure Boot and memory integrity.

The application, helper and installer are unsigned. A checksum beside a binary cannot authenticate its publisher. Require protected CI, reviewable provenance, Authenticode signing with SHA-256 and trusted timestamping of app, CLI and helper, then rebuild and sign NSIS. Verify the publisher and chains with signtool verify /pa /v before generating update metadata. Test on clean systems.

## Update admission

Automatic downloads and installation remain disabled. On an isolated signing host run
`node release/sign.mjs MKRoute-Setup.exe X.Y.Z SEQUENCE private OFFLINE_KEY.pem`
with an independent Ed25519 key and increasing integer sequence. Use a fresh private directory. The Rust verifier in src/update.rs authenticates exact metadata bytes, channel, platform, validity interval, monotonic sequence, version, installer size and SHA-256. Never ship the private key.

Before activation pin a production public key, define key rotation and revocation, restrict HTTPS origins, bound downloads, verify Authenticode again on the staged file and prevent substitution before launch. Use protected atomic sequence storage and a recovery journal. Stop capture, obtain user consent, verify startup after installation and recover the previous trusted install on failure. Test interrupted update and rollback protection. Keep release signing separate from pull request jobs.

## Engineering observations

At revision 82854e4, GitHub Linux runner job 154105439329 recorded these paced 1,000-packet loopback RTTs. CPU is the aggregate sampled forwarding processes as a fraction of one core. The direct case runs no forwarding processes.

| Path | Median ms | p95 ms | p99 ms | CPU | Final RSS MiB |
| --- | ---: | ---: | ---: | ---: | ---: |
| Direct | 0.093 | 0.112 | 0.130 | — | — |
| One relay | 0.313 | 0.364 | 0.401 | 3.3% | 11.59 |
| Ingress with standby and stable egress | 0.457 | 0.514 | 0.543 | 5.2% | 24.53 |

Reproduce after cargo build --release --locked with `python3 benchmarks/hops.py`. This measures the entire local round trip, excluding Windows capture. No WAN or gameplay inference follows.

In a separate Linux run with concurrent workloads, `MK_STREAMS=5000 python3 benchmarks/cycles.py` returned to zero active at the last checkpoint. Adapter and relay file descriptors were 9 and 7 at 100 and 5,000 streams. RSS rose from 5,340 to 5,568 and 5,492 to 5,788 KiB respectively. Sampling cannot exclude leaks. Run longer allocator instrumentation before release.

`MK_CYCLES=18 python3 benchmarks/soak.py` alternated killing an ingress and blocking its traffic under induced wire faults. Over 237.2 seconds, 20,584 of 23,397 datagrams arrived, with 18 switches, 18 rejoins and 18 extra copies. One source socket was observed, with no application duplicates or out-of-order arrivals. The restart guard passed. Loss was 12.0% under faults. This remains disruptive.

The [simulation](benchmarks/simulation.csv) is a separate synthetic policy comparison. Under congestion buildup, direct, reactive and predictive p99 values were 23.975, 34.685 and 31.973 ms. Under random loss the reactive and predictive policies both lost 6.417%. Prediction stays experimental. These scenarios do not establish a commercial advantage.
