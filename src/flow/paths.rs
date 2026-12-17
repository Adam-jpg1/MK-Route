// One authenticated QUIC connection per path. A 128-bit capability groups paths
// at the egress. Only the egress creates the destination-facing socket.
use super::*;
use std::collections::{BTreeMap, VecDeque};
type Id = [u8; 16];
type Msg = (Connection, Vec<u8>);
pub(super) type Registry = Arc<Mutex<HashMap<Id, (Id, mpsc::Sender<Msg>)>>>;
const GAP: Duration = Duration::from_millis(4);
const DATA: u8 = 1;
const PING: u8 = 2;
const DOWN: u8 = 3;
const LIMIT: usize = MAX + 9;
fn frame(kind: u8, seq: u64, data: &[u8]) -> Vec<u8> {
    [&[kind][..], &seq.to_be_bytes(), data].concat()
}
fn number(d: &[u8]) -> u64 {
    u64::from_be_bytes(d[1..9].try_into().unwrap())
}
#[derive(Default)]
struct Order {
    next: u64,
    q: BTreeMap<u64, Vec<u8>>,
    deadline: Option<Instant>,
}
impl Order {
    fn insert(&mut self, d: &[u8]) {
        let n = number(d);
        if n < self.next || n == u64::MAX {
            return;
        }
        if n - self.next >= 64 {
            self.next = n - 63;
            self.q.retain(|&k, _| k >= self.next);
        }
        self.q.entry(n).or_insert_with(|| d[9..].to_vec());
    }
    fn drain(&mut self, expired: bool) -> Vec<Vec<u8>> {
        let mut v = vec![];
        if expired {
            if let Some((&n, _)) = self.q.first_key_value() {
                self.next = n;
            }
        }
        while let Some(b) = self.q.remove(&self.next) {
            v.push(b);
            self.next += 1;
        }
        if self.q.is_empty() {
            self.deadline = None
        } else if expired || self.deadline.is_none() {
            self.deadline = Some(Instant::now() + GAP)
        }
        v
    }
    fn wait(&self) -> Duration {
        self.deadline
            .map(|t| t.saturating_duration_since(Instant::now()))
            .unwrap_or(IDLE)
    }
}
async fn exit_socket(dest: SocketAddr, mut rx: mpsc::Receiver<Msg>, m: M) -> Result<()> {
    let s = UdpSocket::bind(any(dest)).await?;
    s.connect(dest).await?;
    let mut buf = [0; MAX + 1];
    let mut order = Order::default();
    let mut back = None::<Connection>;
    let mut high = None;
    let mut down = 0;
    let mut last = Instant::now();
    loop {
        let mut expired = false;
        tokio::select! {
        _=tokio::time::sleep(IDLE.saturating_sub(last.elapsed()))=>return Ok(()),
        _=tokio::time::sleep(order.wait()),if order.deadline.is_some()=>expired=true,
        msg=rx.recv()=>{
        let Some((c,d))=msg else{return Ok(())};
        if d[0]==PING{
        let mut pong=d;pong.push(m.active.load(Relaxed).min(32) as u8);let _=c.send_datagram(pong.into());continue
        }
        last=Instant::now();
        let n=number(&d);
        if high.is_none_or(|k|n>k){high=Some(n);back=Some(c)}
        order.insert(&d);
        },
        n=s.recv(&mut buf)=>{
        let n=n?;ensure!(n<=MAX,"mtu");
        if let Some(c)=&back{
        m.charge(n+9)?;
        if c.send_datagram(frame(DOWN,down,&buf[..n]).into()).is_err(){m.errors.fetch_add(1,Relaxed);}
        down+=1;m.record(n);
        }
        }
        }
        for d in order.drain(expired) {
            s.send(&d).await?;
            m.record(d.len());
        }
    }
}
pub(super) async fn accept(
    mut l: Link,
    reg: Registry,
    dest: SocketAddr,
    m: M,
    scope: Option<[u8; 32]>,
) -> Result<()> {
    let _a = Active::new(&m);
    let mut id = [0; 16];
    timeout(SETUP, l.rx.read_exact(&mut id)).await??;
    // The same ticket can traverse two approved ingress nodes. Other
    // customers cannot join a flow by choosing the same client session ID.
    if let Some(key) = scope {
        use ring::hmac;
        let mac = hmac::sign(&hmac::Key::new(hmac::HMAC_SHA256, &key), &id);
        id.copy_from_slice(&mac.as_ref()[..16]);
    }
    if let Some(next) = std::env::var_os("MK_NEXT") {
        let peer = next.to_string_lossy().parse::<SocketAddr>()?;
        ensure!(
            peer.port() != 0 && (public(peer.ip()) || peer.ip().is_loopback()),
            "invalid egress"
        );
        let up = Connector::from_dir(peer, "upstream")?;
        let mut link = up.connect(3).await?;
        link.tx.write_all(&id).await?;
        let mut proof = [0; 80];
        timeout(SETUP, link.rx.read_exact(&mut proof)).await??;
        ensure!(
            std::str::from_utf8(&proof[16..])?.trim_end_matches('\0') == dest.to_string(),
            "upstream target mismatch"
        );
        l.tx.write_all(&proof).await?;
        loop {
            tokio::select! {
            _=tokio::time::sleep(IDLE)=>return Ok(()),
            d=l.c.read_datagram()=>{let d=d?;ensure!((9..=LIMIT).contains(&d.len()),"framing");m.charge(d.len())?;m.record(d.len());link.c.send_datagram(d)?;},
            d=link.c.read_datagram()=>{let d=d?;m.charge(d.len())?;m.record(d.len());l.c.send_datagram(d)?;}
            }
        }
    }
    let (cookie, tx) = {
        let mut registry = reg.lock().unwrap();
        registry.retain(|_, v| !v.1.is_closed());
        ensure!(
            registry.len() < 32 || registry.contains_key(&id),
            "capacity"
        );
        registry
            .entry(id)
            .or_insert_with(|| {
                let (tx, rx) = mpsc::channel(128);
                spawn(m.clone(), exit_socket(dest, rx, m.clone()));
                (rand::random::<Id>(), tx)
            })
            .clone()
    };
    let mut proof = [0; 80];
    proof[..16].copy_from_slice(&cookie);
    let label = dest.to_string();
    proof[16..16 + label.len()].copy_from_slice(label.as_bytes());
    l.tx.write_all(&proof).await?;
    loop {
        let d = timeout(IDLE, l.c.read_datagram()).await??;
        ensure!(
            (9..=LIMIT).contains(&d.len()) && (d[0] == DATA || (d[0] == PING && d.len() == 9)),
            "framing"
        );
        m.charge(d.len())?;
        tx.try_send((l.c.clone(), d.to_vec()))
            .map_err(|_| anyhow::anyhow!("egress busy or expired"))?;
    }
}
#[derive(Default)]
struct Quality {
    samples: VecDeque<Option<f64>>,
    load: u8,
    pending: Option<(u64, Instant)>,
    ok: bool,
}
impl Quality {
    fn push(&mut self, x: Option<f64>) {
        if self.samples.len() == 64 {
            self.samples.pop_front();
        }
        self.samples.push_back(x);
        self.ok = x.is_some() || self.samples.iter().rev().take(2).any(Option::is_some);
    }
    // Bound fast retries to paths with observed low tail latency. A missed
    // probe must not shrink the estimate during the second confirmation.
    fn timing(&self) -> (Duration, Duration) {
        let mut rtts = self.samples.iter().rev().flatten().take(12);
        let mut peak = 0f64;
        for _ in 0..3 {
            let Some(sample) = rtts.next() else {
                return (Duration::from_millis(120), Duration::from_millis(200));
            };
            peak = peak.max(*sample);
        }
        peak = rtts.fold(peak, |a, b| a.max(*b));
        (
            Duration::from_millis((2. * peak).ceil().clamp(60., 500.) as u64),
            Duration::from_millis((3. * peak + 10.).ceil().clamp(45., 750.) as u64),
        )
    }
    fn score(&self, mode: &str) -> f64 {
        if !self.ok {
            return f64::INFINITY;
        }
        let v = self.samples.iter().copied().collect::<Vec<_>>();
        let s = crate::stats(&v);
        let (tail, jitter, loss) = match mode {
            "latency" => (0.12, 0.3, 1.),
            "competitive" => (0.35, 1.2, 3.),
            "stability" => (0.45, 1.6, 5.),
            _ => (0.25, 0.8, 2.),
        };
        let med = s.median.unwrap_or(1000.);
        med + tail * (s.p95.unwrap_or(med) - med)
            + 0.1 * (s.p99.unwrap_or(med) - med)
            + jitter * s.jitter.unwrap_or(0.)
            + loss * s.loss
            + 0.5 * (s.forecast.unwrap_or(med) - med).max(0.)
            + f64::from(self.load.saturating_sub(20)) * 2.
    }
}
enum Event {
    Up(Connection, [u8; 80]),
    Frame(Vec<u8>),
    Down,
}

