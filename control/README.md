# MK Route private license operations

Use a [staging Worker](../cloud/README.md) and an isolated, empty test database with the MK Tweaks schema. Never bind a production database for a trial. Review the Worker schema and the application build configuration first. These scripts make no purchases. Run the administrative commands only on an owner-controlled Linux terminal. Keep administrative secrets off the relay and Windows machines.

## Owner console

Use Python 3.10 or later. Provide the HTTPS origin of the dedicated Worker, without a path. Prepare an owner-only regular file with a separate randomly generated Route ADMIN_TOKEN through a secret manager. The command line and environment carry a filename, never the token. Credentials must be single-link files owned by the effective account with no group or other access. Use printable ASCII and at least 32 random bytes encoded as hex. Provision distinct ingress tokens separately through the Worker's RELAY_TOKENS secret.

```sh
umask 077
export MK_CONTROL_URL=https://staging.example.invalid
export ADMIN_TOKEN_FILE="$HOME/.config/mk-route/admin-token"
python3 control/admin.py dashboard
python3 control/admin.py list
python3 control/admin.py list --offset 100
python3 control/admin.py generate route --category beta --days 30 --limit 4 --output "$HOME/private-beta-key.json"
```

Substitute your approved origin. The generation command issues a real key in the configured environment. Its file contains the delivery code and license hash. It is created exclusively with mode 0600. Transfer the code privately through an approved channel and retire the local copy per your retention policy. A failed request can leave an empty reservation. Check the server list before retrying an ambiguous response. No payment is taken. The original purchase flow is unchanged.

Products are `route`, `mk` or `bundle`. Categories are `customer`, `promo` and `beta`. Set 0 days for an indefinite Route license. MK-only records require 0 days and follow MK Tweaks policies. Route limits apply to data flows **per ingress**, from 1 to 24. Never give customers copies of admin tokens, relay tokens, client.key, server.key, server snapshots or operator vaults.

For one existing MK Tweaks license, display full hashes only on a trusted console. Use a SHA-256 license ID in place of LICENSE_ID, never an access code. The hash is sensitive and may be visible to local process inspectors. These commands are alternative operator actions. Run only the intended action.

```sh
python3 control/admin.py list --ids
python3 control/admin.py assign LICENSE_ID --days 30 --category customer --limit 4
python3 control/admin.py limit LICENSE_ID --limit 6
python3 control/admin.py reset LICENSE_ID
python3 control/admin.py revoke LICENSE_ID
```

Assignment grants the Route entitlement to an eligible existing MK key. Reset invalidates the Route session. Bundled device transfers still require the original device reset in the MK Tweaks administrator. Revoking the Route entitlement does not revoke MK Tweaks. Handle MK-only resets and revocations with the existing MK Tweaks console.

The dashboard reports ingress snapshots, pseudonymous user prefixes, per-user active flows and wire-byte counters, plus recent authentication failure counts. Two ingress paths can represent the same player. Counters can reset at process restart or after a grant disappears. These snapshots are neither unique player counts nor billing records. Combine with the fleet dashboard for Docker utilization and routing status. Treat stale reports cautiously.

## Gate two private ingresses

The [private fleet setup](../ops/README.md) provisions the Linux image, inventory and trust files. Its default shared-key mode is a **lab only**. On fresh hosts, keep every listener firewalled to trusted lab and management addresses during enrollment. Never publish a shared-key ingress. Use one stable private egress with its ingress credentials and strict inbound firewall rules for those two hosts and the health monitor only. Restrict Docker forwarding and outbound traffic at the provider layer, including metadata and management networks. Cloudflare handles control requests. Actual UDP requires Docker hosts.

Before the following commands, confirm authorization and complete the staging enrollment. Each ingress must have its own private /opt/mk-route-NAME key directory, the approved image with Rust grant enforcement, pinned inventory, access to its upstream and a synchronized clock. Use a full trusted source checkout on the operator machine. On each ingress transfer only control/sync.py, control/transport.py, control/ingress.py, control/mk-route-sync@.service and the reviewed inventory via trusted SSH. Do not transfer operator secrets. The Docker engine must use normal UID mapping. Verify UID and GID 65532 are reserved for the relay. Use Linux with Python 3.10+, systemd 252+ and Docker. On each **ingress only**, use a trusted administrator shell in the extracted source directory. Set NAME to the precise enrolled alias, such as la or ny. The service token must match that name in RELAY_TOKENS. Use a secret manager to place that one token under /etc/mk-route/NAME.token, owned by root with mode 0600. Do not put secrets in the environment file.

