# Privacy notice draft | MK Route private tests

**Scope.** This explains the current build. A remote trial needs a named operator, privacy contact, host locations, provider list, retention periods and a process for rights requests before any participant connects. If that information is missing, use only a local controlled test.

## On the PC

- The desktop checks running applications, process relationships and common install locations. The helper uses process identity, network addresses and socket ownership to match a selected executable. Traffic for other programs to the same approved endpoint can pass through the Windows filter for classification.
- Saved profiles include full executable paths, which can contain usernames. Select **Forget** while disabled to remove a profile from WebView storage. Benchmark times and sample results persist in local SQLite history. The 50-report display limit does not expire older records.
- Exporting diagnostics writes a local diagnostics.json file with technical details such as counts, timing, capture state and version. It replaces the prior export. The validation tool writes validation.log in its extracted folder. Logs may include OS version, ports, addresses and timestamps. Review and redact before sharing.
- The desktop uses the Windows local application data directory for com.mktweaks.route. Exit the app before backing up or removing its route.db and related SQLite files. Uninstalling may leave data behind. Inspect the extracted test folder, saved reports and any separately created credential folder. Do not remove shared driver files by hand.

## Network access

The relay check contacts the configured primary. Benchmarking sends test probes. Capture can forward matching application data through one or more private servers. Client traffic is encrypted to the relay. A trusted relay processes the decrypted tunnel data and can see unprotected application content. The original application's own encryption, if any, remains important. The destination can see the egress IP. Direct connections reveal your usual source address to the destination.

Operators and providers may observe addresses, timing and traffic volumes. Monitoring uses regional health, usage and load counters. The software does not need advertising, payments or a remote analytics account. That does not establish a no-logs policy for any host. Validate.cmd retrieves external dependencies, including the official driver archive and a Python runtime. Their distribution services and Windows components can process their own request metadata.

## Access-code trials

When access is enabled, activation sends the entered access code and a SHA-256 hash of the Windows MachineGuid over HTTPS to the configured Cloudflare service. The hash is a stable pseudonymous device identifier. A bundled entitlement can share the MK Tweaks device binding. The service checks entitlements, expiration, revocation and device status. Cloudflare handles the connecting IP, including for request limits. The operator must disclose the appropriate service regions and retention settings.

The proposed server configuration stores code and session digests, product and access category, device binding, expiration, revocation, flow limits, session metadata, and aggregated authentication errors. Remembered desktop session data is protected using the Windows account's data protection facilities. The configured service can issue a renewable relay ticket. A gated relay can report an opaque user identifier, active connections and byte counters to the operator. This information can be linked to a license and should be treated as personal data. A local sign-out cannot guarantee immediate remote revocation during an outage.

Before any remote trial, the operator must document actual retention and deletion procedures for inactive license records, device identifiers, expired sessions, relay counters, backups and provider logs. Session expiry is not a guarantee of immediate deletion. Never send an access code, saved session, ticket, machine identifier, credential file or unredacted log in a support request.

## Your choices

Decline elevation or disable capture to stop forwarding. Exit MK Route to stop its running checks. Reconnect interrupted applications directly. You control whether to provide a diagnostic export. Use the private contact supplied with the trial to request access, correction or deletion of operator-held data. Removing local files cannot erase records held by a hosting provider or revoke a shared key.
