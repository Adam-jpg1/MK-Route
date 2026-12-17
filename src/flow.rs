//! Explicit loopback adapter. No interface, DNS or default route changes.
mod grants;
mod paths;
use anyhow::{ensure, Result};
pub use grants::set_ticket;
use quinn::{rustls, Connection, Endpoint, RecvStream, SendStream};
use std::{
    collections::HashMap,
    net::{IpAddr, SocketAddr},
    sync::{
        atomic::{AtomicU64, Ordering::Relaxed},
        Arc, Mutex,
    },
    time::{Duration, Instant},
};
use subtle::ConstantTimeEq;
use tokio::{
    io::{AsyncReadExt, AsyncWriteExt},
    net::{TcpListener, TcpStream, UdpSocket},
    sync::{mpsc, Semaphore},
    time::timeout,
};
const IDLE: Duration = Duration::from_secs(30);
const SETUP: Duration = Duration::from_secs(6);
const MAX: usize = 1100;
pub fn init() -> Result<()> {
    let pair = rcgen::generate_simple_self_signed(vec!["route.invalid".to_string()])?;
    for (path, data) in [
        ("server.key", pair.signing_key.serialize_der()),
        ("relay.der", pair.cert.der().to_vec()),
        ("client.key", rand::random::<[u8; 32]>().to_vec()),
    ] {
        let mut opt = std::fs::OpenOptions::new();
        #[cfg(unix)]
        {
            use std::os::unix::fs::OpenOptionsExt;
            opt.mode(0o600);
        }
        let mut f = opt.create_new(true).write(true).open(path)?;
        std::io::Write::write_all(&mut f, &data)?;
    }
    Ok(())
}
fn read(name: &str) -> Result<Vec<u8>> {
    Ok(std::fs::read(
        std::path::PathBuf::from(std::env::var("MK_CREDENTIALS")?).join(name),
    )?)
}
fn public(ip: IpAddr) -> bool {
    match ip {
        IpAddr::V4(a) => {
            let [x, y, z, _] = a.octets();
            !matches!(x, 0 | 10 | 127 | 224..=255)
                && !matches!(
                    (x, y),
                    (100, 64..=127) | (169, 254) | (172, 16..=31) | (192, 0 | 168) | (198, 18 | 19)
                )
                && !matches!((x, y, z), (192, 88, 99) | (198, 51, 100) | (203, 0, 113))
                && a.octets() != [168, 63, 129, 16]
        }
        IpAddr::V6(a) => {
            let [x, y, ..] = a.segments();
            (0x2000..0x4000).contains(&x)
                && x != 0x2002
                && x != 0x3fff
                && !(x == 0x2001 && (y < 0x200 || y == 0xdb8))
        }
    }
}
#[derive(Default)]
pub struct Meter {
    pub switches: AtomicU64,
    pub rejoins: AtomicU64,
    pub copies: AtomicU64,
    pub paths: Mutex<serde_json::Value>,
    pub route: Mutex<String>,
    pub measurements: Mutex<serde_json::Value>,
    pub bytes: AtomicU64,
    pub units: AtomicU64,
    pub udp: AtomicU64,
    pub errors: AtomicU64,
    pub active: AtomicU64,
    pub rejected: AtomicU64,
    window: Mutex<Option<(Instant, u64, u64)>>,
}
impl Meter {
    pub fn report(&self) -> serde_json::Value {
        serde_json::json!({"switches":self.switches.load(Relaxed),"rejoins":self.rejoins.load(Relaxed),"copies":self.copies.load(Relaxed),"paths":if self.active.load(Relaxed)==0{serde_json::Value::Null}else{self.paths.lock().unwrap().clone()},"route":*self.route.lock().unwrap(),"measurements":*self.measurements.lock().unwrap(),"bytes":self.bytes.load(Relaxed),"units":self.units.load(Relaxed),"udp":self.udp.load(Relaxed),"errors":self.errors.load(Relaxed),"active":self.active.load(Relaxed),"rejected":self.rejected.load(Relaxed)})
    }
    fn charge(&self, n: usize) -> Result<()> {
        let mut g = self.window.lock().unwrap();
        let w = g.get_or_insert((Instant::now(), 0, 0));
        if w.0.elapsed() >= Duration::from_secs(1) {
            *w = (Instant::now(), 0, 0)
        }
        // A rejected large write must not consume the remaining budget for
        // smaller, unrelated flows in this window.
        if n as u64 > 2_000_000 - w.1 || w.2 >= 5000 {
            self.rejected.fetch_add(1, Relaxed);
            anyhow::bail!("capacity limit");
        }
        w.1 += n as u64;
        w.2 += 1;
        Ok(())
    }
    fn record(&self, n: usize) {
        self.bytes.fetch_add(n as u64, Relaxed);
        self.units.fetch_add(1, Relaxed);
    }
}
type M = Arc<Meter>;
struct Active(M);
impl Active {
    fn new(m: &M) -> Self {
        m.active.fetch_add(1, Relaxed);
        Self(m.clone())
    }
}
impl Drop for Active {
    fn drop(&mut self) {
        self.0.active.fetch_sub(1, Relaxed);
    }
}
fn spawn(m: M, f: impl std::future::Future<Output = Result<()>> + Send + 'static) {
    tokio::spawn(async move {
        if let Err(e) = f.await {
            m.errors.fetch_add(1, Relaxed);
            eprintln!("flow: {e}")
        }
    });
}
fn transport() -> Arc<quinn::TransportConfig> {
    let mut t = quinn::TransportConfig::default();
    t.max_concurrent_bidi_streams(1u32.into())
        .max_concurrent_uni_streams(0u32.into())
        .max_idle_timeout(Some(quinn::VarInt::from_u32(15000).into()))
        .keep_alive_interval(Some(Duration::from_secs(5)))
        .datagram_receive_buffer_size(Some(128 * 1024))
        .datagram_send_buffer_size(128 * 1024)
        .receive_window(262144u32.into())
        .send_window(262144);
    Arc::new(t)
}
struct Link {
    c: Connection,
    tx: SendStream,
    rx: RecvStream,
}
async fn stream(mut tcp: TcpStream, mut l: Link, m: M) -> Result<()> {
    tcp.set_nodelay(true)?;
    let _active = Active::new(&m);
    let (mut a, mut b) = ([0; 16384], [0; 16384]);
    let (mut up, mut down) = (true, true);
    while up || down {
        tokio::select! {
        _=tokio::time::sleep(IDLE)=>break,
        n=tcp.read(&mut a),if up=>{let n=n?;if n==0{up=false;l.tx.finish()?}else{m.charge(n)?;timeout(IDLE,l.tx.write_all(&a[..n])).await??;m.record(n)}},
        n=l.rx.read(&mut b),if down=>{if let Some(n)=n?{m.charge(n)?;timeout(IDLE,tcp.write_all(&b[..n])).await??;m.record(n)}else{down=false;tcp.shutdown().await?}}
        }
    }
    if !up {
        let _ = timeout(SETUP, l.tx.stopped()).await;
    }
    Ok(())
}
async fn datagrams(
    l: Link,
    s: Arc<UdpSocket>,
    mut local: Option<(
        SocketAddr,
        mpsc::Receiver<Vec<u8>>,
        String,
        crate::owner::Identity,
    )>,
    m: M,
) -> Result<()> {
    let _active = Active::new(&m);
    let mut buf = [0; MAX + 1];
    loop {
        tokio::select! {
        _=tokio::time::sleep(IDLE)=>return Ok(()),
        data=async{if let Some((_,rx,_,_))=&mut local{Ok(rx.recv().await)}else{let n=s.recv(&mut buf).await?; Ok::<_,std::io::Error>(Some(buf[..n].to_vec()))}}=>{
        let Some(data)=data? else{return Ok(())};let n=data.len();ensure!(n<=MAX,"oversized datagram");m.charge(n)?;
        timeout(SETUP,l.c.send_datagram_wait(data.into())).await??;m.udp.fetch_add(1,Relaxed);m.record(n)
        },
        result=l.c.read_datagram()=>{
        let data=match result{Ok(d)=>d,Err(quinn::ConnectionError::ApplicationClosed(_))=>return Ok(()),Err(e)=>return Err(e.into())};
        let n=data.len();ensure!(n<=MAX,"oversized datagram");m.charge(n)?;
        if let Some((peer,_,path,pid))=&local{ensure!(crate::owner::check(*peer,s.local_addr()?,false,path)==Some(*pid),"owner changed");s.send_to(&data,*peer).await?;}else{s.send(&data).await?;}m.udp.fetch_add(1,Relaxed);m.record(n)
        }
        }
    }
}
fn any(a: SocketAddr) -> SocketAddr {
    if a.is_ipv4() { "0.0.0.0:0" } else { "[::]:0" }
        .parse()
        .unwrap()
}
fn target_label(addr: SocketAddr) -> [u8; 64] {
    let mut label = [0; 64];
    let s = addr.to_string();
    label[..s.len()].copy_from_slice(s.as_bytes());
    label
}
fn token() -> Result<[u8; 32]> {
    read("client.key")?
        .try_into()
        .map_err(|_| anyhow::anyhow!("invalid client key"))
}
// Source limits apply only after QUIC address validation. A lease is held
// inside the task so failure, cancellation and normal completion all release
// capacity. No address history survives the last live lease.
#[derive(Clone, Default)]
struct SourcePool(Arc<Mutex<HashMap<IpAddr, usize>>>);
struct SourceLease(SourcePool, IpAddr);
impl SourcePool {
    fn acquire(&self, ip: IpAddr, limit: usize) -> Option<SourceLease> {
        let ip = ip.to_canonical();
        let mut peers = self.0.lock().unwrap();
        let count = peers.entry(ip).or_default();
        if *count >= limit {
            return None;
        }
        *count += 1;
        Some(SourceLease(self.clone(), ip))
    }
}
impl Drop for SourceLease {
    fn drop(&mut self) {
        let Self(pool, ip) = self;
        let mut peers = pool.0.lock().unwrap();
        if let Some(n) = peers.get_mut(ip) {
            *n -= 1;
            if *n == 0 {
                peers.remove(ip);
            }
        }
    }
}
const DATA_SLOTS: usize = 30;

