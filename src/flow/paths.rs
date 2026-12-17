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
pub(super) async fn accept(mut l: Link, reg: Registry, dest: SocketAddr, m: M) -> Result<()> {
    let _a = Active::new(&m);
    let mut id = [0; 16];
    timeout(SETUP, l.rx.read_exact(&mut id)).await??;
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
pub(super) async fn run(
    c: Connector,
    alt: Connector,
    s: Arc<UdpSocket>,
    local: (SocketAddr, mpsc::Receiver<Vec<u8>>, String, u32),
    m: M,
) -> Result<()> {
    let (addr, mut rx, path, pid) = local;
    let id = rand::random::<Id>();
    let mode = std::env::var("MK_MODE").unwrap_or_default();
    let mut links: [Option<Connection>; 2] = [None, None];
    let mut quality = [Quality::default(), Quality::default()];
    let mut tasks = tokio::task::JoinSet::new();
    let (tx, mut events) = mpsc::channel(128);
    for (i, con) in [c, alt].into_iter().enumerate() {
        let tx = tx.clone();
        tasks.spawn(async move {
            let mut l = con.connect(3).await?;
            l.tx.write_all(&id).await?;
            let mut proof = vec![0; 80];
            timeout(SETUP, l.rx.read_exact(&mut proof)).await??;
            if let Ok(expected) = std::env::var("MK_CAPTURE_TARGET") {
                ensure!(
                    std::str::from_utf8(&proof[16..])?
                        .trim_end_matches('\0')
                        .parse::<SocketAddr>()?
                        == expected.parse()?,
                    "unexpected destination"
                );
            }
            tx.send((i, Some(l.c.clone()), proof)).await?;
            loop {
                let d = l.c.read_datagram().await?;
                tx.send((i, None, d.to_vec()))
                    .await
                    .map_err(|_| anyhow::anyhow!("closed"))?;
            }
            #[allow(unreachable_code)]
            Ok::<(), anyhow::Error>(())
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
    let mut wake = Instant::now() + Duration::from_millis(500);
    let mut pending = VecDeque::new();
    let mut proof = None;
    let mut logged = None;
    loop {
        let mut expired = false;
        tokio::select! {
               _=tokio::time::sleep(IDLE.saturating_sub(last.elapsed()))=>return Ok(()),
               _=tokio::time::sleep(order.wait()),if order.deadline.is_some()=>expired=true,
               _=tokio::time::sleep(wake.saturating_duration_since(Instant::now()))=>{
               tick+=1;
               for (q,link) in quality.iter_mut().zip(&links){
               if q.pending.take().is_some(){q.push(None)}
               if let Some(c)=link{
               if c.send_datagram(frame(PING,tick,&[]).into()).is_ok(){q.pending=Some((tick,Instant::now()))}else{q.ok=false}
               }
               }
               let scores=[quality[0].score(&mode),quality[1].score(&mode)];
               let best=1-current;
               if quality[best].ok && (!quality[current].ok || (quality[best].samples.len()>=5&&changed.elapsed()>=Duration::from_secs(10)&&scores[best]+(scores[current]*0.1).max(4.)<scores[current])){
               current=best;changed=Instant::now();
               }
               let healthy=quality.iter().all(|q|q.ok&&q.samples.len()>10&&q.samples.iter().rev().take(8).all(Option::is_some));
               wake=Instant::now()+Duration::from_millis(if healthy{1500}else{500});
               let info=quality.iter().map(|q|if q.samples.is_empty(){serde_json::Value::Null}else{serde_json::json!({"score":q.score(&mode),"healthy":q.ok,"load":q.load,"quality":crate::stats(&q.samples.iter().copied().collect::<Vec<_>>())})}).collect::<Vec<_>>();
               *m.paths.lock().unwrap()=serde_json::json!({"active":current,"paths":info});
               },
               v=rx.recv()=>{let Some(v)=v else{return Ok(())};last=Instant::now();ensure!(pending.len()<64,"path queue full");pending.push_back(v);},
               e=events.recv()=>{
               let Some((i,link,d))=e else{anyhow::bail!("no paths")};
               if let Some(l)=link{
        if let Some(first)=&proof{ensure!(first==&d,"alternate does not share egress socket")}else{proof=Some(d)}
        links[i]=Some(l);
        }
               else if d.len()==10&&d[0]==PING{
               if let Some((k,t))=quality[i].pending{if k==number(&d){quality[i].pending=None;quality[i].load=d[9];quality[i].push(Some(t.elapsed().as_secs_f64()*1000.));}}
               }else if (9..=LIMIT).contains(&d.len())&&d[0]==DOWN{order.insert(&d);}
               }
               }
        while let Some(v) = pending.front() {
            if links[current].is_none() {
                if links[1 - current].is_none() {
                    break;
                }
                current = 1 - current;
            }
            let bytes = frame(DATA, seq, v);
            let mut sent = false;
            for i in [current, 1 - current] {
                let Some(l) = &links[i] else { continue };
                if sent
                    && !(matches!(mode.as_str(), "competitive" | "stability")
                        && seq % 10 == 0
                        && quality[current]
                            .samples
                            .iter()
                            .rev()
                            .take(5)
                            .any(Option::is_none)
                        && quality[i].ok)
                {
                    break;
                }
                if l.send_datagram(bytes.clone().into()).is_ok() {
                    if !sent {
                        current = i;
                    }
                    sent = true;
                }
            }
            ensure!(sent, "all paths closed");
            if logged != Some(current) {
                eprintln!("udp-path={current}");
                logged = Some(current);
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
