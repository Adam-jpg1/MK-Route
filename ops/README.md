# Private fleet operations

The topology uses provider-independent Docker hosts. Assign Los Angeles and New York to separate providers where possible and Dallas to a third provider. Locations are planning labels only. Use evidence from trial destinations before expanding. Verify host authenticity, terms of service, abuse contacts, egress policy and data-transfer pricing first. No infrastructure is ordered by these scripts.

## Relay source bundle

From an audited, committed checkout run `bash ops/package.sh`. This creates a Linux source archive and SHA-256 file under dist. The package includes the locked Rust engine, Dockerfile and deployment utilities. No customer credentials are included. Use a trusted build artifact, since a checksum supplied beside an archive is a corruption check only.

On a clean Linux operator machine download both files into the same private directory and run the following once.

```sh
sha256sum -c MKRoute-relay.tar.gz.sha256
test ! -e "$HOME/MKRoute-relay" && tar -xzf MKRoute-relay.tar.gz -C "$HOME"
cd "$HOME/MKRoute-relay"
```

## Enrollment

Use a trusted Linux x86-64 operator host with Python 3, Docker, OpenSSH, Rust and a C compiler. Use three private test hosts with Docker installed, reserved public addresses and SSH aliases configured for administrative deployment. Pin each host key out of band. Never turn off host key checking. Use the extracted bundle or a clean checkout. Use a private operator account, with no other writers to the vault or its ancestors. Configure a separate SSH alias for each host. The installer disables SSH forwarding and uses BatchMode with strict host-key checks.

```sh
cargo build --release --locked
python3 ops/test_fleet.py
docker build -t mk-route:dev .
cp ops/regions.example.json "$HOME/regions.json"
```

On a clean deployment use a new inventory file and an unused vault directory. Replace **every** documentation IP in the copied inventory. Use a single operator-approved global IPv4 target with permission to forward both TCP and UDP, and three distinct public IPv4 UDP endpoints. Each alias must allow installation under /opt and Docker operations. Configure cloud and Docker-aware host firewalls **before deployment**. Allow only test client IPs to the ingress ports, only ingress IPs to Dallas, and the monitoring host to all three ports. Restrict outbound traffic to the authorized target and necessary egress links. Deny metadata and internal services. Prevent deployment loops. Keep port 41402 client-local.

```sh
python3 ops/fleet.py init "$HOME/regions.json" "$HOME/mk-vault"
python3 ops/fleet.py preflight "$HOME/regions.json" "$HOME/mk-vault"
python3 ops/fleet.py install "$HOME/regions.json" "$HOME/mk-vault"
python3 ops/fleet.py check "$HOME/regions.json" "$HOME/mk-vault"
python3 ops/fleet.py watch "$HOME/regions.json" "$HOME/mk-vault"
```

Init is offline. It pins the exact inventory in the vault. Changing even an SSH alias invalidates preflight. For an older private vault without enrollment.json, verify its entire inventory against the original out of band and run `python3 ops/fleet.py adopt "$HOME/regions.json" "$HOME/mk-vault"` once before preflight. Adoption checks local key copies and permissions. It cannot infer the original host identities and never replaces an enrollment record.

Install is an explicit remote change on existing authorized hosts. It resolves one immutable local Docker image ID, uploads by that ID and transfers each host only its own required keys over pinned SSH. A Docker health probe runs once per minute. Docker restarts exited containers, while a failed probe alone only marks a running container unhealthy. If provisioning is interrupted, inspect each host before retrying. There is no distributed rollback. It intentionally fails on a preexisting enrollment directory. Watch polls authenticated QUIC health every 90 seconds when healthy or 30 seconds during problems. The atomic registry.json includes a timestamp, healthy addresses and regional counts, payload and error reports. Stale records older than 120 seconds should be treated as unavailable. Peers with failed authentication, mismatched target, high occupancy or unhealthy upstream are excluded on the next poll. Setup time includes TLS. Health is distinct from game reachability. This is operator discovery. There is no public registration service or automatic desktop download of the registry.

## Operator monitoring

Leave one watch process running. In a second shell on the same operator host, run the following from the package directory.

```sh
python3 ops/fleet.py dashboard "$HOME/regions.json" "$HOME/mk-vault"
python3 ops/fleet.py discover "$HOME/regions.json" "$HOME/mk-vault"
```

The dashboard shows occupancy, cumulative payload bytes, sampled payload bits per second, errors, rejected transfers and health handshake time. A dash means unavailable, including the initial reading and counter resets. Payload excludes protocol overhead. Use provider egress counters for budgeting. The registry is local and private. Discovery returns a JSON pair only when both pinned ingress endpoints and the shared egress are ready, the record is at most 120 seconds old, and the clock is consistent. Exit 2 indicates withdrawal or expiry for check, discover and dashboard. Missing or invalid files fail closed. No daemon exposes a network port. No user packets or payload contents are collected by the monitor.