pub async fn server(bind: SocketAddr, dest: SocketAddr) -> Result<()> {
    ensure!(
        dest.port() > 0
            && (public(dest.ip()) || (bind.ip().is_loopback() && dest.ip().is_loopback())),
        "restricted destination"
    );
    ensure!(bind != dest, "relay cannot forward to itself");
    let secret = token()?;
    let access = grants::Access::configured()?;
    let mut cfg = quinn::ServerConfig::with_single_cert(
        vec![read("relay.der")?.into()],
        rustls::pki_types::PrivatePkcs8KeyDer::from(read("server.key")?).into(),
    )?;
    cfg.transport_config(transport());
    cfg.migration(false)
        .max_incoming(64)
        .incoming_buffer_size(64 * 1024)
        .incoming_buffer_size_total(2 * 1024 * 1024);
    let ep = Endpoint::server(cfg, bind)?;
    let slots = Arc::new(Semaphore::new(32));
    let meter = M::default();
    let registry = paths::Registry::default();
    let pending = SourcePool::default();
    let sources = SourcePool::default();
    let data_slots = Arc::new(Semaphore::new(DATA_SLOTS));
    let mut admissions = (Instant::now(), 0);
    let mut health = tokio::time::interval(Duration::from_secs(10));
    loop {
        let incoming = tokio::select! {_=health.tick()=>{eprintln!("{}",meter.report());continue},x=ep.accept()=>x};
        let Some(i) = incoming else { break };
        if !i.remote_address_validated() {
            let _ = i.retry();
            continue;
        }
        if admissions.0.elapsed() >= Duration::from_secs(1) {
            admissions = (Instant::now(), 0);
        }
        admissions.1 += 1;
        if admissions.1 > 64 {
            meter.rejected.fetch_add(1, Relaxed);
            i.refuse();
            continue;
        }
        let Ok(permit) = slots.clone().try_acquire_owned() else {
            meter.rejected.fetch_add(1, Relaxed);
            i.refuse();
            continue;
        };
        let source = i.remote_address().ip().to_canonical();
        let Some(handshake) = pending.acquire(source, if source.is_loopback() { 32 } else { 8 })
        else {
            meter.rejected.fetch_add(1, Relaxed);
            i.refuse();
            continue;
        };
        let access = access.clone();
        let sources = sources.clone();
        let data_slots = data_slots.clone();
        let reg = registry.clone();
        let m = meter.clone();
        spawn(m.clone(), async move {
            let _permit = permit;
            let (kind, mut l, lease) = timeout(SETUP, async {
                let c = i.await?;
                let (tx, mut rx) = c.accept_bi().await?;
                let mut h = [0; 33];
                rx.read_exact(&mut h).await?;
                let licensed = h[0] & 128 != 0;
                h[0] &= 127;
                ensure!(h[0] <= 7, "unknown protocol");
                let lease = if licensed {
                    access
                        .as_ref()
                        .ok_or_else(|| anyhow::anyhow!("unconfigured ingress"))?
                        .authorize(&c, h[0], &h[1..])?
                } else {
                    ensure!(
                        (access.is_none() || h[0] == 5) && bool::from(secret.ct_eq(&h[1..])),
                        "access denied"
                    );
                    None
                };
                // v0.4 capture: recheck the authenticated service on every new
                // single-path connection, including after a relay restart.
                if h[0] >= 6 {
                    let mut label = [0; 64];
                    rx.read_exact(&mut label).await?;
                    ensure!(label == target_label(dest), "capture service changed");
                    h[0] -= 6;
                }
                Ok::<_, anyhow::Error>((h[0], Link { c, tx, rx }, lease))
            })
            .await??;
            drop(handshake);
            if kind == 5 {
                l.tx.write_all(&[1]).await?;
                let mut info = m.report();
                info["target"] = dest.to_string().into();
                let used = DATA_SLOTS - data_slots.available_permits();
                let ready = access.as_ref().is_none_or(grants::Access::ready);
                info["grants_ready"] = ready.into();
                info["licensed"] = access.is_some().into();
                info["available"] = (ready && used < 24 && m.active.load(Relaxed) < 24).into();
                info["data_slots_used"] = used.into();
                info["data_slots_limit"] = DATA_SLOTS.into();
                l.tx.write_all(info.to_string().as_bytes()).await?;
                l.tx.finish()?;
                let _ = timeout(SETUP, l.tx.stopped()).await;
                return Ok(());
            }
            if kind == 4 {
                let mut label = [0; 64];
                let d = dest.to_string();
                label[..d.len()].copy_from_slice(d.as_bytes());
                l.tx.write_all(&[1]).await?;
                l.tx.write_all(&label).await?;
                l.tx.finish()?;
                let _ = timeout(SETUP, l.tx.stopped()).await;
                return Ok(());
            }
            // Leave room for authenticated health and preflight even when
            // all data slots are occupied. Public NAT peers share a budget.
            let (Ok(_slot), Some(_source)) = (
                data_slots.try_acquire_owned(),
                sources.acquire(source, if source.is_loopback() { DATA_SLOTS } else { 24 }),
            ) else {
                m.rejected.fetch_add(1, Relaxed);
                anyhow::bail!("relay flow limit")
            };
            let scope = lease.as_ref().map(grants::Lease::scope);
            let forwarding = async move {
                if kind == 3 {
                    l.tx.write_all(&[1]).await?;
                    return paths::accept(l, reg, dest, m, scope).await;
                }
                if kind == 1 {
                    let tcp = timeout(SETUP, TcpStream::connect(dest)).await??;
                    l.tx.write_all(&[1]).await?;
                    stream(tcp, l, m).await
                } else {
                    let source = if bind.ip().is_loopback()
                        && dest.ip().is_loopback()
                        && bind.is_ipv4() == dest.is_ipv4()
                    {
                        SocketAddr::new(bind.ip(), 0)
                    } else {
                        any(dest)
                    };
                    let s = UdpSocket::bind(source).await?;
                    s.connect(dest).await?;
                    l.tx.write_all(&[1]).await?;
                    if kind == 2 {
                        ensure!(m.active.load(Relaxed) < 24, "relay busy");
                        let mut a = [0; 64];
                        let label = dest.to_string();
                        a[..label.len()].copy_from_slice(label.as_bytes());
                        l.tx.write_all(&a).await?;
                    }
                    datagrams(l, Arc::new(s), None, m).await
                }
            };
            tokio::select! {biased; ended=grants::enforce(lease)=>ended, result=forwarding=>result}
        });
    }
    Ok(())
}
#[derive(Clone)]
struct Connector {
    pinned: Option<SocketAddr>,
    ep: Endpoint,
    peer: SocketAddr,
    secret: Option<[u8; 32]>,
}
impl Connector {
    fn new(peer: SocketAddr) -> Result<Self> {
        Self::from_dir(peer, "")
    }
    fn from_dir(peer: SocketAddr, dir: &str) -> Result<Self> {
        let file = |s: &str| {
            read(&if dir.is_empty() {
                s.into()
            } else {
                format!("{dir}/{s}")
            })
        };
        let mut roots = rustls::RootCertStore::empty();
        roots.add(file("relay.der")?.into())?;
        let mut cfg = quinn::ClientConfig::with_root_certificates(Arc::new(roots))?;
        cfg.transport_config(transport());
        let mut ep = Endpoint::client(any(peer))?;
        ep.set_default_client_config(cfg);
        Ok(Self {
            ep,
            pinned: None,
            peer,
            secret: if dir != "upstream" && grants::current()?.is_some() {
                None
            } else {
                Some(
                    file("client.key")?
                        .try_into()
                        .map_err(|_| anyhow::anyhow!("invalid key"))?,
                )
            },
        })
    }
    async fn connect(&self, kind: u8) -> Result<Link> {
        timeout(SETUP, async {
            let c = self.ep.connect(self.peer, "route.invalid")?.await?;
            let (mut tx, mut rx) = c.open_bi().await?;
            let wire = if kind <= 1 && self.pinned.is_some() {
                kind + 6
            } else {
                kind
            };
            let (opcode, auth) = match self.secret {
                None => {
                    let key = grants::current()?.ok_or_else(|| anyhow::anyhow!("signed out"))?;
                    (wire | 128, grants::proof(&c, wire, &key)?)
                }
                Some(k) if std::env::var_os("MK_TICKET_MODE").is_some() => {
                    (wire | 128, grants::proof(&c, wire, &k)?)
                }
                Some(k) => (wire, k),
            };
            tx.write_all(&[&[opcode][..], &auth].concat()).await?;
            if wire >= 6 {
                tx.write_all(&target_label(self.pinned.unwrap())).await?;
            }
            let mut ack = [0];
            rx.read_exact(&mut ack).await?;
            ensure!(ack == [1], "no admission");
            Ok(Link { c, tx, rx })
        })
        .await?
    }
}
// Automatic selection is opt-in for byte-echo services only. Never probe a game.
async fn choose(c: &Connector, d: SocketAddr, m: &M) -> Result<bool> {
    let l = c.connect(2).await?;
    let mut l = l;
    let mut buf = [0; 64];
    l.rx.read_exact(&mut buf).await?;
    let name = std::str::from_utf8(&buf)?.trim_end_matches('\0');
    ensure!(name.parse::<SocketAddr>()? == d, "echo target mismatch");
    let s = UdpSocket::bind(any(d)).await?;
    s.connect(d).await?;
    let mut a = vec![];
    let mut b = vec![];
    for _ in 0..40 {
        let id = rand::random::<[u8; 32]>();
        let start = Instant::now();
        let (direct, relay) = tokio::join!(
            timeout(Duration::from_millis(350), async {
                s.send(&id).await?;
                let mut reply = [0; 64];
                loop {
                    let n = s.recv(&mut reply).await?;
                    if reply[..n] == id {
                        return Ok::<_, anyhow::Error>(start.elapsed().as_secs_f64() * 1000.);
                    }
                }
            }),
            timeout(Duration::from_millis(350), async {
                l.c.send_datagram(id.to_vec().into())?;
                loop {
                    if l.c.read_datagram().await?.as_ref() == id {
                        return Ok::<_, anyhow::Error>(start.elapsed().as_secs_f64() * 1000.);
                    }
                }
            })
        );
        a.push(direct.ok().and_then(Result::ok));
        b.push(relay.ok().and_then(Result::ok));
        tokio::time::sleep(Duration::from_millis(30)).await;
    }
    let (direct, relay, win) = crate::compare(&a, &b);
    let stable = win
        && (0..2).all(|i| {
            let j = i * 20;
            (j..j + 20)
                .filter(|&k| matches!((a[k],b[k]),(Some(x),Some(y)) if y+5.<x))
                .count()
                >= 16
        });
    let info = serde_json::json!({"direct":direct,"relay":relay,"relay_selected":stable});
    eprintln!("{info}");
    *m.measurements.lock().unwrap() = info;
    Ok(stable)
}
async fn direct_udp(
    dest: SocketAddr,
    s: Arc<UdpSocket>,
    addr: SocketAddr,
    mut rx: mpsc::Receiver<Vec<u8>>,
    profile: String,
    pid: crate::owner::Identity,
    m: M,
) -> Result<()> {
    let u = UdpSocket::bind(any(dest)).await?;
    u.connect(dest).await?;
    let _active = Active::new(&m);
    let mut buf = [0; MAX + 1];
    loop {
        tokio::select! {
        _=tokio::time::sleep(IDLE)=>return Ok(()),
        v=rx.recv()=>{let Some(v)=v else{return Ok(())};u.send(&v).await?;m.udp.fetch_add(1,Relaxed);m.record(v.len())},
        n=u.recv(&mut buf)=>{let n=n?;ensure!(n<=MAX&&crate::owner::check(addr,s.local_addr()?,false,&profile)==Some(pid),"invalid reply or owner");s.send_to(&buf[..n],addr).await?;m.udp.fetch_add(1,Relaxed);m.record(n)}
        }
    }
}
pub async fn health(peer: SocketAddr) -> Result<serde_json::Value> {
    let start = Instant::now();
    let con = Connector::new(peer)?;
    let mut link = con.connect(5).await?;
    let mut info: serde_json::Value =
        serde_json::from_slice(&timeout(SETUP, link.rx.read_to_end(4096)).await??)?;
    info["setup_ms"] = (start.elapsed().as_secs_f64() * 1000.).into();
    Ok(info)
}
fn approved(raw: &str) -> Result<Vec<SocketAddr>> {
    ensure!(raw.len() <= 2048, "destination list too long");
    let mut endpoints = Vec::new();
    for item in raw.split(',') {
        let addr: SocketAddr = item.trim().parse()?;
        ensure!(
            endpoints.len() < 32
                && !endpoints.contains(&addr)
                && !matches!(addr.port(), 0 | 41402)
                && (public(addr.ip()) || addr.ip().is_loopback()),
            "invalid capture destination"
        );
        endpoints.push(addr);
    }
    Ok(endpoints)
}

