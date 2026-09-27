# Swify target coordinates (MVP)

## Coordinate space

`GuidanceInstruction.coordinate_space` is **`virtual_screen_primary`** for the MVP.

- **Origin:** top-left of the **primary display** in the OS virtual desktop coordinate system.
- **Units:** logical pixels at **100% display scaling** on that display.
- **`TargetBounds`:** `{ x, y, width, height }` — axis-aligned rectangle for overlay highlighting.

The backend does **not** convert between physical pixels, Retina scaling, or secondary monitors in this MVP. The desktop client must:

1. Send `ScreenCaptureMeta` with `display_width`, `display_height`, and `scale_factor` on `POST /api/v1/tasks/{id}/screen`.
2. Map captured frames and pointer events into **`virtual_screen_primary`** before sending `user_action` payloads or interpreting `guide.target`.

## Future

`coordinate_space` is an extensibility field for `per_monitor_virtual`, `normalized_0_1`, etc. Clients must not assume all guides use the same space without reading `coordinate_space`.
