# Concurrent session test

Run on a dedicated Linux test host from the repository root. Reserve loopback ports 61000–61100 and allow at least 1,100 open descriptors for the harness. No external server, root privileges or system network changes are required.

```sh
cargo build --release --locked
python3 benchmarks/load.py > sweep.jsonl
```

For a small smoke test use `python3 benchmarks/load.py --sessions 10 --hz 5 --seconds 2`. For A/B comparisons pass each archived binary with `--exe`. Match binary SHA-256, hardware, CPU allocation, host load, packet sizes and test parameters when reproducing results.

## Method and limits

* A session is a distinct UDP client socket, authenticated QUIC connection and unique egress socket. One local adapter and one single-hop relay serve up to 20 sessions per shard. At 1,000 sessions this means 50 relay processes and 50 adapter processes on **one host**. It does not represent 1,000 independent players, one relay handling 1,000 flows or the two-hop adaptive topology.
* Each run uses ephemeral credentials and a fixed loopback echo destination. The harness verifies the flow identifier on every response, checks stable and distinct egress ports, and queries authenticated active session counts before measuring. It stops on a mismatch. Linux loopback bypasses Windows capture and public-source limits.
* The first exploratory baseline burst produced 998 of 1,000 warm-up replies within six seconds. The timed trials below instead launch 20 flows at a time with 60 ms spacing, retrying warm-up only. This isolates steady-state forwarding. Cold-start burst capacity remains unverified.
* After warm-up every flow sends 128-byte payloads at an offered 5 or 50 Hz, staggered across clients for five seconds. The destination echoes each payload. The script counts unique deliveries through a one-second drain, measures RTT and records any schedule shortfall separately. RTT includes generator and echo scheduling. Throughput counts both application directions for completed replies and excludes QUIC headers, retransmissions and control traffic.
* CPU is process time divided by the timed interval, in cores. RSS is the end-of-send sum for each process group and includes shared pages counted multiple times. Per-flow RSS includes fixed process cost. It is neither incremental heap allocation nor a leak estimate.
* Each cell is a single sample on a shared two-vCPU Linux container with concurrent development activity. There is no statistical ranking. Repeat on isolated systems to decide capacity or performance regressions. TCP, multipath, public-IP quotas and geographic routes need separate tests.

## Observed trials

| Build | Flows | Hz | Schedule met % | Loss % | p95 ms | Payload Mbps | Relay CPU cores | Relay RSS MiB |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| baseline | 10 | 5 | 100.0 | 0.0 | 1.242 | 0.102 | 0.012 | 6.0 |
| baseline | 100 | 5 | 100.0 | 0.0 | 0.496 | 1.024 | 0.054 | 35.7 |
| baseline | 1000 | 5 | 100.0 | 0.0 | 3.54 | 10.24 | 0.288 | 352.7 |
| baseline | 10 | 50 | 100.0 | 0.0 | 3.641 | 1.024 | 0.044 | 5.9 |
| baseline | 100 | 50 | 99.988 | 0.0 | 1.968 | 10.239 | 0.228 | 35.4 |
| baseline | 1000 | 50 | 43.052 | 16.5214 | 89.717 | 36.802 | 0.73 | 352.4 |
| candidate | 10 | 5 | 100.0 | 0.0 | 2.011 | 0.102 | 0.012 | 6.1 |
| candidate | 100 | 5 | 100.0 | 0.0 | 1.453 | 1.024 | 0.066 | 35.8 |
| candidate | 1000 | 5 | 99.996 | 0.0 | 1.306 | 10.24 | 0.29 | 356.2 |
| candidate | 10 | 50 | 100.0 | 0.0 | 1.758 | 1.024 | 0.058 | 5.9 |
| candidate | 100 | 50 | 100.0 | 0.0 | 2.134 | 10.24 | 0.226 | 35.8 |
| candidate | 1000 | 50 | 35.899 | 9.6281 | 74.939 | 33.221 | 0.752 | 357.3 |
