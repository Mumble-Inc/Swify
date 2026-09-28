mod accessibility;
mod capture;
mod pointer;
mod screen_capture_access;

use tauri::Manager;

/// Used by `--screen-capture-preflight` (same Mach-O as the .app) for TCC diagnostics.
pub fn screen_capture_preflight_diagnostic() -> bool {
    screen_capture_access::screen_capture_preflight()
}

// Learn more about Tauri commands at https://tauri.app/develop/calling-rust/
#[tauri::command]
fn greet(name: &str) -> String {
    format!("Hello, {}! You've been greeted from Rust!", name)
}

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    tauri::Builder::default()
        .plugin(tauri_plugin_opener::init())
        .plugin(tauri_plugin_global_shortcut::Builder::new().build())
        .setup(|app| {
            if let Some(window) = app.get_webview_window("main") {
                let _ = window.set_decorations(false);
                let _ = window.set_always_on_top(true);
                // Alpha 0 is required on Windows; any other alpha becomes opaque.
                let _ = window.set_background_color(Some(tauri::window::Color(0, 0, 0, 0)));
                if let Ok(Some(monitor)) = window.primary_monitor() {
                    let _ = window.set_position(*monitor.position());
                    let _ = window.set_size(*monitor.size());
                }
                // Clicks pass through to the desktop apps underneath the highlight.
                let _ = window.set_ignore_cursor_events(true);
            }
            Ok(())
        })
        .invoke_handler(tauri::generate_handler![
            greet,
            capture::capture_monitor,
            capture::persist_capture_png,
            pointer::overlay_pointer_logical,
            accessibility::safari_address_field_focused,
            screen_capture_access::screen_capture_status_cmd
        ])
        .run(tauri::generate_context!())
        .expect("error while running tauri application");
}
