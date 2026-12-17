//! Only the native process handles session values. The WebView receives
//! an access state and a deadline, never a ticket, session or device hash.
use super::Controller;
use serde_json::{json, Value};
use std::{
    io::Write,
    path::{Path, PathBuf},
    process::{Command, Stdio},
    sync::atomic::{AtomicU64, Ordering},
    time::{SystemTime, UNIX_EPOCH},
};
use tauri::Manager;

// Operator provisioning is machine-wide, never read from the working directory,
// WebView, HKCU or a user-supplied environment variable.
fn configured() -> Result<Option<&'static str>, String> {
    static CONFIG: std::sync::OnceLock<Result<Option<String>, String>> = std::sync::OnceLock::new();
    CONFIG
        .get_or_init(|| {
            if let Some(url) = option_env!("MK_AUTH_URL") {
                return origin(url).map(Some);
            }
            let p = Path::new(r"C:\Program Files\MK Route Access\origin.txt");
            match p.symlink_metadata() {
                Err(e) if e.kind() == std::io::ErrorKind::NotFound => Ok(None),
                Ok(m) if m.is_file() && m.len() <= 512 => {
                    let raw = std::fs::read_to_string(p)
                        .map_err(|_| "Access service configuration unavailable.")?;
                    origin(raw.trim()).map(Some)
                }
                _ => Err("Invalid access service configuration.".into()),
            }
        })
        .as_ref()
        .map(|v| v.as_deref())
        .map_err(Clone::clone)
}
const NETWORK: &str = "Access service unavailable. Check your connection and device clock.";
const STORAGE: &str =
    "Cannot access the saved Windows session. Clear it or check folder permissions.";
static UNTIL: AtomicU64 = AtomicU64::new(0);
static SESSION: tokio::sync::Mutex<Option<String>> = tokio::sync::Mutex::const_new(None);

fn now() -> u64 {
    SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .unwrap_or_default()
        .as_secs()
}

pub(super) fn require() -> Result<(), String> {
    if configured()?.is_none() || UNTIL.load(Ordering::Acquire) > now() {
        Ok(())
    } else {
        Err("Verify your MK Route access code first.".into())
    }
}

fn origin(raw: &str) -> Result<String, String> {
    let bad = "Invalid access service configuration.";
    let url = tauri::Url::parse(raw).map_err(|_| bad)?;
    if url.scheme() != "https"
        || url.host_str().is_none()
        || url.path() != "/"
        || !url.username().is_empty()
        || url.password().is_some()
        || url.query().is_some()
        || url.fragment().is_some()
    {
        return Err(bad.into());
    }
    Ok(url.origin().ascii_serialization())
}

fn valid_code(s: &str) -> bool {
    let mut parts = s.split('-');
    parts.next() == Some("MK")
        && s.len() == 22
        && parts.all(|v| {
            v.len() == 4
                && v.bytes()
                    .all(|b| b.is_ascii_uppercase() || b.is_ascii_digit())
        })
}

fn ticket(s: &str) -> Option<[u8; 32]> {
    if s.len() != 64 || !s.bytes().all(|b| b.is_ascii_hexdigit()) {
        return None;
    }
    let mut data = [0; 32];
    for (i, n) in data.iter_mut().enumerate() {
        *n = u8::from_str_radix(&s[i * 2..i * 2 + 2], 16).ok()?;
    }
    Some(data)
}

