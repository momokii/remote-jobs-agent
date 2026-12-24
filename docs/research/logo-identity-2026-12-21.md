# Brand logo mark & favicon — Dispatch Desk research (snapshot 2026-12-21)

> **Historical snapshot (2026-12-21).** This file records research/planning/audit evidence
> as of that date/commit, not a current contract. Current guides: [docs index](../README.md),
> [architecture](../architecture.md), [user-flow](../user-flow.md); counts/labels may have
> changed since this snapshot.

**Question:** What does a proper brand mark + tab icon need for the local-first "Dispatch Desk"
web app (`remote-jobs-agent`): browser favicon requirements, header-logo accessibility, a
distinctive design direction in the existing palette/type, and concrete file/HTML/CSS changes
with acceptance tests?

**Snapshot:** Repo `remote-jobs-agent` at HEAD `cce3714` (2026-12-21). While this note was being
researched, concurrent commits landed in the same checkout: `00159be` (review route rail),
`40b437f` (Waypoint logo, favicons, header lockup), `cce3714` (brand docs). **The note therefore
describes both the required design and the state of the just-landed implementation; all
`file:line` citations are against HEAD `cce3714`.** I changed no code, committed nothing, and ran
no browser/axe/screen-reader tests or live-source/LLM calls.

**Method:** Read the web templates, CSS tokens/styles, app wiring, security headers, i18n,
foundation tests, design plan, `docs/brand.md`, and the existing research-note conventions;
inspected the committed SVG/ICO/PNG bytes (dimensions, alpha, ICO frames); computed WCAG contrast
ratios from the token hex values; fetched primary specs/guidance (WHATWG HTML link types,
MDN `<link>`/rel docs, caniuse SVG-favicon support data, web.dev manifest/maskable-icon guides,
W3C WAI WCAG 2.2 Understanding 1.1.1 / 1.4.11 / 2.5.8, Techniques H2/H67) on 2026-12-21.

**Claim limits:** Static source/asset inspection plus arithmetic contrast only. No browser tab,
dark-mode, 16px-raster, focus-ring, screen-reader, or axe run was performed; visual appearance is
predicted from SVG coordinates and PNG dimensions. Browser tab themes vary by OS/browser, so
"legible in dark/light tabs" is a contrast argument, not a screenshot. No zero-risk claims.

---

## 1. Key findings and recommendations

1. **The landed Waypoint mark fits the brief and needs only targeted hardening.** The mark is a
   route that starts lower-left, bends upward, and ends at an ochre waypoint — a literal picture
   of the ordered route profile → scan → triage → verify & draft → track, with a human decision
   as the terminus (`docs/brand.md:1-21`; `static/img/favicon.svg`). It avoids robot/briefcase/
   rocket/gradient SaaS clichés and uses only token colors. Keep it.
2. **Favicon markup has two semantics issues and no cache-busting.** `base.html:7` puts
   `sizes="any"` on the multi-size `.ico`, while the SVG (`base.html:8`) has no `sizes="any"`.
   WHATWG defines `any` as a *scalable* icon (e.g. SVG) and forbids listing sizes the file does
   not contain. Add `sizes="any"` to the SVG; give the ICO its real sizes
   (`16x16 32x32 48x48 64x64`) or omit `sizes`. Add a version query/hash for cache busting.
3. **SVG favicon still needs the ICO/PNG fallback.** As of the 2026-12-21 caniuse snapshot, SVG
   favicons are Chrome 80+, Edge 80+, Firefox 41+ (partial before 41), Safari 26+/iOS 26+;
   baseline is **low (2025-09-15)**. The current three-format set + root compatibility routes
   (`app.py:205-219`) is the right shape; older Safari/other UAs must get ICO/PNG.
4. **Header accessibility is mostly correct: decorative `alt=""` + adjacent wordmark text.**
   `<img class="brand-mark" ... alt="" width="32" height="32">` plus
   `<span class="brand-word">{{ t('app.name') }}</span>` inside one link (`base.html:19-22`)
   gives the link the wordmark as its accessible name without double announcement (WCAG 1.1.1
   techniques H2/H67). Weak spots: link hit height is 32px desktop / 28px mobile (passes WCAG
   2.5.8 AA 24×24 but below the 40–44px touch target the app plan aims for), and the link href
   is unconditionally `/` (`base.html:19`) instead of the contextual `/login` target.
