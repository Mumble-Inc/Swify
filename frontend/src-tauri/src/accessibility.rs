//! macOS Accessibility (AXUIElement) — the authoritative source of UI element identity.
//!
//! Returns roles, labels and *tight* bounds for the frontmost window's interactive
//! elements. Bounds are logical, top-left-origin, global display coordinates — the
//! same space the Swify overlay window uses (see `docs/COORDINATES.md`).
//!
//! Reads degrade to an explicit `availability` state rather than guessing: grounding
//! must never invent a target because Accessibility was unavailable.

use serde::Serialize;

/// Why an Accessibility read produced no elements.
#[derive(Serialize, Clone, Copy, PartialEq, Eq, Debug)]
#[serde(rename_all = "snake_case")]
#[allow(dead_code)] // `Unsupported` is only constructed in the non-macOS build.
pub enum AxAvailability {
    Ok,
    /// The process is not trusted for Accessibility.
    PermissionDenied,
    /// Trusted, but the frontmost app exposes no usable window (or is Swify itself).
    NoFrontmostWindow,
    Unsupported,
}

/// One interactive element from the frontmost window's Accessibility tree.
#[derive(Serialize, Clone, Debug)]
pub struct AxElement {
    /// Identity within a snapshot: role plus integer geometry.
    pub id: String,
    pub role: String,
    pub subrole: String,
    /// Best human label: title, else description, else placeholder.
    pub label: String,
    pub title: String,
    pub description: String,
    pub placeholder: String,
    /// Truncated current value. Evidence for typing verification.
    pub value: String,
    pub focused: bool,
    pub enabled: bool,
    pub x: f64,
    pub y: f64,
    pub width: f64,
    pub height: f64,
    /// AX tree depth. Shallow elements are app chrome, deep ones are content.
    pub depth: u32,
    /// True when the element is inside an `AXWebArea` (page content, not app chrome).
    pub in_web_area: bool,
}

#[derive(Serialize, Clone, Debug)]
pub struct AxSnapshot {
    pub availability: AxAvailability,
    pub app_name: String,
    pub pid: i32,
    pub window_title: String,
    pub window_x: f64,
    pub window_y: f64,
    pub window_width: f64,
    pub window_height: f64,
    pub elements: Vec<AxElement>,
    pub elapsed_ms: f64,
    /// True when the walk hit its node budget and the tree may be incomplete.
    pub truncated: bool,
}

/// Cheap per-poll signal used for verification.
#[derive(Serialize, Clone, Debug, PartialEq)]
pub struct AxFocus {
    pub availability: AxAvailability,
    pub app_name: String,
    pub role: String,
    pub subrole: String,
    pub label: String,
    pub value: String,
    pub x: f64,
    pub y: f64,
    pub width: f64,
    pub height: f64,
    /// Title of the frontmost window; cheap page-change evidence.
    pub window_title: String,
}

#[cfg(target_os = "macos")]
mod imp {
    use super::{AxAvailability, AxElement, AxFocus, AxSnapshot};
    use accessibility_sys::{
        kAXChildrenAttribute, kAXDescriptionAttribute, kAXEnabledAttribute,
        kAXFocusedAttribute, kAXFocusedUIElementAttribute,
        kAXMainWindowAttribute, kAXPlaceholderValueAttribute, kAXPositionAttribute,
        kAXRoleAttribute, kAXSizeAttribute,
        kAXSubroleAttribute, kAXTitleAttribute, kAXValueAttribute, kAXValueTypeCGPoint,
        kAXValueTypeCGSize, kAXWindowsAttribute, AXIsProcessTrusted,
        AXUIElementCopyAttributeValue, AXUIElementCreateApplication, AXUIElementRef,
        AXValueGetValue, AXValueRef,
    };
    use core_foundation::array::CFArrayGetTypeID;
    use core_foundation::base::{CFGetTypeID, CFRelease, CFRetain, CFTypeRef, TCFType};
    use core_foundation::boolean::CFBoolean;
    use core_foundation::dictionary::CFDictionary;
    use core_foundation::string::{CFString, CFStringGetTypeID, CFStringRef};
    use core_foundation_sys::array::{CFArrayGetCount, CFArrayGetValueAtIndex, CFArrayRef};
    use core_foundation_sys::number::{CFBooleanGetTypeID, CFBooleanGetValue};
    use core_graphics_types::geometry::{CGPoint, CGSize};
    use std::collections::HashSet;
    use std::time::Instant;