// A fixed script with no interpolated user data. Sensitive input and output
// travel on anonymous pipes. DPAPI binds remembered sessions to this Windows
// account, with additional per-origin entropy to isolate staging credentials.
const SCRIPT: &str = r#"
$ErrorActionPreference='Stop'
try {
  Add-Type -AssemblyName System.Security
  Add-Type -AssemblyName System.Net.Http
  $msg=[Console]::In.ReadToEnd() | ConvertFrom-Json
  $enc=[Text.Encoding]::UTF8
  $scope=[Security.Cryptography.DataProtectionScope]::CurrentUser
  $dp=[Security.Cryptography.ProtectedData]
  $entropy=$enc.GetBytes('com.mktweaks.route/v1/'+$msg.origin)
  $guid=[Microsoft.Win32.Registry]::GetValue('HKEY_LOCAL_MACHINE\SOFTWARE\Microsoft\Cryptography','MachineGuid',$null)
  if(!$guid){ throw 'device' }
  $null=[guid]::Parse($guid)
  $hash=[Security.Cryptography.SHA256]::Create()
  $hwid=[BitConverter]::ToString($hash.ComputeHash($enc.GetBytes($guid))).Replace('-','').ToLowerInvariant()
  $hash.Dispose()
  $body=@{hwid=$hwid}
  if ($msg.action -eq 'activate') { $body.key=$msg.key }
  else {
    try {
      $plain=$dp::Unprotect([Convert]::FromBase64String($msg.saved),$entropy,$scope)
      $body.session=$enc.GetString($plain)
      if ($body.session -cnotmatch '^[a-f0-9]{64}$') { throw 'session' }
    } catch {
      [Console]::Write((@{error='local'} | ConvertTo-Json -Compress))
      exit 0
    }
  }
  # BEGIN HTTPS
  $handler=[Net.Http.HttpClientHandler]::new()
  $handler.AllowAutoRedirect=$false
  $handler.UseCookies=$false
  $client=[Net.Http.HttpClient]::new($handler)
  $client.Timeout=[TimeSpan]::FromSeconds(8)
  $client.MaxResponseContentBufferSize=16384
  $content=[Net.Http.StringContent]::new(($body | ConvertTo-Json -Compress),$enc,'application/json')
  $uri=$msg.origin+'/route/'+$msg.action
  $response=$client.PostAsync($uri,$content).GetAwaiter().GetResult()
  $reply=$response.Content.ReadAsStringAsync().GetAwaiter().GetResult() | ConvertFrom-Json
  if (!$response.IsSuccessStatusCode) {
    $reason='network'
    if ($reply.error -in @('invalid','revoked','used','expired','entitlement','limited')) { $reason=$reply.error }
    if ([int]$response.StatusCode -eq 429) { $reason='limited' }
    [Console]::Write((@{error=$reason} | ConvertTo-Json -Compress))
    exit 0
  }
  # END HTTPS
  if ($msg.action -eq 'logout') {
    if ($reply.ok -ne $true) { throw 'logout' }
    [Console]::Write((@{ok=$true} | ConvertTo-Json -Compress))
    exit 0
  }
  if ($reply.session -cnotmatch '^[a-f0-9]{64}$' -or $reply.ticket -cnotmatch '^[a-f0-9]{64}$') { throw 'session' }
  $sealed=[Convert]::ToBase64String($dp::Protect($enc.GetBytes($reply.session),$entropy,$scope))
  [Console]::Write((@{saved=$sealed;ticket=$reply.ticket;expires=$reply.expires} | ConvertTo-Json -Compress))
} catch { exit 1 }
"#;

fn exchange(script: &str, message: Value) -> Result<Value, String> {
    let mut cmd = Command::new(r"C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe");
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        cmd.creation_flags(0x08000000);
    }
    let mut child = cmd
        .args(["-NoProfile", "-NonInteractive", "-Command", script])
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .stderr(Stdio::null())
        .spawn()
        .map_err(|_| NETWORK)?;
    let written = child
        .stdin
        .take()
        .ok_or(NETWORK)?
        .write_all(message.to_string().as_bytes());
    let result = child.wait_with_output().map_err(|_| NETWORK)?;
    if written.is_err() || !result.status.success() || result.stdout.len() > 8192 {
        return Err(NETWORK.into());
    }
    serde_json::from_slice(&result.stdout).map_err(|_| NETWORK.into())
}

fn read_saved(p: &Path) -> Result<Option<String>, String> {
    match p.symlink_metadata() {
        Err(e) if e.kind() == std::io::ErrorKind::NotFound => Ok(None),
        Ok(m) if m.is_file() && m.len() <= 4096 => std::fs::read_to_string(p)
            .map(Some)
            .map_err(|_| STORAGE.into()),
        _ => Err(STORAGE.into()),
    }
}

fn erase(p: &Path) -> Result<(), String> {
    match std::fs::remove_file(p) {
        Ok(()) => Ok(()),
        Err(e) if e.kind() == std::io::ErrorKind::NotFound => Ok(()),
        Err(_) => Err(STORAGE.into()),
    }
}

fn write_saved(p: &Path, s: &str) -> Result<(), String> {
    let tmp = p.with_extension(format!("{}.tmp", std::process::id()));
    let mut f = std::fs::OpenOptions::new()
        .write(true)
        .create_new(true)
        .open(&tmp)
        .map_err(|_| STORAGE)?;
    let result = f.write_all(s.as_bytes()).and_then(|_| f.sync_all());
    drop(f);
    if result.and_then(|_| std::fs::rename(&tmp, p)).is_err() {
        let _ = erase(&tmp);
        return Err(STORAGE.into());
    }
    Ok(())
}

async fn lock_app(state: &tauri::State<'_, Controller>) -> Result<(), String> {
    UNTIL.store(0, Ordering::Release);
    mk_route::flow::set_ticket(None);
    let previous = state.lock().map_err(|_| "Controller unavailable")?.take();
    // The adapter owns a Tokio runtime. Always drop it outside async context.
    tauri::async_runtime::spawn_blocking(move || drop(previous))
        .await
        .map_err(|_| "Could not stop the adapter.")?;
    Ok(())
}

