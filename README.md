# laudowicz.com

The live site. Plain HTML, one small build step.

- `src/site.html` — the source of truth: every page in one file, the way the site was written.
- `src/routes.json` — per page: title, description, share image, structured data.
- `tools/build.py` — writes `public/**/index.html` (one file per page, holding only that page's
  content), `public/sitemap.xml` and `public/feed.xml`.
- `tools/check.py` — loads every built page as https://laudowicz.com at 11 widths, day and night,
  and with JavaScript off. `python3 tools/check.py quick` runs three widths.
- `tools/patchlib.py` — assert-before-replace helper for changing `src/site.html` safely.
- `public/` — everything that gets served. `img/`, `logos/`, `fonts/`, `og/`, `lang/de.json`,
  `404.html`, `llms.txt`, `robots.txt`, `_headers` are edited directly.
  **`public/**/index.html` is generated. Do not edit it by hand.**
- `src/worker.js`, `wrangler.jsonc` — Cloudflare Worker: redirects and static assets.

## Changing the site

1. Patch `src/site.html` (never rewrite it; use `tools/patchlib.py`).
2. `python3 tools/build.py`
3. `python3 tools/check.py`
4. Commit and push to `main`. Cloudflare Workers Builds deploys in about 40 seconds.

A new page needs a container in `src/site.html`, an entry in the `pg` map inside `route()`,
and an entry in `src/routes.json`. Any new English string needs a German entry in
`public/lang/de.json` in the same change.