For persistent polling on a Linux system with a running user systemd manager, use the default bundle path `$HOME/MKRoute-relay` and inventory and vault paths shown above. Stop the foreground watch process first.

```sh
install -Dm600 ops/mk-route-fleet.service "$HOME/.config/systemd/user/mk-route-fleet.service"
systemctl --user daemon-reload
systemctl --user enable --now mk-route-fleet.service
systemctl --user status mk-route-fleet.service
```

The user manager must continue running after logout for continuous supervision. To stop the service run `systemctl --user disable --now mk-route-fleet.service`. A failed probe cannot distinguish transient network failures from server faults. Check the local clock and credentials, Docker health, host firewalls and upstream reachability before recycling an unhealthy node. Never change egress during an active session.

## Private client configuration

To rotate to another fleet without changing the Windows binaries, use a fresh reviewed inventory, new vault and fresh deployment hosts, repeat preflight and check, then distribute the new client credentials and addresses between sessions. Retire the previous nodes after draining. Live automatic desktop key rotation is unavailable.

Transfer **only** the client subdirectory to the PC privately. Set MK_CREDENTIALS to its local absolute path, MK_FORWARD to the LA endpoint, MK_ALTERNATE to the NY endpoint, MK_CAPTURE_TARGET to the fixed authorized service, and optionally MK_MODE to automatic, competitive, latency or stability. Restart the desktop from that environment. For single-hop trials unset MK_ALTERNATE. Do not configure an echo workload against a game server.

The credential directory includes per-host relay.der and client.key, with server.key restricted to the operator and corresponding host. Ingress upstream directories contain Dallas client credentials. Never share all-client credentials publicly. One trust group per fleet. Bandwidth quotas are aggregate. Public sources share 24 data slots per IP and eight pending handshakes. Per-user revocation, automatic key rotation and independent multi-tenant quotas remain release blockers. For retirement stop and remove each named mk-route-la, mk-route-ny or mk-route-dal container on its own host. Revoke firewall access and retire each corresponding key directory according to your retention policy. No installer command purchases a service.

## Capacity model

Illustrative assumptions for **continuous average concurrency** over 30 days. One UDP flow per player, 100 kb/s combined application rate, 128-byte mean payload, 50 packets/s per direction or less, and two authenticated paths. Every egress flow occupies two QUIC connections at Dallas. The server cap is 32 total connections and 30 data slots, with health withdrawal at 24 active connections. Use 10 players per three-host group for headroom. Three flows per player would cut that to three players per group. These are planning bounds, not load-test results.

Per 128-byte packet budget 9 bytes sequence framing plus approximately 60 bytes for IPv4, UDP, short-header QUIC, datagram and encryption per encrypted link. Actual header sizes, ACKs and padding vary. The second encrypted hop adds an estimated 197 bytes per packet of network transfer and its own processing and propagation delay. Destination-facing IPv4/UDP adds 28 bytes. Count one charged outbound encrypted hop and half a charged plain hop plus half a second charged encrypted hop across the three hosts for symmetric traffic. This gives (1.5 × 197 + 0.5 × 156) / 128 = 2.92 times combined payload. Round to **3.2** for probes and limited redundancy. At 32.4 GB/month of payload per user, plan 103.68 GB of aggregate VPS outbound per user. Worst-case one-way traffic and small packets may cost more. The 9-byte probes and 10-byte replies normally occur once per second per healthy path. Budget for 200 ms intervals during warmup or degraded conditions and expedited checks after return traffic goes quiet. Shared infrastructure has no independent redundancy guarantee.

| Concurrent users | Groups | VPS instances | Aggregate outbound/month | Illustrative cost/month |
|---:|---:|---:|---:|---:|
| 10 | 1 | 3 | 1.04 TB | $18–30 |
| 100 | 10 | 30 | 10.37 TB | $180–300 |
| 1,000 | 100 | 300 | 103.68 TB | $1,800–3,000 |
| 10,000 | 1,000 | 3,000 | 1,036.8 TB | $18,000–30,000 |

Assumes $6–10 per VPS with 1 TB outbound included on each, sufficiently balanced transfer and no overage. Excludes backups, IPv4 fees, support, taxes, data transfer premiums and control infrastructure. This conservative replication of the prototype is expensive. Benchmark larger hosts and multiplexing before scaling. No configuration currently supports 10,000 users on one deployment.