5. **Contrast passes the relevant thresholds; dark-tab legibility depends on the route, not the
   tile.** Computed ratios: mist on ink **13.78:1**, ochre on ink **3.55:1**, surface core on
   ochre **4.30:1**, ink wordmark on surface **15.26:1**, focus petrol on surface **7.42:1**.
   Ink tile on a dark tab (`#202124`) is only **1.03:1**, so the tile silhouette disappears, but
   the mist route on that dark tab is **14.23:1** and remains visible. No separate dark-mode
   favicon is required; do not rely on color alone.
6. **The 16px raster and apple-touch asset should be verified/fixed.** The route stroke is
   6/64 = 1.5px and the waypoint core radius is 2.4/64 = 0.6px at 16px; the core may vanish in
   the 16px ICO frame (acceptable if the ochre dot still reads, but test it). The committed
   `apple-touch-icon.png` (180×180 RGBA) has transparent corners and a 4/64 inset tile; iOS
   supplies its own rounded mask and prefers an opaque full-bleed 180×180 icon, so a full-bleed
   ink background is safer.
7. **Manifest/PWA remains optional and should stay out of V0.** The app is local-first, has no
   service worker, and needs no install/offline promise. Chromium installability expects
   manifest icons at least 192×192 and 512×512; maskable icons need key content within a central
   circle of radius 40% of icon width and expect the outer 10% may be cropped
   (`docs/brand.md` does not claim a manifest). Keep `apple-touch-icon` only; add a manifest only
   if installability becomes a product requirement.
8. **The existing CSP and template hygiene already accommodate self-hosted icons.**
   `img-src 'self' data:` (`headers.py:11-14`) allows `/static/img/*` and the root icon routes;
   no CDN, data-URI favicon, inline SVG, or inline style/script is needed. `nosniff` is set
   (`headers.py:50-52`), so MIME types must remain exact (`image/svg+xml`, `image/x-icon`,
   `image/png`) — the tests already assert this (`tests/web/test_foundation_auth.py:488-497`).

---

## 2. Browser tab/favicon requirements

### 2.1 What the HTML standard requires