    /// Node budget. Safari's full page tree is ~500 nodes; 6000 covers heavy web apps
    /// while bounding worst-case latency. Exceeding it sets `truncated`.
    const MAX_NODES: u32 = 6000;
    /// Windows walked per snapshot. Covers a document window plus its menus, sheets
    /// and palettes without letting a window-heavy app blow the latency budget.
    const MAX_WINDOWS: isize = 6;
    const MAX_DEPTH: u32 = 18;
    /// Below this in either axis an element is a decoration, not a click target.
    const MIN_TARGET_SIZE: f64 = 6.0;
    /// Fraction of an element's area that must fall inside the window to be reachable.
    /// Scrolled-out list rows and oversized content groups report real but unreachable
    /// rects, and highlighting those would point the user at nothing.
    const MIN_VISIBLE_FRACTION: f64 = 0.6;
    /// Values are verification evidence, not content to mirror.
    const MAX_VALUE_CHARS: usize = 160;

    /// Roles Swify can ask a user to interact with.
    const INTERACTIVE_ROLES: &[&str] = &[
        "AXTextField",
        "AXTextArea",
        "AXComboBox",
        "AXSearchField",
        "AXButton",
        "AXMenuButton",
        "AXPopUpButton",
        "AXLink",
        "AXCheckBox",
        "AXRadioButton",
        "AXSlider",
        "AXDisclosureTriangle",
    ];

    /// Releases a CoreFoundation value obtained from a `Copy` call.
    struct Owned(CFTypeRef);
    impl Drop for Owned {
        fn drop(&mut self) {
            if !self.0.is_null() {
                unsafe { CFRelease(self.0) }
            }
        }
    }

    /// An owning `AXUIElementRef`.
    ///
    /// Children and windows are borrowed from a CFArray that is released as soon as the
    /// enclosing `Owned` drops, so every element we keep past that point must be retained.
    struct AxRef(AXUIElementRef);
    impl AxRef {
        /// Retains a borrowed element (`CFArrayGetValueAtIndex` gives a +0 reference).
        unsafe fn retain(el: AXUIElementRef) -> Self {
            CFRetain(el as CFTypeRef);
            Self(el)
        }
        /// Takes ownership of an already-retained element (`AXUIElementCreate*`).
        fn adopt(el: AXUIElementRef) -> Self {
            Self(el)
        }
        fn as_raw(&self) -> AXUIElementRef {
            self.0
        }
    }
    impl Drop for AxRef {
        fn drop(&mut self) {
            if !self.0.is_null() {
                unsafe { CFRelease(self.0 as CFTypeRef) }
            }
        }
    }

    fn copy_attr(el: AXUIElementRef, name: &str) -> Option<Owned> {
        if el.is_null() {
            return None;
        }
        let key = CFString::new(name);
        let mut out: CFTypeRef = std::ptr::null();
        let err =
            unsafe { AXUIElementCopyAttributeValue(el, key.as_concrete_TypeRef(), &mut out) };
        if err == 0 && !out.is_null() {
            Some(Owned(out))
        } else {
            None
        }
    }

    fn attr_string(el: AXUIElementRef, name: &str) -> String {
        let Some(v) = copy_attr(el, name) else {
            return String::new();
        };
        unsafe {
            if CFGetTypeID(v.0) != CFStringGetTypeID() {
                return String::new();
            }
            CFString::wrap_under_get_rule(v.0 as CFStringRef).to_string()
        }
    }

    fn attr_bool(el: AXUIElementRef, name: &str) -> bool {
        let Some(v) = copy_attr(el, name) else {
            return false;
        };
        unsafe {
            if CFGetTypeID(v.0) != CFBooleanGetTypeID() {
                return false;
            }
            CFBooleanGetValue(v.0 as _)
        }
    }