async fn follow(
    con: &Connector,
    id: Id,
    index: usize,
    out: &mpsc::Sender<(usize, Event)>,
) -> Result<()> {
    let mut l = con.connect(3).await?;
    l.tx.write_all(&id).await?;
    let mut proof = [0; 80];
    timeout(SETUP, l.rx.read_exact(&mut proof)).await??;
    if let Some(expected) = con.pinned {
        ensure!(
            std::str::from_utf8(&proof[16..])?
                .trim_end_matches('\0')
                .parse::<SocketAddr>()?
                == expected,
            "unexpected destination"
        );
    }
    out.send((index, Event::Up(l.c.clone(), proof)))
        .await
        .map_err(|_| anyhow::anyhow!("session ended"))?;
    loop {
        let d = l.c.read_datagram().await?;
        ensure!((9..=LIMIT).contains(&d.len()), "invalid downstream length");
        out.send((index, Event::Frame(d.to_vec())))
            .await
            .map_err(|_| anyhow::anyhow!("session ended"))?;
    }
}

fn preferable(active: &Quality, other: &Quality, dwell: Duration, mode: &str) -> bool {
    if !other.ok {
        return false;
    }
    if !active.ok {
        return true;
    }
    let cost = active.score(mode);
    other.samples.len() >= 5
        && dwell >= Duration::from_secs(10)
        && other.score(mode) + (cost * 0.1).max(4.) < cost
}
fn duplicate(mode: &str, seq: u64, active: &Quality, other: &Quality) -> bool {
    matches!(mode, "competitive" | "stability")
        && seq > 0
        && seq % 10 == 0
        && active.samples.iter().rev().take(5).any(Option::is_none)
        && other.ok
        && other.load < 24
}
pub(super) async fn run(
    c: Connector,
    alt: Connector,
    s: Arc<UdpSocket>,
    local: (
        SocketAddr,
        mpsc::Receiver<Vec<u8>>,
        String,
        crate::owner::Identity,
    ),
    mode: String,
    m: M,
) -> Result<()> {
    let (addr, mut rx, path, pid) = local;
    let id = rand::random::<Id>();

    let mut links: [Option<Connection>; 2] = [None, None];
    let mut q = [Quality::default(), Quality::default()];
    let mut tasks = tokio::task::JoinSet::new();
    let (tx, mut events) = mpsc::channel(128);
    for (i, con) in [c, alt].into_iter().enumerate() {
        let tx = tx.clone();
        tasks.spawn(async move {
            let mut delay = 1;
            loop {
                let started = Instant::now();
                let _ = follow(&con, id, i, &tx).await;
                if tx.send((i, Event::Down)).await.is_err() {
                    break;
                }
                if started.elapsed() > Duration::from_secs(15) {
                    delay = 1
                }
                tokio::time::sleep(Duration::from_secs(delay)).await;
                delay = (delay * 2).min(8);
            }
        });
    }
    drop(tx);
    let _active = Active::new(&m);
    let mut current = 0;
    let mut changed = Instant::now();
    let mut order = Order::default();
    let mut last = Instant::now();
    let mut seq = 0u64;
    let mut tick = 0u64;
    let mut wake = Instant::now() + Duration::from_millis(250);
    let mut pending = VecDeque::new();
    let mut proof = None;
    let mut logged = None;
    let mut joined = [false; 2];
    // Probe sooner only when an established return stream falls silent.
    let mut received = [None::<Instant>; 2];
    let mut accelerated = [false; 2];
    loop {
        let mut expired = false;
        tokio::select! {
            _=tokio::time::sleep(IDLE.saturating_sub(last.elapsed()))=>return Ok(()),
            _=tokio::time::sleep(order.wait()),if order.deadline.is_some()=>expired=true,
            _=tokio::time::sleep(wake.saturating_duration_since(Instant::now()))=>{
                tick+=1;
                let mut retry=None;
                for (index,(quality,link)) in q.iter_mut().zip(&links).enumerate(){
                    let urgent = index==current && accelerated[index];
                    let mut timeout=quality.timing().1;
                    if !urgent {timeout=timeout.max(Duration::from_millis(200));}
                    if urgent {retry=Some(timeout);}
                    if let Some((_,sent))=quality.pending {
                        if let Some(remaining)=timeout.checked_sub(sent.elapsed()){
                            if urgent {retry=Some(remaining);}
                            continue
                        }
                        quality.pending=None;
                        quality.push(None)
                    }
                    if quality.samples.len()>=4 && quality.samples.iter().rev().take(4).all(Option::is_none){if let Some(link)=link{link.close(1u32.into(),b"unresponsive path");} continue}
                    if let Some(c)=link{
                        if c.send_datagram(frame(PING,tick,&[]).into()).is_ok(){
                            quality.pending=Some((tick,Instant::now()));
                        }else{quality.ok=false}
                    }
                }
                if preferable(&q[current],&q[1-current],changed.elapsed(),&mode){
                    current=1-current;
                    changed=Instant::now();
                }
                let healthy=q.iter().all(|p|p.ok&&p.samples.len()>10&&p.samples.iter().rev().take(8).all(Option::is_some));
                wake=Instant::now()+retry.unwrap_or_else(||Duration::from_millis(if healthy{1000}else{200}));
                let info=q.iter().map(|p|if p.samples.is_empty(){serde_json::Value::Null}else{
                    serde_json::json!({"score":p.score(&mode),"healthy":p.ok,"load":p.load,"quality":crate::stats(&p.samples.iter().copied().collect::<Vec<_>>())})
                }).collect::<Vec<_>>();
                *m.paths.lock().unwrap()=serde_json::json!({"active":current,"paths":info});
            }
            v=rx.recv()=>{
                let Some(v)=v else{return Ok(())};
                last=Instant::now();
                if !accelerated[current] && received[current].is_some_and(|at|at.elapsed()>=q[current].timing().0){
                    accelerated[current]=true;
                    wake=last;
                }
                if pending.len()==64 {pending.pop_front();m.rejected.fetch_add(1,Relaxed);}
                pending.push_back((last,v));
            }
            event=events.recv()=>{
                let Some((i,e))=event else{anyhow::bail!("no paths")};
                match e{
                    Event::Up(l,p)=>{
                        // A restarted egress must never take over an existing game flow.
                        if proof.is_some_and(|first|first!=p){
                            m.rejected.fetch_add(1,Relaxed);
                            l.close(1u32.into(),b"egress changed");
                            continue
                        }
                        proof=Some(p);
                        if joined[i]{m.rejoins.fetch_add(1,Relaxed);}
                        joined[i]=true;
                        q[i]=Quality::default();
                        received[i]=None;
                        accelerated[i]=false;
                        links[i]=Some(l);
                        wake=Instant::now();
                    }
                    Event::Down=>{
                        links[i]=None;
                        q[i].ok=false;
                        q[i].pending=None;
                        m.errors.fetch_add(1,Relaxed);
                    }
                    Event::Frame(d) if links[i].is_some()=>{
                        if d.len()==10&&d[0]==PING{
                            if let Some((k,t))=q[i].pending{
                                if k==number(&d){
                                    q[i].pending=None;
                                    q[i].load=d[9];
                                    q[i].push(Some(t.elapsed().as_secs_f64()*1000.));
                                    // A healthy pong with no server traffic is not a failure.
                                    if accelerated[i] {received[i]=None;accelerated[i]=false;}
                                }
                            }
                        }else if d[0]==DOWN {
                            received[i]=Some(Instant::now());
                            accelerated[i]=false;
                            order.insert(&d);
                        }
                    }
                    Event::Frame(_)=>{}
                }
            }
        }
        while let Some((at, v)) = pending.front() {
            if at.elapsed()
                > if seq == 0 {
                    SETUP
                } else {
                    Duration::from_millis(250)
                }
            {
                pending.pop_front();
                m.rejected.fetch_add(1, Relaxed);
                continue;
            }
            let bytes = frame(DATA, seq, v);
            let mut sent = false;
            for i in [current, 1 - current] {
                let Some(l) = &links[i] else { continue };
                if sent && !duplicate(&mode, seq, &q[current], &q[i]) {
                    break;
                }
                if l.send_datagram(bytes.clone().into()).is_ok() {
                    if !sent {
                        current = i;
                    } else {
                        m.copies.fetch_add(1, Relaxed);
                    }
                    sent = true;
                }
            }
            if !sent {
                break;
            }
            if logged != Some(current) {
                if logged.is_some() {
                    m.switches.fetch_add(1, Relaxed);
                }
                eprintln!("udp-path={current}");
                logged = Some(current);
                changed = Instant::now();
            }
            seq += 1;
            m.record(v.len());
            m.udp.fetch_add(1, Relaxed);
            pending.pop_front();
        }
        for v in order.drain(expired) {
            ensure!(
                crate::owner::check(addr, s.local_addr()?, false, &path) == Some(pid),
                "owner changed"
            );
            s.send_to(&v, addr).await?;
            m.record(v.len());
            m.udp.fetch_add(1, Relaxed);
        }
    }
}
#[test]
fn bounded_decisions() {
    let (mut a, mut b) = (Quality::default(), Quality::default());
    for _ in 0..100 {
        a.push(Some(90.));
        b.push(Some(20.));
    }
    assert_eq!(a.samples.len(), 64);
    assert!(!preferable(&a, &b, Duration::from_secs(9), "automatic"));
    assert!(preferable(&a, &b, Duration::from_secs(10), "automatic"));
    a.push(None);
    assert_eq!(
        (1..=100)
            .filter(|&n| duplicate("competitive", n, &a, &b))
            .count(),
        10
    );
    assert!(!duplicate("automatic", 10, &a, &b));
    b.load = 24;
    assert!(!duplicate("competitive", 10, &a, &b));
    a.push(None);
    assert!(preferable(&a, &b, Duration::ZERO, "latency"));
}
#[test]
fn reorder_and_drop_duplicates() {
    let mut r = Order::default();
    for n in [1, 1, 0, 3] {
        r.insert(&frame(DATA, n, &[n as u8]))
    }
    assert_eq!(r.drain(false), vec![vec![0], vec![1]]);
    assert_eq!(r.drain(true), vec![vec![3]]);
    r.insert(&frame(DATA, 0, &[0]));
    assert!(r.drain(false).is_empty());
}

#[test]
fn recovery_deadline_respects_measured_rtt() {
    let mut p = Quality::default();
    assert_eq!(p.timing().1.as_millis(), 200);
    for _ in 0..12 {
        p.push(Some(8.));
    }
    assert_eq!(p.timing().1.as_millis(), 45);
    p.push(Some(130.));
    p.push(None);
    assert_eq!(p.timing().1.as_millis(), 400);
    assert_eq!(p.timing().0.as_millis(), 260);
    p.push(Some(1000.));
    assert_eq!(p.timing().1.as_millis(), 750);
}

#[test]
fn profiles_have_distinct_costs_and_redundancy() {
    let mut p = Quality::default();
    let mut standby = Quality::default();
    for v in [20., 21., 22., 90., 24.] {
        p.push(Some(v));
        standby.push(Some(25.));
    }
    p.push(None);
    assert!(p.score("latency") < p.score("automatic"));
    assert!(p.score("automatic") < p.score("competitive"));
    assert!(p.score("competitive") < p.score("stability"));
    for mode in ["automatic", "latency", "manual"] {
        assert!(!duplicate(mode, 10, &p, &standby));
    }
    for mode in ["competitive", "stability"] {
        assert!(duplicate(mode, 10, &p, &standby));
    }
}
