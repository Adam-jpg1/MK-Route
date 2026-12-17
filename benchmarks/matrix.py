"""Seeded policy sensitivity analysis. No product, network or user data."""
from argparse import ArgumentParser
from collections import deque
import csv
import heapq
import math
from pathlib import Path
from random import Random
from statistics import fmean

SCENES = "healthy direct_queue congestion burst asymmetric correlated primary_down all_down overload random".split()
POLICIES = "direct vpn single reactive predictive old_9ea2d4e mk_03dbc82 candidate no_copy xor10".split()
STEP = 20  # ms, one fixed-size 128-byte payload per tick
INF = math.inf
FIELDS = "median_ms p95_ms p99_ms jitter_ms loss_pct late_or_lost_80ms_pct longest_loss_ms interruptions recovery_ms switches extra_pct probes extra_bytes_per_payload".split()


def trace(scene, seed):
    """One immutable impairment schedule shared by all strategies."""
    r = Random(seed)
    start = r.randrange(12200, 16200, STEP)
    duration = r.randrange(2600, 6400, STEP)
    base = [r.uniform(16, 48), r.uniform(18, 41), r.uniform(26, 51)]
    period, width = r.randrange(12, 35), r.randrange(2, 9)
    random_loss = r.uniform(.025, .14)
    rows = []
    for t in range(0, 30000, STEP):
        data, probes, spare = [], [], []
        elapsed = t - start
        active = 0 <= elapsed < duration
        for path, floor in enumerate(base):
            delay = floor + r.uniform(-2, 2)
            loss = 0
            if active:
                if scene == "all_down" or (scene == "correlated" and path != 0):
                    loss = 1
                if scene == "direct_queue" and path == 0:
                    delay += r.uniform(12, 110)
                    loss = .03
                if scene == "random":
                    loss = random_loss if path == 1 else random_loss / 3
                if path == 1:
                    if scene == "primary_down":
                        loss = 1
                    elif scene == "burst" and elapsed // STEP % period < width:
                        loss = 1
                    elif scene == "congestion":
                        delay += elapsed / duration * 115
                    elif scene == "overload":
                        delay += r.uniform(12, 65)
                        loss = .04
                    elif scene == "asymmetric":
                        # Reverse-only slow queue. We model the combined RTT.
                        delay += r.uniform(20, 105)
            for dest in data, probes, spare:
                dest.append(INF if r.random() < loss else delay + r.uniform(-1, 1))
        rows.append((data, probes, spare, 31 if active and scene == "overload" else 4))
    return start, rows


def quantile(ordered, p):
    return ordered[math.ceil(len(ordered)*p)-1] if ordered else None


def jitter(values):
    return fmean(abs(a-b) for a,b in zip(values,values[1:])) if len(values)>1 else 0


def score(samples, load, policy):
    if not samples or not any(map(math.isfinite, list(samples)[-2:])):
        return INF
    values = [v for v in samples if math.isfinite(v)]
    if policy in ("predictive", "reactive"):
        trend = (values[-1]-values[-4])/3 if len(values)>=4 else 0
        return fmean(values[-3:]) + (4*trend if policy == "predictive" else 0)
    ordered = sorted(values)
    median = quantile(ordered,.5)
    ewma = values[0]
    for v in values[1:]:
        ewma = .8*ewma + .2*v
    return (median + .35*(quantile(ordered,.95)-median)
            + .1*(quantile(ordered,.99)-median) + 1.2*jitter(values)
            + 300*(1-len(values)/len(samples)) + .5*max(0,ewma-median)
            + 2*max(0,load-20))


def parity(arrivals, at, delay):
    """Optimistic XOR decoder. Reconstruct only one erasure from 10 packets."""
    block = arrivals[-10:]
    if block.count(INF) == 1 and math.isfinite(delay):
        ready = max(at+delay, max(v for v in block if math.isfinite(v)))
        arrivals[len(arrivals)-10+block.index(INF)] = ready


def timing(samples):
    recent = [v for v in samples if math.isfinite(v)][-12:]
    if len(recent)<3:
        return (120,200)
    peak = max(recent)
    return (min(500,max(60,math.ceil(2*peak))),
            min(750,max(45,math.ceil(3*peak+10))))


