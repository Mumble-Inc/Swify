# Status

Working macOS product: command bar, overlay guidance, Accessibility grounding, step-specific verification, bundled tutoring process.

## Works

- ⌘⇧Space command bar
- Natural-language goal → plan
- Safari / Google first flow (address bar → type URL → search box → query)
- Exactly-once step advancement; stale observations discarded
- Tight Accessibility targets, or TARGET NOT FOUND
- Screen capture with explicit permission states
- User-facing permission recovery

## Not in this build

- Voice
- Windows / Linux
- Cloud accounts, auth, or billing
- Automatically performing the user's task (by design)
- A published macOS download. `website/` is the static page; the button stays inactive until `MACOS_DOWNLOAD_URL` in `website/site.js` points at a release file.
