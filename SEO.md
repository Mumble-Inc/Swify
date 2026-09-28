# Search and launch notes

The public pages that can be indexed are the static files in `website/`:

- `/`
- `/privacy/`
- `/terms/`

The desktop app (`frontend/`) is a local shell. Its HTML sends `noindex`. Do not point Search Console at the tutoring API or at `localhost`.

## Before the site is public

Replace every `PUBLIC_ORIGIN` in `website/` (`index.html`, `privacy/index.html`, `terms/index.html`, `robots.txt`, `sitemap.xml`) with the real `https://` origin, including the scheme and no trailing path. Example shape: `https://example.com` becomes the prefix, so the homepage canonical is `https://example.com/`.

Do not publish the sitemap until that replacement is done. `PUBLIC_ORIGIN` is a marker, not a domain.

HTTPS is a hosting setting. This repository does not redirect development servers to HTTPS.

## Search Console

There is no verification token in the repo. After the site is deployed on the real origin, add the property in Google Search Console and use whichever method the console offers (DNS or an HTML file). Do not invent a token here.

## What this repo will not do

Do not buy links, submit the site to spam directories, or automate outreach.

Reasonable places to mention Swify later, only when there is a real release:

- The project README and GitHub releases
- Accessibility and desktop-tutor communities, with a plain description
- A product announcement you actually publish
- Partnerships you actually have

## Abuse controls that are not in the product

CAPTCHA is not wired up. The tutoring API is a local process with in-memory rate limits, not a public multi-tenant service. Add a CAPTCHA only if that API is later exposed on the internet and the limits are not enough. That choice needs a provider and keys, which are not in this repo.
