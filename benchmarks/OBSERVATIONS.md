# Controlled recovery trials for the private beta

The Linux transport in f4a25e8 matches d361c6a. Tests used actual local QUIC processes with induced impairments. See [method and model](REPORT.md) for workload definitions and the [simulation heatmap](matrix.svg) for synthetic policy comparisons. No game servers or commercial products participated.

## Observed primary failures

Legacy is 9ea2d4e. Previous is the prior 6dfe3d8 client. Timing adds only the adaptive deadline implementation. Integrated also contains the admission and rate accounting changes. Repeat is an independent second run of the integrated binary. A build cache initially returned the integrated executable for the historical checkout. SHA-256 identified the duplicate, so its measurements are labeled repeat. The actual legacy trial used a freshly rebuilt, distinct executable.

| Seed | Build | Lost % | Median recovery ms | p95 ms | Max ms | Under 250 ms | Copies | Switches | Rejoins | Queue bytes per packet sent |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 0 | legacy | 12.323 | 1552.62 | 2000.14 | 2083.71 | 0/30 | 107 | 41 | 30 | 338.6 |
| 0 | previous | 3.635 | 342.13 | 419.21 | 426.84 | 3/30 | 50 | 38 | 30 | 367.5 |
| 0 | timing | 1.776 | 150.46 | 230.89 | 305.87 | 29/30 | 35 | 38 | 30 | 371.6 |
| 0 | integrated | 1.682 | 146.8 | 218.77 | 289.66 | 29/30 | 42 | 39 | 30 | 371.7 |
| 0 | repeat | 1.665 | 139.43 | 197.03 | 199.8 | 30/30 | 39 | 39 | 30 | 371.9 |
| 90137 | legacy | 14.13 | 1824.98 | 2078.01 | 2078.01 | 0/4 | 6 | 5 | 4 | 335.2 |
| 90137 | previous | 4.334 | 397.08 | 472.61 | 472.61 | 0/4 | 7 | 7 | 4 | 371.8 |
| 90137 | timing | 2.861 | 260.38 | 429.64 | 429.64 | 2/4 | 3 | 7 | 4 | 375.4 |
| 90137 | integrated | 2.441 | 188.23 | 535.42 | 535.42 | 3/4 | 4 | 6 | 4 | 374.1 |
| 90137 | repeat | 1.787 | 196.34 | 232.03 | 232.03 | 4/4 | 1 | 4 | 4 | 375.8 |
| 712067 | legacy | 13.007 | 1577.69 | 1996.3 | 1996.3 | 0/4 | 18 | 5 | 4 | 340.5 |
| 712067 | previous | 4.815 | 417.11 | 451.17 | 451.17 | 0/4 | 17 | 6 | 4 | 370.8 |
| 712067 | timing | 3.625 | 293.21 | 544.51 | 544.51 | 1/4 | 4 | 6 | 4 | 373.0 |
| 712067 | integrated | 3.331 | 270.64 | 402.49 | 402.49 | 0/4 | 5 | 6 | 4 | 373.4 |
| 712067 | repeat | 2.785 | 239.31 | 330.03 | 330.03 | 3/4 | 3 | 6 | 4 | 372.7 |
| 33017 | legacy | 11.779 | 1417.04 | 2005.65 | 2005.65 | 0/4 | 14 | 5 | 4 | 344.2 |
| 33017 | previous | 4.478 | 424.87 | 464.28 | 464.28 | 0/4 | 16 | 7 | 4 | 367.1 |
| 33017 | timing | 2.488 | 239.72 | 277.15 | 277.15 | 2/4 | 11 | 4 | 4 | 372.3 |
| 33017 | integrated | 2.504 | 234.25 | 262.84 | 262.84 | 2/4 | 11 | 5 | 4 | 372.4 |
| 33017 | repeat | 2.397 | 235.68 | 272.22 | 272.22 | 2/4 | 27 | 7 | 4 | 372.8 |

Seed zero used 30 failures. All other seeds used four each, so their p95 equals their maximum. Each run preserved one destination-visible source socket with zero duplicate or non-increasing application deliveries. Restart guards passed. A successful rejoin alone does not demonstrate uninterrupted play.