def simulate(policy, start, rows):
    dynamic = policy not in ("direct", "vpn", "single")
    accelerated = dynamic and policy != "old_9ea2d4e"
    candidate = policy in ("candidate","xor10","no_copy")
    retry = 200 if accelerated else 250
    deadlines = {1:(120,200),2:(120,200)}
    current = {"direct":0,"vpn":2}.get(policy,1)
    hist = {p:deque(maxlen=64) for p in (1,2)}
    pending, load, last = {}, {1:4,2:4}, {}
    next_tick = changed = switches = extra = probes = 0
    arrivals, feedback = [], []
    urgent = set()
    for i,(data, ping, spare, utilization) in enumerate(rows):
        t = i*STEP
        while feedback and feedback[0][0]<=t:
            when,path = heapq.heappop(feedback)
            last[path] = when
            urgent.discard(path)
        for path,(sent,delay,capacity) in list(pending.items()):
            if sent+delay <= t:
                hist[path].append(delay)
                load[path] = capacity
                del pending[path]
                if path in urgent:
                    urgent.remove(path)
                    last.pop(path,None)
        silence = deadlines.get(current,(120,200))[0]
        if accelerated and current in last and t-last[current]>=silence and current not in urgent:
            urgent.add(current)
            next_tick = t
        if dynamic and t>=next_tick:
            wake = None
            for p in (1,2):
                timeout = 150 if accelerated else 0
                if candidate:
                    deadlines[p] = timing(hist[p])
                    timeout = deadlines[p][1]
                    if current==p and p in urgent:
                        wake = timeout
                    else:
                        timeout = max(timeout,200)
                if p in pending:
                    remaining = timeout-(t-pending[p][0])
                    if remaining>0:
                        if candidate and current==p and p in urgent:
                            wake = remaining
                        continue
                    hist[p].append(INF)
                pending[p] = (t,ping[p],utilization if p==1 else 4)
                probes += 1
            a,b = current,3-current
            sa,sb = [score(hist[p],load[p],policy) for p in (a,b)]
            if sb < INF and (sa==INF or (t-changed>=10000 and len(hist[b])>=5
                                           and sb+max(4,.1*sa)<sa)):
                current = b
                changed = t
                switches += 1
            healthy = all(len(h)>10 and INF not in list(h)[-8:] for h in hist.values())
            next_tick = t+(wake or (1000 if healthy and current not in urgent else retry))
        peer = 3-current
        arrival = t+data[current]
        arrivals.append(arrival)
        if dynamic and math.isfinite(arrival):
            heapq.heappush(feedback,(arrival,current))
        if (policy in ("old_9ea2d4e","mk_03dbc82","candidate","xor10") and i and i%10==0
                and INF in list(hist[current])[-5:] and load[peer]<24
                and score(hist[peer],load[peer],policy)<INF):
            extra += 1
            if policy=="xor10":
                parity(arrivals,t,spare[peer])
            else:
                arrivals[-1] = min(arrival,t+spare[peer])
    return metrics(arrivals,start,switches,extra,probes)


def metrics(arrivals,start,switches,extra,probes):
    run = longest = events = late = 0
    values = []
    for i,v in enumerate(arrivals):
        if math.isfinite(v):
            run = 0
            values.append(v-i*STEP)
        else:
            events += int(run==0)
            run += STEP
            longest = max(longest,run)
        late += int(v-i*STEP>80)
    ordered = sorted(values)
    n = len(arrivals)
    # First arrival from a packet emitted during or after outage onset.
    first = min(arrivals[start//STEP:])
    recovery = first-start if math.isfinite(first) else None
    return [quantile(ordered,p) for p in (.5,.95,.99)] + [
        jitter(values),100*(n-len(values))/n,100*late/n,longest,events,recovery,
        switches,100*extra/n,probes,(extra*197+probes*139)/n]


def graph(summary, out):
    colors = ["#112238","#15385d","#195989","#1671a8","#0a799b"]
    svg = ['<svg xmlns="http://www.w3.org/2000/svg" width="1300" height="1130" viewBox="0 0 1300 1130">',
           '<rect width="100%" height="100%" fill="#090f18"/>',
           '<g fill="#f2f6ff" font-family="sans-serif" font-size="14">']
    def label(x,y,s,size=14):
        svg.append(f'<text x="{x}" y="{y}" font-size="{size}">{s}</text>')
    label(32,40,"MK Route   /   Synthetic path policy trials",24)
    label(32,70,"Means across paired seeds. Darker cells indicate lower values within each panel. No commercial product was tested.")
    for panel,(field,title) in enumerate([("loss_pct","Missing replies (%)"),("p99_ms","Delivered RTT p99 (ms)")]):
        top=120+panel*505
        label(32,top,title,19)
        high=max(row[field] for row in summary.values())
        for i,s in enumerate(SCENES):
            label(32,top+74+39*i,s.replace("_"," "))
        for j,p in enumerate(POLICIES):
            x=156+110*j
            label(x,top+40,p,13)
            for i,s in enumerate(SCENES):
                y=top+50+39*i
                z=summary[s,p][field]
                color=colors[round(4*math.sqrt(z/high))] if high else colors[0]
                svg.append(f'<rect x="{x}" y="{y}" width="106" height="36" rx="4" fill="{color}"/>')
                label(x+22,y+23,f'{z:.2f}')
    svg.append('</g></svg>')
    out.write_text("\n".join(svg)+"\n")


def main():
    ap=ArgumentParser()
    ap.add_argument("--seed",type=int,default=704419)
    ap.add_argument("--trials",type=int,default=32)
    ap.add_argument("--out",type=Path,default=Path(__file__).parent)
    args=ap.parse_args()
    if args.trials<2:
        ap.error("use at least two seeds")
    args.out.mkdir(parents=True,exist_ok=True)
    seeds = Random(args.seed).sample(range(1,2**31),args.trials)
    summary={}
    with (args.out/"matrix-trials.csv").open("w",newline="") as f, (args.out/"matrix.csv").open("w",newline="") as g:
        raw,agg=(csv.writer(x,lineterminator="\n") for x in (f,g))
        raw.writerow(["scenario","policy","seed",*FIELDS])
        agg.writerow(["scenario","policy","trials",*FIELDS])
        for s in SCENES:
            traces = [(seed,*trace(s,seed)) for seed in seeds]
            for p in POLICIES:
                runs=[]
                for seed,start,rows in traces:
                    values=simulate(p,start,rows)
                    if s not in ("primary_down","all_down","correlated"):
                        values[FIELDS.index("recovery_ms")]=None
                    raw.writerow([s,p,seed,*[None if x is None else round(x,4) for x in values]])
                    runs.append(values)
                avg=[round(fmean(col),4) if None not in col else None for col in zip(*runs)]
                summary[s,p]=dict(zip(FIELDS,avg))
                agg.writerow([s,p,len(seeds),*avg])
    graph(summary,args.out/"matrix.svg")


if __name__=="__main__":
    main()
