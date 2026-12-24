# Brand & Logo — remote-jobs-agent ("The Waypoint")

## Concept

The mark is a **routed waypoint**: a cream route starts at the lower-left,
bends upward through the desk flow, and ends at an ochre waypoint with a paper
core. It is a literal picture of the product's five-step review route (set job preferences →
find jobs → review matches → check & prepare → my applications) and its promise: the app shows the
path and stops at a human decision. There is no robot, briefcase, rocket, or
generic gradient — the brand is a quiet dispatcher's stamp, not a SaaS badge.

- **Tile:** ink `#17262A`, rounded 14/64 corner radius.
- **Route:** mist `#EDF2F0`, 6/64 stroke, rounded caps/joins.
- **Waypoint:** ochre `#A76B2B` with surface `#FBFDFC` core.
- All colors come from `web/static/css/tokens.css`; the mark adds no new color.
- The mark is decorative in the header (`alt=""`) because the adjacent
  `remote-jobs-agent` wordmark labels the link.

Contrast (computed from the token hex values): mist on ink **13.78:1**;
ochre on ink **3.55:1** (meets WCAG 2.2 non-text contrast 3:1); surface cores
on their fills **> 15:1**. Shape + text carry meaning, never color alone.

## Asset inventory

| File | Purpose | Notes |
|---|---|---|
| `src/remote_jobs_agent/web/static/img/logo-mark.svg` | Master mark for the app header | 64×64 viewBox, title/desc metadata, used at 32×32 (28×28 ≤ 420px) |
| `src/remote_jobs_agent/web/static/img/favicon.svg` | Browser tab icon (modern browsers) | 64×64 viewBox, same geometry, no scripts/external refs |
| `src/remote_jobs_agent/web/static/img/favicon.ico` | Browser tab fallback | Multi-size 16/32/48/64 ICO; declared with real `sizes="16x16 32x32 48x48 64x64"` |
| `src/remote_jobs_agent/web/static/img/favicon-32.png` | PNG tab fallback | 32×32 RGBA; declared `sizes="32x32"` |
| `src/remote_jobs_agent/web/static/img/apple-touch-icon.png` | iOS/touch home icon | 180×180 opaque full-bleed ink RGB for system rounded masking |
| `src/remote_jobs_agent/web/static/img/icon-192.png`, `icon-512.png` | PWA manifest icons | Full-bleed ink RGB; content inside maskable safe circle (`any maskable`) |
| `src/remote_jobs_agent/web/static/manifest.webmanifest` | Optional PWA manifest | `display: standalone`, start `/`, theme colors from tokens; no service worker/offline promise |

The wordmark stays HTML text (`remote-jobs-agent`) in the app's display token
stack (`Bricolage Grotesque`, `IBM Plex Sans`, then intentional system UI
fallback; font binaries are not bundled in V1) beside the mark so it stays
selectable, translatable, and crisp at every width. The mark image is
decorative (`alt=""`) because the adjacent wordmark supplies the link's
accessible name.

## Where it is wired

- `web/templates/base.html`: versioned `<link rel="icon">` entries — SVG
  (`type="image/svg+xml" sizes="any"`) first, ICO with real sizes
  (`16x16 32x32 48x48 64x64`), PNG `32x32`, plus `apple-touch-icon` (`?v=1`
  via `ASSET_VERSION` in `web/templating.py`; bump on geometry/color changes).
  Header brand link uses the contextual target (`/` signed in, `/login`
  signed out) and contains `<img class="brand-mark" ... alt="" width="32"
  height="32">` plus `<span class="brand-word">{{ t('app.name') }}</span>`.
- `web/static/css/app.css`: `.brand` inline-flex lockup with `min-height: 40px`
  focus/touch target; `.brand-mark` 32px (28px under 420px); link focus uses
  the existing `:focus-visible` token.
- `web/headers.py`: existing CSP `img-src 'self' data:` allows the self-hosted
  assets; no CDN, inline SVG, or inline style/script is used.
- Root compatibility routes (`/favicon.ico`, `/favicon.svg`, `/favicon-32.png`,
  `/apple-touch-icon.png`) and `/manifest.webmanifest` serve the same files for
  browsers/tools that request conventional root paths; they are public and exempt
  from the security middleware's `no-store` default (`PUBLIC_ICON_PATHS` in
  `web/headers.py`) so caches can use validators. CSP stays `img-src 'self' data:`.
- Applies to every page built from `base.html`, including first-run
  `/setup` and `/login`; `/` handles the signed-in vs first-run redirect.

## Usage rules

- Keep at least half the tile's corner radius as clear space; minimum size
  16px (favicon) / 24px (UI), preferred 32px in the header.
- Do not recolor, rotate, stretch, add gradients/shadows, or place the mark
  on a low-contrast ochre/petrol field. Use the master SVG; generate rasters
  from it rather than redrawing.
- Keep the tile's rounded corners on light and dark surfaces; the ink tile
  itself provides the tab contrast in both themes.

## Research & verification

- Research note: `docs/research/logo-identity-2026-12-21.md` (dated snapshot;
  browser icon requirements, accessibility, tab legibility, acceptance criteria).
- Current audits: `docs/audits/browser-ui-audit-2026-12-23.md` and
  `docs/audits/ui-polish-audit-2026-12-24.md` (headless Chromium + axe, 0
  violations; logo loads at 32×32).
- Tests: `tests/web/test_foundation_auth.py::test_brand_logo_assets_favicon_and_header_lockup`
  (links, header lockup, valid SVG geometry/palette, PNG/ICO signatures and
  dimensions, static serving); template hygiene tests still require no inline
  styles/scripts.
