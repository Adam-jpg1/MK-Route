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
fn main() {
    tauri::Builder::default()
        .setup(|app| {
            let p = app.path().app_local_data_dir()?;
            std::fs::create_dir_all(&p)?;
            std::env::set_current_dir(p)?;
            Ok(())
        })
        .invoke_handler(tauri::generate_handler![benchmark, history])
        .run(tauri::generate_context!())
        .expect("desktop startup");
}
