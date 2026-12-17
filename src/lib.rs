pub mod flow;
pub mod owner;
pub mod update;
use anyhow::{ensure, Result};
use chacha20poly1305::{
    aead::{Aead, KeyInit},
    XChaCha20Poly1305,
};
use rand::{rngs::OsRng, RngCore};
use std::{
    collections::HashMap,
    net::{SocketAddr, UdpSocket},
    time::{Duration, Instant, SystemTime, UNIX_EPOCH},
};
type Cipher = XChaCha20Poly1305;
fn now() -> u64 {
    SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .unwrap_or_default()
        .as_secs()
}
fn key() -> Result<Cipher> {
    let bytes = std::fs::read(std::env::var("MK_KEY_FILE")?)?;
    Cipher::new_from_slice(&bytes).map_err(|_| anyhow::anyhow!("Expected 32 raw key bytes"))
}
fn seal(c: &Cipher, kind: u8, data: &[u8]) -> Vec<u8> {
    let mut nonce = [0; 24];
    OsRng.fill_bytes(&mut nonce);
    let body = [&[kind][..], &now().to_be_bytes(), data].concat();
    let mut packet = nonce.to_vec();
    packet.extend(c.encrypt((&nonce).into(), body.as_ref()).unwrap());
    packet
}
fn open(c: &Cipher, packet: &[u8], kind: u8) -> Option<Vec<u8>> {
    if packet.len() < 49 {
        return None;
    }
    let body = c.decrypt(packet[..24].into(), &packet[24..]).ok()?;
    let ts = u64::from_be_bytes(body[1..9].try_into().ok()?);
    (body[0] == kind && now().abs_diff(ts) <= 10).then(|| body[9..].to_vec())
}
fn socket(peer: SocketAddr) -> Result<UdpSocket> {
    let s = UdpSocket::bind(if peer.is_ipv4() {
        "0.0.0.0:0"
    } else {
        "[::]:0"
    })?;
    s.connect(peer)?;
    s.set_read_timeout(Some(Duration::from_millis(500)))?;
    Ok(s)
}
// Only one outstanding request per socket. Reject late replies by challenge.
fn exchange(s: &UdpSocket, c: &Cipher, via: bool) -> Result<()> {
    let mut id = [0; 64];
    OsRng.fill_bytes(&mut id);
    let p = seal(c, 0, &id);
    s.send(&if via { seal(c, 2, &p) } else { p })?;
    let mut buf = [0; 512];
    let end = Instant::now() + Duration::from_millis(500);
    loop {
        let left = end.saturating_duration_since(Instant::now());
        ensure!(!left.is_zero(), "echo timeout");
        s.set_read_timeout(Some(left))?;
        let n = s.recv(&mut buf)?;
        let reply = if via {
            open(c, &buf[..n], 3).unwrap_or_default()
        } else {
            buf[..n].to_vec()
        };
        if open(c, &reply, 1).as_deref() == Some(id.as_slice()) {
            return Ok(());
        }
    }
}
pub fn serve(bind: SocketAddr, target: Option<SocketAddr>) -> Result<()> {
    let c = key()?;
    let s = UdpSocket::bind(bind)?;
    let upstream = target.map(socket).transpose()?;
    let mut seen = HashMap::new();
    let mut second = now();
    let mut count = 0;
    let mut buf = [0; 512];
    loop {
        let (n, addr) = s.recv_from(&mut buf)?;
        let t = now();
        if second != t {
            count = 0;
            second = t;
            seen.retain(|_, expires| *expires >= t)
        }
        if count >= 100 || seen.len() >= 2200 {
            continue;
        }
        let kind = if upstream.is_some() { 2 } else { 0 };
        if n != if upstream.is_some() { 162 } else { 113 } {
            continue;
        }
        let Some(body) = open(&c, &buf[..n], kind) else {
            continue;
        };
        if seen.insert(buf[..24].to_vec(), t + 21).is_some() {
            continue;
        }
        count += 1;
        let response = if let Some(u) = &upstream {
            let Some(id) = open(&c, &body, 0) else {
                continue;
            };
            if u.send(&body).is_err() {
                continue;
            }
            let end = Instant::now() + Duration::from_millis(500);
            let matched = loop {
                let left = end.saturating_duration_since(Instant::now());
                if left.is_zero() {
                    break false;
                }
                u.set_read_timeout(Some(left))?;
                let Ok(n) = u.recv(&mut buf) else { break false };
                if n == 113 && open(&c, &buf[..n], 1).as_ref() == Some(&id) {
                    break true;
                }
            };
            if !matched {
                continue;
            }
            seal(&c, 3, &buf[..113])
        } else {
            seal(&c, 1, &body)
        };
        let _ = s.send_to(&response, addr);
    }
}
#[derive(serde::Serialize, Debug)]
struct Stats {
    received: usize,
    loss: f64,
    avg: Option<f64>,
    median: Option<f64>,
    p95: Option<f64>,
    p99: Option<f64>,
    jitter: Option<f64>,
    forecast: Option<f64>,
}
fn stats(samples: &[Option<f64>]) -> Stats {
    let mut v: Vec<_> = samples.iter().flatten().copied().collect();
    let n = v.len();
    let loss = 100. * (samples.len() - n) as f64 / samples.len() as f64;
    let jitter =
        (n > 1).then(|| v.windows(2).map(|p| (p[1] - p[0]).abs()).sum::<f64>() / (n - 1) as f64);
    let forecast = v.iter().copied().reduce(|a, b| 0.8 * a + 0.2 * b);
    v.sort_by(f64::total_cmp);
    let q = |p: usize| v.get((n * p).div_ceil(100).saturating_sub(1)).copied();
    Stats {
        received: n,
        loss,
        avg: (n > 0).then(|| v.iter().sum::<f64>() / n as f64),
        median: q(50),
        p95: q(95),
        p99: q(99),
        jitter,
        forecast,
    }
}
fn probe(
    s: UdpSocket,
    c: Cipher,
    via: bool,
    sync: std::sync::Arc<std::sync::Barrier>,
) -> Vec<Option<f64>> {
    (0..40)
        .map(|_| {
            sync.wait();
            let start = Instant::now();
            let ms = exchange(&s, &c, via)
                .ok()
                .map(|_| start.elapsed().as_secs_f64() * 1000.);
            std::thread::sleep(Duration::from_millis(100));
            ms
        })
        .collect()
}
fn db() -> Result<rusqlite::Connection> {
    let db = rusqlite::Connection::open("route.db")?;
    db.execute("CREATE TABLE IF NOT EXISTS runs(report TEXT NOT NULL)", [])?;
    Ok(db)
}
pub fn history() -> Result<Vec<String>> {
    let db = db()?;
    let mut q = db.prepare("SELECT report FROM runs ORDER BY rowid DESC LIMIT 50")?;
    let rows = q.query_map([], |r| r.get(0))?;
    Ok(rows.collect::<Result<_, _>>()?)
}
fn compare(direct: &[Option<f64>], via: &[Option<f64>]) -> (Stats, Stats, bool) {
    let d = stats(direct);
    let r = stats(via);
    let wins = direct
        .iter()
        .zip(via)
        .filter(|(a, b)| matches!((a,b),(Some(x),Some(y)) if y + 5.0 < *x))
        .count();
    let candidate = wins >= 32
        && r.received >= 38
        && r.loss <= d.loss
        && r.median < d.median
        && r.jitter.unwrap_or_default() <= d.jitter.unwrap_or_default() + 2.0
        && r.p95 < d.p95
        && r.avg < d.avg
        && r.forecast < d.forecast;
    (d, r, candidate)
}
pub fn run() -> Result<String> {
    let target = std::env::var("MK_TARGET")?.parse()?;
    let relay = std::env::var("MK_RELAY")?.parse()?;
    let (a, b, c) = (socket(target)?, socket(relay)?, key()?);
    let sync = std::sync::Arc::new(std::sync::Barrier::new(2));
    let (other, c2) = (sync.clone(), c.clone());
    let thread = std::thread::spawn(move || probe(b, c2, true, other));
    let direct = probe(a, c, false, sync);
    let via = thread.join().map_err(|_| anyhow::anyhow!("probe failed"))?;
    let (d, r, candidate) = compare(&direct, &via);
    let report=serde_json::json!({"time":now(),"direct":d,"relay":r,"samples":[direct,via],"candidate":candidate}).to_string();
    let mut conn = db()?;
    let tx = conn.transaction()?;
    tx.execute("INSERT INTO runs VALUES (?)", [&report])?;
    tx.execute(
        "DELETE FROM runs WHERE rowid NOT IN (SELECT rowid FROM runs ORDER BY rowid DESC LIMIT 50)",
        [],
    )?;
    tx.commit()?;
    Ok(report)
}
#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn authentication() {
        let c = Cipher::new(&[1; 32].into());
        let mut p = seal(&c, 0, b"test");
        assert_eq!(open(&c, &p, 0).unwrap(), b"test");
        assert!(open(&c, &p, 1).is_none());
        p[30] ^= 1;
        assert!(open(&c, &p, 0).is_none());
    }
    #[test]
    fn outage() {
        let s = stats(&[None; 40]);
        assert_eq!(s.loss, 100.);
        assert_eq!(s.avg, None)
    }
    #[test]
    fn spike() {
        let s = stats(&[Some(10.), None, Some(100.), Some(10.)]);
        assert_eq!(s.p95, Some(100.));
        assert_eq!(s.jitter, Some(90.));
        assert_eq!(s.loss, 25.)
    }

    #[test]
    fn simulated_routes() {
        let direct = [Some(50.); 40];
        let fast = [Some(30.); 40];
        assert!(compare(&direct, &fast).2);
        assert!(!compare(&direct, &[None; 40]).2);
        assert!(!compare(&[None; 40], &fast).2);
        let mut path = fast;
        path[8..12].fill(None);
        assert!(!compare(&direct, &path).2);
        path = fast;
        path[30..].fill(Some(49.));
        assert!(!compare(&direct, &path).2);
        path = fast;
        path[38..].fill(Some(150.));
        assert!(!compare(&direct, &path).2);
        path = fast;
        path[0..2].fill(Some(490.));
        assert!(!compare(&direct, &path).2);
    }
}