#[test]
fn strict_capture_policy() {
    assert_eq!(approved("127.0.0.1:4000,[::1]:4000").unwrap().len(), 2);
    for raw in [
        "",
        "10.0.0.1:123",
        "169.254.169.254:80",
        "[::1]:41402",
        "*:*",
        "127.0.0.1:1,127.0.0.1:1",
    ] {
        assert!(approved(raw).is_err(), "{raw}");
    }
}

pub async fn client(
    bind: SocketAddr,
    peer: SocketAddr,
    path: String,
    meter: M,
    ready: std::sync::mpsc::Sender<Option<SocketAddr>>,
) -> Result<()> {
    client_mode(bind, peer, path, meter, ready, None).await
}
pub async fn client_mode(
    bind: SocketAddr,
    peer: SocketAddr,
    path: String,
    meter: M,
    ready: std::sync::mpsc::Sender<Option<SocketAddr>>,
    requested: Option<String>,
) -> Result<()> {
    let mode = requested
        .or_else(|| std::env::var("MK_MODE").ok())
        .unwrap_or_else(|| "automatic".into());
    ensure!(
        matches!(
            mode.as_str(),
            "automatic" | "latency" | "competitive" | "stability" | "manual"
        ),
        "unknown mode"
    );
    ensure!(
        bind.ip() == std::net::Ipv4Addr::LOCALHOST && bind.port() > 0,
        "use IPv4 loopback"
    );
    ensure!(peer.port() != 0 && peer != bind, "invalid relay address");
    #[cfg(not(windows))]
    ensure!(
        peer.ip().is_loopback(),
        "non-Windows adapter is loopback-test only"
    );
    let mut con = Connector::new(peer)?;
    let mut alternate = std::env::var("MK_ALTERNATE")
        .ok()
        .filter(|_| mode != "manual")
        .map(|a| -> Result<_> {
            let addr: SocketAddr = a.parse()?;
            ensure!(
                addr != peer
                    && addr != bind
                    && addr.port() > 0
                    && (cfg!(windows) || addr.ip().is_loopback()),
                "bad alternate"
            );
            Connector::from_dir(addr, "alternate")
        })
        .transpose()?;
    let fixed = std::env::var_os("MK_CAPTURE_TARGET");
    let allow = std::env::var_os("MK_CAPTURE_ALLOW");
    ensure!(
        fixed.is_none() || allow.is_none(),
        "conflicting capture settings"
    );
    let single = fixed.is_some();
    let mut selected = None;
    if let Some(raw) = fixed.or(allow) {
        let list = approved(
            raw.to_str()
                .ok_or_else(|| anyhow::anyhow!("invalid destination encoding"))?,
        )?;
        ensure!(
            (!single || list.len() == 1) && std::env::var_os("MK_AUTO_ECHO").is_none(),
            "capture conflict"
        );
        for conn in std::iter::once(&mut con).chain(alternate.iter_mut()) {
            let mut link = conn.connect(4).await?;
            let mut label = [0; 64];
            timeout(SETUP, link.rx.read_exact(&mut label)).await??;
            let addr: SocketAddr = std::str::from_utf8(&label)?
                .trim_end_matches('\0')
                .parse()?;
            ensure!(
                list.contains(&addr)
                    && addr != bind
                    && addr != conn.peer
                    && (!addr.ip().is_loopback() || conn.peer.ip().is_loopback())
                    && selected.is_none_or(|previous| previous == addr),
                "relay target mismatch"
            );
            selected = Some(addr);
            conn.pinned = selected;
        }
    }
    let tcp = TcpListener::bind(bind).await?;
    let udp = Arc::new(UdpSocket::bind(bind).await?);
    if std::env::var_os("MK_LOG_COUNTERS").is_some() {
        let counters = meter.clone();
        tokio::spawn(async move {
            loop {
                tokio::time::sleep(Duration::from_secs(2)).await;
                let mut report = counters.report();
                report.as_object_mut().unwrap().remove("route");
                eprintln!("{report}");
            }
        });
    }
    let mut flows: HashMap<(SocketAddr, crate::owner::Identity), mpsc::Sender<Vec<u8>>> =
        HashMap::new();
    let slots = Arc::new(Semaphore::new(32));
    let mut buf = [0; MAX + 1];
    ensure!(
        alternate.is_none() || std::env::var_os("MK_AUTO_ECHO").is_none(),
        "echo measurements cannot select an unmeasured alternate path"
    );
    let direct = if let Some(raw) = std::env::var_os("MK_AUTO_ECHO") {
        let d: SocketAddr = raw.to_string_lossy().parse()?;
        ensure!(
            d.port() != 0
                && d != bind
                && (public(d.ip()) || (peer.ip().is_loopback() && d.ip().is_loopback())),
            "invalid echo"
        );
        *meter.route.lock().unwrap() = "Testing echo paths".into();
        let use_relay = choose(&con, d, &meter).await.unwrap_or_else(|_| {
            meter.errors.fetch_add(1, Relaxed);
            false
        });
        if use_relay {
            None
        } else {
            Some(d)
        }
    } else {
        None
    };
    *meter.route.lock().unwrap() = if direct.is_some() {
        "Direct • insufficient relay evidence or unavailable".into()
    } else if std::env::var_os("MK_AUTO_ECHO").is_some() {
        format!("Relay {peer} • both echo windows favored relay")
    } else {
        if alternate.is_some() {
            "Adaptive UDP • shared egress, TCP pinned to primary".into()
        } else {
            format!("Manual relay {peer} • no improvement assumed")
        }
    };
    meter.route.lock().unwrap().push_str(&format!(" • {mode}"));
    if let Some(endpoint) = selected {
        meter
            .route
            .lock()
            .unwrap()
            .push_str(&format!(" • Authorized destination {endpoint}"));
    }
    ready.send(selected)?;
    loop {
        let m = meter.clone();
        let c = con.clone();
        tokio::select! {
               event=tcp.accept()=>{
               let (s,addr)=event?;
               if crate::owner::check(addr,bind,true,&path).is_none(){m.rejected.fetch_add(1,Relaxed);continue}
               let Ok(permit)=slots.clone().try_acquire_owned() else{m.rejected.fetch_add(1,Relaxed);continue};
               spawn(m.clone(),async move{let _p=permit;if let Some(dest)=direct{
        let mut s=s;let mut remote=timeout(SETUP,TcpStream::connect(dest)).await??;
        let _a=Active::new(&m);let (a,b)=tokio::io::copy_bidirectional(&mut s,&mut remote).await?;
        m.bytes.fetch_add(a+b,Relaxed);Ok(())
        }else{stream(s,c.connect(1).await?,m).await}});
               },
               event=udp.recv_from(&mut buf)=>{
               let (n,addr)=match event{Ok(v)=>v,Err(_)=>{m.errors.fetch_add(1,Relaxed);continue}};
               let Some(pid)=crate::owner::check(addr,bind,false,&path) else{m.rejected.fetch_add(1,Relaxed);continue};
               if n>MAX{m.rejected.fetch_add(1,Relaxed);continue}
               flows.retain(|_,v|!v.is_closed());
               let id=(addr,pid);
               if !flows.contains_key(&id){
               let Ok(permit)=slots.clone().try_acquire_owned() else{m.rejected.fetch_add(1,Relaxed);continue};
               let (tx,rx)=mpsc::channel(64);flows.insert(id,tx);
               let s=udp.clone();let profile=path.clone();
               let stats=m.clone();let alt=alternate.clone();let mode=mode.clone();
               spawn(m.clone(),async move{let _p=permit;if let Some(d)=direct{direct_udp(d,s,addr,rx,profile,pid,stats).await}else if let Some(a)=alt{paths::run(c,a,s,(addr,rx,profile,pid),mode,stats).await}else{datagrams(c.connect(0).await?,s,Some((addr,rx,profile,pid)),stats).await}});
               }
               if flows[&id].try_send(buf[..n].to_vec()).is_err(){m.errors.fetch_add(1,Relaxed);}
               }
               }
    }
}
#[test]
fn restricted() {
    for ip in [
        "::1",
        "127.0.0.1",
        "169.254.169.254",
        "168.63.129.16",
        "::ffff:10.0.0.1",
        "fc00::1",
        "100.100.100.200",
        "192.168.1.1",
    ] {
        assert!(!public(ip.parse().unwrap()))
    }
}

#[test]
fn bounded_accounting() {
    let m = M::default();
    let active = Active::new(&m);
    assert_eq!(m.active.load(Relaxed), 1);
    assert!(m.charge(2_000_000).is_ok());
    assert!(m.charge(1).is_err());
    drop(active);
    assert_eq!(m.active.load(Relaxed), 0);
}

#[test]
fn source_limits_release_and_isolate() {
    let pool = SourcePool::default();
    let a = "192.0.2.1".parse().unwrap();
    let b = "192.0.2.2".parse().unwrap();
    let first = pool.acquire(a, 1).unwrap();
    assert!(pool
        .acquire("::ffff:192.0.2.1".parse().unwrap(), 1)
        .is_none());
    assert!(pool.acquire(b, 1).is_some());
    drop(first);
    assert!(pool.acquire(a, 1).is_some());
    assert!(pool.0.lock().unwrap().is_empty());
}

#[test]
fn rejection_preserves_headroom() {
    let meter = Meter::default();
    meter.charge(1_999_900).unwrap();
    assert!(meter.charge(101).is_err());
    meter.charge(100).unwrap();
    assert_eq!(meter.rejected.load(Relaxed), 1);
}
