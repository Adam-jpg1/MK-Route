# Private beta benchmark notes

[Live recovery results and raw samples](OBSERVATIONS.md)

These are measurements of local software and a separate model of routing decisions. There are no commercial measurements. Do not infer an advantage over ExitLag from these tests.

## Live transport and recovery

The earlier client started a faster probe after 120 ms of silence with continuing outbound traffic, then retried at 200 ms. The current client checks the maximum of up to 12 recent successful probe RTTs. After three successes it uses twice that maximum for the silence interval (60–500 ms) and three times the maximum plus 10 ms for urgent retries (45–750 ms). It still needs two missed checks after a healthy path. A healthy pong cancels the urgent state. Changes to relay admission are separate. The score, standby topology, normal dwell rule and one-in-ten conditional duplicate policy remain unchanged.

Run `python3 benchmarks/paired.py OLD TIMING NEW` with absolute paths to three Linux release binaries. OLD is the 6dfe3d8 client, TIMING adds only the src/flow/paths.rs change from d361c6a, NEW is the integrated d361c6a engine. Use cargo build --locked --release in each checkout. Each child uses separate local ports and the same seeded delay, loss, duplication and reordering rules. Three new seeds each run four alternating kills and blackholes. Seed zero repeats the original 30-cycle schedule. Independent QUIC timing changes frame counts and fault alignment. Measurements are paired workloads, not identical packet traces.

Recovery is time to the first returned datagram sent after the failure began. It includes the destination round trip. The older paths_test.py pauses up to 200 ms waiting for each reply plus 60 ms between sends. Its first successful reply metric cannot resolve sub-250 ms recovery after even one timeout. Preserve both tests. Measure loss before the separate restart guard. Wire bytes count the UDP contents observed at the two ingress queues, excluding additional hops, IP headers and billing overhead. Source stability refers to a single loopback destination-facing socket.

For healthy operation run `python3 benchmarks/healthy.py OLD NEW` to alternate builds four times. Each trial checks every reply and measures 1,000 packets per path after warm-up. CPU totals include the forwarding processes and omit the destination and generator. Shared-host scheduling affects all trials.

## Concurrent sessions

See [load results](load.md), [previous JSONL](load-baseline.jsonl) and [candidate JSONL](load-candidate.jsonl). At 1,000 connections and 50 Hz per flow the host missed most scheduled sends. Do not size a public fleet from the successful low-rate trial.

## Seeded policy model

[Matrix CSV](matrix.csv) · [Loss and latency chart](matrix.svg)

Run `python3 benchmarks/matrix_test.py` and `python3 benchmarks/matrix.py` from the repository root. The default 32 seeds produce 3,200 trials across ten conditions and ten policies. Each trace covers 30 seconds at 50 Hz. Trial means include only delivered RTTs for latency. Read loss and missed deadlines alongside latency. The fixed VPN-style path and single relay are two different synthetic paths. Their relative performance follows the assigned impairments. No actual VPN or competitor was used. Modeled CPU and memory are omitted because the model does not run the transports.

During primary outages the previous and candidate models averaged 1.365% and 0.788% missing replies and 408 and 261 ms recovery. Correlated failures can defeat both paths. The simple predictive comparator does not justify enabling a new predictor. Under random loss, idealized XOR parity across ten packets lowered total missing replies from 1.131% to 1.115% but increased the late-or-missing rate at 80 ms from 1.131% to 1.135%. It also worsened primary outage loss. This model assumes one erasure, equal-sized packets and no decoding cost. Keep selective duplication. No parity code was added to the transport.