The timing-only build improved both loss and median recovery over the previous build on every schedule. On seed zero, the integrated build sent 42 extra application copies versus 50 on the previous build, with 39 switches versus 38. Ingress queue bytes rose about 1.2% in total. Results support faster detection as the main contributor. They do not isolate the effects of OS scheduling, transient contention or wire-level retransmission. Packet counts and delivery timing varied across runs. The first paired seeds overlapped separate load testing. Legacy and repeat ran later. These are matched configurations, with no claim of identical physical queue behavior.

## Paced healthy loopback

Medians of four trials per build, 1,000 measured packets per trial and ten warm-ups. Trials alternated build order and shared the host with fault tests. All measured replies matched. P95 values are medians of trial percentiles. Direct excludes forwarding processes. Compare the magnitude of direct-path variation before interpreting small differences.

| Mode | Build | Median ms | p95 ms | p99 ms | CPU % of one core | Summed RSS MiB |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| direct | previous | 0.053 | 0.439 | 2.086 | 0.0 | 0.0 |
| direct | integrated | 0.065 | 0.191 | 0.713 | 0.0 | 0.0 |
| one | previous | 0.307 | 0.768 | 2.621 | 2.65 | 9.611 |
| one | integrated | 0.347 | 0.872 | 2.413 | 2.75 | 9.729 |
| two_active_standby | previous | 0.458 | 1.201 | 3.025 | 4.45 | 19.918 |
| two_active_standby | integrated | 0.422 | 1.04 | 2.716 | 3.8 | 19.572 |

Single-hop p95 increased in this sample and adaptive p95 decreased. Zero degradation remains unproven. Repeat under controlled physical load before making any latency claims.

## Raw results

The following JSON includes the measured recovery interval for every fault. The client and egress arrays contain RSS in KiB, open descriptor count and process CPU ticks. The healthy_start tuple counts packets sent and received at warm-up cutoff with packets still in flight. It is not a steady-state loss estimate.

