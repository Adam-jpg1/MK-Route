# Reading the synthetic comparison

[Chart](../benchmarks/matrix.svg) · [Means](../benchmarks/matrix.csv) · [Per-seed data](../benchmarks/matrix-trials.csv) · [Transport measurements](../benchmarks/REPORT.md)

The policy matrix is a sensitivity test. Every strategy sees the same precomputed impairment schedule within a seed. Each trial emits 1,500 fixed 128-byte messages over 30 seconds at 50 Hz. Each of ten scenarios uses 32 seeds. Replicate from the checkout root with Python 3.

```sh
python3 benchmarks/matrix_test.py
python3 benchmarks/matrix.py --out matrix-repeat
python3 benchmarks/matrix.py --seed 972631 --out matrix-holdout
```

Direct, single relay and VPN-style policies use fixed paths 0, 1 and 2 respectively. Path distributions differ. The VPN label means a fixed tunnel path and cannot predict a particular product's behavior. Reactive and predictive models differ by a linear trend term. The historical and candidate models approximate competitive scoring and timeouts, with observations quantized to 20 ms. The candidate uses recent peak RTT for silence and confirmation deadlines. The model omits real QUIC handshakes, connection resets, socket costs and the reorder buffer. Asymmetric queueing enters as additional RTT. CPU and memory results belong to separate live tests.

Recovery measures the first reply to a packet sent from outage onset onward. A primary outage may leave a policy already using another path unaffected. Missing and late replies are counted separately from delivered-packet percentiles. The 80 ms deadline is illustrative. Extra bytes estimate client-side control and redundant traffic with 139 bytes per probe exchange and 197 per spare datagram. This excludes base packet costs, provider accounting and other hops.

For primary outages, mean missing replies fell from 1.365% in the 03dbc82 model to 0.788% in the candidate. Mean recovery moved from 408 to 261 ms. Only 10 of 32 candidate trials recovered within 250 ms. The second seed set gave 1.302% versus 0.756% and 385 versus 251 ms. Healthy means matched. Shared outages still caused about 15% loss. These scenarios differ from the repeated fault workload.

Removing copies entirely gave 0.813% missing on primary outages. Most of the modelled difference came from detection timing. The XOR experiment replaces each selective copy with one parity packet covering ten messages. It assumes an optimistic single-erasure decoder and equal transmission opportunities. Under random loss, XOR recovered a few more late replies but did not beat duplication at the 80 ms deadline. No parity codec is enabled by this comparison.
