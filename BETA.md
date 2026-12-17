# MK Route 0.5 RC · private integration guide

**Status:** controlled engineering tests only. No real game is approved. No ads, payments or public proxy. The optional capture module is separate from the desktop installer until signing, compatibility and physical testing are complete.

## Verify on Windows x64

1. On a disposable Windows 10 or 11 test PC close games and other packet-capture tools. Use the **MKRoute-integration** artifact from the same revision as the **MKRoute-0.5-RC-x64** application. Extract into a new private folder. Review the unsigned helper and scripts before granting administrator rights. Do not use a shared or untrusted writable folder.
2. Double-click **Validate.cmd** and review the UAC request. Check validation.log afterwards. Alternatively, in an elevated PowerShell window in the integration folder run the following single command. It downloads the pinned official WinDivert package and portable test interpreter, verifies SHA-256 digests and checks the driver signature. It requires internet access for these downloads. No local Python, game, proxy setting or rented VPS is required.

```powershell
.\test.ps1
```

3. Look for direct matching client/destination ports, changed ports during capture, a matching unselected UDP port, relay health counters, restoration after stop and a final pass per address family. On failure record the error and exit code. Leave Windows security policy intact. A rejected binary or driver requires investigation. If an interrupted test left MKCapture running, close its test console and verify the process exited. The helper watches its parent. No route, adapter, DNS, firewall or startup changes are made.

The harness uses a numeric destination, random challenge, independent server socket and actual encrypted relay. Only the selected interpreter's outbound traffic to that endpoint is eligible. No settings on the client socket change between direct and redirected tests. The port evidence is specific to same-host control, where the relay has to open a different socket. A physical WAN test should additionally compare server-observed **IP** and correlate packet counts from a private destination, without logging game contents.

## Desktop capture trial

Use a trusted controlled endpoint, outside competitive play. The UI stays unprivileged. For the optional integration, run `.\install.ps1` from the integration directory as administrator once. It copies the helper and verified dependencies into a new protected directory under Program Files. Run the desktop installer separately or use MKRoute.exe. Keep the CLI in the extraction directory.

For a same-PC exercise, start a UDP echo server using a separately installed Python interpreter. In a second normal PowerShell window run the remaining commands from that folder. Substitute the actual desktop path.

```powershell
python -c "import socket as s; u=s.socket(2,2); u.bind(('127.0.0.1',41601)); exec('while True:\n d,a=u.recvfrom(2000); print(a,flush=True); u.sendto(d.upper(),a)')"
```

```powershell
$cli=(Resolve-Path .\mk-route.exe).Path
$env:MK_CREDENTIALS="$env:LOCALAPPDATA\MKRouteTest03"
New-Item -Type Directory $env:MK_CREDENTIALS
Push-Location $env:MK_CREDENTIALS
& $cli init
Pop-Location
$env:MK_CAPTURE_TARGET="127.0.0.1:41601"
$env:MK_FORWARD="127.0.0.1:41603"
$relay=Start-Process $cli -ArgumentList "forward $env:MK_FORWARD $env:MK_CAPTURE_TARGET" -PassThru
& "C:\Path\To\MKRoute.exe"
```

Choose the running Python interpreter (install Python separately for this manual exercise). Select **Transparent capture**, click **Save & arm**, approve only the intended MKCapture helper, and wait for confirmation. In another terminal in the integration folder run

```powershell
python -c "import socket as s; u=s.socket(2,2); u.settimeout(5); u.connect(('127.0.0.1',41601)); print(u.getsockname()); u.send(b'mk'); print(u.recv(32))"
```

Compare the printed port to the destination log, then disable and repeat. Check diagnostics and confirm MKCapture exits. Stop the test server with Ctrl+C and the relay with `Stop-Process -Id $relay.Id`. To remove the optional helper use elevated `.\install.ps1 -Remove`. Uninstall the UI separately in Windows Settings. The WinDivert driver is loaded on demand and shared with other consumers. Close other capture tools first. Removal requests unload only for a running WinDivert service pointing at the installed MK Route driver. If Windows still locks it, reboot and repeat removal. Do not delete unrelated driver services. Delete the private test keys after the trial. Diagnostics export overwrites diagnostics.json in the desktop's local data directory. It omits executable names, credentials, raw IP addresses and payloads.

## Supported scope and architecture

