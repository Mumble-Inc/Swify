//! macOS privacy permission states as first-class product states.
//!
//! Screen Recording has no API that distinguishes "never asked" from "denied", so we
//! persist a marker the first time we prompt. Without it the UI would tell a user who
//! has never seen the dialog to go un-deny something in System Settings.

use serde::Serialize;

#[derive(Serialize, Clone, Copy, PartialEq, Eq, Debug)]
#[serde(rename_all = "snake_case")]
pub enum PermissionState {
    Granted,
    /// The system dialog has never been shown for this user.
    NotRequested,
    /// We prompted and the user did not grant it.
    Denied,
    Unsupported,
}

#[derive(Serialize, Clone, Debug)]
pub struct PermissionReport {
    pub screen_recording: PermissionState,
    pub accessibility: PermissionState,
    /// Absolute path of the running binary — the identity macOS keys TCC against.
    pub executable: String,
}

fn marker_path() -> Option<std::path::PathBuf> {
    let home = std::env::var("HOME").ok()?;
    let exe = std::env::current_exe().ok()?;
    let stamp = exe
        .metadata()
        .ok()
        .and_then(|m| m.modified().ok())
        .and_then(|t| t.duration_since(std::time::UNIX_EPOCH).ok())
        .map(|d| d.as_secs())
        .unwrap_or(0);
    Some(
        std::path::PathBuf::from(home)
            .join(".swify")
            .join(format!("screen-recording-requested-{stamp}")),
    )
}

fn screen_recording_was_requested() -> bool {
    marker_path().map(|p| p.exists()).unwrap_or(false)
}

fn mark_screen_recording_requested() {
    if let Some(p) = marker_path() {
        if let Some(dir) = p.parent() {
            let _ = std::fs::create_dir_all(dir);
        }
        let _ = std::fs::write(&p, b"1");
    }
}

pub fn executable_path() -> String {
    std::env::current_exe()
        .map(|p| p.display().to_string())
        .unwrap_or_else(|_| "unknown".to_string())
}

#[cfg(target_os = "macos")]
mod macos {
    extern "C" {
        fn CGPreflightScreenCaptureAccess() -> bool;
        fn CGRequestScreenCaptureAccess() -> bool;
    }

    pub fn screen_capture_granted() -> bool {
        unsafe { CGPreflightScreenCaptureAccess() }
    }

    /// Shows the system dialog. macOS only displays it once per binary identity;
    /// afterwards it returns the stored answer without any UI.
    pub fn request_screen_capture() -> bool {
        unsafe { CGRequestScreenCaptureAccess() }
    }
}

#[cfg(not(target_os = "macos"))]
mod macos {
    pub fn screen_capture_granted() -> bool {
        false
    }
    pub fn request_screen_capture() -> bool {
        false
    }
}

pub fn screen_recording_state() -> PermissionState {
    if cfg!(not(target_os = "macos")) {
        return PermissionState::Unsupported;
    }
    if macos::screen_capture_granted() {
        PermissionState::Granted
    } else if screen_recording_was_requested() {
        PermissionState::Denied
    } else {
        PermissionState::NotRequested
    }
}

pub fn accessibility_state() -> PermissionState {
    match crate::accessibility::permission_status() {
        "granted" => PermissionState::Granted,
        "unsupported" => PermissionState::Unsupported,
        // Accessibility is a manual toggle in System Settings; macOS reports no
        // intermediate state, so an ungranted read is always actionable as "denied".
        _ => PermissionState::Denied,
    }
}

/// Ensures Screen Recording before a capture attempt. Prompts at most once per launch.
pub fn ensure_screen_recording() -> PermissionState {
    if macos::screen_capture_granted() {
        return PermissionState::Granted;
    }
    if !screen_recording_was_requested() {
        mark_screen_recording_requested();
        macos::request_screen_capture();
        if macos::screen_capture_granted() {
            return PermissionState::Granted;
        }
    }
    PermissionState::Denied
}

#[tauri::command]
pub fn permission_report() -> PermissionReport {
    PermissionReport {
        screen_recording: screen_recording_state(),
        accessibility: accessibility_state(),
        executable: executable_path(),
    }
}

/// Explicit user-driven request for Screen Recording.
#[tauri::command]
pub fn request_screen_recording() -> PermissionState {
    ensure_screen_recording()
}

/// Opens the relevant System Settings pane so recovery is one click, not a hunt.
#[tauri::command]
pub fn open_privacy_settings(pane: String) -> Result<(), String> {
    let anchor = match pane.as_str() {
        "accessibility" => "Privacy_Accessibility",
        "screen_recording" => "Privacy_ScreenCapture",
        other => return Err(format!("unknown settings pane: {other}")),
    };
    let url = format!("x-apple.systempreferences:com.apple.preference.security?{anchor}");
    std::process::Command::new("open")
        .arg(url)
        .spawn()
        .map(|_| ())
        .map_err(|e| e.to_string())
}
