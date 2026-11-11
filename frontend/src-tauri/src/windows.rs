//! Window roles and display geometry.
//!
//! Swify uses two windows with fixed, non-overlapping responsibilities:
//!
//! * `overlay` — covers the display, transparent, always-on-top, and *permanently*
//!   click-through. It only draws. Because it never accepts input there is no need to
//!   toggle `ignore_cursor_events`, which the previous design polled the cursor
//!   position over IPC every 32 ms to decide.
//! * `command` — a small focusable panel for the command bar. Real keyboard focus,
//!   shown and hidden on the activation shortcut.

use serde::Serialize;
use tauri::{AppHandle, LogicalPosition, LogicalSize, Manager, WebviewWindow};

/// Logical size of the command panel. Height fits the bar plus its status row.
const COMMAND_WIDTH: f64 = 720.0;
const COMMAND_HEIGHT: f64 = 236.0;
/// Fraction of the display height the command panel sits at. Slightly above centre
/// reads as a launcher rather than a dialog.
const COMMAND_TOP_FRACTION: f64 = 0.24;

#[derive(Serialize, Clone, Debug)]
pub struct DisplayInfo {
    /// Logical, top-left-origin origin of the display in the virtual screen.
    pub logical_x: f64,
    pub logical_y: f64,
    pub logical_width: f64,
    pub logical_height: f64,
    pub physical_width: u32,
    pub physical_height: u32,
    pub scale_factor: f64,
}

fn overlay_window(app: &AppHandle) -> Option<WebviewWindow> {
    app.get_webview_window(crate::OVERLAY_WINDOW)
}

/// Stretches the overlay across the display that currently shows the menu bar.
pub fn position_overlay(window: &WebviewWindow) -> Result<(), String> {
    let monitor = window
        .primary_monitor()
        .map_err(|e| e.to_string())?
        .ok_or_else(|| "no primary display".to_string())?;
    let scale = monitor.scale_factor();
    let pos = monitor.position().to_logical::<f64>(scale);
    let size = monitor.size().to_logical::<f64>(scale);

    window
        .set_position(LogicalPosition::new(pos.x, pos.y))
        .map_err(|e| e.to_string())?;
    window
        .set_size(LogicalSize::new(size.width, size.height))
        .map_err(|e| e.to_string())?;
    Ok(())
}

pub fn configure_overlay(window: &WebviewWindow) {
    let _ = window.set_decorations(false);
    let _ = window.set_always_on_top(true);
    // Alpha 0 is required for a transparent window on Windows; harmless on macOS.
    let _ = window.set_background_color(Some(tauri::window::Color(0, 0, 0, 0)));
    // The overlay must never steal a click that belongs to the app being taught.
    let _ = window.set_ignore_cursor_events(true);
    let _ = position_overlay(window);
}

pub fn configure_command(window: &WebviewWindow) {
    let _ = window.set_decorations(false);
    let _ = window.set_always_on_top(true);
    let _ = window.set_background_color(Some(tauri::window::Color(0, 0, 0, 0)));
    let _ = window.set_resizable(false);
    let _ = window.hide();
}

fn center_command(window: &WebviewWindow) -> Result<(), String> {
    let monitor = window
        .primary_monitor()
        .map_err(|e| e.to_string())?
        .ok_or_else(|| "no primary display".to_string())?;
    let scale = monitor.scale_factor();
    let pos = monitor.position().to_logical::<f64>(scale);
    let size = monitor.size().to_logical::<f64>(scale);

    window
        .set_size(LogicalSize::new(COMMAND_WIDTH, COMMAND_HEIGHT))
        .map_err(|e| e.to_string())?;
    window
        .set_position(LogicalPosition::new(
            pos.x + (size.width - COMMAND_WIDTH) / 2.0,
            pos.y + size.height * COMMAND_TOP_FRACTION,
        ))
        .map_err(|e| e.to_string())?;
    Ok(())
}

#[tauri::command]
pub fn show_command_bar(app: AppHandle) -> Result<(), String> {
    // Record the user's app before this window becomes frontmost. After
    // `show` + `set_focus`, macOS reports Swify as both frontmost and the
    // menu-bar owner, and the lesson would otherwise observe itself.
    crate::accessibility::remember_target_app();
    let window = app
        .get_webview_window(crate::COMMAND_WINDOW)
        .ok_or_else(|| "command window missing".to_string())?;
    center_command(&window)?;
    window.show().map_err(|e| e.to_string())?;
    window.set_focus().map_err(|e| e.to_string())?;
    Ok(())
}

#[tauri::command]
pub fn hide_command_bar(app: AppHandle) -> Result<(), String> {
    if let Some(window) = app.get_webview_window(crate::COMMAND_WINDOW) {
        window.hide().map_err(|e| e.to_string())?;
    }
    Ok(())
}

/// Keeps the overlay aligned with the display; called before each guidance render.
#[tauri::command]
pub fn sync_overlay(app: AppHandle) -> Result<DisplayInfo, String> {
    let window = overlay_window(&app).ok_or_else(|| "overlay window missing".to_string())?;
    position_overlay(&window)?;
    let _ = window.show();
    let _ = window.set_always_on_top(true);

    let monitor = window
        .primary_monitor()
        .map_err(|e| e.to_string())?
        .ok_or_else(|| "no primary display".to_string())?;
    let scale = monitor.scale_factor();
    let pos = monitor.position().to_logical::<f64>(scale);
    let size = monitor.size().to_logical::<f64>(scale);
    let physical = monitor.size();

    Ok(DisplayInfo {
        logical_x: pos.x,
        logical_y: pos.y,
        logical_width: size.width,
        logical_height: size.height,
        physical_width: physical.width,
        physical_height: physical.height,
        scale_factor: scale,
    })
}

#[tauri::command]
pub fn hide_overlay(app: AppHandle) -> Result<(), String> {
    if let Some(window) = overlay_window(&app) {
        window.hide().map_err(|e| e.to_string())?;
    }
    Ok(())
}
