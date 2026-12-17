#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]
use tauri::Manager;
#[tauri::command]
async fn benchmark() -> Result<String, String> {
    tauri::async_runtime::spawn_blocking(|| mk_route::run().map_err(|e| e.to_string()))
        .await
        .map_err(|e| e.to_string())?
}
#[tauri::command]
fn history() -> Result<Vec<String>, String> {
    mk_route::history().map_err(|e| e.to_string())
}
use mk_route::flow::Meter;
use serde_json::{json, Value};
use std::sync::{Arc, Mutex};
struct Worker {
    runtime: tokio::runtime::Runtime,
    task: tokio::task::JoinHandle<Result<(), String>>,
    meter: Arc<Meter>,
    path: String,
}
type Controller = Mutex<Option<Worker>>;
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
        Some(w) => json!({"app":w.path,"stats":w.meter.report()}),
        None => Value::Null,
    })
}
#[tauri::command]
fn adapter(path: String, state: tauri::State<Controller>) -> Result<(), String> {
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
    let app = path.clone();
    let runtime = tokio::runtime::Builder::new_multi_thread()
        .worker_threads(2)
        .enable_all()
        .build()
        .map_err(|e| e.to_string())?;
    let task = runtime.spawn(async move {
        let (tx, _rx) = std::sync::mpsc::channel();
        mk_route::flow::client("127.0.0.1:41402".parse().unwrap(), peer, app, m, tx)
            .await
            .map_err(|e| e.to_string())
    });
    *state = Some(Worker {
        runtime,
        task,
        meter,
        path,
    });
    Ok(())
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
            history,
            applications,
            status,
            adapter
        ])
        .run(tauri::generate_context!())
        .expect("desktop startup");
}
