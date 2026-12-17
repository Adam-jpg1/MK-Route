# MK Route 0.4 | private engineering beta

Free, unsigned and restricted to controlled trials. No public relay service or verified games are included. Review [security limits](SECURITY-REVIEW.md) and [game restrictions](GAMES.md) before installing. Do not grant elevation to files from an untrusted source. The included SHA256SUMS detects corruption. Authenticate the original workflow and REVISION independently.

## What changed

The client adjusts urgent probe deadlines to recent path latency. The relay reserves capacity for health checks and limits concurrent connections per public address. The desktop refreshes running applications and can check the configured relay and activate a saved profile. The Linux operator tools withdraw stale or unavailable routes. See the [benchmark report](benchmarks/REPORT.md) and [deployment guide](ops/README.md).

## Start a controlled trial

1. Extract the full kit to a new private directory. On a disposable x64 Windows test system, run capture/Validate.cmd and check capture/validation.log. It asks for elevation and downloads verified dependencies. Keep games closed. No paid infrastructure is needed.
2. Run MKRoute-Setup.exe or MKRoute.exe with WebView2 installed. The portable desktop still requires the optional helper for transparent routing. Follow [the integration guide](BETA.md) using the capture folder. Install the helper separately with administrator consent.
3. Use the local controlled destination in that guide or a privately provisioned endpoint. Launch the desktop from the configured PowerShell session. Check relay health. Select the exact executable, enable Transparent capture, then choose Save & arm. Confirm the approved destination and helper status before creating a new connection. Once saved, use Enable saved capture with administrator consent. Child processes require separate selection.
4. Disable capture before changing networks or relay settings. Reconnect the application if the source address changes. Remove the helper using install.ps1 -Remove from an elevated PowerShell in capture, then uninstall the desktop from Windows Settings.

## Troubleshooting

* If a relay check fails, verify the system clock, pinned client files, address and authenticated operator health. Never copy server.key to the desktop.
* If the route is armed with no packets, check the process path and approved server address. Unknown destinations stay direct. Existing TCP sessions need a fresh connection. UDP payloads above 1,100 bytes are unsupported.
* If Windows blocks an executable or driver, stop the trial. Keep security controls enabled. Close other capture tools before removal. If a driver file stays locked, reboot and retry removal.
* A relay setup duration measures admission. An echo comparison measures the configured test endpoint. Neither establishes an improvement for a game. No automatic switch to a different public egress is promised.

## Privacy

Running application paths and child suggestions are processed locally. Saved executable paths use WebView storage. Forget removes a saved entry. Benchmark samples and timestamps persist in local SQLite history. Exported diagnostics, helper logs and validation logs may contain technical metadata. Review files before sharing. After uninstall, check the com.mktweaks.route local application data folder, extracted test directory and separately created credential directories for retained files. Back up any wanted reports before removing private data.

A private relay observes source addresses, destination and traffic timing and can access the forwarded application data after tunnel decryption. The destination sees the egress address. Use trusted operators. The monitor records counters, health and regional load. No remote analytics, billing or advertising service is required. Keep credentials and monitoring files private.
