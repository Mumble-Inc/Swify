# Swify target coordinates (MVP)

## Coordinate space: `virtual_screen_primary`

For the primary-monitor MVP, **`GuidanceInstruction.target` uses the same pixel grid as the captured PNG**:

| Stage | Space | Origin | Units |
|-------|--------|--------|--------|
| xcap PNG | capture physical | top-left of primary monitor crop | physical pixels (`image.width` × `image.height`) |
| VLM / heuristic `bounds` | screenshot pixels | same as PNG | physical pixels |
| Deterministic fallback | legacy logical | top-left primary @ 100% scale | logical; backend multiplies by `scale_factor` when a Retina capture is present |
| `ScreenCaptureMeta` | metadata | — | `display_width` / `display_height` = PNG size; `scale_factor` from monitor |
| Tauri overlay window | CSS logical | top-left of primary monitor | logical pixels (`physical / scale_factor`) |
| `GuideOverlay` highlight | CSS logical | within overlay `position: fixed` | `target_physical / scale_factor` |

The desktop client must **not** subtract global virtual-desktop offsets for primary-only captures: bounds are **monitor-local capture pixels**, not global desktop coordinates.

## Desktop conversion (frontend)

```text
css_x = target.x / scale_factor
css_y = target.y / scale_factor
css_w = target.width / scale_factor
css_h = target.height / scale_factor
```

Overlay window is sized/positioned to the primary monitor logical rect via Tauri `primaryMonitor()`.

## Debugging

- Frontend: `GuideDebugPanel` (dev only) — capture preview with backend vs overlay rectangles.
- Backend: `GET /api/v1/tasks/{id}/diagnostics` when `SWIFY_DEBUG=true` — last understanding source, elements, raw vs aligned targets.

## Future

`coordinate_space` may add `per_monitor_virtual` or normalized `[0,1]` rects; clients must read the field before converting.
