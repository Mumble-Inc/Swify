use std::thread;
use std::time::Duration;

use base64::Engine;
use image::ImageEncoder;
use image::codecs::png::PngEncoder;
use serde::Serialize;
use tauri::{AppHandle, Manager, WebviewWindow};
use xcap::Monitor;

/// In-memory capture. The PNG is not written to disk.
#[derive(Serialize)]
pub struct MonitorCapture {
    pub monitor_id: u32,
    pub name: String,
    pub x: i32,
    pub y: i32,
    pub width: u32,
    pub height: u32,
    pub scale_factor: f32,
    pub is_primary: bool,
    pub png_base64: String,
}

/// Hides the overlay, captures, then shows it again even if capture fails.
struct RestoreOverlay(WebviewWindow);

impl Drop for RestoreOverlay {
    fn drop(&mut self) {
        let _ = self.0.show();
        let _ = self.0.set_always_on_top(true);
        // Windows can clear click-through when the window is shown again.
        let _ = self.0.set_ignore_cursor_events(true);
    }
}

#[tauri::command]
pub async fn capture_monitor(
    app: AppHandle,
    monitor_id: Option<u32>,
) -> Result<MonitorCapture, String> {
    let window = app
        .get_webview_window("main")
        .ok_or_else(|| "overlay window is missing".to_string())?;

    window.hide().map_err(|err| err.to_string())?;
    let _restore = RestoreOverlay(window);

    // Wait until the compositor has dropped the overlay, then capture off the UI thread.
    tauri::async_runtime::spawn_blocking(move || {
        thread::sleep(Duration::from_millis(48));
        capture_blocking(monitor_id)
    })
    .await
    .map_err(|err| format!("capture task failed: {err}"))?
}

fn capture_blocking(monitor_id: Option<u32>) -> Result<MonitorCapture, String> {
    let monitor = select_monitor(monitor_id)?;
    let image = monitor.capture_image().map_err(|err| err.to_string())?;

    let mut png = Vec::new();
    PngEncoder::new(&mut png)
        .write_image(
            image.as_raw(),
            image.width(),
            image.height(),
            image::ExtendedColorType::Rgba8,
        )
        .map_err(|err| err.to_string())?;

    Ok(MonitorCapture {
        monitor_id: monitor.id().map_err(|err| err.to_string())?,
        name: monitor.name().map_err(|err| err.to_string())?,
        x: monitor.x().map_err(|err| err.to_string())?,
        y: monitor.y().map_err(|err| err.to_string())?,
        width: image.width(),
        height: image.height(),
        scale_factor: monitor.scale_factor().map_err(|err| err.to_string())?,
        is_primary: monitor.is_primary().map_err(|err| err.to_string())?,
        png_base64: base64::engine::general_purpose::STANDARD.encode(png),
    })
}

fn select_monitor(monitor_id: Option<u32>) -> Result<Monitor, String> {
    let mut monitors = Monitor::all().map_err(|err| err.to_string())?;
    if monitors.is_empty() {
        return Err("no monitors available".to_string());
    }

    let index = if let Some(id) = monitor_id {
        monitors
            .iter()
            .position(|monitor| monitor.id().ok() == Some(id))
            .ok_or_else(|| format!("monitor {id} was not found"))?
    } else {
        monitors
            .iter()
            .position(|monitor| monitor.is_primary().unwrap_or(false))
            .unwrap_or(0)
    };

    Ok(monitors.swap_remove(index))
}
