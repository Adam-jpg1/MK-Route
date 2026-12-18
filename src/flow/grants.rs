//! Optional licensed ingress. In this mode the legacy operator key can
//! inspect health but never authenticate a forwarding connection.
use super::*;
use ring::{digest, hmac};
use serde::Deserialize;
use std::{
    path::{Path, PathBuf},
    time::{SystemTime, UNIX_EPOCH},
};

static TICKET: Mutex<Option<([u8; 32], u64)>> = Mutex::new(None);
pub fn set_ticket(value: Option<([u8; 32], u64)>) {
    *TICKET.lock().unwrap() = value;
}
pub(super) fn current() -> Result<Option<[u8; 32]>> {
    match *TICKET.lock().unwrap() {
        None => Ok(None),
        Some((key, end)) => {
            ensure!(end > now(), "session expired");
            Ok(Some(key))
        }
    }
}
fn now() -> u64 {
    SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .unwrap_or_default()
        .as_secs()
}
fn binding(c: &Connection, kind: u8) -> Result<[u8; 32]> {
    let mut data = [0; 32];
    c.export_keying_material(&mut data, b"EXPORTER-MKRoute-grant-v1", &[kind])
        .map_err(|_| anyhow::anyhow!("TLS channel unavailable"))?;
    Ok(data)
}
pub(super) fn proof(c: &Connection, kind: u8, ticket: &[u8; 32]) -> Result<[u8; 32]> {
    let key = digest::digest(&digest::SHA256, ticket);
    let mac = hmac::sign(
        &hmac::Key::new(hmac::HMAC_SHA256, key.as_ref()),
        &binding(c, kind)?,
    );
    Ok(mac.as_ref().try_into().unwrap())
}
#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct File {
    generated: u64,
    grants: Vec<Grant>,
}
#[derive(Deserialize, Clone)]
#[serde(deny_unknown_fields)]
struct Grant {
    user: String,
    hash: String,
    expires: u64,
    limit: usize,
}
fn hex(v: &str) -> Result<[u8; 32]> {
    ensure!(
        v.len() == 64
            && v.bytes()
                .all(|c| c.is_ascii_digit() || matches!(c, b'a'..=b'f')),
        "grant format"
    );
    let mut raw = [0; 32];
    for (n, b) in raw.iter_mut().enumerate() {
        *b = u8::from_str_radix(&v[n * 2..n * 2 + 2], 16)?
    }
    Ok(raw)
}
#[derive(Default)]
struct User {
    active: usize,
    bytes: u64,
}
#[derive(Default)]
struct Ledger {
    highest: u64,
    users: HashMap<String, User>,
    grants: HashMap<[u8; 32], Grant>,
    generated: u64,
}
impl Ledger {
    fn update(&mut self, raw: &[u8], t: u64) -> Result<()> {
        let file: File = serde_json::from_slice(raw)?;
        ensure!(
            file.generated >= self.highest
                && file.generated <= t + 5
                && t.saturating_sub(file.generated) <= 45
                && file.grants.len() <= 256,
            "stale or oversized inventory"
        );
        let mut next = HashMap::new();
        let mut seen = std::collections::HashSet::new();
        for item in file.grants {
            let hash = hex(&item.hash)?;
            ensure!(
                seen.insert(hex(&item.user)?)
                    && (1..=24).contains(&item.limit)
                    && item.expires <= file.generated + 330,
                "bad grant"
            );
            ensure!(next.insert(hash, item).is_none(), "duplicate grant");
        }
        self.users
            .retain(|k, v| v.active != 0 || next.values().any(|g| &g.user == k));
        self.highest = file.generated;
        self.generated = file.generated;
        self.grants = next;
        Ok(())
    }
    fn valid(&self, key: &[u8; 32], user: &str, t: u64) -> bool {
        self.generated <= t + 5
            && t.saturating_sub(self.generated) <= 45
            && self.grants.get(key).is_some_and(|g| {
                g.expires > t
                    && g.user == user
                    && self.users.get(user).is_none_or(|u| u.active <= g.limit)
            })
    }
}
#[derive(Clone)]
pub(super) struct Access(Arc<Mutex<Ledger>>);
fn read_grants(path: &Path) -> Result<Vec<u8>> {
    use std::io::Read;
    let file = std::fs::File::open(path)?;
    ensure!(file.metadata()?.is_file(), "invalid grant source");
    let mut buf = vec![];
    file.take(131073).read_to_end(&mut buf)?;
    ensure!(buf.len() <= 131072, "oversized grants");
    Ok(buf)
}
fn publish(path: &Path, rows: Vec<serde_json::Value>) -> Result<()> {
    use std::io::Write;
    #[cfg(unix)]
    use std::os::unix::fs::{OpenOptionsExt, PermissionsExt};
    let temp = path.with_extension(format!("{}.tmp", rand::random::<u64>()));
    let mut opt = std::fs::OpenOptions::new();
    opt.create_new(true).write(true);
    #[cfg(unix)]
    opt.mode(0o600);
    let mut f = opt.open(&temp)?;
    let result = (|| -> Result<()> {
        f.write_all(&serde_json::to_vec(&serde_json::json!({"users":rows}))?)?;
        #[cfg(unix)]
        f.set_permissions(std::fs::Permissions::from_mode(0o640))?;
        drop(f);
        std::fs::rename(&temp, path)?;
        Ok(())
    })();
    if result.is_err() {
        let _ = std::fs::remove_file(temp);
    }
    result
}
impl Access {
    pub(super) fn ready(&self) -> bool {
        let l = self.0.lock().unwrap();
        let t = now();
        l.generated <= t + 5 && t.saturating_sub(l.generated) <= 45
    }
    pub(super) fn configured() -> Result<Option<Self>> {
        let Some(file) = std::env::var_os("MK_GRANTS") else {
            ensure!(
                std::env::var_os("MK_USAGE").is_none(),
                "MK_GRANTS required with MK_USAGE"
            );
            return Ok(None);
        };
        let path = PathBuf::from(file);
        let usage = PathBuf::from(
            std::env::var_os("MK_USAGE").ok_or_else(|| anyhow::anyhow!("MK_USAGE required"))?,
        );
        ensure!(
            path.is_absolute() && usage.is_absolute() && path != usage,
            "use distinct absolute control paths"
        );
        let access = Self(Arc::default());
        let ledger = access.0.clone();
        // Only this task reads the protected local agent snapshot. Admission and
        // active leases also check its age independently if the reader stalls.
        tokio::spawn(async move {
            loop {
                let raw = read_grants(&path);
                let rows = {
                    let mut l = ledger.lock().unwrap();
                    if raw.and_then(|v| l.update(&v, now())).is_err() {
                        l.grants.clear();
                        l.generated = 0;
                    }
                    l.users.iter().map(|(id,u)|serde_json::json!({"user":id,"active":u.active,"bytes":u.bytes})).collect()
                };
                if publish(&usage, rows).is_err() {
                    let mut failed = ledger.lock().unwrap();
                    failed.grants.clear();
                    failed.generated = 0;
                }
                tokio::time::sleep(Duration::from_secs(1)).await;
            }
        });
        Ok(Some(access))
    }
    pub(super) fn authorize(&self, c: &Connection, kind: u8, tag: &[u8]) -> Result<Option<Lease>> {
        let data = binding(c, kind)?;
        let mut l = self.0.lock().unwrap();
        let (&hash, g) = l
            .grants
            .iter()
            .find(|(k, _)| {
                hmac::verify(&hmac::Key::new(hmac::HMAC_SHA256, &k[..]), &data, tag).is_ok()
            })
            .ok_or_else(|| anyhow::anyhow!("access denied"))?;
        ensure!(l.valid(&hash, &g.user, now()), "grant expired");
        if matches!(kind, 4 | 5) {
            return Ok(None);
        }
        let (id, limit) = (g.user.clone(), g.limit);
        ensure!(
            l.users.len() < 256 || l.users.contains_key(&id),
            "usage limit"
        );
        let user = l.users.entry(id.clone()).or_default();
        ensure!(user.active < limit, "session limit");
        user.active += 1;
        Ok(Some(Lease {
            access: self.clone(),
            hash,
            id,
            c: c.clone(),
            last: 0,
        }))
    }
}
pub(super) struct Lease {
    access: Access,
    hash: [u8; 32],
    id: String,
    c: Connection,
    last: u64,
}
impl Lease {
    pub(super) fn scope(&self) -> [u8; 32] {
        self.hash
    }
    fn sample(&mut self, end: bool) -> bool {
        let stats = self.c.stats();
        let total = stats.udp_tx.bytes.saturating_add(stats.udp_rx.bytes);
        let mut l = self.access.0.lock().unwrap();
        let u = l.users.get_mut(&self.id).unwrap();
        u.bytes = u.bytes.saturating_add(total.saturating_sub(self.last));
        self.last = total;
        if end {
            u.active -= 1;
        }
        l.valid(&self.hash, &self.id, now())
    }
}
impl Drop for Lease {
    fn drop(&mut self) {
        self.sample(true);
    }
}
pub(super) async fn enforce(lease: Option<Lease>) -> Result<()> {
    let Some(mut lease) = lease else {
        return std::future::pending().await;
    };
    loop {
        if !lease.sample(false) {
            lease.c.close(1u32.into(), b"access ended");
            anyhow::bail!("access ended")
        }
        tokio::time::sleep(Duration::from_millis(500)).await;
    }
}
#[test]
fn reject_rollback_and_expired() {
    let mut l = Ledger::default();
    let row = serde_json::json!({"generated":500,"grants":[{"user":"a".repeat(64),"hash":"b".repeat(64),"expires":560,"limit":1}]});
    l.update(row.to_string().as_bytes(), 500).unwrap();
    let key = [0xbb; 32];
    let id = "a".repeat(64);
    assert!(l.valid(&key, &id, 540));
    assert!(!l.valid(&key, &id, 546));
    assert!(l.update(br#"{"generated":499,"grants":[]}"#, 501).is_err());
    l.update(br#"{"generated":501,"grants":[]}"#, 501).unwrap();
    assert!(!l.valid(&key, &id, 501));
}