    fn attr_rect(el: AXUIElementRef) -> Option<(f64, f64, f64, f64)> {
        let pos = copy_attr(el, kAXPositionAttribute)?;
        let size = copy_attr(el, kAXSizeAttribute)?;
        let mut origin = CGPoint { x: 0.0, y: 0.0 };
        let mut dims = CGSize {
            width: 0.0,
            height: 0.0,
        };
        let ok = unsafe {
            AXValueGetValue(
                pos.0 as AXValueRef,
                kAXValueTypeCGPoint,
                &mut origin as *mut _ as *mut std::ffi::c_void,
            ) && AXValueGetValue(
                size.0 as AXValueRef,
                kAXValueTypeCGSize,
                &mut dims as *mut _ as *mut std::ffi::c_void,
            )
        };
        if !ok || !origin.x.is_finite() || !dims.width.is_finite() {
            return None;
        }
        Some((origin.x, origin.y, dims.width, dims.height))
    }

    fn children(el: AXUIElementRef) -> Vec<AxRef> {
        let Some(v) = copy_attr(el, kAXChildrenAttribute) else {
            return Vec::new();
        };
        unsafe {
            if CFGetTypeID(v.0) != CFArrayGetTypeID() {
                return Vec::new();
            }
            let arr = v.0 as CFArrayRef;
            (0..CFArrayGetCount(arr))
                .map(|i| CFArrayGetValueAtIndex(arr, i) as AXUIElementRef)
                .filter(|p| !p.is_null())
                .map(|p| AxRef::retain(p))
                .collect()
        }
    }

    /// Every window of the application, newest first.
    ///
    /// All of them are walked, not just the first. Opening a menu, a sheet, or an
    /// autocomplete panel adds a *new window* at the front of this list: focusing
    /// Safari's address bar pushes its suggestions panel to `AXWindows[0]`, so reading
    /// only that window made the browser's own toolbar disappear from the snapshot.
    /// Walking all of them also means a dropdown item is a legitimate target.
    fn windows(app: AXUIElementRef) -> Vec<AxRef> {
        let Some(v) = copy_attr(app, kAXWindowsAttribute) else {
            return Vec::new();
        };
        unsafe {
            if CFGetTypeID(v.0) != CFArrayGetTypeID() {
                return Vec::new();
            }
            let arr = v.0 as CFArrayRef;
            (0..CFArrayGetCount(arr).min(MAX_WINDOWS))
                .map(|i| CFArrayGetValueAtIndex(arr, i) as AXUIElementRef)
                .filter(|p| !p.is_null())
                .map(|p| AxRef::retain(p))
                .collect()
        }
    }

    /// The window whose geometry and title describe "the app" to the user.
    ///
    /// `AXMainWindow` rather than the first window, because transient panels are not
    /// what a person means by the Safari window.
    fn main_window(app: AXUIElementRef) -> Option<AxRef> {
        if let Some(v) = copy_attr(app, kAXMainWindowAttribute) {
            let w = v.0 as AXUIElementRef;
            if !w.is_null() {
                return Some(unsafe { AxRef::retain(w) });
            }
        }
        windows(app).into_iter().next()
    }

    fn truncate_chars(raw: &str) -> String {
        if raw.chars().count() <= MAX_VALUE_CHARS {
            raw.to_string()
        } else {
            raw.chars().take(MAX_VALUE_CHARS).collect()
        }
    }

    fn best_label(title: &str, description: &str, placeholder: &str) -> String {
        [title, description, placeholder]
            .into_iter()
            .find(|s| !s.trim().is_empty())
            .unwrap_or("")
            .to_string()
    }

