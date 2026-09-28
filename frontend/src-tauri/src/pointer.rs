use serde::Serialize;
use tauri::WebviewWindow;

#[derive(Serialize)]
pub struct OverlayPointer {
    /// Logical CSS coordinates relative to the overlay window origin.
    pub x: f64,
    pub y: f64,
}

#[tauri::command]
pub fn overlay_pointer_logical(window: WebviewWindow) -> Result<OverlayPointer, String> {
    let cursor = window.cursor_position().map_err(|e| e.to_string())?;
    let outer = window.outer_position().map_err(|e| e.to_string())?;
    let scale = window.scale_factor().map_err(|e| e.to_string())?;
    let x = (cursor.x - outer.x as f64) / scale;
    let y = (cursor.y - outer.y as f64) / scale;
    Ok(OverlayPointer { x, y })
}