```sh
set -eu
umask 077
NAME=la
ORIGIN=https://staging.example.invalid
ROOT=/var/lib/mk-route/$NAME
getent passwd mkroute-sync >/dev/null || useradd --system --no-create-home --shell /usr/sbin/nologin mkroute-sync
install -d -m 0755 /opt/mk-route-control /var/lib/mk-route "$ROOT"
install -d -m 0700 /etc/mk-route
install -m 0644 control/sync.py control/transport.py /opt/mk-route-control/
install -m 0644 control/mk-route-sync@.service /etc/systemd/system/
install -d -o mkroute-sync -g 65532 -m 0750 "$ROOT/authorization"
install -d -o 65532 -g 65532 -m 0750 "$ROOT/metrics"
printf 'MK_CONTROL_URL=%s\n' "$ORIGIN" > "/etc/mk-route/$NAME.env"
test -s "/etc/mk-route/$NAME.token"
systemd-analyze verify /etc/systemd/system/mk-route-sync@.service
systemctl daemon-reload
systemctl enable --now "mk-route-sync@$NAME.service"
systemctl status "mk-route-sync@$NAME.service"
```

Install the exact approved inventory copy at /etc/mk-route/regions.json with mode 0600. Wait for the first successful sync. Verify the grant file exists without printing its contents. Use the trusted exact Docker image ID from the approved staging rollout. Compare the installed artifact against that image ID out of band. An older application can ignore MK_GRANTS. Never treat a digest alone as proof that the image supports authorization.

```sh
test -s "$ROOT/authorization/grants.json"
IMAGE=$(docker inspect --format '{{.Image}}' "mk-route-$NAME")
python3 control/ingress.py /etc/mk-route/regions.json "$NAME" "$IMAGE"
```

The command above only prints a plan. Drain the previous instance, close its UDP listener to customers at the provider firewall and check that the image and target are correct. With permission, on **initial migration only**, stop the lab container and keep its name separate and restart policy disabled. This interrupts active connections. Never automatically fall back to the old shared-key container.

```sh
docker update --restart=no "mk-route-$NAME"
docker stop "mk-route-$NAME"
docker rename "mk-route-$NAME" "mk-route-$NAME-private-lab"
python3 control/ingress.py /etc/mk-route/regions.json "$NAME" "$IMAGE" --start
docker exec "mk-route-$NAME" mk-route health 127.0.0.1:41403
test -s "$ROOT/metrics/usage.json"
```

Repeat with the other ingress. The grants directory is mounted read-only, the metrics directory writable and the Worker credential is never mounted. Keep the egress on private upstream trust. Distribute only approved ingress certificate pins (relay.der and alternate/relay.der) and endpoint configuration to an authentication-enabled Windows build. The existing shared-key operator credentials can perform health probes. Verify those credentials cannot forward on either gated ingress. Verify an approved staging code connects, telemetry changes and revocation stops forwarding before opening any new firewall rule. Do not open the network to the public.

## Recovery and shutdown

The companion polls every ten seconds. The relay checks grant age and removes access once the snapshot exceeds 45 seconds or its ticket expires. Stale usage, malformed data or an unavailable control service can therefore interrupt sessions. A normal activation or revocation may take a polling interval to arrive. If a newly activated profile fails preflight, wait for both ingresses to sync, then try again. Verify freshness after sleep, network recovery or clock correction.

To withdraw an ingress, close access at the provider firewall, drain traffic and run `docker stop "mk-route-$NAME"` then `systemctl stop "mk-route-sync@$NAME.service"`. Disable restart and the unit before permanent removal. After an extended shutdown, an old metrics file can cause safe refusal to sync. Only while the relay is stopped, move stale usage.json into private archival storage outside both mounts. Start the synchronization service again, wait for a fresh snapshot and restart the **gated** container. Never edit snapshot timestamps. Check the usage file permissions and logs if refresh fails. The authorization file contains reusable proof material and must remain secret.

A compromised ingress token can expose the active grant inventory. Rotate the affected token, revoke affected sessions and secure the hosts before restoring service. The current design supports one trusted small private fleet. Per-ingress limits do not establish a cross-region total. There is no historical billing ledger or automated payment integration.

## Validation

Run `python3 control/test_control.py` from the checkout. These tests exercise request validation, token permissions, output redaction, grant publication, denial of stale and oversized inputs, revocation and deployment argument construction using local fixtures. Run the Worker and Rust integration suites separately. Host service installation, staging secrets, live HTTPS, NAT/firewall policy and live fleet operation require a provisioned test environment.