    /// The application the user is working in.
    ///
    /// `frontmostApplication` is the documented answer but includes *accessory* apps:
    /// a notification banner briefly makes `UserNotificationCenter` frontmost, and
    /// reading its tree instead of Safari's makes the lesson fail for a second.
    /// Accessory apps are skipped in favour of the app owning the menu bar, which is
    /// the user's actual app.
    ///
    /// The system-wide AX element also advertises `AXFocusedApplication`, but reading
    /// it returns `kAXErrorCannotComplete` (-25204) on current macOS.
    ///
    /// Returns `None` only when even the menu-bar owner is Swify (no user app in front).
    fn frontmost_app() -> Option<(AxRef, i32, String)> {
        use objc2_app_kit::{NSApplicationActivationPolicy, NSWorkspace};

        let workspace = NSWorkspace::sharedWorkspace();
        let self_pid = std::process::id() as i32;
        let app = workspace
            .frontmostApplication()
            .filter(|candidate| {
                candidate.activationPolicy() == NSApplicationActivationPolicy::Regular
            })
            .or_else(|| workspace.menuBarOwningApplication())
            .and_then(|candidate| {
                // Overlay and command bar make Swify frontmost. Safari still owns
                // the menu bar — read that tree instead of reporting an empty screen.
                if candidate.processIdentifier() == self_pid {
                    workspace
                        .menuBarOwningApplication()
                        .filter(|other| other.processIdentifier() != self_pid)
                } else {
                    Some(candidate)
                }
            })?;

        let pid = app.processIdentifier();
        if pid <= 0 || pid == self_pid {
            return None;
        }
        let name = app
            .localizedName()
            .map(|n| n.to_string())
            .unwrap_or_default();

        let el = unsafe { AXUIElementCreateApplication(pid) };
        if el.is_null() {
            return None;
        }
        Some((AxRef::adopt(el), pid, name))
    }

    fn blank_snapshot(availability: AxAvailability) -> AxSnapshot {
        AxSnapshot {
            availability,
            app_name: String::new(),
            pid: 0,
            window_title: String::new(),
            window_x: 0.0,
            window_y: 0.0,
            window_width: 0.0,
            window_height: 0.0,
            elements: Vec::new(),
            elapsed_ms: 0.0,
            truncated: false,
        }
    }

    /// Fraction of `(x, y, w, h)` that lies inside `clip`.
    fn visible_fraction(
        (x, y, w, h): (f64, f64, f64, f64),
        clip: (f64, f64, f64, f64),
    ) -> f64 {
        let area = w * h;
        if area <= 0.0 {
            return 0.0;
        }
        let (cx, cy, cw, ch) = clip;
        if cw <= 0.0 || ch <= 0.0 {
            // Unknown window bounds: do not filter on geometry we do not have.
            return 1.0;
        }
        let overlap_w = (x + w).min(cx + cw) - x.max(cx);
        let overlap_h = (y + h).min(cy + ch) - y.max(cy);
        if overlap_w <= 0.0 || overlap_h <= 0.0 {
            return 0.0;
        }
        (overlap_w * overlap_h) / area
    }

    struct Walker {
        out: Vec<AxElement>,
        visited: u32,
        truncated: bool,
        /// Window rect used to reject unreachable elements.
        clip: (f64, f64, f64, f64),
    }

    impl Walker {
        fn walk(&mut self, el: AXUIElementRef, depth: u32, in_web_area: bool) {
            if self.visited >= MAX_NODES {
                self.truncated = true;
                return;
            }
            if depth > MAX_DEPTH {
                return;
            }
            self.visited += 1;

            let role = attr_string(el, kAXRoleAttribute);
            let web = in_web_area || role == "AXWebArea";

            if INTERACTIVE_ROLES.contains(&role.as_str()) {
                if let Some((x, y, w, h)) = attr_rect(el) {
                    if w >= MIN_TARGET_SIZE
                        && h >= MIN_TARGET_SIZE
                        && visible_fraction((x, y, w, h), self.clip) >= MIN_VISIBLE_FRACTION
                    {
                        let title = attr_string(el, kAXTitleAttribute);
                        let description = attr_string(el, kAXDescriptionAttribute);
                        let placeholder = attr_string(el, kAXPlaceholderValueAttribute);
                        self.out.push(AxElement {
                            id: format!(
                                "{role}:{}:{}:{}:{}",
                                x as i64, y as i64, w as i64, h as i64
                            ),
                            subrole: attr_string(el, kAXSubroleAttribute),
                            label: best_label(&title, &description, &placeholder),
                            title,
                            description,
                            placeholder,
                            value: truncate_chars(&attr_string(el, kAXValueAttribute)),
                            focused: attr_bool(el, kAXFocusedAttribute),
                            enabled: attr_bool(el, kAXEnabledAttribute),
                            role,
                            x,
                            y,
                            width: w,
                            height: h,
                            depth,
                            in_web_area: web,
                        });
                    }
                }
            }

            for child in children(el) {
                self.walk(child.as_raw(), depth + 1, web);
            }
        }
    }

