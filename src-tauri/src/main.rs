#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]
use tauri::Manager;
#[tauri::command]
async fn benchmark() -> Result<String, String> {
    static LOCK: Mutex<()> = Mutex::new(());
    let work = tauri::async_runtime::spawn_blocking(|| {
        let _guard = LOCK
            .try_lock()
            .map_err(|_| "Benchmark already running".to_string())?;
        mk_route::run().map_err(|e| e.to_string())
    });
    work.await.map_err(|e| e.to_string())?
}
#[tauri::command]
fn history() -> Result<Vec<String>, String> {
    mk_route::history().map_err(|e| e.to_string())
}
use mk_route::flow::Meter;
use serde_json::{json, Value};
use std::sync::{Arc, Mutex};
struct Supervisor(std::process::Child);
impl Drop for Supervisor {
    fn drop(&mut self) {
        let _ = self.0.kill();
        let _ = self.0.wait();
    }
}
struct Worker {
    capture: bool,
    confirmed: Arc<std::sync::atomic::AtomicBool>,
    runtime: tokio::runtime::Runtime,
    task: tokio::task::JoinHandle<Result<(), String>>,
    meter: Arc<Meter>,
    path: String,
}
type Controller = Mutex<Option<Worker>>;
#[tauri::command]
fn installed() -> Vec<String> {
    let mut found = Vec::new();
    for root in ["ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA"] {
        let Some(root) = std::env::var_os(root) else {
            continue;
        };
        for relative in [
            r"Epic Games\Fortnite\FortniteGame\Binaries\Win64\FortniteClient-Win64-Shipping.exe",
            r"Steam\steamapps\common\Counter-Strike Global Offensive\game\bin\win64\cs2.exe",
            r"Steam\steamapps\common\Apex Legends\r5apex.exe",
            r"Epic Games\rocketleague\Binaries\Win64\RocketLeague.exe",
            r"Overwatch\_retail_\Overwatch.exe",
            r"Steam\steamapps\common\PUBG\TslGame\Binaries\Win64\TslGame.exe",
            r"Steam\steamapps\common\Grand Theft Auto V\GTA5.exe",
        ] {
            let path = std::path::PathBuf::from(&root).join(relative);
            if path.is_file() {
                found.push(path.to_string_lossy().into_owned())
            }
        }
    }
    found
}
#[tauri::command]
fn children(parent: String) -> Vec<String> {
    #[cfg(windows)]
    {
        mk_route::owner::children(&parent)
    }
    #[cfg(not(windows))]
    {
        let _ = parent;
        vec![]
    }
}
#[tauri::command]
fn applications() -> Vec<String> {
    #[cfg(windows)]
    {
        mk_route::owner::apps()
    }
    #[cfg(not(windows))]
    {
        vec![]
    }
}
#[tauri::command]
fn status(state: tauri::State<Controller>) -> Result<Value, String> {
    let mut state = state.lock().map_err(|_| "controller unavailable")?;
    if state.as_ref().is_some_and(|w| w.task.is_finished()) {
        let w = state.take().unwrap();
        let result = w.runtime.block_on(w.task).map_err(|e| e.to_string())?;
        result?;
    }
    Ok(match &*state {
        Some(w) => {
            json!({"app":w.path,"stats":w.meter.report(),"capture":w.capture,"confirmed":w.confirmed.load(std::sync::atomic::Ordering::Acquire)})
        }
        None => Value::Null,
    })
}
#[tauri::command]
fn adapter(path: String, capture: bool, state: tauri::State<Controller>) -> Result<(), String> {
    let mut state = state.lock().map_err(|_| "controller unavailable")?;
    if path.is_empty() {
        state.take();
        return Ok(());
    }
    if state.is_some() {
        return Err("Disable the existing profile first".into());
    }
    if !cfg!(windows)
        || path.len() > 1024
        || path.starts_with(r"\\")
        || !std::path::Path::new(&path).is_absolute()
        || !path.to_ascii_lowercase().ends_with(".exe")
        || !std::path::Path::new(&path).is_file()
    {
        return Err("Select a local Windows executable".into());
    }
    let peer = std::env::var("MK_FORWARD")
        .map_err(|_| "Set MK_FORWARD and MK_CREDENTIALS before startup")?
        .parse()
        .map_err(|_| "Invalid MK_FORWARD address")?;
    let meter = Arc::new(Meter::default());
    let m = meter.clone();
    let target = std::env::var("MK_CAPTURE_TARGET")
        .ok()
        .map(|raw| raw.parse::<std::net::SocketAddr>())
        .transpose()
        .map_err(|_| "Invalid MK_CAPTURE_TARGET")?;
    let helper = r"C:\Program Files\MK Route Capture\MKCapture.exe";
    if capture {
        if target.is_none() || !std::path::Path::new(helper).is_file() {
            return Err(
                "Install the optional capture helper and configure MK_CAPTURE_TARGET first".into(),
            );
        }
        if path.contains(['"', '\n', '\r'])
            || path.eq_ignore_ascii_case(helper)
            || path.to_lowercase().contains("valorant")
            || path.to_lowercase().contains("mk-route")
        {
            return Err("Unsupported capture profile".into());
        }
    }
    let app = if capture { helper.into() } else { path.clone() };
    let game = path.clone();
    let confirmed = Arc::new(std::sync::atomic::AtomicBool::new(false));
    let ack = confirmed.clone();
    let runtime = tokio::runtime::Builder::new_multi_thread()
        .worker_threads(2)
        .enable_all()
        .build()
        .map_err(|e| e.to_string())?;
    let task = runtime.spawn(async move {
        let (tx, rx) = std::sync::mpsc::channel();
 let engine=mk_route::flow::client("127.0.0.1:41402".parse().unwrap(),peer,app,m,tx);
 tokio::pin!(engine);
 if !capture{return engine.await.map_err(|e|e.to_string())}
 let addr=target.unwrap();
 tokio::select!{
 result=&mut engine=>return result.map_err(|e|e.to_string()),
 ready=tokio::task::spawn_blocking(move||rx.recv())=>{ready.map_err(|e|e.to_string())?.map_err(|_|"Relay preflight failed")?;}
 }
 let mut cmd=std::process::Command::new(r"C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe");
 #[cfg(windows)]{use std::os::windows::process::CommandExt;cmd.creation_flags(0x08000000);}
 cmd.args(["-NoProfile","-NonInteractive","-Command",include_str!("watch.ps1")])
 .env("MK_GAME",game).env("MK_UI_PID",std::process::id().to_string()).env("MK_ADDRESS",addr.ip().to_string()).env("MK_PORT",addr.port().to_string()).env("MK_HELPER",helper).stdout(std::process::Stdio::piped());
 let mut guard=Supervisor(cmd.spawn().map_err(|e|e.to_string())?);
 let output=guard.0.stdout.take().unwrap();
 std::thread::spawn(move||{
 use std::io::BufRead;
 let mut line=String::new();
 if std::io::BufReader::new(output).read_line(&mut line).is_ok()&&line.trim()=="ready"{ack.store(true,std::sync::atomic::Ordering::Release);}
 });
 loop{
 tokio::select!{
 result=&mut engine=>return result.map_err(|e|e.to_string()),
 _=tokio::time::sleep(std::time::Duration::from_millis(300))=>if guard.0.try_wait().map_err(|e|e.to_string())?.is_some(){return Err("Capture stopped or elevation declined. Reconnect active sessions.".into())}
 }
 }
    });
    *state = Some(Worker {
        capture,
        confirmed,
        runtime,
        task,
        meter,
        path,
    });
    Ok(())
}
#[tauri::command]
fn export_report(state: tauri::State<Controller>, app: tauri::AppHandle) -> Result<String, String> {
    let guard = state.lock().map_err(|_| "busy")?;
    let stats = guard.as_ref().ok_or("Arm a profile first")?.meter.report();
    let p = app
        .path()
        .app_local_data_dir()
        .map_err(|e| e.to_string())?
        .join("diagnostics.json");
    let mut safe = stats;
    safe["version"] = env!("CARGO_PKG_VERSION").into();
    safe["capture"] = guard.as_ref().unwrap().capture.into();
    safe["exported_unix"] = std::time::SystemTime::now()
        .duration_since(std::time::UNIX_EPOCH)
        .unwrap_or_default()
        .as_secs()
        .into();
    safe.as_object_mut().unwrap().remove("route");
    std::fs::write(&p, safe.to_string()).map_err(|e| e.to_string())?;
    Ok(p.display().to_string())
}
fn main() {
    tauri::Builder::default()
        .manage(Controller::default())
        .setup(|app| {
            let p = app.path().app_local_data_dir()?;
            std::fs::create_dir_all(&p)?;
            std::env::set_current_dir(p)?;
            Ok(())
        })
        .invoke_handler(tauri::generate_handler![
            benchmark,
            export_report,
            history,
            applications,
            children,
            installed,
            status,
            adapter
        ])
        .run(tauri::generate_context!())
        .expect("desktop startup");
}