- `rel="icon"` on `<link>` creates an external resource link representing the page/site; a page
  may provide multiple icons, and the user agent chooses by `type`, `media`, and `sizes`
  attributes. If multiple are equally appropriate, it uses the **last one declared in tree
  order**; if a chosen icon is unsupported/bad, it must try the next-most-appropriate one
  (WHATWG HTML §4.6.8.9, <https://html.spec.whatwg.org/multipage/links.html#rel-icon>).
- `sizes` values are **raw pixels**, not CSS pixels. `sizes="any"` means the resource is a
  **scalable icon, e.g. SVG**; bitmap keywords must correspond to sizes actually in the file
  (WHATWG `sizes` attribute, <https://html.spec.whatwg.org/multipage/links.html#attr-link-sizes>).
  Therefore `sizes="any"` on the ICO (`base.html:7`) is semantically wrong, and the SVG
  (`base.html:8`) should carry `sizes="any"` (MDN `<link>` also documents `any` for
  `image/svg+xml`, <https://developer.mozilla.org/en-US/docs/Web/HTML/Reference/Elements/link>).
- There is no default `type`; user agents expect an image. Serving correct MIME types matters
  because the app sends `X-Content-Type-Options: nosniff` (`headers.py:50-52`); caniuse notes
  Chromium requires `image/svg+xml` for SVG favicons.

### 2.2 Support and fallback (snapshot 2026-12-21)

- Caniuse `link-icon-svg` ("SVG favicons"): Chrome/Edge first full support **80** (with
  served `image/svg+xml`; Chromium renders in secure static mode/SMIL start-time behavior),
  Firefox **41** (partial before 41: only first load), Safari/iOS Safari **26.0**, Samsung
  Internet **13.0**; Baseline status **low** (2025-09-15).
  <https://caniuse.com/link-icon-svg> (data fetched 2026-12-21 from the page's embedded
  `initialFeatData`).
- Consequence: **always keep ICO and PNG fallbacks.** The current set — ICO multi-frame
  (16/32/48/64, verified from the file), SVG, 32×32 PNG, and 180×180 apple-touch PNG — is
  appropriate. Ordering: declaring ICO first and SVG second currently lets modern browsers pick
  the SVG; when adding `sizes="any"` to the SVG, keep SVG before/alongside the fallbacks and
  ensure fallback links do not claim `any`. Recommended pattern:

  ```html
  <link rel="icon" href="/static/img/favicon.svg?v=1" type="image/svg+xml" sizes="any">
  <link rel="icon" href="/static/img/favicon.ico?v=1" sizes="16x16 32x32 48x48 64x64">
  <link rel="icon" href="/static/img/favicon-32.png?v=1" type="image/png" sizes="32x32">
  <link rel="apple-touch-icon" href="/static/img/apple-touch-icon.png?v=1">
  ```

  (Exact order is a hint; the important parts are valid `type`/`sizes` and a raster fallback.
  `apple-touch-icon` is non-standard and ignored by standard `rel=icon` selection; MDN notes
  iOS uses it instead of `rel=icon` for home-screen icons:
  <https://developer.mozilla.org/en-US/docs/Web/HTML/Reference/Attributes/rel>.)

### 2.3 How this repo serves icons and CSP implications

- `StaticFiles` mounts `web/static` at `/static` (`app.py:202-203`), so
  `/static/img/favicon.svg`, `/static/img/favicon.ico`, `/static/img/favicon-32.png`,
  `/static/img/apple-touch-icon.png`, and `/static/img/logo-mark.svg` are served directly.
  Additional root compatibility routes `/favicon.ico`, `/favicon.svg`, `/favicon-32.png`,
  `/apple-touch-icon.png` serve the same files with explicit media types (`app.py:205-219`) for
  tools/browsers that request conventional root paths. These are public like static; they
  bypass auth and are included in tests (`tests/web/test_foundation_auth.py:488-497`).
- Headers: CSP is `default-src 'self'; img-src 'self' data:; ...` (`headers.py:11-14`). A
  self-hosted `/static/img` favicon or `<img src="/static/img/logo-mark.svg">` satisfies
  `img-src 'self'`; no CSP change is needed. A CDN or external favicon would be blocked; an
  inline `data:image/svg+xml` favicon would technically satisfy `data:` but is harder to cache
  and version, so keep files. SVG favicons are rendered as images (scripts disabled in browsers'
  secure static mode), and the repo tests already reject `<script`/`href=` in the SVGs
  (`tests/web/test_foundation_auth.py:463-469`).
- Caching: `/static/` paths skip the `no-store` branch (`headers.py:58-59`), so StaticFiles
  sends ETag/Last-Modified validators; favicon caches are notoriously sticky, so add a version
  query (`?v=1`) or content-hashed filename and bump it on geometry/color changes. The root
  compatibility routes are **not** under `/static/`, so they receive `Cache-Control: no-store`
  from `headers.py:58-59`; if root icons should be cacheable, exempt those exact paths or
  redirect them to the static URLs.
- No inline style/script: `tests/web/test_foundation_auth.py:61-68` globally forbids `style=`,
  `<style`, `<script>`, and `onclick=` in templates. Use `<img>`/`<link>` files, not inline
  `<svg>` + `<style>` or a data-URI with inline attributes.

### 2.4 Manifest/apple-touch (optional)

- Web app manifest icons are optional. If adopted, web.dev's manifest guide expects at least
  192×192 and 512×512 PNGs for Chromium (SVG also supported, but raster fallback advised), and
  notes Chromium SVG icons can respond to `prefers-color-scheme` yet stay in their install-time
  state rather than updating live (<https://web.dev/articles/add-manifest>).
- Maskable icons need a full-bleed opaque background; the "minimum safe zone" is a central
  circle with radius equal to **40% of the icon width**, and the outer 10% edge may be cropped
  (<https://web.dev/articles/maskable-icon>; MDN manifest `icons` also documents
  `purpose: any | maskable | monochrome`, <https://developer.mozilla.org/en-US/docs/Web/Progressive_web_apps/Manifest/Reference/icons>).
  The current mark's content sits within that safe circle (waypoint farthest extent ≈34.6% of
  64px from center), but its tile is inset 4/64 and corners are transparent, so it is not a
  ready maskable asset; a manifest would need separate full-bleed 192/512 assets.
- Recommendation for this local-first app: **do not add a manifest/service worker in V0**; keep
  the 180×180 `apple-touch-icon` as a low-cost optional convenience. Make the apple-touch PNG
  opaque full-bleed ink (currently transparent corners/inset, verified with PIL) so iOS's
  rounded mask does not reveal black/transparent corners.

---

## 3. Accessibility rules for the header logo link

### 3.1 Text alternative and accessible name

- The header lockup is a single link containing the mark and the visible wordmark
  (`base.html:19-22`). Decorative image + adjacent text in the same link is the canonical pattern:
  WCAG 1.1.1 Situation A/F, Technique **H2** (combining adjacent image and text links for the
  same resource) and **H67** (null `alt=""` and no `title` on ignored images)
  (<https://www.w3.org/WAI/WCAG22/Techniques/html/H2>,
  <https://www.w3.org/WAI/WCAG22/Techniques/html/H67>). Keep `alt=""`, `width="32"`,
  `height="32"` for layout stability; the visible `remote-jobs-agent` text supplies the link
  name and stays selectable/translatable (`base.html:21`). Do not add `aria-label` to the link
  duplicating the wordmark, and do not give the `<img>` an `alt="logo"` (that would announce
  "logo remote-jobs-agent" or worse, repeat the name). The `role="img"`/`aria-labelledby` inside
  `logo-mark.svg` is inert when loaded via `<img alt="">`; it is harmless but should not be
  relied on as the page-level alternative.
- If the wordmark is ever hidden at a compact breakpoint (currently it is not — only the mark
  shrinks to 28px at ≤420px, `app.css:203-208`), the link still needs an accessible name via
  visible text or `aria-label`; otherwise the icon-only link would fail 4.1.2/1.1.1.
- Icon assets do not need alt text in the favicon `<link>`; favicons are browser chrome, not
  page content.

### 3.2 Focus target and target size

- The global `:focus-visible` rule draws a 2px `--color-focus` (#1F5C63) outline with 2px offset
  (`app.css:58-60`). Petrol on surface is **7.42:1**, comfortably above the 3:1 non-text
  contrast minimum; keep the outline un-clipped around the brand link (`overflow` not hidden).
- Current hit area: `.brand` is inline-flex with no padding (`app.css:179-190`); the 32px mark
  sets its height on desktop (`app.css:192-197`) and 28px under 420px (`:203-208`), so the link
  is 32px/28px tall. WCAG 2.5.8 Target Size (Minimum), Level AA requires **24×24 CSS px**
  (<https://www.w3.org/WAI/WCAG22/Understanding/target-size-minimum.html>), so this passes AA,
  but it is below the 40–44px touch-target recommendation in the app's design plan. Add
  `min-height: 40px` (or block padding `var(--space-1)`) to `.brand` and adjust header gap if
  needed; keep the visible mark at 32/28px. Also restore the contextual brand `href`
  (`/login` when logged out, `/` when logged in) instead of the current unconditional `/`
  (`base.html:19`), avoiding an unnecessary redirect on auth pages.
- The header is sticky (`app.css:161-167`); verify keyboard focus on the brand link is not
  obscured by the sticky header (WCAG 2.4.11) in a real browser, especially at narrow widths.

### 3.3 Contrast and dark/light tab legibility

WCAG 2.2 SC 1.4.11 Non-text Contrast requires **3:1** for parts of graphics required to
understand content and for UI component states; logos are exempted, but the WAI Understanding
document explicitly says that when a logo **acts as a UI component (a link or control)**,
authors should use a variant with sufficient contrast or provide an equivalent conforming
control (<https://www.w3.org/WAI/WCAG22/Understanding/non-text-contrast.html>, "Logos").
The landed mark meets the stronger best-practice reading:

| Pair | Contrast | Notes |
|---|---:|---|
| Mist `#EDF2F0` route on ink `#17262A` | **13.78:1** | route shape carries the mark |
| Ochre `#A76B2B` waypoint on ink | **3.55:1** | ≥3:1 non-text threshold |
| Surface `#FBFDFC` core on ochre | **4.30:1** | ≥3:1; core radius is sub-pixel at 16px |
| Ink wordmark on surface | **15.26:1** | ≥4.5:1 text |
| Petrol focus ring `#1F5C63` on surface | **7.42:1** | ≥3:1 UI component |
| Ink tile on white / light tab (`#DEE1E6`) | 15.59:1 / 11.89:1 | tile silhouette visible |
| Ink tile on dark tab (`#202124`) | **1.03:1** | silhouette disappears; route still 14.23:1 on `#202124` |

  Computed with WCAG relative-luminance formula from `tokens.css:3-14`; browser tab colors vary,
  and a dark-tab tile may also show a faint edge in some themes. Because the mist route and
  ochre waypoint are internal, the icon remains recognizable on both light and dark tabs without
  a `prefers-color-scheme` SVG variant; avoid relying on the tile edge for recognition. Shape +
  adjacent wordmark carry meaning, never color alone (WCAG 1.4.1). The app itself declares
  `color-scheme: light` (`tokens.css:2`), so this is about browser chrome, not an app dark theme.

### 3.4 Size and safe area (16px / 32px)

- `logo-mark.svg` and `favicon.svg` share a 64×64 viewBox with the tile at 4..60 (6.25% inset,
  rx 14). At 32px the 6/64 stroke is 3px, the waypoint is ~3.25px radius; at 16px the stroke is
  1.5px and the surface core radius is ~0.6px (likely sub-pixel/antialiased away). The route
  bend and ochre dot should remain legible, but **verify a 16px raster** (ICO frame) and the
  browser tab; consider a slightly thicker route or larger waypoint only if 16px breaks up.
- The 4px transparent inset gives ~1px clear margin at 16px; the docs/brand rule asks for at
  least half the corner radius as clear space (7/64 viewBox = 1.75px at 16px), which the current
  transparent border does not literally meet. For header art keep the 32px lockup; for the
  favicon, a 16px test matters more than the 64-grid rule. If a maskable manifest is ever added,
  use full-bleed art and keep the route/waypoint inside the 40%-radius safe circle.

---

## 4. Design-direction recommendations for a distinctive Dispatch Desk mark

The brief asks for a local-first job-search review desk ("ordered route profile→scan→triage→
verify&draft→track, honest flags, no auto-submit"), palette ink/mist/surface/petrol/ochre/madder,
Bricolage Grotesque / IBM Plex Sans / IBM Plex Mono, and warns against generic AI gradients/cards.

- **Keep the Waypoint concept (landed in `docs/brand.md:1-21`).** A routed path ending at a
  waypoint is specific to this product: the route encodes the real ordered workflow, and the
  terminal waypoint/decision encodes "stops at a human decision — never auto-submits." It reads
  as a dispatcher's stamp/mark rather than a generic SaaS badge; no robot, briefcase, rocket,
  checkmark, or gradient. This matches the design plan's "boldness spent only on the route"
  principle (`docs/plans/ui-flow-clarity-design-2026-12-20.md:43-56,57-70`).
- **Color budget: 2 colors minimum, 3 at most.** Ink tile + mist route is enough to read at
  16px and in monochrome; ochre waypoint is a distinctive accent (and must remain ≥3:1 on ink).
  Do not add petrol/madder to the mark (madder is reserved for destructive actions; petrol is
  the UI action/current-step color — keeping the mark to ink/mist/ochre preserves those
  semantics, `docs/plans/ui-flow-clarity-design-2026-12-20.md:18-28`). Avoid gradients,
  shadows, and extra colors; reuse `logo-mark.svg` geometry for rasters rather than redrawing.
- **Alternatives considered and not recommended:** (a) route-only line without tile — cheap but
  weak in browser tabs and against dark/light chrome; (b) flag/stamp alone — generic
  notification/checkmark association; (c) monogram "DD" — type-dependent, loses the route
  story, and duplicates the wordmark; (d) any 1-color-only mark in petrol/madder — lower
  contrast on dark tabs and collides with action/destructive semantics. The ink tile + mist
  route is robust precisely because it does not depend on a single external background.
- **Wordmark stays live HTML text, not outlined SVG.** The current `<img>` mark + HTML
  `remote-jobs-agent` text in the display face (`Bricolage Grotesque` fallback stack,
  `tokens.css:16-18`; `base.html:20-21`) preserves i18n, selection, crispness, and accessibility.
  Keep the mark at 32px in the header (28px ≤420px); avoid redrawing the wordmark as paths.
- **Honesty in brand copy.** If the mark appears on docs/landing/empty states, pair it with the
  product promise ("review-only; nothing is submitted") rather than implying automation or a
  guaranteed job. No fake "verified" checkmark or seal inside the mark.

---

## 5. Concrete file/HTML/CSS changes + acceptance criteria and tests

### 5.1 Recommended delta relative to HEAD `cce3714`

| File / location | Current (HEAD) | Recommended change |
|---|---|---|
| `web/templates/base.html:7-10` | ICO `sizes="any"`, SVG no `sizes`, PNG 32; no version | Give SVG `sizes="any"`; give ICO real sizes (`16x16 32x32 48x48 64x64`) or omit `sizes`; add `?v=1` (or hashed filenames) to all icon URLs; keep `apple-touch-icon` 180px link |
| `web/templates/base.html:19-22` | `<a class="brand" href="/">` + `<img alt="" width="32" height="32">` + wordmark | Keep `alt=""`/dimensions/wordmark; restore contextual href (`{{ '/' if account else '/login' }}`); if a compact icon-only mode is added later, provide an accessible name |
| `web/static/css/app.css:179-208` | `.brand` inline-flex, 32px mark, 28px ≤420px, no block padding | Add `min-height: 40px` (or block padding) to `.brand` so the focus/touch target is comfortable; keep visible size 32/28px; preserve focus-visible outline |
| `web/static/img/apple-touch-icon.png` | 180×180 RGBA with transparent corners/11px inset tile | Regenerate opaque full-bleed 180×180 (ink background; mark centered with clear space) for iOS rounded masking |
| `web/static/img/favicon.svg`, `favicon-32.png`, `favicon.ico` | Shared Waypoint geometry | Verify 16px ICO frame visually; if core/route breaks up, simplify 16px frame (thicker route/larger waypoint dot) while keeping SVG master geometry |
| `web/web/app.py:205-219` | Root compat routes serve images via `FileResponse` | Keep; optionally set a cache header or redirect root routes to `/static/img/...` so headers middleware's `no-store` (for non-`/static/`) doesn't defeat caching |
| `web/headers.py:11-14,58-59` | CSP `img-src 'self' data:`; `no-store` only skipped for `/static/` | No CSP change needed; if root icon routes stay, exempt `/favicon.*`/`/apple-touch-icon.png` from `no-store` or redirect; never weaken `img-src` to external origins |
| `web/static/img/logo-mark.svg`, `favicon.svg` | 64×64 viewBox; no scripts/hrefs; palette token hexes | Keep self-contained geometry/colors; do not add inline style/script or external refs (template hygiene test) |
| `docs/brand.md` | Documents Waypoint, inventory, usage | Update if ICO `sizes`/apple-touch/raster refinements land; keep contrast numbers sourced from tokens |

Concrete markup target (only `base.html` head/brand block changes; no inline style/script):

```html
<link rel="icon" href="/static/img/favicon.svg?v=1" type="image/svg+xml" sizes="any">
<link rel="icon" href="/static/img/favicon.ico?v=1" sizes="16x16 32x32 48x48 64x64">
<link rel="icon" href="/static/img/favicon-32.png?v=1" type="image/png" sizes="32x32">
<link rel="apple-touch-icon" href="/static/img/apple-touch-icon.png?v=1">

<a class="brand" href="{{ '/' if account else '/login' }}">
  <img class="brand-mark" src="/static/img/logo-mark.svg" alt="" width="32" height="32">
  <span class="brand-word">{{ t('app.name') }}</span>
</a>
```

CSS delta (tailwind-free, tokens only):

```css
.brand {
  min-height: 40px; /* focus/touch target; visual mark stays 32px / 28px */
}
```

### 5.2 Acceptance criteria

1. **Every page** built from `base.html` (including `/setup` and `/login`) declares SVG + ICO +
   PNG + apple-touch icons with correct `type`/`sizes` and valid versioned URLs; no external
   icon/CDN; no inline style/script (`tests/web/test_foundation_auth.py:61-68`).
2. **Serving:** `/static/img/{favicon.svg,favicon.ico,favicon-32.png,apple-touch-icon.png,logo-mark.svg}`
   and root compat `/favicon.{ico,svg}`, `/favicon-32.png`, `/apple-touch-icon.png` return 200
   with exact MIME (`image/svg+xml`, `image/x-icon`, `image/png`) under `nosniff`; CSP remains
   `default-src 'self'; img-src 'self' data:` and includes no new origins.
3. **Accessibility:** header link accessible name is exactly the visible app name, once; the
   mark is ignored by AT (`alt=""`, no duplicate `aria-label`); focus-visible ring visible and
   not obscured; hit area ≥24×24 CSS px (target 40px+); wordmark contrast ≥4.5:1 and mark
   non-text contrast ≥3:1 on surface; no meaning conveyed by color alone; verified manually in a
   browser at 320px/1440px with keyboard and light/dark tab chrome.
4. **Visual:** mark reads at 16px/32px in browser tabs; tab visible in light and dark browser
   chrome (route/waypoint contrast, not just tile edge); apple-touch is opaque 180×180; mark
   geometry/colors identical between `logo-mark.svg` and `favicon.svg`; no gradients/shadows,
   no non-token colors.
5. **Asset integrity:** SVG parses as XML, has `viewBox="0 0 64 64"`, contains no `<script` or
   `href=`, palette matches token hexes; ICO magic `\x00\x00\x01\x00` and multiple frames
   (16/32/48/64); PNG signatures and dimensions 32×32 / 180×180; `uv run pytest` and
   `uv run ruff check .` pass.
6. **Optional manifest (only if added):** 192×192 and 512×512 icons (plus maskable with opaque
   full-bleed and content within 40%-radius safe circle); `manifest.webmanifest` linked via
   `<link rel="manifest">`; no service worker/network caching that violates local-first/no-PII
   rules.

### 5.3 Tests to add / update

- Extend `tests/web/test_foundation_auth.py::test_brand_logo_assets_favicon_and_header_lockup`
  (currently lines 443-497) to assert:
  - `<link rel="icon" ... type="image/svg+xml" sizes="any">`;
  - ICO link has real sizes (or no `sizes="any"`);
  - versioned URLs (if adopted) match the served file path (query ignored by StaticFiles);
  - `/favicon.*` root routes return 200 with `X-Content-Type-Options: nosniff` and correct
    content-type, and CSP contains `img-src 'self' data:`;
  - `apple-touch-icon.png` is 180×180 with no transparent corner alpha (if regenerated opaque);
  - `logo-mark.svg` has no `<script>`/`href=` and exact `viewBox`/token colors (already
    present);
  - base.html includes the `alt=""` mark + `brand-word` text inside the same `<a>` and no
    `aria-label` duplicating the name.
- Keep `test_templates_have_no_inline_style_or_script` (lines 61-68) passing; no inline SVG
  `<style>`/`style=` additions.
- Manual/opt-in browser check (not default network test): load `/setup` and `/` in Chromium/
  Firefox/Safari with light and dark browser themes at 16px/32px; verify tab icon, focus ring,
  no console/CSP errors, and apple-touch preview (opaque corners). Record evidence with
  `file:line`/screenshot; do not claim zero-risk from static checks alone.
- Commands verified during this research (offline, no code changed): `uv run pytest
  tests/web/test_foundation_auth.py -q` → 14 passed; `uv run ruff check .` → all checks passed.

---

## 6. Primary sources (fetched/read-only 2026-12-21)

**External primary/guidance:**
- WHATWG HTML Living Standard — `rel="icon"` link type and `sizes` attribute:
  <https://html.spec.whatwg.org/multipage/links.html#rel-icon> and
  <https://html.spec.whatwg.org/multipage/links.html#attr-link-sizes>
- MDN `<link>` element reference (icon links, `sizes="any"`, `apple-touch-icon` note):
  <https://developer.mozilla.org/en-US/docs/Web/HTML/Reference/Elements/link> and
  <https://developer.mozilla.org/en-US/docs/Web/HTML/Reference/Attributes/rel>
- caniuse "SVG favicons" support notes (Chrome 80+, Firefox 41+, Safari 26+, baseline low,
  MIME requirement, secure static mode): <https://caniuse.com/link-icon-svg>
- web.dev "Add a web app manifest" (192/512 icons, maskable, SVG + `prefers-color-scheme`
  caveat): <https://web.dev/articles/add-manifest>
- web.dev "Adaptive icon support in PWAs with maskable icons" (40% radius safe zone, 10% crop):
  <https://web.dev/articles/maskable-icon>
- MDN Web app manifest `icons` member (`sizes`, `purpose`: any/maskable/monochrome):
  <https://developer.mozilla.org/en-US/docs/Web/Progressive_web_apps/Manifest/Reference/icons>
- W3C WAI WCAG 2.2 Understanding SC 1.4.11 Non-text Contrast (3:1; logo/UI-component note):
  <https://www.w3.org/WAI/WCAG22/Understanding/non-text-contrast.html>
- W3C WAI WCAG 2.2 Understanding SC 1.1.1 Non-text Content:
  <https://www.w3.org/WAI/WCAG22/Understanding/non-text-content.html>
- W3C WAI Techniques H2 (combining adjacent image and text links) and H67 (null alt text):
  <https://www.w3.org/WAI/WCAG22/Techniques/html/H2>,
  <https://www.w3.org/WAI/WCAG22/Techniques/html/H67>
- W3C WAI WCAG 2.2 Understanding SC 2.5.8 Target Size (Minimum), Level AA (24×24 CSS px):
  <https://www.w3.org/WAI/WCAG22/Understanding/target-size-minimum.html>

**Repo (HEAD `cce3714`, 2026-12-21):**
- `src/remote_jobs_agent/web/templates/base.html:7-10` (favicon links), `:19-22` (header
  lockup), `:16` (skip link); `tests/web/test_foundation_auth.py:443-497`
  (`test_brand_logo_assets_favicon_and_header_lockup`), `:61-68` (inline style/script ban),
  `:25-40` (headers/static smoke).
- `src/remote_jobs_agent/web/app.py:56-57` (`IMAGE_DIR`), `:202-203` (`/static` mount),
  `:205-219` (root favicon compatibility routes).
- `src/remote_jobs_agent/web/headers.py:11-14` (CSP `img-src 'self' data:`), `:50-59`
  (`X-Content-Type-Options`, `Cache-Control` no-store exception for `/static/`).
- `src/remote_jobs_agent/web/static/css/tokens.css:2-18` (color scheme, token palette, font
  stacks); `web/static/css/app.css:58-60` (`:focus-visible`), `:161-208` (site header, brand
  lockup, 28px mobile mark).
- `src/remote_jobs_agent/web/static/img/{logo-mark.svg,favicon.svg,favicon.ico,favicon-32.png,apple-touch-icon.png}`
  (SVG geometry/colors; PNG/ICO dimensions and alpha verified with PIL on 2026-12-21).
- `docs/brand.md:1-70` (Waypoint concept, contrast claims, asset inventory, wiring, usage);
  `docs/plans/ui-flow-clarity-design-2026-12-20.md:18-28` (tokens/type), `:57-70` (principles);
  `docs/architecture.md:43-50` (web static/img seam).
- History during research: `00159be` review flow rail; `40b437f` Waypoint assets/wiring;
  `cce3714` brand documentation.