    pub fn trusted() -> bool {
        unsafe { AXIsProcessTrusted() }
    }

    /// Shows the system Accessibility prompt once. No-op when already trusted.
    pub fn request_permission() -> bool {
        if trusted() {
            return true;
        }
        let opts = CFDictionary::from_CFType_pairs(&[(
            CFString::new("AXTrustedCheckOptionPrompt"),
            CFBoolean::true_value(),
        )]);
        unsafe { accessibility_sys::AXIsProcessTrustedWithOptions(opts.as_concrete_TypeRef()) }
    }

    pub fn snapshot() -> AxSnapshot {
        if !trusted() {
            return blank_snapshot(AxAvailability::PermissionDenied);
        }
        let Some((app, pid, app_name)) = frontmost_app() else {
            return blank_snapshot(AxAvailability::NoFrontmostWindow);
        };

        let started = Instant::now();
        let all = windows(app.as_raw());
        if all.is_empty() {
            let mut s = blank_snapshot(AxAvailability::NoFrontmostWindow);
            s.app_name = app_name;
            s.pid = pid;
            return s;
        }

        let main = main_window(app.as_raw());
        let (wx, wy, ww, wh) = main
            .as_ref()
            .and_then(|w| attr_rect(w.as_raw()))
            .unwrap_or((0.0, 0.0, 0.0, 0.0));

        let mut walker = Walker {
            out: Vec::new(),
            visited: 0,
            truncated: false,
            clip: (0.0, 0.0, 0.0, 0.0),
        };
        let mut seen: HashSet<String> = HashSet::new();
        for window in &all {
            // Each window clips its own subtree; a panel's items are not bounded by
            // the browser window's rect.
            walker.clip = attr_rect(window.as_raw()).unwrap_or((0.0, 0.0, 0.0, 0.0));
            walker.walk(window.as_raw(), 0, false);
        }
        // Windows can share subviews, so the same control may be reached twice.
        walker.out.retain(|el| seen.insert(el.id.clone()));

        AxSnapshot {
            availability: AxAvailability::Ok,
            app_name,
            pid,
            window_title: main
                .as_ref()
                .map(|w| attr_string(w.as_raw(), kAXTitleAttribute))
                .unwrap_or_default(),
            window_x: wx,
            window_y: wy,
            window_width: ww,
            window_height: wh,
            elements: walker.out,
            elapsed_ms: started.elapsed().as_secs_f64() * 1000.0,
            truncated: walker.truncated,
        }
    }

    fn blank_focus(availability: AxAvailability) -> AxFocus {
        AxFocus {
            availability,
            app_name: String::new(),
            role: String::new(),
            subrole: String::new(),
            label: String::new(),
            value: String::new(),
            x: 0.0,
            y: 0.0,
            width: 0.0,
            height: 0.0,
            window_title: String::new(),
        }
    }

    pub fn focus() -> AxFocus {
        if !trusted() {
            return blank_focus(AxAvailability::PermissionDenied);
        }
        let Some((app, _pid, app_name)) = frontmost_app() else {
            return blank_focus(AxAvailability::NoFrontmostWindow);
        };

        let window_title = main_window(app.as_raw())
            .map(|w| attr_string(w.as_raw(), kAXTitleAttribute))
            .unwrap_or_default();

        let Some(fe) = copy_attr(app.as_raw(), kAXFocusedUIElementAttribute) else {
            let mut f = blank_focus(AxAvailability::Ok);
            f.app_name = app_name;
            f.window_title = window_title;
            return f;
        };
        let el = fe.0 as AXUIElementRef;
        let (x, y, w, h) = attr_rect(el).unwrap_or((0.0, 0.0, 0.0, 0.0));
        let title = attr_string(el, kAXTitleAttribute);
        let description = attr_string(el, kAXDescriptionAttribute);
        let placeholder = attr_string(el, kAXPlaceholderValueAttribute);

        AxFocus {
            availability: AxAvailability::Ok,
            app_name,
            role: attr_string(el, kAXRoleAttribute),
            subrole: attr_string(el, kAXSubroleAttribute),
            label: best_label(&title, &description, &placeholder),
            value: truncate_chars(&attr_string(el, kAXValueAttribute)),
            x,
            y,
            width: w,
            height: h,
            window_title,
        }
    }
}

