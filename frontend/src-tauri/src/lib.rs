//! Swify desktop shell.
//!
//! This crate owns *only* macOS integration: Accessibility reads, screen capture,
//! privacy permission state, window behaviour, and launching the tutoring process.
//! It holds no task state and makes no teaching decisions — those belong to the backend.

mod accessibility;
mod backend;
mod capture;
mod permissions;
mod target_app;
mod windows;

use tauri::Manager;

pub const OVERLAY_WINDOW: &str = "overlay";
pub const COMMAND_WINDOW: &str = "command";

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    tauri::Builder::default()
        .plugin(tauri_plugin_global_shortcut::Builder::new().build())
        .setup(|app| {
            backend::start(app.handle());
            if let Some(overlay) = app.get_webview_window(OVERLAY_WINDOW) {
                windows::configure_overlay(&overlay);
            }
            if let Some(command) = app.get_webview_window(COMMAND_WINDOW) {
                windows::configure_command(&command);
            }
            Ok(())
        })
        .invoke_handler(tauri::generate_handler![
            accessibility::ax_permission_status,
            accessibility::ax_request_permission,
            accessibility::ax_snapshot,
            accessibility::ax_focus,
            accessibility::bind_lesson_target,
            accessibility::prepare_lesson_target,
            accessibility::attach_lesson_task,
            accessibility::release_lesson_target,
            capture::capture_display,
            permissions::permission_report,
            permissions::request_screen_recording,
            permissions::open_privacy_settings,
            windows::show_command_bar,
            windows::hide_command_bar,
            windows::sync_overlay,
            windows::hide_overlay,
            backend::backend_url,
            backend::expected_backend_build_id,
        ])
        .build(tauri::generate_context!())
        .expect("error while building Swify")
        .run(|app, event| {
            if matches!(
                event,
                tauri::RunEvent::Exit | tauri::RunEvent::ExitRequested { .. }
            ) {
                if let Some(state) = app.try_state::<backend::BackendState>() {
                    state.stop();
                }
            }
        });
}
