"""Indicative private group capacity and transfer. No provider or network calls."""
import argparse
import csv
import math
import sys

# kbit/s total application payload, active UDP flows, wire multiplier
WORKLOAD = {"low": (50, 1, 3.0), "typical": (100, 1, 3.2), "high": (250, 3, 4.0)}


def estimate(users, workload, price=8, included=1000, overage=.01, duty=1, hours=30, session_hours=2):
    kbps, flows, factor = WORKLOAD[workload]
    # Reserve four data slots under the 24-slot withdrawal threshold.
    cap = 20 // (2 * flows)
    groups = math.ceil(users / cap)
    active = math.ceil(users * duty * 720 / hours)
    outbound = users * kbps * factor * 0.324 * duty
    # Budget the busiest ingress and egress at half each. No pooled allowance.
    extra = 0
    for count in (cap, users % cap):
        if count:
            half = count * kbps * factor * .324 * duty / 2
            extra += 2 * max(0, half - included) * (users // cap if count == cap else 1)
    base = groups * 3 * price
    # Each gigabyte is decimal. The rate already includes both directions.
    payload_gb_hour = kbps * 3600 / 8_000_000
    return dict(scenario=workload, concurrent=users, kbps=kbps, flows=flows,
                session_hours=session_hours,
                payload_GB_hour=round(payload_gb_hour,6),
                billed_GB_hour=round(payload_gb_hour*factor,6),
                billed_GB_session=round(payload_gb_hour*factor*session_hours,6),
                billed_GB_MAU=round(payload_gb_hour*factor*hours,6),
                users_per_group=cap, vps=groups*3,
                cpu_limit_cores=groups*3, ram_limit_MiB=groups*3*256,
                mean_Mbps=round(users*kbps*factor*duty/1000,3),
                monthly_active=active, USD_per_MAU=round((base+extra*overage)/active,4),
                total_GB=round(outbound,2),
                base_USD=round(base,2), excess_USD=round(extra*overage,2),
                monthly_USD=round(base+extra*overage,2))


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--users", type=int, nargs="+", default=[10,50,100,500,1000,10000])
    parser.add_argument("--price",type=float,default=8,help="USD per server-month")
    parser.add_argument("--included",type=float,default=1000,help="Outbound GB per host")
    parser.add_argument("--overage",type=float,default=.01,help="USD per extra GB")
    parser.add_argument("--duty",type=float,default=1,help="Mean / peak concurrent users")
    parser.add_argument("--hours",type=float,default=30,help="Mean monthly routed hours per active user")
    parser.add_argument("--session-hours",type=float,default=2,help="Typical play session duration")
    args=parser.parse_args()
    if not all(0 <= x <= 1e9 for x in (args.price,args.included,args.overage)) or not (
            0 < args.session_hours <= 720 and 0 < args.hours <= 720 * args.duty <= 720 and all(1 <= x <= 1e9 for x in args.users)):
        parser.error("Invalid plan, concurrency or duty cycle")
    writer=csv.DictWriter(sys.stdout,fieldnames=estimate(1,"low").keys(),lineterminator="\n")
    writer.writeheader()
    for users in args.users:
        for scenario in WORKLOAD:
            writer.writerow(estimate(users,scenario,args.price,args.included,args.overage,args.duty,args.hours,args.session_hours))
