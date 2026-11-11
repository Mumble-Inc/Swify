//! Screen capture with explicit outcomes and complete frame metadata.
//!
//! The PNG is written to disk here and only its path crosses the IPC boundary. Returning
//! base64 would push several megabytes through the webview per frame, and the previous
//! design did it twice (capture, then a second call to persist).
//!
//! Capture is only needed when Accessibility cannot describe the screen, so this runs
//! on demand rather than on a schedule.

use std::path::PathBuf;
use std::time::{SystemTime, UNIX_EPOCH};

use base64::Engine;
use image::codecs::png::PngEncoder;
use image::ImageEncoder;
use serde::Serialize;
use tauri::{AppHandle, Manager};
use xcap::Monitor;

use crate::permissions::{ensure_screen_recording, PermissionState};

#[derive(Serialize, Clone, Copy, PartialEq, Eq, Debug)]
#[serde(rename_all = "snake_case")]
pub enum CaptureStatus {
    Ok,
    /// Screen Recording has never been requested; the UI should offer the prompt.
    PermissionNotRequested,
    /// Screen Recording was refused; the UI should offer System Settings.
    PermissionDenied,
    NoDisplay,
    /// Permission is fine but the capture itself failed.
    Failed,
}

/// A real captured frame. Present only when `status == Ok`.
#[derive(Serialize, Clone, Debug)]
pub struct CapturedFrame {
    /// Identity for this frame; every downstream event carries it.
    pub frame_id: String,
    /// Absolute PNG path — the backend's `frame_ref`.
    pub path: String,
    /// Physical pixel dimensions of the PNG.
    pub width: u32,
    pub height: u32,
    pub scale_factor: f64,
    /// Logical (point) size of the display.
    pub logical_width: f64,
    pub logical_height: f64,
    /// Physical global origin of this display in the virtual screen.
    pub origin_x: i32,
    pub origin_y: i32,
    pub display_id: u32,
    pub display_name: String,
    pub is_primary: bool,
    pub captured_at_ms: u64,
}

#[derive(Serialize, Clone, Debug)]
pub struct CaptureResult {
    pub status: CaptureStatus,
    /// Diagnostic detail. Never shown raw to users.
    pub message: String,
    pub frame: Option<CapturedFrame>,
    /// Small PNG for the debug panel; requested explicitly, never by default.
    pub preview_base64: Option<String>,
}

impl CaptureResult {
    fn err(status: CaptureStatus, message: impl Into<String>) -> Self {
        Self {
            status,
            message: message.into(),
            frame: None,
            preview_base64: None,
        }
    }
}

fn now_ms() -> u64 {
    SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .map(|d| d.as_millis() as u64)
        .unwrap_or(0)
}

fn frames_dir() -> Result<PathBuf, String> {
    if let Ok(dir) = std::env::var("SWIFY_FRAMES_DIR") {
        if !dir.trim().is_empty() {
            return Ok(PathBuf::from(dir.trim()));
        }
    }
    let home = std::env::var("HOME").map_err(|_| "HOME is not set".to_string())?;
    Ok(PathBuf::from(home).join(".swify").join("frames"))
}

/// Keeps at most `keep` newest frames so a long session cannot fill the disk.
fn prune_frames(dir: &PathBuf, keep: usize) {
    let Ok(entries) = std::fs::read_dir(dir) else {
        return;
    };
    let mut pngs: Vec<_> = entries
        .filter_map(|e| e.ok())
        .filter(|e| e.path().extension().is_some_and(|x| x == "png"))
        .filter_map(|e| {
            e.metadata()
                .ok()
                .and_then(|m| m.modified().ok())
                .map(|t| (t, e.path()))
        })
        .collect();
    if pngs.len() <= keep {
        return;
    }
    pngs.sort_by_key(|(t, _)| *t);
    for (_, path) in pngs.iter().take(pngs.len() - keep) {
        let _ = std::fs::remove_file(path);
    }
}

fn select_monitor(display_id: Option<u32>) -> Result<Monitor, String> {
    let mut monitors = Monitor::all().map_err(|e| e.to_string())?;
    if monitors.is_empty() {
        return Err("no displays available".to_string());
    }
    let index = match display_id {
        Some(id) => monitors
            .iter()
            .position(|m| m.id().ok() == Some(id))
            .ok_or_else(|| format!("display {id} not found"))?,
        None => monitors
            .iter()
            .position(|m| m.is_primary().unwrap_or(false))
            .unwrap_or(0),
    };
    Ok(monitors.swap_remove(index))
}

