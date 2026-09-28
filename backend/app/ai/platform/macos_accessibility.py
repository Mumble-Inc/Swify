"""Optional macOS Accessibility probes (Safari). Returns None when unavailable."""

from __future__ import annotations

import platform
import subprocess


def probe_safari_address_field_focused() -> bool | None:
    """
    True when Safari's front window has a focused address/search field.
    None when Accessibility is unavailable or Safari is not frontmost.
    """
    if platform.system() != "Darwin":
        return None

    script = """
    tell application "System Events"
      if not (exists process "Safari") then return "unavailable"
      if frontmost of process "Safari" is false then return "unavailable"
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
    """
    try:
        out = subprocess.run(
            ["osascript", "-e", script],
            capture_output=True,
            text=True,
            timeout=1.5,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None

    raw = (out.stdout or "").strip().lower()
    if raw == "true":
        return True
    if raw == "false":
        return False
    return None


def enumerate_safari_address_fields() -> list[dict]:
    """
    Visible Safari toolbar text fields (address/search), with bounds in screen pixels.
    Empty list when Accessibility unavailable.
    """
    if platform.system() != "Darwin":
        return []

    script = """
    set out to ""
    tell application "System Events"
      if not (exists process "Safari") then return ""
      tell process "Safari"
        try
          set tb to first toolbar of front window
          repeat with c in (every UI element of tb)
            try
              set r to value of attribute "AXRole" of c
              if r is "AXTextField" or r is "AXComboBox" then
                set p to position of c
                set s to size of c
                set t to ""
                try
                  set t to value of attribute "AXTitle" of c
                end try
                set out to out & (item 1 of p as text) & "," & (item 2 of p as text) & "," & (item 1 of s as text) & "," & (item 2 of s as text) & "," & t & linefeed
              end if
            end try
          end repeat
        end try
      end tell
    end tell
    return out
    """
    try:
        out = subprocess.run(
            ["osascript", "-e", script],
            capture_output=True,
            text=True,
            timeout=2.0,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return []

    rows: list[dict] = []
    for line in (out.stdout or "").strip().splitlines():
        parts = line.split(",", 4)
        if len(parts) < 4:
            continue
        try:
            x, y, width, height = (int(float(p)) for p in parts[:4])
        except ValueError:
            continue
        if width < 80 or height < 10:
            continue
        label = parts[4].strip() if len(parts) > 4 else ""
        rows.append(
            {
                "role": "text_field",
                "label": label or "Safari address field",
                "bounds": {"x": x, "y": y, "width": width, "height": height},
                "confidence": 0.92,
            }
        )
    return rows