#[tauri::command]
pub(super) async fn access_session(
    action: String,
    key: Option<String>,
    remember: Option<bool>,
    state: tauri::State<'_, Controller>,
    app: tauri::AppHandle,
) -> Result<Value, String> {
    let Some(service) = configured()? else {
        return Ok(json!({"state":"lab"}));
    };
    let service = origin(service)?;
    let mut current = SESSION
        .try_lock()
        .map_err(|_| "Access check already running.")?;
    let file: PathBuf = app
        .path()
        .app_local_data_dir()
        .map_err(|_| STORAGE)?
        .join("route-session.dat");
    if !matches!(action.as_str(), "activate" | "renew" | "logout") {
        return Err("Unknown access operation.".into());
    }
    let activate = action == "activate";
    let logout = action == "logout";
    let code = key.unwrap_or_default();
    if activate && (!valid_code(&code) || current.is_some()) {
        return Err("Sign out before entering another valid MK access code.".into());
    }
    if !activate && !code.is_empty() {
        return Err("Unexpected access code.".into());
    }
    let saved = if activate {
        None
    } else if let Some(s) = current.as_ref() {
        Some(s.clone())
    } else {
        read_saved(&file).or_else(|e| if logout { Ok(None) } else { Err(e) })?
    };
    if logout {
        lock_app(&state).await?;
        current.take();
        erase(&file)?;
    }
    if !activate && saved.is_none() {
        return Ok(json!({"state":"locked"}));
    }
    let persist = if activate {
        remember.unwrap_or(false)
    } else {
        file.is_file()
    };
    let msg = json!({"origin":service,"action":action,"key":code,"saved":saved});
    let answer = tauri::async_runtime::spawn_blocking(move || exchange(SCRIPT, msg))
        .await
        .map_err(|_| NETWORK)?;
    if logout {
        let ok = answer.is_ok_and(|v| v["ok"] == true);
        return Ok(
            json!({"state":"locked","message":if ok {""}else{"Signed out locally. The server could not confirm revocation."}}),
        );
    }
    let result = answer?;
    if let Some(reason) = result["error"].as_str() {
        let message = match reason {
            "limited" => return Err("Too many attempts. Wait a minute and retry.".into()),
            "invalid" => "Invalid access code or session.",
            "revoked" => "This access code was revoked.",
            "expired" => "Access expired. Enter a current code.",
            "used" => "This code is registered to a different device.",
            "entitlement" => "This code does not include MK Route.",
            "local" => "Saved access cannot be opened on this account. Enter your code again.",
            _ => return Err(NETWORK.into()),
        };
        lock_app(&state).await?;
        current.take();
        if !activate {
            erase(&file)?;
        }
        return Ok(json!({"state":"locked","message":message}));
    }
    let expires = result["expires"].as_u64().ok_or(NETWORK)?;
    let ttl = expires.saturating_sub(now());
    if ttl == 0 || ttl > 600 {
        return Err(NETWORK.into());
    }
    let grant = ticket(result["ticket"].as_str().ok_or(NETWORK)?).ok_or(NETWORK)?;
    let sealed = result["saved"]
        .as_str()
        .filter(|s| s.len() <= 4096 && !s.is_empty())
        .ok_or(NETWORK)?;
    if persist {
        write_saved(&file, sealed)?
    } else if activate {
        erase(&file)?
    }
    *current = Some(sealed.to_owned());
    mk_route::flow::set_ticket(Some((grant, expires)));
    UNTIL.store(expires, Ordering::Release);
    Ok(json!({"state":"active","expires":expires}))
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn strict_access_input() {
        assert!(origin("https://example.org/").is_ok());
        for bad in [
            "http://example.org",
            "https://bad@example.org",
            "https://example.org/admin",
            "https://example.org?q=x",
        ] {
            assert!(origin(bad).is_err())
        }
        assert!(!valid_code("MK-1234"));
        assert!(!ticket(&"x".repeat(64)).is_some());
    }
    #[cfg(windows)]
    #[test]
    fn dpapi_roundtrip_with_offline_response() {
        let (before, https) = SCRIPT.split_once("# BEGIN HTTPS").unwrap();
        let (_, after) = https.split_once("# END HTTPS").unwrap();
        let fixture=format!("{before}\n if ($body.hwid -cnotmatch '^[0-9a-f]{{64}}$') {{throw 'guid'}}\n if ($msg.action -eq 'renew' -and $body.session -ne ('a'*64)) {{throw 'session'}}\n $reply=@{{session='a'*64;ticket='b'*64;expires=123}}\n{after}");
        let result = exchange(
            &fixture,
            json!({"action":"activate","origin":"https://test.invalid"}),
        )
        .unwrap();
        assert!(result["saved"].is_string() && result.get("session").is_none());
        let next = exchange(
            &fixture,
            json!({"action":"renew","origin":"https://test.invalid","saved":result["saved"]}),
        )
        .unwrap();
        assert_eq!(next["ticket"], "b".repeat(64));
        let rejected = exchange(
            &fixture,
            json!({"action":"renew","origin":"https://other.invalid","saved":result["saved"]}),
        )
        .unwrap();
        assert_eq!(rejected["error"], "local");
    }
}