/// Capture one display. `hide_overlay` must be true whenever Swify's own overlay is
/// visible, or the highlight ends up baked into the frame the VLM analyses.
#[tauri::command]
pub async fn capture_display(
    app: AppHandle,
    display_id: Option<u32>,
    want_preview: Option<bool>,
) -> CaptureResult {
    // The overlay is click-through and always-on-top, so it would appear in the frame.
    let overlay = app.get_webview_window(crate::OVERLAY_WINDOW);
    let was_visible = overlay
        .as_ref()
        .and_then(|w| w.is_visible().ok())
        .unwrap_or(false);
    if was_visible {
        if let Some(w) = &overlay {
            let _ = w.hide();
        }
    }

    let result = tauri::async_runtime::spawn_blocking(move || {
        capture_blocking(display_id, want_preview.unwrap_or(false))
    })
    .await
    .unwrap_or_else(|e| CaptureResult::err(CaptureStatus::Failed, format!("capture task: {e}")));

    if was_visible {
        if let Some(w) = &overlay {
            let _ = w.show();
            let _ = w.set_always_on_top(true);
        }
    }
    result
}

fn capture_blocking(display_id: Option<u32>, want_preview: bool) -> CaptureResult {
    match ensure_screen_recording() {
        PermissionState::Granted => {}
        PermissionState::NotRequested => {
            return CaptureResult::err(
                CaptureStatus::PermissionNotRequested,
                "Screen Recording has not been requested",
            )
        }
        _ => {
            return CaptureResult::err(
                CaptureStatus::PermissionDenied,
                format!(
                    "Screen Recording not granted for {}",
                    crate::permissions::executable_path()
                ),
            )
        }
    }

    let monitor = match select_monitor(display_id) {
        Ok(m) => m,
        Err(e) => return CaptureResult::err(CaptureStatus::NoDisplay, e),
    };

    let image = match monitor.capture_image() {
        Ok(img) => img,
        Err(e) => return CaptureResult::err(CaptureStatus::Failed, e.to_string()),
    };

    let mut png = Vec::new();
    if let Err(e) = PngEncoder::new(&mut png).write_image(
        image.as_raw(),
        image.width(),
        image.height(),
        image::ExtendedColorType::Rgba8,
    ) {
        return CaptureResult::err(CaptureStatus::Failed, format!("png encode: {e}"));
    }

    let dir = match frames_dir() {
        Ok(d) => d,
        Err(e) => return CaptureResult::err(CaptureStatus::Failed, e),
    };
    if let Err(e) = std::fs::create_dir_all(&dir) {
        return CaptureResult::err(CaptureStatus::Failed, format!("frames dir: {e}"));
    }

    let captured_at_ms = now_ms();
    let frame_id = format!("frame-{captured_at_ms:x}-{:x}", image.width());
    let path = dir.join(format!("{frame_id}.png"));
    if let Err(e) = std::fs::write(&path, &png) {
        return CaptureResult::err(CaptureStatus::Failed, format!("write frame: {e}"));
    }
    prune_frames(&dir, 40);

    let scale_factor = monitor.scale_factor().unwrap_or(1.0) as f64;
    let width = image.width();
    let height = image.height();

    CaptureResult {
        status: CaptureStatus::Ok,
        message: String::new(),
        frame: Some(CapturedFrame {
            frame_id,
            path: path.to_string_lossy().into_owned(),
            width,
            height,
            scale_factor,
            logical_width: if scale_factor > 0.0 {
                width as f64 / scale_factor
            } else {
                width as f64
            },
            logical_height: if scale_factor > 0.0 {
                height as f64 / scale_factor
            } else {
                height as f64
            },
            origin_x: monitor.x().unwrap_or(0),
            origin_y: monitor.y().unwrap_or(0),
            display_id: monitor.id().unwrap_or(0),
            display_name: monitor.name().unwrap_or_else(|_| "display".to_string()),
            is_primary: monitor.is_primary().unwrap_or(false),
            captured_at_ms,
        }),
        preview_base64: want_preview
            .then(|| base64::engine::general_purpose::STANDARD.encode(&png)),
    }
}
