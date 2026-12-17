//! Offline admission gate for a future signed updater. No keys are shipped in lab builds.
//! A trusted, compiled-in application policy supplies the Ed25519 public key.
//! This module deliberately never fetches or executes an installer.
use anyhow::{ensure, Result};
use ring::{digest, signature};
use std::io::Read;

const MAX_INSTALLER: u64 = 256 * 1024 * 1024;
#[derive(serde::Deserialize)]
#[serde(deny_unknown_fields)]
struct Manifest {
    product: String,
    channel: String,
    platform: String,
    version: [u32; 3],
    sequence: u64,
    issued: u64,
    expires: u64,
    size: u64,
    sha256: String,
}

pub struct Policy {
    pub key: [u8; 32],
    pub channel: String,
    pub installed: [u32; 3],
    pub highest_sequence: u64,
}

impl Policy {
    pub fn verify(
        &self,
        now: u64,
        metadata: &[u8],
        sig: &[u8],
        mut installer: impl Read,
    ) -> Result<([u32; 3], u64)> {
        ensure!(
            metadata.len() <= 4096 && sig.len() == 64,
            "invalid envelope"
        );
        signature::UnparsedPublicKey::new(&signature::ED25519, self.key)
            .verify(metadata, sig)
            .map_err(|_| anyhow::anyhow!("untrusted manifest"))?;
        let m: Manifest = serde_json::from_slice(metadata)?;
        ensure!(
            m.product == "com.mktweaks.route"
                && m.channel == self.channel
                && m.platform == "windows-x86_64-nsis",
            "unexpected release"
        );
        ensure!(
            m.version > self.installed && m.sequence > self.highest_sequence,
            "rollback"
        );
        ensure!(
            m.issued <= now && now < m.expires && m.expires - m.issued <= 7 * 86400,
            "expired or invalid update window"
        );
        ensure!(m.size > 0 && m.size <= MAX_INSTALLER, "installer size");
        let mut h = digest::Context::new(&digest::SHA256);
        let mut remaining = m.size;
        let mut buf = [0u8; 16384];
        while remaining > 0 {
            let n = remaining.min(buf.len() as u64) as usize;
            installer.read_exact(&mut buf[..n])?;
            h.update(&buf[..n]);
            remaining -= n as u64;
        }
        ensure!(installer.read(&mut buf[..1])? == 0, "trailing bytes");
        let hash: String = h
            .finish()
            .as_ref()
            .iter()
            .map(|x| format!("{x:02x}"))
            .collect();
        ensure!(hash == m.sha256, "installer digest mismatch");
        Ok((m.version, m.sequence))
    }
}
#[test]
fn admission() {
    use signature::KeyPair;
    let key = signature::Ed25519KeyPair::from_seed_unchecked(&[7; 32]).unwrap();
    let mut p = Policy {
        key: key.public_key().as_ref().try_into().unwrap(),
        channel: "private".into(),
        installed: [0, 4, 0],
        highest_sequence: 2,
    };
    let meta=br#"{"product":"com.mktweaks.route","platform":"windows-x86_64-nsis","channel":"private","version":[0,4,1],"sequence":3,"issued":50,"expires":100,"size":3,"sha256":"ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"}"#;
    let signature = key.sign(meta);
    let sig = signature.as_ref();
    let data = b"abc".as_slice();
    assert_eq!(p.verify(75, meta, sig, data).unwrap(), ([0, 4, 1], 3));
    for when in [49, 100] {
        assert!(p.verify(when, meta, sig, data).is_err());
    }
    for data in ["abc!", "ABC", "ab"] {
        assert!(p.verify(75, meta, sig, data.as_bytes()).is_err());
    }
    assert!(p.verify(75, meta, &[0; 64], data).is_err());
    p.channel = "stable".into();
    assert!(p.verify(75, meta, sig, data).is_err());
    p.channel = "private".into();
    p.highest_sequence = 3;
    assert!(p.verify(75, meta, sig, data).is_err());
}