#[cfg(not(target_os = "macos"))]
mod imp {
    use super::{AxAvailability, AxFocus, AxSnapshot};

    pub fn trusted() -> bool {
        false
    }
    pub fn request_permission() -> bool {
        false
    }
    pub fn snapshot() -> AxSnapshot {
        AxSnapshot {
            availability: AxAvailability::Unsupported,
            app_name: String::new(),
            pid: 0,
            window_title: String::new(),
            window_x: 0.0,
            window_y: 0.0,
            window_width: 0.0,
            window_height: 0.0,
            elements: Vec::new(),
            elapsed_ms: 0.0,
            truncated: false,
        }
    }
    pub fn focus() -> AxFocus {
        AxFocus {
            availability: AxAvailability::Unsupported,
            app_name: String::new(),
            role: String::new(),
            subrole: String::new(),
            label: String::new(),
            value: String::new(),
            x: 0.0,
            y: 0.0,
            width: 0.0,
            height: 0.0,
            window_title: String::new(),
        }
    }
}

pub use imp::{focus, snapshot, trusted};

/// `"granted" | "denied" | "unsupported"`.
pub fn permission_status() -> &'static str {
    if cfg!(not(target_os = "macos")) {
        "unsupported"
    } else if trusted() {
        "granted"
    } else {
        "denied"
    }
}

#[tauri::command]
pub fn ax_permission_status() -> &'static str {
    permission_status()
}

/// Shows the system Accessibility prompt. Returns the status after the attempt.
#[tauri::command]
pub fn ax_request_permission() -> &'static str {
    imp::request_permission();
    permission_status()
}

/// Full element tree of the frontmost window. ~100 ms; call once per guidance step.
#[tauri::command]
pub fn ax_snapshot() -> AxSnapshot {
    snapshot()
}

/// Focused element only. Sub-millisecond; safe to sample while waiting for the user.
#[tauri::command]
pub fn ax_focus() -> AxFocus {
    focus()
}

#[cfg(test)]
mod tests {
    // `visible_fraction` lives in the macOS-only module; mirror it here so the
    // geometry rule is covered on every platform.
    fn visible_fraction((x, y, w, h): (f64, f64, f64, f64), clip: (f64, f64, f64, f64)) -> f64 {
        let area = w * h;
        if area <= 0.0 {
            return 0.0;
        }
        let (cx, cy, cw, ch) = clip;
        if cw <= 0.0 || ch <= 0.0 {
            return 1.0;
        }
        let ow = (x + w).min(cx + cw) - x.max(cx);
        let oh = (y + h).min(cy + ch) - y.max(cy);
        if ow <= 0.0 || oh <= 0.0 {
            return 0.0;
        }
        (ow * oh) / area
    }

    const WINDOW: (f64, f64, f64, f64) = (0.0, 37.0, 1470.0, 839.0);

    #[test]
    fn address_bar_inside_window_is_fully_visible() {
        assert_eq!(visible_fraction((460.0, 55.0, 541.0, 31.0), WINDOW), 1.0);
    }

    #[test]
    fn scrolled_out_row_is_rejected() {
        // A list row below the window bottom (876) is real but unreachable.
        assert_eq!(visible_fraction((6.0, 1046.0, 248.0, 36.0), WINDOW), 0.0);
    }

    #[test]
    fn giant_content_group_is_mostly_offscreen() {
        // Safari reports scroll containers far taller than the window.
        let f = visible_fraction((481.0, -21228.0, 768.0, 21911.0), WINDOW);
        assert!(f < 0.6, "expected mostly-offscreen, got {f}");
    }

    #[test]
    fn half_clipped_element_reports_half() {
        let f = visible_fraction((0.0, 37.0, 100.0, 100.0), (0.0, 37.0, 50.0, 100.0));
        assert!((f - 0.5).abs() < 1e-9, "got {f}");
    }

    #[test]
    fn unknown_window_bounds_do_not_filter() {
        assert_eq!(visible_fraction((10.0, 10.0, 10.0, 10.0), (0.0, 0.0, 0.0, 0.0)), 1.0);
    }
}