[WinDivert 2.2.2-A](https://reqrypt.org/windivert-doc.html) has an official pre-signed x64 driver and user-mode API. The installer retrieves the original archive separately, without bundling third-party binaries. Review the [upstream license](https://github.com/basil00/WinDivert) and LGPL/GPL obligations including license, source availability and replacement rights before any redistribution. The upstream archive is pinned for reproducibility. Reassess maintenance, revocations, Windows build compatibility and publisher policies before release. WFP per-flow callouts require development, signing and service lifecycle work. Wintun alone does not classify processes. The previous [architecture notes](README.md#transport-and-selection) cover those alternatives.

* A narrowly scoped WinDivert NETWORK filter examines outbound UDP/TCP for one operator-authorized IP and port. The signed driver has no executable identity at NETWORK. IP Helper table inspection, full executable path, PID and process creation time protect associations. Unknown or ambiguous ownership passes direct. Child/launcher suggestions require explicit selection. No automatic inheritance by services. Snapshot races, shared ports, PID turnover and path replacement still require stress testing. No anti-cheat integration.
* The relay confirms the configured numeric target before desktop capture starts. The helper discovers socket tuples for this target. It cannot discover an arbitrary game server pool or silently authorize new destinations. Different interfaces, fragmented traffic, complex headers and mid-session migration are outside the validation envelope. A changed local address requires disabling and re-arming. Independent protocols or destinations remain direct.
* UDP maps each app source to a helper socket and reconstructs responses with the original remote identity after rechecking ownership. 32 mappings, 30 s idle, 1100-byte payload limit. TCP only redirects new SYNs to an ephemeral bridge and reverses the translated packets. A bounded tuple table and capped bridge count protect resources. Close old TCP sessions before switching. Tuple entries can persist until table pressure or disable. The unprivileged adapter accepts the helper path only. It retains the 0.2 explicit endpoint mode when capture is unchecked.
* The UI requests elevation for a separate executable via a user-level supervisor. A parent process handle and stop event bound its lifetime. No persistent system-wide VPN. Crash or disable returns subsequent traffic to normal routing. Existing sessions can disconnect or reveal a changed source IP. This is not a privacy VPN. No guarantee of isolation from hostile local processes or third-party packet filters.
* The unsigned desktop and helper require Authenticode signing, timestamping, signature checks before elevation and protected installation before external use. The third-party driver signature does not cover MK Route. Smoke tests of the UI executable are distinct from interactive consent and physical network trials.

## Stable egress and routing

In the optional pair configuration, client → LA or New York → Dallas → fixed authorized destination. Both paths are authenticated QUIC links with hop-by-hop encryption. All relays are trusted with payloads. The client presents a random flow capability. Dallas returns a separate random per-session cookie and target. A mismatch stops the flow. One connected UDP socket at Dallas preserves the destination-facing source during ingress changes. TCP stays pinned to the primary ingress for its lifetime and has no stable-egress switching. Do not configure cyclic upstream chains.

Set MK_ALTERNATE and the credential layout described in [operations](ops/README.md). MK_MODE accepts latency, competitive, stability or automatic (default). A 64-sample rolling score uses nearest-rank median/p95/p99, successive RTT variation, misses, positive EWMA deviation and egress load. End-to-egress probes include the intermediate hop. The algorithm does not know game RTT. After five samples a healthy challenger must beat the incumbent by 10% or 4 ms, whichever is higher, following a 10 s dwell. Two recent misses can trigger earlier switching. Healthy paths probe about once per second, with faster checks after misses. Competitive and stability modes may duplicate every tenth outbound datagram during recent measured probe loss if another path is healthy. The budget is packet-count based. No downstream duplication. Duplicate suppression and a 64-frame window with a 4 ms gap timer bound reordering. Shared Wi-Fi, ISP and egress failures affect both paths.

No transparent direct-vs-game latency claim. For controlled echo servers, use the separate 0.2 automatic echo test with capture and alternate path variables **unset**. If direct wins or evidence is insufficient, leave capture disabled. Reconnect after egress failure, sleep or address changes. Disconnected ingress workers retry with bounded backoff. A different egress proof prevents admission. Probes do not keep idle game sessions alive indefinitely. The UI path panel reports the latest active flow snapshot. A complete historical per-region model is pending.

## Reproduction

Run the original [validation](VALIDATION.md), plus `python3 paths_test.py` on Linux after a release build and `python3 benchmarks/compare.py`. The three-relay test kills the actual active ingress identified by the client, requires one observed source tuple and checks that killing the second path causes no silent direct fallback. The trace model in [simulation.csv](benchmarks/simulation.csv) runs ten fixed seeds, 240 half-second epochs, ten scenarios and six strategies. Synthetic observations are shared for fairness and exclude handshake delays and real queue behavior. Loss is per epoch, longest gap is consecutive missed time, and extra copies excludes protocol headers. It approximates the scoring policy, not the live asynchronous transport. CPU time and Linux RSS printed by the script reflect simulation overhead only.

Linear trend prediction performed inconsistently and stays experimental. A Kalman model would require justified noise assumptions and held-out traces. Neither is enabled in live selection. No licensed commercial benchmark or real-game validation has occurred.

## Approved destination discovery

For a controlled fleet with more than one possible destination, replace the fixed MK_CAPTURE_TARGET on the **client** with MK_CAPTURE_ALLOW. Example for the private loopback test only, before starting MK Route in the same PowerShell session.

```powershell
Remove-Item Env:MK_CAPTURE_TARGET -ErrorAction SilentlyContinue
$env:MK_CAPTURE_ALLOW='127.0.0.1:41601,127.0.0.1:41602'
```

Use only exact authorized IP and port pairs. Enclose IPv6 addresses in brackets. The desktop verifies the authenticated relay's configured target against up to 32 unique entries before launching capture. Both adaptive paths must agree. Loopback is permitted only for local relays. The chosen endpoint appears in route status and stays pinned through reconnects. To change it, disable and re-arm between sessions. Other destinations stay direct. A list does not authorize the relay to forward to arbitrary addresses. Each relay still serves a single provisioned target. There is no passive discovery of arbitrary game servers.

The adapter now keys UDP ownership by process creation time as well as PID. The adaptive transport expedites probes after 60–500 ms of return-stream silence depending on recent measured delay with continuing outbound traffic. A quiet server alone cannot trigger a failover. Only failed path checks or a better measured route can change the preferred path.
