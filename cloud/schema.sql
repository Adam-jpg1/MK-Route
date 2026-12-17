-- Additive sidecar. Existing MK Tweaks licenses table must already exist.
CREATE TABLE IF NOT EXISTS route_entitlements (
    id TEXT PRIMARY KEY,
    subject TEXT NOT NULL UNIQUE,
    product TEXT NOT NULL CHECK(product IN ('route','bundle')),
    category TEXT NOT NULL CHECK(category IN ('customer','beta','promo')),
    hwid TEXT,
    expires INTEGER,
    revoked INTEGER NOT NULL DEFAULT 0,
    max_flows INTEGER NOT NULL CHECK(max_flows BETWEEN 1 AND 24)
);
CREATE TABLE IF NOT EXISTS route_sessions (
    id TEXT PRIMARY KEY REFERENCES route_entitlements(id) ON DELETE CASCADE,
    digest TEXT NOT NULL UNIQUE,
    hwid TEXT NOT NULL,
    until_time INTEGER NOT NULL,
    nonce TEXT NOT NULL,
    ticket TEXT NOT NULL UNIQUE,
    deadline INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS route_expiry ON route_sessions(deadline);
CREATE TABLE IF NOT EXISTS route_telemetry (
    relay TEXT PRIMARY KEY,
    updated INTEGER NOT NULL,
    counters TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS route_failures (
    minute INTEGER NOT NULL,
    error TEXT NOT NULL,
    total INTEGER NOT NULL,
    PRIMARY KEY(minute,error)
);
CREATE VIEW IF NOT EXISTS route_access AS
SELECT e.id, e.subject, e.product, e.category, e.expires, e.max_flows,
       CASE WHEN e.product='bundle' THEN m.hwid ELSE e.hwid END AS hwid,
       CASE WHEN e.product='bundle' AND COALESCE(m.revoked,1)<>0 THEN 1 ELSE e.revoked END AS revoked
FROM route_entitlements e LEFT JOIN licenses m ON m.hash=e.id;
