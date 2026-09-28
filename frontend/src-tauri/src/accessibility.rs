use std::process::Command;

/// True when Safari's address/search field is focused (macOS Accessibility).
#[tauri::command]
pub fn safari_address_field_focused() -> bool {
    let script = r#"
tell application "System Events"
  if not (exists process "Safari") then return "false"
  if frontmost of process "Safari" is false then return "false"
  tell process "Safari"
    try
      set tb to first toolbar of front window
      repeat with c in (every UI element of tb)
        try
          set r to value of attribute "AXRole" of c
          if r is "AXTextField" or r is "AXComboBox" then
            set f to value of attribute "AXFocused" of c
            if f is true then return "true"
          end if
        end try
      end repeat
    end try
  end tell
end tell
return "false"
"#;

    let output = Command::new("osascript")
        .arg("-e")
        .arg(script)
        .output();

    match output {
        Ok(out) => {
            let text = String::from_utf8_lossy(&out.stdout).trim().to_lowercase();
            text == "true"
        }
        Err(_) => false,
    }
}
