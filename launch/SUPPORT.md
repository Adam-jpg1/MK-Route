# MK Route | support and FAQ

**Can I play a supported game today?** No game has passed gameplay verification. A "running" or "saved" badge identifies a process or profile. Use an approved test client and destination only. Never disable an anti-cheat system to get capture working.

**Can I test for free?** Yes. The private kit includes a controlled loopback test. Follow [the setup guide](../START-HERE.md) on a disposable Windows system. Keep games closed. The portable desktop still needs WebView2 and the optional elevated helper for transparent capture.

**Why does Check relay show a low number but the connection still feels slow?** Setup time measures a relay check. Path measurements end at the egress. The independent echo benchmark only describes the configured echo endpoint. A server beyond the egress may still be slow. Compare repeated trials to the same permitted destination. If no benefit is evident, keep the direct connection.

**Why is the relay unavailable?** Check that the operator approved the endpoint, the client directory is private and complete and the correct environment was used to start the desktop. If capacity is exhausted, wait for the operator to restore availability. Never substitute a server private key or bypass a certificate check.

**Why are packet counters unchanged?** Check the selected process, including whether a child process owns the connection. Confirm the helper and destination status. Start a new connection after activation. Unapproved destinations stay direct. UDP payloads larger than 1,100 bytes are unsupported.

**What if the connection fails?** Disable capture, close the test client and reconnect directly. In explicit adapter mode restore the application's original endpoint. If the app crashed, verify MKCapture has exited. Avoid switching networks during active sessions. Contact the operator if the issue persists.

**How do I remove it?** Close capture tools. From the trusted capture directory, run `./install.ps1 -Remove` in elevated PowerShell. If the driver remains locked, reboot and retry removal. Uninstall the desktop separately in Windows Settings. Do not manually delete system services or disable Windows security. See [local data cleanup](PRIVACY.md).

## Private issue report

Send the following only to the organizer's verified private contact. If none is provided, keep the report locally. Report credential exposure immediately. Never post secret files, packet contents, usernames, complete paths, public addresses or unredacted logs.

- Build revision, Windows edition and build, VM or physical hardware
- Test mode and protocol, direct baseline and observed result
- Approximate UTC time, action taken, error message with identifiers removed
- Whether disabling restored connectivity and whether another application was affected
- Reproduction steps and frequency, with optional reviewed diagnostic summary

A useful report distinguishes a failed setup, high RTT, dropped replies and a complete outage. Avoid rerunning a harmful failure just to gather evidence.

## Access problems

**Why does my MK Tweaks code fail?** The trial requires an explicit Route or combined entitlement. Check the invitation for the correct build and product. Ask the issuing operator to confirm the license without sending the code itself.

**What if my code is expired, revoked or bound to another PC?** Contact the issuer through the verified private support channel. A bundled device reset can affect MK Tweaks too. Changing a session does not extend a license. Avoid repeated activation attempts if rate limited.

**I signed in but cannot connect.** Allow time for the operator's relay authorization refresh. Check the Windows clock, relay health and certificate pins. A stale authorization feed should prevent forwarding. Never disable certificate verification. Report the UTC time and error category only.