```json
{
  "recovery": [
    {
      "seed": 90137,
      "sent": 5053,
      "received": 4834,
      "loss_pct": 4.334,
      "recovery_ms": [
        363.85,
        430.31,
        472.61,
        351.41
      ],
      "wire_bytes": 1878461,
      "healthy_start": [
        246,
        245
      ],
      "rtt_ms": [
        14.624,
        38.868,
        69.799
      ],
      "copies": 7,
      "switches": 7,
      "rejoins": 4,
      "client": [
        5128,
        10,
        95
      ],
      "egress": [
        5444,
        8,
        66
      ],
      "duplicates": 0,
      "order_errors": 0,
      "sources": 1,
      "build": "previous"
    },
    {
      "seed": 90137,
      "sent": 4998,
      "received": 4855,
      "loss_pct": 2.861,
      "recovery_ms": [
        429.64,
        159.76,
        302.85,
        217.92
      ],
      "wire_bytes": 1876126,
      "healthy_start": [
        231,
        228
      ],
      "rtt_ms": [
        14.577,
        33.936,
        63.804
      ],
      "copies": 3,
      "switches": 7,
      "rejoins": 4,
      "client": [
        5216,
        10,
        97
      ],
      "egress": [
        5280,
        8,
        65
      ],
      "duplicates": 0,
      "order_errors": 0,
      "sources": 1,
      "build": "timing"
    },
    {
      "seed": 90137,
      "sent": 4997,
      "received": 4875,
      "loss_pct": 2.441,
      "recovery_ms": [
        212.27,
        164.18,
        535.42,
        138.14
      ],
      "wire_bytes": 1869622,
      "healthy_start": [
        231,
        229
      ],
      "rtt_ms": [
        14.589,
        34.017,
        68.442
      ],
      "copies": 4,
      "switches": 6,
      "rejoins": 4,
      "client": [
        5068,
        10,
        101
      ],
      "egress": [
        5400,
        8,
        64
      ],
      "duplicates": 0,
      "order_errors": 0,
      "sources": 1,
      "build": "integrated"
    },
    {
      "seed": 712067,
      "sent": 5192,
      "received": 4942,
      "loss_pct": 4.815,
      "recovery_ms": [
        389.44,
        361.13,
        451.17,
        444.78
      ],
      "wire_bytes": 1925355,
      "healthy_start": [
        296,
        292
      ],
      "rtt_ms": [
        26.457,
        50.866,
        88.812
      ],
      "copies": 17,
      "switches": 6,
      "rejoins": 4,
      "client": [
        5192,
        10,
        97
      ],
      "egress": [
        5504,
        8,
        59
      ],
      "duplicates": 0,
      "order_errors": 0,
      "sources": 1,
      "build": "previous"
    },
    {
      "seed": 712067,
      "sent": 5158,
      "received": 4971,
      "loss_pct": 3.625,
      "recovery_ms": [
        282.37,
        544.51,
        304.04,
        219.16
      ],
      "wire_bytes": 1923770,
      "healthy_start": [
        296,
        292
      ],
      "rtt_ms": [
        26.403,
        46.496,
        83.38
      ],
      "copies": 4,
      "switches": 6,
      "rejoins": 4,
      "client": [
        5240,
        10,
        106
      ],
      "egress": [
        5292,
        8,
        59
      ],
      "duplicates": 0,
      "order_errors": 0,
      "sources": 1,
      "build": "timing"
    },
    {
      "seed": 712067,
      "sent": 5163,
      "received": 4991,
      "loss_pct": 3.331,
      "recovery_ms": [
        277.79,
        402.49,
        263.49,
        251.01
      ],
      "wire_bytes": 1928093,
      "healthy_start": [
        296,
        292
      ],
      "rtt_ms": [
        26.458,
        49.197,
        80.457
      ],
      "copies": 5,
      "switches": 6,
      "rejoins": 4,
      "client": [
        4996,
        10,
        100
      ],
      "egress": [
        5456,
        8,
        61
      ],
      "duplicates": 0,
      "order_errors": 0,
      "sources": 1,
      "build": "integrated"
    },
    {
      "seed": 33017,
      "sent": 5427,
      "received": 5184,
      "loss_pct": 4.478,
      "recovery_ms": [
        464.28,
        448.2,
        401.54,
        368.02
      ],
      "wire_bytes": 1992050,
      "healthy_start": [
        297,
        293
      ],
      "rtt_ms": [
        24.741,
        28.348,
        32.726
      ],
      "copies": 16,
      "switches": 7,
      "rejoins": 4,
      "client": [
        5024,
        10,
        103
      ],
      "egress": [
        5316,
        8,
        69
      ],
      "duplicates": 0,
      "order_errors": 0,
      "sources": 1,
      "build": "previous"
    },
    {
      "seed": 33017,
      "sent": 5425,
      "received": 5290,
      "loss_pct": 2.488,
      "recovery_ms": [
        272.54,
        277.15,
        206.89,
        199.77
      ],
      "wire_bytes": 2019873,
      "healthy_start": [
        296,
        283
      ],
      "rtt_ms": [
        24.723,
        28.667,
        32.81
      ],
      "copies": 11,
      "switches": 4,
      "rejoins": 4,
      "client": [
        5104,
        10,
        100
      ],
      "egress": [
        5320,
        8,
        68
      ],
      "duplicates": 0,
      "order_errors": 0,
      "sources": 1,
      "build": "timing"
    },
    {
      "seed": 33017,
      "sent": 5431,
      "received": 5295,
      "loss_pct": 2.504,
      "recovery_ms": [
        262.84,
        195.64,
        211.59,
        256.9
      ],
      "wire_bytes": 2022639,
      "healthy_start": [
        297,
        292
      ],
      "rtt_ms": [
        24.738,
        28.716,
        32.932
      ],
      "copies": 11,
      "switches": 5,
      "rejoins": 4,
      "client": [
        5188,
        10,
        105
      ],
      "egress": [
        5328,
        8,
        68
      ],
      "duplicates": 0,
      "order_errors": 0,
      "sources": 1,
      "build": "integrated"
    },
    {
      "seed": 0,
      "sent": 38626,
      "received": 37222,
      "loss_pct": 3.635,
      "recovery_ms": [
        364.08,
        337.26,
        380.49,
        341.09,
        336.9,
        426.84,
        419.2,
        389.85,
        337.27,
        406.05,
        340.48,
        335.57,
        325.37,
        335.13,
        339.7,
        338.69,
        340.61,
        138.83,
        198.03,
        357.77,
        419.21,
        336.35,
        363.9,
        218.38,
        367.39,
        383.86,
        343.54,
        401.96,
        343.18,
        347.68
      ],
      "wire_bytes": 14194121,
      "healthy_start": [
        296,
        293
      ],
      "rtt_ms": [
        9.104,
        14.843,
        18.409
      ],
      "copies": 50,
      "switches": 38,
      "rejoins": 30,
      "client": [
        5128,
        10,
        715
      ],
      "egress": [
        5252,
        8,
        467
      ],
      "duplicates": 0,
      "order_errors": 0,
      "sources": 1,
      "build": "previous"
    },
    {
      "seed": 0,
      "sent": 38626,
      "received": 37940,
      "loss_pct": 1.776,
      "recovery_ms": [
        151.66,
        194.75,
        187.85,
        135.62,
        184.99,
        207.12,
        186.85,
        118.7,
        125.93,
        115.02,
        82.58,
        132.83,
        126.35,
        305.87,
        198.07,
        230.89,
        152.43,
        125.65,
        113.91,
        124.83,
        175.59,
        176.32,
        159.23,
        185.43,
        149.26,
        134.71,
        124.07,
        205.07,
        94.15,
        84.2
      ],
      "wire_bytes": 14353199,
      "healthy_start": [
        297,
        294
      ],
      "rtt_ms": [
        9.097,
        14.859,
        18.295
      ],
      "copies": 35,
      "switches": 38,
      "rejoins": 30,
      "client": [
        5384,
        10,
        724
      ],
      "egress": [
        5572,
        8,
        428
      ],
      "duplicates": 0,
      "order_errors": 0,
      "sources": 1,
      "build": "timing"
    },
    {
      "seed": 0,
      "sent": 38646,
      "received": 37996,
      "loss_pct": 1.682,
      "recovery_ms": [
        147.69,
        145.0,
        156.84,
        145.23,
        155.08,
        120.71,
        203.23,
        175.22,
        125.41,
        153.76,
        135.17,
        182.14,
        131.61,
        218.77,
        147.46,
        126.77,
        95.72,
        130.22,
        175.95,
        185.94,
        289.66,
        138.16,
        115.19,
        125.15,
        146.13,
        127.35,
        187.14,
        165.23,
        138.32,
        175.09
      ],
      "wire_bytes": 14365946,
      "healthy_start": [
        297,
        294
      ],
      "rtt_ms": [
        9.089,
        14.846,
        18.383
      ],
      "copies": 42,
      "switches": 39,
      "rejoins": 30,
      "client": [
        5204,
        10,
        712
      ],
      "egress": [
        5520,
        8,
        436
      ],
      "duplicates": 0,
      "order_errors": 0,
      "sources": 1,
      "build": "integrated"
    },
    {
      "seed": 90137,
      "sent": 5407,
      "received": 4643,
      "loss_pct": 14.13,
      "recovery_ms": [
        2033.98,
        1348.2,
        2078.01,
        1615.98
      ],
      "wire_bytes": 1812395,
      "healthy_start": [
        293,
        290
      ],
      "rtt_ms": [
        13.811,
        20.517,
        25.968
      ],
      "copies": 6,
      "switches": 5,
      "rejoins": 4,
      "client": [
        4920,
        10,
        109
      ],
      "egress": [
        5596,
        8,
        67
      ],
      "duplicates": 0,
      "order_errors": 0,
      "sources": 1,
      "build": "legacy"
    },
    {
      "seed": 712067,
      "sent": 5428,
      "received": 4722,
      "loss_pct": 13.007,
      "recovery_ms": [
        1080.01,
        1734.85,
        1420.53,
        1996.3
      ],
      "wire_bytes": 1848375,
      "healthy_start": [
        297,
        292
      ],
      "rtt_ms": [
        26.202,
        32.926,
        35.615
      ],
      "copies": 18,
      "switches": 5,
      "rejoins": 4,
      "client": [
        4828,
        10,
        97
      ],
      "egress": [
        5368,
        8,
        59
      ],
      "duplicates": 0,
      "order_errors": 0,
      "sources": 1,
      "build": "legacy"
    },
    {
      "seed": 33017,
      "sent": 5425,
      "received": 4786,
      "loss_pct": 11.779,
      "recovery_ms": [
        2005.65,
        1575.41,
        1258.67,
        1063.6
      ],
      "wire_bytes": 1867321,
      "healthy_start": [
        296,
        292
      ],
      "rtt_ms": [
        24.719,
        28.165,
        33.062
      ],
      "copies": 14,
      "switches": 5,
      "rejoins": 4,
      "client": [
        4868,
        10,
        100
      ],
      "egress": [
        5288,
        8,
        58
      ],
      "duplicates": 0,
      "order_errors": 0,
      "sources": 1,
      "build": "legacy"
    },
    {
      "seed": 0,
      "sent": 38804,
      "received": 34022,
      "loss_pct": 12.323,
      "recovery_ms": [
        1884.5,
        1528.27,
        1074.74,
        1675.96,
        330.81,
        1855.14,
        1429.76,
        1199.26,
        1681.34,
        1253.93,
        1339.51,
        2000.14,
        1576.98,
        1260.7,
        359.07,
        1928.29,
        1827.97,
        377.58,
        1700.45,
        1308.88,
        1863.77,
        1420.94,
        408.77,
        1959.66,
        1766.27,
        1310.68,
        1975.29,
        1451.19,
        2083.71,
        1645.81
      ],
      "wire_bytes": 13137921,
      "healthy_start": [
        296,
        293
      ],
      "rtt_ms": [
        9.09,
        14.312,
        17.288
      ],
      "copies": 107,
      "switches": 41,
      "rejoins": 30,
      "client": [
        5120,
        10,
        742
      ],
      "egress": [
        5372,
        8,
        401
      ],
      "duplicates": 0,
      "order_errors": 0,
      "sources": 1,
      "build": "legacy"
    },
    {
      "seed": 90137,
      "sent": 5260,
      "received": 5166,
      "loss_pct": 1.787,
      "recovery_ms": [
        232.03,
        215.26,
        177.43,
        160.72
      ],
      "wire_bytes": 1976458,
      "healthy_start": [
        297,
        295
      ],
      "rtt_ms": [
        14.139,
        23.164,
        33.868
      ],
      "copies": 1,
      "switches": 4,
      "rejoins": 4,
      "client": [
        5012,
        10,
        110
      ],
      "egress": [
        5396,
        8,
        68
      ],
      "duplicates": 0,
      "order_errors": 0,
      "sources": 1,
      "build": "repeat"
    },
    {
      "seed": 712067,
      "sent": 5422,
      "received": 5271,
      "loss_pct": 2.785,
      "recovery_ms": [
        330.03,
        228.75,
        204.29,
        249.87
      ],
      "wire_bytes": 2020956,
      "healthy_start": [
        291,
        286
      ],
      "rtt_ms": [
        26.18,
        32.961,
        38.41
      ],
      "copies": 3,
      "switches": 6,
      "rejoins": 4,
      "client": [
        5204,
        10,
        97
      ],
      "egress": [
        5456,
        8,
        59
      ],
      "duplicates": 0,
      "order_errors": 0,
      "sources": 1,
      "build": "repeat"
    },
    {
      "seed": 33017,
      "sent": 5423,
      "received": 5293,
      "loss_pct": 2.397,
      "recovery_ms": [
        260.8,
        199.63,
        210.55,
        272.22
      ],
      "wire_bytes": 2021625,
      "healthy_start": [
        297,
        293
      ],
      "rtt_ms": [
        24.731,
        27.879,
        32.896
      ],
      "copies": 27,
      "switches": 7,
      "rejoins": 4,
      "client": [
        5140,
        10,
        97
      ],
      "egress": [
        5392,
        8,
        62
      ],
      "duplicates": 0,
      "order_errors": 0,
      "sources": 1,
      "build": "repeat"
    },
    {
      "seed": 0,
      "sent": 38802,
      "received": 38156,
      "loss_pct": 1.665,
      "recovery_ms": [
        156.71,
        126.62,
        145.7,
        144.35,
        135.31,
        125.77,
        124.8,
        197.03,
        135.13,
        177.82,
        199.8,
        178.81,
        184.16,
        124.81,
        177.74,
        135.58,
        96.34,
        83.6,
        152.83,
        134.94,
        127.89,
        135.17,
        155.84,
        113.45,
        156.71,
        182.92,
        125.95,
        134.7,
        187.7,
        143.28
      ],
      "wire_bytes": 14431518,
      "healthy_start": [
        296,
        294
      ],
      "rtt_ms": [
        9.089,
        14.149,
        17.341
      ],
      "copies": 39,
      "switches": 39,
      "rejoins": 30,
      "client": [
        5100,
        10,
        779
      ],
      "egress": [
        5392,
        8,
        437
      ],
      "duplicates": 0,
      "order_errors": 0,
      "sources": 1,
      "build": "repeat"
    }
  ],
  "healthy": [
    {
      "trial": 1,
      "build": "previous",
      "mode": "direct",
      "packets": 1000,
      "median_ms": 0.03270999968663091,
      "p95_ms": 0.10146299973712303,
      "p99_ms": 0.2800620004563825,
      "cpu_one_core_pct": 0.0,
      "final_sum_rss_mib": 0
    },
    {
      "trial": 1,
      "build": "previous",
      "mode": "one",
      "packets": 1000,
      "median_ms": 0.3468630002316786,
      "p95_ms": 0.6207459991856012,
      "p99_ms": 2.7164560015080497,
      "cpu_one_core_pct": 2.9998989892012395,
      "final_sum_rss_mib": 9.52734375
    },
    {
      "trial": 1,
      "build": "previous",
      "mode": "two_active_standby",
      "packets": 1000,
      "median_ms": 0.47010849993966985,
      "p95_ms": 0.9994770007324405,
      "p99_ms": 3.269921000537579,
      "cpu_one_core_pct": 4.599778528483091,
      "final_sum_rss_mib": 19.984375
    },
    {
      "trial": 1,
      "build": "integrated",
      "mode": "direct",
      "packets": 1000,
      "median_ms": 0.07068600007187342,
      "p95_ms": 0.230056999498629,
      "p99_ms": 0.7812780004314845,
      "cpu_one_core_pct": 0.0,
      "final_sum_rss_mib": 0
    },
    {
      "trial": 1,
      "build": "integrated",
      "mode": "one",
      "packets": 1000,
      "median_ms": 0.3303280000181985,
      "p95_ms": 0.6275010000535985,
      "p99_ms": 1.4207220010575838,
      "cpu_one_core_pct": 2.699926583866401,
      "final_sum_rss_mib": 9.71875
    },
    {
      "trial": 1,
      "build": "integrated",
      "mode": "two_active_standby",
      "packets": 1000,
      "median_ms": 0.3999524997198023,
      "p95_ms": 0.711902999682934,
      "p99_ms": 1.4658399995823856,
      "cpu_one_core_pct": 3.4998839826958394,
      "final_sum_rss_mib": 19.35546875
    },
    {
      "trial": 2,
      "build": "integrated",
      "mode": "direct",
      "packets": 1000,
      "median_ms": 0.05821800004923716,
      "p95_ms": 0.13706699974136427,
      "p99_ms": 0.6453130008594599,
      "cpu_one_core_pct": 0.0,
      "final_sum_rss_mib": 0
    },
    {
      "trial": 2,
      "build": "integrated",
      "mode": "one",
      "packets": 1000,
      "median_ms": 0.3460375000940985,
      "p95_ms": 1.0780359989439603,
      "p99_ms": 3.399957000510767,
      "cpu_one_core_pct": 2.599898679608298,
      "final_sum_rss_mib": 9.7421875
    },
    {
      "trial": 2,
      "build": "integrated",
      "mode": "two_active_standby",
      "packets": 1000,
      "median_ms": 0.47247749989765,
      "p95_ms": 2.1657050001522293,
      "p99_ms": 8.01153000065824,
      "cpu_one_core_pct": 4.099844851621106,
      "final_sum_rss_mib": 19.98046875
    },
    {
      "trial": 2,
      "build": "previous",
      "mode": "direct",
      "packets": 1000,
      "median_ms": 0.09157800013781525,
      "p95_ms": 1.237446000232012,
      "p99_ms": 4.812806999325403,
      "cpu_one_core_pct": 0.0,
      "final_sum_rss_mib": 0
    },
    {
      "trial": 2,
      "build": "previous",
      "mode": "one",
      "packets": 1000,
      "median_ms": 0.3163874998790561,
      "p95_ms": 1.6040490008890629,
      "p99_ms": 4.880790998868179,
      "cpu_one_core_pct": 2.799910514020196,
      "final_sum_rss_mib": 9.71875
    },
    {
      "trial": 2,
      "build": "previous",
      "mode": "two_active_standby",
      "packets": 1000,
      "median_ms": 0.44568200064531993,
      "p95_ms": 1.4018040001246845,
      "p99_ms": 3.8320199982990744,
      "cpu_one_core_pct": 4.299845352191475,
      "final_sum_rss_mib": 19.75390625
    },
    {
      "trial": 3,
      "build": "previous",
      "mode": "direct",
      "packets": 1000,
      "median_ms": 0.07217399888759246,
      "p95_ms": 0.7569120007246966,
      "p99_ms": 3.8921750001463806,
      "cpu_one_core_pct": 0.0,
      "final_sum_rss_mib": 0
    },
    {
      "trial": 3,
      "build": "previous",
      "mode": "one",
      "packets": 1000,
      "median_ms": 0.29850000009901123,
      "p95_ms": 0.7628499988641124,
      "p99_ms": 2.526239999497193,
      "cpu_one_core_pct": 2.3999355458909806,
      "final_sum_rss_mib": 9.40234375
    },
    {
      "trial": 3,
      "build": "previous",
      "mode": "two_active_standby",
      "packets": 1000,
      "median_ms": 0.4042549999212497,
      "p95_ms": 0.8548799996788148,
      "p99_ms": 2.5405710002814885,
      "cpu_one_core_pct": 3.6998341316262238,
      "final_sum_rss_mib": 20.15625
    },
    {
      "trial": 3,
      "build": "integrated",
      "mode": "direct",
      "packets": 1000,
      "median_ms": 0.05844300085300347,
      "p95_ms": 0.15248000090650748,
      "p99_ms": 0.6095389999245526,
      "cpu_one_core_pct": 0.0,
      "final_sum_rss_mib": 0
    },
    {
      "trial": 3,
      "build": "integrated",
      "mode": "one",
      "packets": 1000,
      "median_ms": 0.34707350005191984,
      "p95_ms": 0.6650630002695834,
      "p99_ms": 1.8094079987349687,
      "cpu_one_core_pct": 2.7998938089874965,
      "final_sum_rss_mib": 9.48828125
    },
    {
      "trial": 3,
      "build": "integrated",
      "mode": "two_active_standby",
      "packets": 1000,
      "median_ms": 0.33015299959515687,
      "p95_ms": 0.6533149989991216,
      "p99_ms": 1.6866529986145906,
      "cpu_one_core_pct": 3.099831140728271,
      "final_sum_rss_mib": 19.62109375
    },
    {
      "trial": 4,
      "build": "integrated",
      "mode": "direct",
      "packets": 1000,
      "median_ms": 0.08092700045381207,
      "p95_ms": 0.23920099920360371,
      "p99_ms": 0.8209580009861384,
      "cpu_one_core_pct": 0.0,
      "final_sum_rss_mib": 0
    },
    {
      "trial": 4,
      "build": "integrated",
      "mode": "one",
      "packets": 1000,
      "median_ms": 0.35869100065610837,
      "p95_ms": 1.1137999990751268,
      "p99_ms": 3.0166899996402208,
      "cpu_one_core_pct": 2.8998772368867756,
      "final_sum_rss_mib": 9.73828125
    },
    {
      "trial": 4,
      "build": "integrated",
      "mode": "two_active_standby",
      "packets": 1000,
      "median_ms": 0.44310849989415146,
      "p95_ms": 1.3676409998879535,
      "p99_ms": 3.7456740010384237,
      "cpu_one_core_pct": 4.399833953785743,
      "final_sum_rss_mib": 19.5234375
    },
    {
      "trial": 4,
      "build": "previous",
      "mode": "direct",
      "packets": 1000,
      "median_ms": 0.03331500010972377,
      "p95_ms": 0.12093199984519742,
      "p99_ms": 0.24641100026201457,
      "cpu_one_core_pct": 0.0,
      "final_sum_rss_mib": 0
    },
    {
      "trial": 4,
      "build": "previous",
      "mode": "one",
      "packets": 1000,
      "median_ms": 0.28067350012861425,
      "p95_ms": 0.7727450010861503,
      "p99_ms": 2.017663000515313,
      "cpu_one_core_pct": 2.49991692776047,
      "final_sum_rss_mib": 9.6953125
    },
    {
      "trial": 4,
      "build": "previous",
      "mode": "two_active_standby",
      "packets": 1000,
      "median_ms": 0.496774000566802,
      "p95_ms": 1.4460509992204607,
      "p99_ms": 2.781004001008114,
      "cpu_one_core_pct": 4.999820643933347,
      "final_sum_rss_mib": 19.8515625
    }
  ]
}
```
