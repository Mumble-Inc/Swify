//! macOS Screen Recording gate — avoid re-prompting on every capture when already granted.

#[cfg(target_os = "macos")]
mod macos {
    use std::sync::atomic::{AtomicBool, Ordering};
    use std::sync::OnceLock;

    static PROMPTED: AtomicBool = AtomicBool::new(false);
    static EXEC_PATH: OnceLock<String> = OnceLock::new();

    extern "C" {
        fn CGPreflightScreenCaptureAccess() -> bool;
        fn CGRequestScreenCaptureAccess() -> bool;
    }

    fn executable_path() -> String {
        EXEC_PATH
            .get_or_init(|| {
                std::env::current_exe()
                    .map(|p| p.display().to_string())
                    .unwrap_or_else(|_| "Swify".to_string())
            })
            .clone()
    }

    pub fn status_message() -> String {
        if preflight() {
            return "granted".to_string();
        }
        format!(
            "not_granted (binary: {})",
            executable_path()
        )
    }

    pub fn preflight() -> bool {
        unsafe { CGPreflightScreenCaptureAccess() }
    }

    /// Call once before capture. Does not re-open System Settings if already granted.
    pub fn ensure() -> Result<(), String> {
        if preflight() {
            return Ok(());
        }

        if !PROMPTED.swap(true, Ordering::SeqCst) {
            unsafe {
                let _ = CGRequestScreenCaptureAccess();
            }
            if preflight() {
                return Ok(());
            }
        }

        Err(permission_help())
    }

    fn signing_identity_hint() -> String {
        let path = executable_path();
        let output = std::process::Command::new("codesign")
            .args(["-dv", &path])
            .output();
        match output {
            Ok(out) if out.status.success() => {
                let text = String::from_utf8_lossy(&out.stderr);
                let id = text
                    .lines()
                    .find_map(|l| l.strip_prefix("Identifier="))
                    .unwrap_or("unknown");
                let cdhash = text
                    .lines()
                    .find_map(|l| l.strip_prefix("CDHash="))
                    .unwrap_or("unknown");
                format!("codesign Identifier={id} CDHash={cdhash}")
            }
            _ => "codesign=unavailable".to_string(),
        }
    }

    fn permission_help() -> String {
        let path = executable_path();
        let signing = signing_identity_hint();
        format!(
            "Screen Recording is not active for this process ({path}; {signing}). \
Launch only the release bundle at \
frontend/src-tauri/target/release/bundle/macos/Swify.app \
(not target/release/tauri-app or tauri dev). \
In System Settings → Privacy & Security → Screen Recording, enable that Swify.app, \
then quit Swify (⌘Q) and reopen. \
After each rebuild you may need to toggle Screen Recording off and on because ad-hoc builds are keyed by CDHash until you code-sign with an Apple Development or Developer ID certificate."
        )
    }
}

#[cfg(target_os = "macos")]
pub use macos::{ensure as ensure_screen_capture_access, preflight as screen_capture_preflight, status_message as screen_capture_status};

#[cfg(not(target_os = "macos"))]
pub fn ensure_screen_capture_access() -> Result<(), String> {
    Ok(())
}

#[cfg(not(target_os = "macos"))]
pub fn screen_capture_preflight() -> bool {
    true
}

#[cfg(not(target_os = "macos"))]
pub fn screen_capture_status() -> String {
    "granted".to_string()
}

#[tauri::command]
pub fn screen_capture_status_cmd() -> String {
    screen_capture_status()
}
