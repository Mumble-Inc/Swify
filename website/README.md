# Swify website

Public page for downloading the macOS app. Static files only: no build step and no product runtime.

## Preview

From this folder:

```sh
python3 -m http.server 4173
```

Open `http://127.0.0.1:4173`.

## Download link

Set `MACOS_DOWNLOAD_URL` in `site.js` to the published release file (for example a `.dmg` or `.zip` of `Swify.app`). While that string is empty, the button stays inactive.

## Deploy

Host this folder as a static site. The site root is `website/`. Point the host at `index.html`. Do not put API keys or `.env` files here.
