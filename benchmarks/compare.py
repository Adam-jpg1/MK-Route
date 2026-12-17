"""Deterministic sensitivity analysis. No external traffic or measured Internet data."""
import csv,math,random,resource,statistics as st,time
from pathlib import Path
scenarios="stable buildup spikes random burst outage correlated overload oscillation background".split()
strategies="direct single reactive predictive adaptive selective".split()
def percentile(x,q):
    return sorted(x)[math.ceil(q*len(x))-1] if x else 0
def trace(s,seed):
    r=random.Random(seed)
    for t in range(240):
        x=[r.uniform(m-1,m+1) for m in [23,26,31]]
        if s=="buildup" and 40<=t<150:x[1]+=(t-40)*.65
        if s=="spikes" and t%37==0:x[1]+=100
        if s=="random" and r.random()<.07:x[1]=None
        if s=="burst" and t%50 in range(22,26):x[1]=None
        if s=="outage" and 70<=t<140:x[1]=None
        if s=="correlated" and 70<=t<90:x[1]=x[2]=None
        if s=="overload" and 40<=t<150:x[1]+=30
        if s=="oscillation":x[1+(t//7)%2]+=18
        if s=="background" and 50<=t<120:
            queue=r.uniform(10,90)
            x=[v+queue for v in x]
        yield x,30 if s=="overload" and 40<=t<150 else 3
def score(h,load,policy):
    v=[x for x in h if x is not None]
    if not v or h[-2:]==[None,None]:return math.inf
    if policy in ("reactive","predictive"):
        trend=(v[-1]-v[-4])/3 if len(v)>=4 else 0
        return st.mean(v[-3:])+(4*trend if policy=="predictive" else 0)
    med=percentile(v,.5)
    jitter=st.mean(abs(a-b) for a,b in zip(v,v[1:])) if len(v)>1 else 0
    ew=v[0]
    for x in v[1:]:ew=.8*ew+.2*x
    return (med+.25*(percentile(v,.95)-med)+.1*(percentile(v,.99)-med)+.8*jitter+
            200*(1-len(v)/len(h))+.5*max(0,ew-med)+2*max(0,load-20))
def simulate(policy,series):
    active=0 if policy=="direct" else 1
    history=[[],[],[]]
    switched=last=extra=run=longest=events=0
    values=[]
    for t,(x,load) in enumerate(series):
        # Choose from previous observations only. One time step represents 500 ms.
        if policy not in ("direct","single") and t>=5:
            other=3-active
            scores=[0]+[score(history[k],prev_load if k==1 else 3,policy) for k in (1,2)]
            if scores[other]<math.inf and (scores[active]==math.inf or
                (t-last>=20 and scores[other]+max(4,scores[active]*.1)<scores[active])):
                active=other;last=t;switched+=1
        y=x[active]
        if policy=="selective" and t%10==0 and None in history[active][-5:] and history[3-active][-1:]!=[None]:
            extra+=1
            choices=[a for a in (y,x[3-active]) if a is not None]
            y=min(choices,default=None)
        if y is None:
            events+=int(run==0);run+=1;longest=max(run,longest)
        else:values.append(y);run=0
        for k in (1,2):history[k]=(history[k]+[x[k]])[-64:]
        prev_load=load
    return [percentile(values,q) for q in (.5,.95,.99)]+[
        st.mean(abs(a-b) for a,b in zip(values,values[1:])),100*(1-len(values)/len(series)),
        longest*.5,events,switched,100*extra/len(series)]
if __name__=="__main__":
    start=time.process_time()
    with (Path(__file__).parent/"simulation.csv").open("w") as f:
        w=csv.writer(f,lineterminator="\n")
        w.writerow("scenario policy median_ms p95_ms p99_ms jitter_ms loss_pct longest_gap_s interruptions switches extra_copies_pct".split())
        for s in scenarios:
            traces=[list(trace(s,i)) for i in range(10)]
            for p in strategies:
                rows=[simulate(p,x) for x in traces]
                w.writerow([s,p]+[round(st.mean(c),3) for c in zip(*rows)])
    print("simulation only CPU seconds",round(time.process_time()-start,3),"peak RSS KiB on Linux",resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
