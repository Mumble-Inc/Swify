// Prevents additional console window on Windows in release, DO NOT REMOVE!!
#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

fn main() {
    if std::env::args().any(|a| a == "--screen-capture-preflight") {
        #[cfg(target_os = "macos")]
        {
            let ok = tauri_app_lib::screen_capture_preflight_diagnostic();
            println!("CGPreflightScreenCaptureAccess={}", ok);
            std::process::exit(if ok { 0 } else { 1 });
        }
        #[cfg(not(target_os = "macos"))]
        {
            println!("CGPreflightScreenCaptureAccess=true");
            std::process::exit(0);
        }
    }
    tauri_app_lib::run()
}
