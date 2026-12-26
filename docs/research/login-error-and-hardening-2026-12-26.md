# Login error feedback and remaining feasible hardening — remote-jobs-agent (snapshot 2026-12-26)

> **Historical snapshot (2026-12-26).** This file records research evidence at
> HEAD `d8ea53e`, not a current contract. Current guides: [docs index](../README.md),
> [architecture](../architecture.md), [user-flow](../user-flow.md),
> [operations](../operations.md), [README](../../README.md); counts/labels/code may have
> changed since this snapshot.

**Question:** (1) What is the best-practice UX for login authentication error feedback in
a small local-first app — compact inline alert vs a large GOV.UK-style error summary —
covering sizing/placement/typography/contrast, focus/announcement, generic credentials
wording, and avoiding oversized/empty error boxes, and how should we interpret the user
complaint **“error terlalu besar”** (“the error is too big”)? (2) What evidence-backed
implementation guidance and concrete acceptance criteria close the remaining feasible
hardening: streaming 6 MiB request-body ceiling, DB-backed re-auth failure throttles plus
dummy Argon2 verification for unknown emails, delete filesystem/vault atomicity and orphan
cleanup, stale `running` scan recovery + scan concurrency lock + thread-safe
`RateLimiter`, LLM per-run budgets for plan/draft, optional systemd
`EnvironmentFile=-` semantics, smoke temp cleanup, and CI Node24/full-SHA pinning?

**Snapshot:** Repo `remote-jobs-agent`, HEAD
`d8ea53ebb82b6c4505ca2f94b263effa87d93638` (`d8ea53e`, 2026-12-26). While this note was
being written, another worker was concurrently landing the V1.4 implementation in this
working tree/`main` (commits including `18f0384`, `36d1434`, `acc45c4`, plus uncommitted
edits and an untracked `spec/SPEC-readiness-hardening-v1.4.md`). **All `file:line`
citations below refer to `d8ea53e`**, read with `git show d8ea53e:<path>`, not to those
in-progress line numbers. I edited no code/secrets/data, committed nothing, and wrote only
this note. Host-private paths/IPs, env values, credentials, and user data are omitted.
The code delta from the prior review's `2c4fd2b` to `d8ea53e` is docs-only
(`docs/README.md`, `docs/architecture.md`, `docs/operations.md`,
`docs/research/remaining-work-review-2026-12-26.md`); the prior verified baseline was
`ruff` clean and `218 passed, 2 skipped` offline.

**Method / limits:** Read `AGENTS.md`, `README.md`, `docs/README.md`,
`docs/CONTEXT.md`, `docs/architecture.md`, `docs/operations.md`, `docs/user-flow.md`,
`docs/live-smoke.md`, `scripts/live_transport_smoke.py`, `.github/workflows/ci.yml`,
`.gitignore`, `pyproject.toml`, `uv.lock`, the relevant `spec/SPEC-*.md`, prior notes
[`remaining-work-review-2026-12-26.md`](remaining-work-review-2026-12-26.md) and
[`ui-polish-validation-i18n-2026-12-24.md`](ui-polish-validation-i18n-2026-12-24.md),
the login/CSS/JS/i18n templates and routes, auth/services/storage/vault/LLM/scan/rate-limit
code, migrations, and relevant tests. Fetched primary sources on 2026-12-26 UTC (listed in
§4): GOV.UK Design System error summary/error message/validation/passwords/colour; W3C WAI
WCAG 2.2 Understanding 3.3.1, 3.3.2, 3.3.3, 4.1.3, 1.4.3, 2.4.7; OWASP Authentication
and Password Storage cheat sheets; Starlette requests docs and
`RequestBodyLimitMiddleware` source; FastAPI request-body-limits docs and the installed
`fastapi 0.168.3`/`starlette 1.11.2` source; systemd.exec `EnvironmentFile=`; SQLite
foreign-key/transaction docs; Python `tempfile`/`shutil`/`threading` docs; GitHub Actions
hardening docs and Node20 deprecation changelog plus `action.yml` manifests.

**Not done here:** no fresh test/ruff run against `d8ea53e` (working tree had concurrent
edits; delta from the previously verified `2c4fd2b` is docs-only), no browser/Playwright/
axe run, no screen reader or human usability session, no native Indonesian review, no host
unit/env inspection, no live network/LLM/SMTP/webhook call, no penetration test. The
complaint “error terlalu besar” was provided as text only, with no screenshot or measured
dimensions; the size reasoning below is static CSS arithmetic plus primary-source guidance,
not a claim of measured runtime pixels. External guidance is informative, not a compliance
certificate or zero-risk claim. No application-submission scope is added.

---

## 1. Verdict in brief

- **Login complaint (“error terlalu besar”) is explained by HEAD markup/CSS.** At
  `d8ea53e`, the generic credential failure renders a full-panel-width `.danger-box` with a
  **20 px display-font title** (`Could not sign in`) above a **13 px body** (`Email or
  password is incorrect.`), inside a 560 px `narrow-sm` panel that is not centered/hardened
  for auth. Static arithmetic gives roughly 75 px box height plus 16 px bottom margin
  (about 90 px total) before the form, and near-full content width on mobile. It is not a
  contrast problem: all current error colors exceed WCAG AA (9.83:1 title, 15.26:1 body,
  7.18:1 border). It is a **visual-weight/duplication/placement problem**.
- **Recommendation:** use a **compact inline alert** for authentication outcomes (`401`
  invalid credentials, `429` throttled): centered auth panel (max-width ~460 px), compact
  alert immediately below the page heading and above the form, 16 px title + 13–14 px body,
  8×12 px padding, 3 px left border, one concise title/body pair, `role="alert"`, aria
  wiring on both credential fields, and focus that does not falsely blame only the email
  field. Keep the **GOV.UK-style linked error summary + inline field errors only for actual
  field-validation errors** (malformed email, password mismatch), not for generic
  credential failure. GOV.UK explicitly frames the error summary as a *validation-error*
  pattern; OWASP requires generic authentication responses; GOV.UK Passwords says not to
  reveal whether username or password was wrong.
- **Hardening:** all eight requested items are open at `d8ea53e` with concrete file:line
  gaps and feasible, dependency-free/`uv`-locked implementations. Highest-value/quickest:
  enable FastAPI's built-in `max_body_size` (already available in pinned FastAPI 0.168.3)
  plus header/fixture tests; add action-scoped `auth_throttles` rows + dummy Argon2 verify;
  put `account_keys`/`account_secrets` deletion in the same DB transaction as account
  deletion and stop swallowing `rmtree` errors; wrap scan runs in terminal-state handling
  plus a DB scan lease; enforce LLM budgets before provider calls; fix `EnvironmentFile=-`,
  smoke `TemporaryDirectory`, and Node24 full-SHA CI pins. Each section below ends with
  concrete acceptance criteria.

---

## 2. Part 1 — Login authentication error feedback

### 2.1 What HEAD `d8ea53e` actually renders

- **Markup:** `src/remote_jobs_agent/web/templates/auth/login.html:5-20` puts the error
  inside `<section class="panel narrow-sm">`. For `error_items` (validation errors) it
  includes `partials/error_summary.html:1-16`; otherwise for `errors` (401/429 and some
  action errors) it renders a `div.danger-box[role="alert"]` containing
  `<div id="login-error">`, a `<p class="alert-title">` (line 12), and a single
  `<p class="alert-body">` (line 14) or list (line 16). The form starts at line 21 with
  `novalidate`; both inputs are `required` (lines 26, 31), `autocomplete` is correct
  (`username` / `current-password`), email value is preserved (line 26), and password is
  never repopulated (lines 30-31).
- **Routes:** `src/remote_jobs_agent/web/auth_routes.py:334-394` renders:
  - `AuthenticationError` (line 365-376): `errors=["auth.login.invalid"]`,
    `error_title="auth.login.failed_title"`, HTTP 401. EN catalog:
    `auth.login.failed_title = "Could not sign in"`, `auth.login.invalid = "Email or
    password is incorrect."`; ID: `"Tidak bisa masuk"` / `"Email atau kata sandi salah."`
    (`web/i18n/en.json:99,830`, `id.json:99,830`).
  - `RateLimitError` (lines 350-364): `errors=["auth.login.throttled"]`,
    `error_title="auth.login.throttled_title"`, HTTP 429 + `Retry-After` header; EN
    `"Too many attempts — try again later."`, ID `"Terlalu banyak percobaan — coba lagi
    nanti."` (`en.json:362,831`, `id.json:362,831`).
  - `ValidationError` (lines 377-394): passes `_auth_error_payload(...)`
    (`auth_routes.py:163-190`), producing `error_items`, `field_errors`, `focus_field`; this
    path does use the shared linked summary and inline `field_error` messages
    (`login.html:27,32`), as asserted by
    `tests/web/test_ui_polish.py:526-550`.
- **Shared summary:** `src/remote_jobs_agent/web/templates/partials/error_summary.html:1-16`
  renders `div.danger-box[role="alert"][id="errors-..."]` with a 20 px `.alert-title`
  (`errors.check_title = "Please check the form"` / `"Periksa kembali isian Anda"`), then a
  linked `<ul class="error-summary-list">` to `#<field>`. It has no `tabindex="-1"` or
  focus hook; JS focuses the first `[data-focus-error]` (`web/static/js/app.js:77-82,168`),
  not the summary. That matches the current README contract for validation
  (`README.md:257-263`) but differs from GOV.UK's validation guidance (focus summary), a
  trade-off discussed below.
- **CSS sizes at `d8ea53e`:**
  - Tokens: `--text-sm: 13px`, `--text-base: 16px`, `--text-lg: 20px`, `--space-2: 8px`,
    `--space-3: 12px`, `--space-4: 16px` (`web/static/css/tokens.css:20-39`);
    `--color-surface: #FBFDFC`, `--color-ink: #17262A`, `--color-madder: #8E3B46`,
    `--color-madder-dark: #6E2D36`, `--color-focus: #1F5C63` (`tokens.css:3-14`).
  - Layout: `main` has 24 px/16 px padding (`app.css:316-320`; mobile 16 px/12 px at
    `:1271-1273`); `.panel` has 16 px padding (`:352-357`); `.narrow-sm` is max-width
    560 px (`:368-370`); `.narrow` is 640 px (`:364-366`) used by setup/invite.
  - Alert: `.danger-box` has 12×16 px padding, 4 px left border + 1 px other borders,
    16 px bottom margin (`app.css:388-414`); `.alert-title` is 20 px/1.25, 600,
    Bricolage display font, 4 px bottom margin (`:440-447,460-462`); `.alert-body` is
    13 px/1.5 (`:449-453`). Thus a two-line credential alert is roughly:
    padding 16 px top/bottom + title 25 px + 4 px gap + body 19.5 px + borders ≈ **75 px**
    tall, plus 16 px margin ≈ **91 px**, spanning up to 528 px inside the panel (and
    almost the full content width at a 390 px viewport). The validation-summary branch
    with one 16 px list item is similar or taller.
- **Contrast (computed from tokens):** title `#6E2D36` on `#FBFDFC` = **9.83:1**; body
  `#17262A` on `#FBFDFC` = **15.26:1**; error border `#8E3B46` on surface = **7.18:1**;
  focus outline `#1F5C63` on surface = **7.42:1**. All pass WCAG 2.2 SC 1.4.3 AA
  (4.5:1 normal text / 3:1 large text) and non-text 3:1; the focus ring is 2 px with 2 px
  offset (`app.css:58-61`). **Do not change the palette to chase the complaint.**
- **Focus/announcement at HEAD:** the outer `danger-box` has `role="alert"`; both inputs
  get `aria-invalid="true"` and `aria-describedby="login-error"` in the generic-error
  branch (`login.html:26,31`), pointing at the wrapper around title + body. But only
  **email** gets `data-focus-error` (`login.html:26`), and `app.js:77-82,168` focuses it
  on load. For a generic credential error this suggests email is the problem even though
  the message intentionally does not say which credential failed. Also, `role="alert"`
  on content present at initial page load is not uniformly announced by all screen
  readers; focusing the alert or another intentional target is more robust.

### 2.2 Primary-source comparison

| Pattern / source | What the primary source says | Fit for this app's login |
|---|---|---|
| **Compact inline alert** (current `.danger-box` concept, homes at top of form) | WCAG 2.2 SC 3.3.1 explicitly does **not** mandate placement or a summary: errors can be listed at the start/before a form, inline next to fields, or in an alert/dialog; the requirement is that the error is identified and described **in text** ([Understanding 3.3.1](https://www.w3.org/WAI/WCAG22/Understanding/error-identification.html)). SC 3.3.2 warns too much information/instruction can be as harmful as too little ([3.3.2](https://www.w3.org/WAI/WCAG22/Understanding/labels-or-instructions.html)). SC 3.3.3 requires suggestions when known unless security is jeopardised ([3.3.3](https://www.w3.org/WAI/WCAG22/Understanding/error-suggestion.html)). SC 4.1.3 wants status messages programmatically determinable without focus ([4.1.3](https://www.w3.org/WAI/WCAG22/Understanding/status-messages.html)). | **Best fit for 401 invalid credentials and 429 throttled.** There is one generic outcome, no field-specific correction, and OWASP forbids revealing which credential failed. Keep it text-based, concise, and `role="alert"`-announced. |
| **GOV.UK error summary** | “Use this component at the top of a page to summarise any errors a user has made.” “Always show an error summary when there is a validation error, even if there’s only one.” Must move keyboard focus to it, include heading “There is a problem”, link each error to its answer, and use the same wording as the inline message; place at top of main container above `<h1>` ([Error summary](https://design-system.service.gov.uk/components/error-summary/)). HTML uses `role="alert"` inside `govuk-error-summary`. | **Best fit for field-validation errors** (malformed email, mismatched passwords), where each message maps to an answer and can be repeated inline. It is intentionally prominent/large; using its full form for a generic credentials failure is the wrong semantic tool and drives the “terlalu besar” feeling. |
| **GOV.UK error message** | “Show an error message next to the field and in the Error summary component when there is a validation error.” Do not use error messages for ineligibility/permission; do not clear form fields; hidden `Error:` prefix; clear, concise, specific, consistent wording ([Error message](https://design-system.service.gov.uk/components/error-message/)). | Inline field messages are for the validation branch; **do not** put a field-level error under email or password for a generic authentication failure (that would falsely identify which credential is wrong and violate OWASP generic-response guidance). |
| **GOV.UK validation pattern** | Preserve non-secret answers; add `Error: ` to page `<title>`; show error summary at top and move keyboard focus to it; show errors next to fields; turn off HTML5 bubbles with `novalidate` ([Validation](https://design-system.service.gov.uk/patterns/validation/)). | Current templates already use `novalidate`, preserve email, and keep password blank; the validation branch already uses linked summary + field errors. The focus target differs from GOV.UK (repo currently focuses first invalid field); keep consistent and document, or move focus to summary if adopting GOV.UK strictly. |
| **GOV.UK Passwords pattern** | “If a user enters their account details incorrectly, do not reveal whether they got the username or password wrong.” “Do not keep any entered password inputs from an incorrect login attempt.” “Give users between 5 and 10 attempts to enter their password correctly before you lock their account or do any further security checks.” ([Passwords](https://design-system.service.gov.uk/patterns/passwords/)). | Confirms current generic message and non-repopulation are right; current 5-failure/15-minute throttle is within 5–10 attempts. Keep wording generic and do not echo password. |
| **OWASP Authentication Cheat Sheet** | “An application should respond (both HTTP and HTML) in a generic manner” regardless of wrong user/password, nonexistent account, locked, or disabled; avoid response-time discrepancy (no quick-exit path; second pseudo-code performs the same work and returns approximately the same timing); login throttling/lockout; require re-authentication for sensitive features; password change verifies current password ([Authentication Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Authentication_Cheat_Sheet.html)). | Keep one generic message for unknown email / disabled account / wrong password; add dummy Argon2 verify (§3.2). Throttle message must not reveal account existence (current keyed throttle applies to unknown emails too, good). Generic message may add a neutral suggestion (“check both and try again”) without revealing which field failed. |
| **WCAG 2.2 SC 3.3.1 / 3.3.2 / 3.3.3 / 4.1.3** | 3.3.1: error identified + described in text; no fixed display method. 3.3.2: labels/instructions present without clutter. 3.3.3: suggest correction where known, unless security jeopardised. 4.1.3: status messages programmatically determinable so AT can present them without needing focus; changing context is out of scope but announcements/roles still help. | Compact text alert satisfies 3.3.1; labels + autocomplete satisfy 3.3.2; a short neutral “check email and password and try again” satisfies 3.3.3 without leaking which field; `role="alert"` + persistent DOM + focus management supports 4.1.3. |
| **WCAG 2.2 SC 1.4.3 / 2.4.7** | Text contrast ≥ 4.5:1 normal / 3:1 large; keyboard focus indicator visible ([1.4.3](https://www.w3.org/WAI/WCAG22/Understanding/contrast-minimum.html), [2.4.7](https://www.w3.org/WAI/WCAG22/Understanding/focus-visible.html)). | Current error palette passes comfortably; preserve tokens and visible focus ring. |

**Why this explains “error terlalu besar”:** the current login 401 path has a 20 px
display heading for a single generic sentence, two lines of text/padding, a 4 px
left border, full panel width, and another 16 px margin before the form. This is the visual
weight of an action-level summary card, not a lightweight inline auth message. The fix is
not to delete the error or shrink text to illegibility; it is to reduce hierarchy/weight
(compact padding, 16 px title, tighter gap/margin), center/limit the auth panel, stop
using the big validation-summary treatment for a generic credential outcome, and preserve
contrast/aria/localization.

### 2.3 Recommended login error UX + concrete acceptance criteria

**Recommended behavior**

1. **Centered auth card:** apply a shared `.auth-panel` to login/setup/invite: max-width
   ~460 px, `margin-inline: auto`, padding 24 px desktop / 16 px at ≤640 px; heading 26 px
   (`--text-xl`) so the card is balanced and the alert does not span a 560/640 px column.
   Scope any compact alert styling to `.auth-panel` so other form summaries are not
   unintentionally shrunk.
2. **Two-tier errors:**
   - **401 invalid credentials / 429 throttled (authentication outcome):** compact inline
     alert directly under the `<h1>` and above the form, no field-level error, no GOV.UK
     summary list. Keep title + body (existing test contract) but compact: padding
     `8px 12px`, bottom margin 12 px, left border 3 px, title 16 px/1.25/600 with 2 px
     bottom gap (display font is fine, but body ≥13 px, preferably 14–16 px if tokens
     allow), no oversized `20 px` heading. Keep `role="alert"`, id `login-error`, both
     inputs `aria-invalid="true"` + `aria-describedby="login-error"`, and preserve email
     only (never password). EN/ID copy stays generic:
     `Email or password is incorrect.` / `Email atau kata sandi salah.`
     (optionally append a neutral suggestion: `Check both and try again.` /
     `Periksa keduanya lalu coba lagi.` — satisfies 3.3.3 without field attribution).
   - **400 field validation (bad email format/password mismatch):** keep the shared
     GOV.UK-style linked summary + inline `field_error` + `aria-invalid`/
     `aria-describedby="error-<field>"` (`form_macros.html`), same wording in summary and
     field, summary link to `#<field>`. On auth pages it can use the same compact spacing
     as the panel, but keep list links/semantics and do not replace it with the credential
     alert.
3. **Focus/announcement:** keep `role="alert"` (it is a real error, not a passive status).
   For generic credential failure, **remove the email-only `data-focus-error`**; either
   focus the compact alert container (`tabindex="-1"`, mirroring GOV.UK's move-focus-to-
   summary rule) or leave focus neutral/on password, never implying email is the culprit.
   If focusing a container, ensure it is reachable/keyboard-visible and doesn't scroll the
   form out of view; retain `aria-describedby` on both fields. For validation errors,
   preserve the existing linked-summary/first-invalid-field behavior (or deliberately move
   focus to the summary per GOV.UK and update README/user-flow/tests together).
4. **Avoid oversized/empty boxes:** render the alert only when there is at least one
   non-empty localized message (`{% if errors %}` guard already prevents empty boxes);
   render a list only when multiple errors; never emit empty `<li>`, `href="#"` for
   missing field ids, or an empty alert on GET `/login`; do not stack both summary and
   generic alert; do not duplicate the same sentence in title and body. Keep the alert
   above the fold on 390 px and at 200% zoom, and preserve contrast tokens
   (title 9.83:1, body 15.26:1, border 7.18:1, focus 7.42:1 on surface).

**Acceptance criteria**

- [ ] Login/setup/invite auth panels are centered and constrained (max-width ~460 px),
      with no horizontal overflow at 390 px and at 200% zoom.
- [ ] Generic invalid-credentials (401) and throttled (429) responses render exactly one
      compact `role="alert"` alert (title + body, localized EN/ID), with compact spacing
      (≤ ~65–70 px box height for one-line message at default zoom) and no large
      validation-summary list; `errors=[]` renders no alert.
- [ ] Both credential inputs keep `aria-invalid="true"` and `aria-describedby` pointing at
      the alert; email value is preserved; password is never repopulated; `Retry-After` is
      still sent on 429.
- [ ] Generic credential failure does **not** focus email as the sole invalid field;
      focus target is the alert or password/neutral, and keyboard focus stays visible.
- [ ] Login field-validation errors still render the linked summary (`href="#email"`),
      inline `id="error-email"`, matching wording, `aria-invalid`/`aria-describedby`; no
      empty box, no broken links; existing tests
      (`tests/web/test_foundation_auth.py:715-736`,
      `tests/web/test_ui_polish.py:526-550`) remain meaningful and are extended for the
      compact/aria/focus behavior.
- [ ] Contrast tokens unchanged/passing WCAG 1.4.3; browser/axe desktop 1440×960 and mobile
      390×844 re-run with 0 violations; screen-reader announcement/focus remains a manual
      UAT check.

---

## 3. Part 2 — Evidence-backed hardening guidance

### 3.1 Streaming request-body ceiling (chunked bypass)

**Gap at `d8ea53e`**

- `src/remote_jobs_agent/web/headers.py:16` declares `MAX_BODY_BYTES = 6 * 1024 * 1024`,
  but `SecurityHeadersMiddleware.dispatch` only reads the `Content-Length` header
  (`headers.py:36-54`), and returns 413 early at `:40-52` before the security headers at
  `:57-75` are added. Missing or malformed `Content-Length` (e.g. `except ValueError:
  pass` at `:53-54`) or a chunked body with no header bypasses the ceiling entirely.
- Multipart parsing runs before route-level caps such as
  `await resume.read(MAX_RESUME_BYTES + 1)` (`web/profile_routes.py:883-885`) and
  `await criteria_file.read(64 * 1024 + 1)` (`web/profile_routes.py:668-670`).
  Middleware is registered at `web/app.py:210-215`; README claims a 6 MiB body ceiling
  (`README.md:433-437`), spec `spec/SPEC-foundation.md:140`.
- No chunked / missing-`Content-Length` / lying-`Content-Length` tests exist at `d8ea53e`.
- **Primary evidence:** Starlette docs state file uploads are spooled and *not* limited by
  `max_part_size`, and that to “limit the complete request body, including uploaded files
  and multipart encoding overhead, configure `max_body_size` on the application, router,
  mount, or route, or use `RequestBodyLimitMiddleware`.” `request.stream()` yields chunks
  without storing the body, but consumes the stream so subsequent `.body()`/`.form()`/
  `.json()` raise — do **not** read the stream in `BaseHTTPMiddleware.dispatch`.
- **Already in pinned deps:** `uv.lock:275-286` pins `fastapi 0.168.3`, and
  `uv.lock:743-745` pins `starlette 1.11.2`. FastAPI 0.168.3 supports
  `FastAPI(max_body_size=...)` (and per-router/path-operation limits), built on
  `starlette.middleware.body_limit.RequestBodyLimitMiddleware`. FastAPI's docs explicitly
  say it “counts the bytes it reads, even if the client sends the body in chunks without a
  Content-Length header” and returns HTTP 413 when the limit is exceeded; it counts whole
  multipart overhead as well as files ([FastAPI Request Body Limits](https://fastapi.tiangolo.com/advanced/request-body-limits/)).
- **Ordering nuance:** FastAPI builds middleware in this order:
  `ServerErrorMiddleware` → `AppBodyLimitMiddleware(max_body_size=...)` →
  `user_middleware` → `ExceptionMiddleware` (`fastapi/applications.py:1072-1078`), so
  FastAPI's built-in 413 sits **outside** `SecurityHeadersMiddleware` and would not carry
  CSP/nosniff/etc. The current early `Content-Length` 413 in `headers.py:40-52` has the
  same missing-header problem. A tiny outermost ASGI header wrapper (or custom pure-ASGI
  limit middleware placed so its response passes through security headers) is needed if
  the contract requires security headers on 413.

**Implementation guidance**

1. Easiest robust enforcement: pass `max_body_size=MAX_BODY_BYTES` to `FastAPI(...)` in
   `web/app.py:201-208` (keep existing per-route caps: CV 5 MiB, criteria 64 KiB; do not
   set a smaller app default than those or leave route-specific limits intact), and remove/
   narrow the Content-Length-only early return to avoid inconsistent response bodies.
   Alternatively implement a pure-ASGI middleware wrapping `receive` to count actual
   `http.request` body bytes before the app/multipart parser; never read/consume the body
   with `await request.body()` or `request.stream()` inside `BaseHTTPMiddleware`.
2. Keep a safe fast-path for a valid `Content-Length > MAX_BODY_BYTES`; ignore
   missing/malformed/negative headers (let stream counting handle them), and count actual
   bytes so a lying smaller `Content-Length` with chunked delivery still gets 413. Count
   multipart/file bytes and stop reading once over the ceiling.
3. Make 413 responses consistent with the existing API/HTML contract: JSON
   `{"error":{"code":"payload_too_large","message":"Request too large"}}` for `/api` or
   JSON `Accept`, plain text otherwise (or localized HTML if desired), with security
   headers on every response including 413. Verify middleware order and that a 413 is sent
   even if the route reads a file/stream incrementally (FastAPI notes path-operation reads
   can start before total size is known; finish reading before publishing).
4. Add tests: chunked/`Transfer-Encoding: chunked` POST with no `Content-Length` >6 MiB →
   413 before multipart parsing; lies-small `Content-Length` + big stream → 413; malformed/
   negative header → no 500 and stream ceiling still applies; exactly 6 MiB boundary
   accepted by middleware (route may apply its own caps); multipart >6 MiB rejected before
   route read; CV upload ≤5 MiB still works; CV >5 MiB yields the route's normal cap;
   `/api`/JSON Accept gets JSON + security headers; normal HTML gets plain/expected body +
   security headers.

**Acceptance criteria**

- [ ] A request whose actual body bytes exceed 6 MiB gets 413 regardless of
      `Content-Length` presence, absence, negative/malformed value, or chunked delivery,
      and the limit is enforced before multipart/route body parsing/materialization.
- [ ] Requests ≤6 MiB continue normally; existing CV 5 MiB and criteria 64 KiB limits
      remain enforced; no new runtime dependency (use pinned FastAPI/Starlette or stdlib).
- [ ] 413 responses match the HTML/JSON contract and include the security headers;
      regression tests cover chunked, lying-Content-Length, boundary, multipart, and
      route-cap cases; `uv run pytest` and `ruff check .` pass.

---

### 3.2 DB-backed re-auth failure throttles + dummy Argon2 verification

**Gap at `d8ea53e`**

- Login throttling is DB-backed but only keyed by `(email, client_host_hash)`
  (`auth/throttles.py:11-82`, constants 5 failures / 15 min / 15 min lock; key builder
  `:20-24`). It has no account+action dimension, and OWASP notes failed-login counters
  should be associated with the account rather than only the source IP (current login key
  also includes client host). `AccountService.authenticate` checks throttle then queries
  email (`services/accounts.py:183-213`); **unknown or disabled emails skip Argon2
  entirely** and raise immediately (`:202-204`), while existing accounts call
  `passwords.verify_password` (`:205-209`). That is a timing/enumeration side channel; even
  the spec calls dummy verify optional (`spec/SPEC-identity.md:129-130`).
- Re-auth paths call `verify_account_password` directly with no failure throttle or
  failure audit:
  - export: `web/privacy_routes.py:150-183` (`:159` verify; only success path has an
    in-memory 10-second cooldown in `services/privacy.py:481,490-496`);
  - delete account: `web/privacy_routes.py:186-220` (`:196` verify; typed confirm check at
    `:204`; no failure throttle/audit);
  - password change: `services/accounts.py:390-409` (`:398` verify) via
    `web/auth_routes.py:553-587` (`:567` service call; only `ValidationError` 400, no 429/
    `Retry-After`).
  - in-memory delivery test cooldown is similarly per-process (`services/delivery.py:280,712-717`).
- `spec/SPEC-identity.md:129-130` describes throttle only for login and dummy verify as
  optional; privacy spec requires re-auth but no retry limit
  (`spec/SPEC-privacy-data.md:235-236`). Failed re-auth attempts are unlimited and not
  logged as security events.
- `auth_throttles` schema already has `key_hash PK, email_hash, failures,
  window_started_at, locked_until` (`storage/migrations/002_identity.sql:48-55`), and
  account deletion deletes by `email_hash` (`services/privacy.py:771-775`); retention
  prunes old throttle rows (`privacy.py:858-862`). No schema change is required to encode
  action/account-scoped keys.
- Password hasher config matches OWASP Password Storage minimum Argon2id guidance (19 MiB
  memory, time_cost 2, parallelism 1): `auth/passwords.py:10-16` vs OWASP Password Storage
  Cheat Sheet. OWASP also recommends bounded input length to avoid long-password DoS;
  `verify_password` itself does not cap input length (`passwords.py:35-41`).

**Primary-source evidence**

- OWASP Authentication Cheat Sheet: respond generically on both HTTP and HTML for wrong
  credentials, nonexistent accounts, locked, or disabled accounts; avoid timing

  discrepancy by running the same verification work for unknown/existing accounts (its
  second pseudo-code example removes the quick exit); login throttling/account lockout;
  require current-password re-authentication for sensitive actions and password changes.
- OWASP Password Storage Cheat Sheet: Argon2id minimum `19 MiB` memory, `2` iterations,
  `1` parallelism; slow memory-hard verification.
- repo spec/UI already promise generic credentials wording and password confirmation
  (`README.md:257-263`; `docs/user-flow.md:264-272`; `web/i18n/en.json:347-348,372-373`).

**Implementation guidance**

1. Generalize `auth/throttles.py` to an explicit scope/key builder for
   `(account_id, action)` (actions `export`, `delete_account`, `password_change`) in
   addition to the existing login key. Reuse `auth_throttles` with:
   `key_hash = sha256("reauth|<action>|<account_id>")` and `email_hash =
   email_hash(account.email)` (so existing account-delete cleanup at
   `services/privacy.py:771-775` removes re-auth rows too); keep 5 failures / 15-minute
   window / 15-minute lock (or a documented per-action max). Add a service/route helper
   such as `verify_reauth_or_raise(db, account, password, action, now=...)` that:
   checks lock first → raises `RateLimitError` with `retry_after`; on mismatch increments
   failure (DB immediate transaction), records a `security_events` row
   (`reauth_failed`, metadata `{"action": ...}`, no PII/secret), and returns 403/400
   localized error; on correct password clears that action's failure row and returns True.
   Do not count a typed-confirmation mismatch as a password failure (verify order or only
   increment on password failure).
2. Wire routes: export/delete (`privacy_routes.py:159,196`) catch `RateLimitError`, return
   HTTP 429 with `Retry-After` and localized field-linked error (export field
   `export_password`, delete field `delete_password`); password change
   (`auth_routes.py:553-587`) returns localized 429 with `Retry-After` (likely field
   `current_password` and/or summary) and does not change the password. Keep/expand export
   success cooldown or replace it with a DB-backed success/failure limiter so it survives
   restarts; remove or lock the in-memory maps (`privacy.py:481`, `delivery.py:280`).
3. Dummy Argon2 verification: create a constant valid Argon2id hash using the same
   `_HASHER` parameters (e.g. a module-level fixed dummy hash or lazily cached hash; do not
   compute per request). In `AccountService.authenticate`, for `row is None` **or**
   `disabled_at is not None`, still call `passwords.verify_password(password, DUMMY_HASH)`
   (ignore result) before `record_failure` and the same generic `AuthenticationError`;
   ensure the lookup/verify/record sequence matches the wrong-password branch closely.
   Optionally add a constant dummy verify when `verify_account_password` has no row; cap
   login password length at the documented 256-character policy (or handle oversized
   input without expensive hashing) to avoid long-input DoS. Do not expose whether the
   account exists, was disabled, or was throttled beyond the generic message + 429.
4. Update `spec/SPEC-identity.md:129-130` (dummy verify no longer optional; document
   re-auth throttles), privacy spec, README/user-flow, and EN/ID catalogs for the
   throttled re-auth messages.

**Acceptance criteria**

- [ ] Five failed current-password attempts for a given `(account, action)` lock that
      action for 15 minutes; the next attempt returns a localized 429 with `Retry-After`
      and does not invoke Argon2; fake-clock tests cover window expiry/lock expiry,
      independent actions, success reset, and persistence across service re-instantiation
      (DB-backed, not in-memory).
- [ ] Correct password clears only that action's failure row and proceeds; typed
      confirmation mismatch does not count as a password failure; account deletion removes
      all throttle rows (including re-auth keys); retention cleanup still prunes old rows.
- [ ] Failed re-auth attempts for existing accounts write a non-PII security event; no
      password/hash is logged or placed in error response; raw exception text is not
      exposed (catalog-only messages).
- [ ] Unknown and disabled emails invoke `verify_password` once with the dummy Argon2 hash
      (monkeypatched-spy test), record the login failure throttle, and return the same
      generic `Email or password is incorrect.` message as wrong-password; existing
      account wrong-password still verifies its real hash; no account enumeration via
      message/status/timing shortcut.
- [ ] Existing login throttle tests (`tests/web/test_foundation_auth.py:227-300`) still
      pass; new tests cover re-auth export/delete/password-change routes, fake clock,
      restart persistence, `Retry-After`, and dummy verify; specs/README synced.

---

### 3.3 Delete filesystem/vault atomicity + orphan cleanup

**Gap at `d8ea53e`**

- Both profile-delete implementations swallow filesystem errors with
  `shutil.rmtree(..., ignore_errors=True)`:
  `services/privacy.py:741-756` (`:756`) and duplicate `services/profiles.py:456-464`
  (`:464`).
- Account deletion commits `security_events`, `auth_throttles`, and `accounts` rows in one
  transaction (`services/privacy.py:771-775`), then calls `VaultService.delete_account_data`
  in a **separate** transaction (`vault/service.py:180-183`), then removes the account
  directory with `ignore_errors=True` (`privacy.py:777-781`). `account_keys` and
  `account_secrets` have **no FK/cascade** to `accounts` (`storage/migrations/003_vault.sql:2-15`),
  so a crash/failure between steps leaves orphan keys/secrets and/or files while the
  account row is gone. `delete_resume` deletes `profile_resumes` rows then unlinks files
  without OSError handling (`services/profiles.py:651-662`).
- Orphan cleanup only scans `accounts/*/profiles/*/resumes/*.enc` for unknown resume ids
  (`services/privacy.py:949,952-969`); it does not cover orphan `account_keys`/
  `account_secrets` rows or orphan account directories, `path.unlink` can abort the sweep
  on an OSError, and there is no failure-injection/symlink test. `tests/test_privacy_data.py:133-200`
  only asserts the happy path (rows/files gone after successful delete).
- **Primary evidence:** Python `shutil.rmtree` docs: `ignore_errors=True` silently ignores
  errors from failed removals; `ignore_errors=False`/handler propagates/handles errors
  ([shutil](https://docs.python.org/3/library/shutil.html)). SQLite docs explain foreign
  key `ON DELETE CASCADE` and `ON DELETE` actions ([foreign keys](https://www.sqlite.org/foreignkeys.html)),
  and transactions group statements atomically until `COMMIT`/`ROLLBACK`
  ([transactions](https://www.sqlite.org/lang_transaction.html)). A DB transaction cannot
  include filesystem unlinks; the practical invariant is **one DB transaction for all DB
  rows + durable best-effort filesystem cleanup + idempotent orphan sweep**, never silent
  swallowing.

**Implementation guidance**

1. **Atomic DB cleanup:** in `DeleteService.delete_account`, before deleting `accounts`
   in the same `db.transaction(immediate=True)` block, explicitly delete
   `account_secrets` and `account_keys` (or add a migration with FKs/`ON DELETE CASCADE`,
   but explicit same-transaction deletes need no schema change and satisfy the existing
   `foreign_keys=ON` setup). Remove the separate `vault.delete_account_data` call after
   commit (or give the vault helper an optional connection so both run in one transaction).
   Ensure `security_events`/`auth_throttles` cleanup remains in that same transaction and
   covers action-scoped throttle rows. For profile delete, make `ProfileService.delete_profile`
   delegate to `DeleteService.delete_profile` (or shared helper) so there is one behavior.
2. **No silent FS failures:** stop using `ignore_errors=True`; use
   `shutil.rmtree(path, onexc=...)` (Python 3.12) or catch `OSError` per operation, log a
   sanitized relative path + error class via the app logger (which has redaction
   installed) and continue; do not leak raw exception detail to HTML. Keep path
   containment checks (`data_dir/accounts` resolved parent, reject symlink/escape; do not
   follow symlinks). `delete_resume` and old-resume replacement unlinks
   (`profiles.py:624,627,662`) should catch/log per-file OSError instead of aborting or
   disappearing silently; surfaced safe error/audit event if an action cannot complete is
   preferable to a false success, but at minimum log + rely on the retryable sweep.
3. **Idempotent orphan sweep:** extend `RetentionService.cleanup` (and/or a maintenance/
   startup helper) to:
   - delete `account_keys`/`account_secrets` whose `account_id` has no `accounts` row
     (single SQL transaction; counts);
   - delete `data/accounts/<id>` directories whose id has no account row (safe containment,
     reject symlink, catch/log per-entry OSError);
   - keep/repair orphan resume sweep (`profiles.py`/`privacy.py:952-969`) with per-file
     OSError catch/continue and counts.
   Run sweep every retention tick and `maintenance --once`; make it idempotent and bounded.
4. **Tests:** failure injection via monkeypatching `shutil.rmtree`/`Path.unlink` to raise
   `OSError` (assert log/count/other entries still cleaned, no misleading silent success);
   orphan key/secret rows + orphan account dir + orphan resume file + symlink/path
   traversal; account delete with all vault rows gone in same transaction (simulate
   failure before/after commit); duplicate profile-delete paths; last-owner rule unchanged.

**Acceptance criteria**

- [ ] `DELETE` account removes `account_keys` and `account_secrets` in the same DB
      transaction as the account row (verified by transaction/failure-injection test);
      profile delete has one implementation; `ignore_errors=True` is gone from delete
      paths; filesystem failures are logged (no PII/secrets) and do not abort unrelated
      cleanup.
- [ ] Background retention/`maintenance --once` idempotently removes orphan
      account key/secret rows, orphan account directories, and orphan resume files under
      the data dir, with symlink/path-traversal guards and per-entry OSError isolation.
- [ ] Tests cover happy path, failure injection, symlink/path escape, orphan sweep repeated
      run, and account-isolation/owner rules; docs (README/privacy spec) accurately describe
      DB-atomic + retryable filesystem cleanup; ruff/pytest clean.

---

### 3.4 Stale `running` scan recovery + scan concurrency lock + thread-safe `RateLimiter`

**Gap at `d8ea53e`**

- `ScanService.start_scan` inserts `scan_runs.status='running'` (`services/scan.py:773-787`)
  and only updates terminal status at the end (`:847-858`). There is no
  `try/except/finally` around fetch/pipeline work (`:789-837`), so an exception or a killed
  worker/process leaves the run `running` forever. There is no stale-run repair in
  startup, `maintenance` (`cli.py:362-377`), `RetentionService.cleanup`
  (`services/privacy.py:846-950`), or scheduler worker (`scheduler_worker.py:35-55`).
- No scan concurrency lock: manual scan routes are synchronous `def` endpoints
  (`web/scan_routes.py:17-50`), which FastAPI runs in its external threadpool, and
  `SchedulerWorker._run` calls `service.run_due_scans()` in a background daemon thread
  (`scheduler_worker.py:35-55`; `scheduler.py:303-319` calls `start_scan`). Scheduler's
  own DB lock (`scheduler_locks`, `storage/migrations/008_scheduler_delivery.sql:15-20`)
  only serializes scheduler ticks, not manual scans; manual scans and scheduler scans can
  overlap and share one `ScanService`/`RateLimiter`.
- `RateLimiter` is an unsynchronized dict/deque (`sources/rate_limit.py:14-39`); its
  `consume`/`notify_429` check-then-act is racy under concurrent threads. Other in-memory
  cooldown maps (`services/privacy.py:481,493-496`, `services/delivery.py:280,712-717`)
  are likewise per-process/non-thread-safe and reset on restart. `SchedulerWorker.stop`
  joins only 5 seconds (`scheduler_worker.py:51-55`), so shutdown can exit mid-scan.
- Existing limiter test is single-threaded (`tests/test_sources_scan.py:142-157`); no
  stale-run/contention/concurrency tests exist.

**Primary-source evidence**

- FastAPI async docs: a path operation declared with normal `def` runs in an external
  threadpool and is awaited ([Concurrency and async / await](https://fastapi.tiangolo.com/async/));
  this confirms concurrent manual scans can enter `start_scan` simultaneously.
- Python threading docs: `threading.Lock` gives mutual exclusion and all lock methods
  execute atomically; `Thread.join(timeout)` waits only until timeout (check `is_alive()`)
  ([threading](https://docs.python.org/3/library/threading.html)). A daemon worker thread
  can be abandoned at process shutdown, making DB recovery essential.
- Existing scheduler lease shape is already in `scheduler_locks` (lock_name/owner_id/
  acquired_at/expires_at, migration 008:15-20) and retention cleans expired locks
  (`privacy.py:869-871`); reuse that pattern for scans.

**Implementation guidance**

1. **Terminal-state guarantee:** wrap the work after inserting `running` in
   `start_scan` with `try/except/finally`; on any unexpected `Exception` mark the run
   `failed` with `finished_at` and a documented `error_code` (e.g. `scan_aborted` /
   `scan_failed`) and ensure `scan_run_profiles`/fetches are consistent; re-raise or return
   a controlled failed result so the HTTP route/scheduler handles it safely. Release the
   scan lease in `finally` only if owned by this execution.
2. **Stale recovery:** add `ScanService.recover_stale_runs(now=None, max_age=2h)`
   updating `scan_runs SET status='failed', finished_at=now, error_code='scan_stale'`
   where `status='running' AND started_at < cutoff` (decide whether to mark its profile
   rows failed too; document). Call at app startup/lifespan, `maintenance --once`, and
   periodically in retention/scheduler tick; threshold documented. Test with fake clock
   (run just under/over threshold, already-terminal runs untouched).
3. **Scan lease:** acquire a DB lease (e.g. `scan:global`, or per-account + global if
   isolation is desired; keep lock ordering consistent with scheduler's `scheduler:global`
   if reusing table) in a `BEGIN IMMEDIATE` transaction, checking existing non-expired
   lease; use owner UUID, acquired_at, expires_at (TTL longer than worst-case scan and/or
   renewed between profiles like scheduler `_renew_global_lock`), release only if
   owner matches. On contention, manual routes return a controlled localized 409/429/
   notice (not a second overlapping run); scheduler skips/releases safely. Keep global
   lease around all of `start_scan` (including fetch/pipeline/LLM) so shared limiter/cache
   is protected; test two concurrent calls/threads/connections: exactly one runs, seconde
   gets contention, lease released after success and exception, stale lease takeover works.
4. **Thread-safe RateLimiter:** add `self._lock = threading.Lock()` and wrap the entire
   read/prune/append/cooldown update in `consume` and `notify_429`; avoid returning/raising
   while holding state inconsistent. Add a multi-threaded test (e.g. 16 threads × many
   calls with limit N) asserting at most N consume calls succeed in the window and no
   exceptions/corrupt deque; verify cooldown expiry. Also protect or replace in-memory
   export/delivery cooldown maps (the DB-backed re-auth throttle in §3.2 replaces export
   failure handling; lock any retained success cooldown).

**Acceptance criteria**

- [ ] An exception anywhere after `running` insertion cannot leave a run `running`;
      `finally`/except marks terminal status, and startup + maintenance/retention/scheduler
      recovery marks stale `running` runs older than the documented threshold as failed
      (fake-clock test); no active run is touched.
- [ ] A DB lease serializes scan execution across manual threadpool requests and the
      scheduler worker; concurrent attempts produce one run + controlled contention, lease
      is owner-checked/released on success/error, and stale lease takeover is tested.
- [ ] `RateLimiter.consume`/`notify_429` are protected by a lock and pass a concurrency
      test; app test suite/ruff clean; docs mention single-worker + lease semantics and
      stale recovery behavior.

---

### 3.5 LLM per-run budget for `plan_query` / `suggest_draft` (+ shared `explain_matches`)

**Gap at `d8ea53e`**

- Spec promises per-profile/run budgets and pre-call checks (`spec/SPEC-llm-agent.md:201-203`:
  default `max_calls_per_run=6`, `max_tokens_per_run=20000`; “sebelum call cek budget;
  jika habis → skip + `error_code=\"budget_exceeded\"`”). Code does not enforce it for plan
  or draft:
  - `plan_query` has no `run_id` parameter (`services/llm/service.py:262-265`), only checks
    configured minimums `max_calls < 1 or max_tokens < 200` (`:271-273`), calls provider
    (`:310-313`), then compares only the single response's token count to the cap
    (`:327-340`). All usage rows record `run_id=None` (`:287,318,332,347,359`), so repeated
    calls across runs/inputs never see prior usage. Caller `ScanService._freehire_query`
    passes no run id (`services/scan.py:220-222`; called from `start_scan` at `:789-790`).
  - `suggest_draft` similarly only checks minimums (`service.py:525-527`), calls provider
    (`:560-563`), checks only that response's tokens (`:577-590`), records `run_id=None`
    (`:568,582,599,611`), and has no cache/window; caller `DraftService.generate`
    calls it with just account/profile/job (`services/drafts.py:144-155`).
  - `explain_matches` does query prior usage (`service.py:385-397`) but filters
    `purpose = 'explain'` only, so plan usage in the same run is not counted toward the
    shared run budget; it also increments local counter after cache hit (`:416-427`) but
    does not count plan calls.
  - `llm_usage` schema already has `run_id`, `purpose`, prompt/completion tokens,
    `created_at` and indexes on `(account_id, created_at)` and `run_id`
    (`storage/migrations/005_llm_agent.sql:2-17`). Existing tests cover cache, validation,
    and one network-error fallback (`tests/test_llm_agent.py:184-337`), but no pre-call
    budget exhaustion/provider-not-called test.

**Implementation guidance**

1. **Plan + explain share one per-run budget:** add `run_id: str` to `plan_query`
   (pass the `start_scan` run id from `ScanService._freehire_query` into
   `agent.plan_query`); before any provider call, query `llm_usage` for
   `account_id/profile_id/run_id` counting calls and summing tokens for purposes
   `('plan','explain')` (or all run usage), using the profile budget. Include cache hits
   consistently with explain/existing semantics (cache hit does not call provider but
   records usage; count calls if existing contract counts cached calls). If
   calls/tokens already at/over budget, record a `budget_exceeded` usage row (with
   `run_id`, purpose, cached=0, success=0, zero tokens) **without calling provider** and
   return `None`. Change `explain_matches` query to include plan/explain (or all run
   purposes) and keep its pre-check before each batch; update `plan_query` usage rows to
   carry the real `run_id`.
2. **Draft budget scope:** a manual draft generation is not tied to a scan run, so define
   and document a DB-backed action window: e.g. per account+profile rolling 15 minutes,
   query `llm_usage WHERE account_id=? AND profile_id=? AND purpose='draft' AND created_at
   >= now-window`, sum calls/tokens; if exhausted record `budget_exceeded` without provider
   call and return `None`. (If product wants draft to share the total profile allowance,
   count all purposes in the window instead; whichever is chosen must be documented in
   spec/UI and tested.) Do not use unbounded in-memory counters; `llm_usage.created_at`
   already supports this query. Keep existing consent checks (`enabled`,
   `allow_profile_data`) before budget.
3. **Tests:** fake provider with call count assertions: exhaust `max_calls_per_run`/tokens
   across plan + explain in one `run_id`, assert provider not called for the over-budget
   call and `budget_exceeded` recorded; cache hit doesn’t call provider; draft window
   exhaustion (fake clock) skips provider and returns `None`; success path records tokens
   and updates window; different profiles/runs isolated; update `spec/SPEC-llm-agent.md`
   and any UI budget copy.

**Acceptance criteria**

- [ ] `plan_query` accepts/records `run_id`, and plan/explain calls in the same run share
      one budget counted from prior DB usage before provider invocation; `explain_matches`
      counts all relevant run usage, not just prior explain rows.
- [ ] `suggest_draft` enforces a documented DB-backed per-profile rolling action window
      (15 minutes recommended) before provider invocation, counting prior draft usage;
      exhausted budget records `budget_exceeded` and makes zero provider calls.
- [ ] Fake-provider tests prove pre-call skip, token/call accounting, cache-hit behavior,
      isolation across profiles/accounts/runs, and fake-clock window rollover; spec and UI
      copy match; ruff/pytest clean.

---

### 3.6 Optional systemd `EnvironmentFile=-` semantics

**Gap at `d8ea53e`**

- `docs/operations.md:3-6,20` describes a `systemd --user` service and mentions
  `EnvironmentFile` entries, but gives no sanitized unit example or `-` semantics.
  `docs/operations.md:51-56` documents `service.env` and **optional** `opencode-go.env`
  (“only if optional AI is used”). The prior review observed a host unit with a
  non-optional `EnvironmentFile=.../opencode-go.env` and recorded that a missing optional
  file prevents startup (`docs/research/remaining-work-review-2026-12-26.md:313-327`);
  that host unit is not in the repo and was not re-inspected here.
- **Primary evidence:** systemd.exec `EnvironmentFile=` docs: “If the file does not exist,
  cannot be read, or contains invalid content, the service will fail to start. To make the
  file optional, prefix the path with `-`, which causes all errors related to the file to
  be silently ignored.” Paths must be absolute (or `%` specifiers like `%h`; shell
  variables such as `$HOME` are **not** expanded); files override `Environment=`
  ([systemd.exec](https://www.freedesktop.org/software/systemd/man/latest/systemd.exec.html#EnvironmentFile=)).

**Implementation guidance**

- Add a sanitized (placeholder paths only, no host/IP/secrets) systemd `[Service]` example
  to `docs/operations.md` using `%h` and explicit optional semantics, e.g.:
  `EnvironmentFile=%h/.config/remote-jobs-agent/service.env` (required; fail fast if
  misconfigured) and `EnvironmentFile=-%h/.config/remote-jobs-agent/opencode-go.env`
  (optional AI). Note `-` ignores **all** errors for that file (missing, unreadable,
  invalid content), so never use `-` for required `service.env`; keep env files mode `600`
  and unit mode `600`/`644`. Mention hardening/read-only data path if touched separately
  (`NoNewPrivileges`, `PrivateTmp`, `ProtectSystem`, `ReadWritePaths`), no host-private
  paths in tracked docs.
- Verify `systemd-analyze verify` (syntax) and a fresh-host start/restart with the optional
  AI env file absent; confirm app still serves `/healthz` and AI reports unconfigured.
  Also test with the optional file present/unreadable to document the `-` behavior.

**Acceptance criteria**

- [ ] `docs/operations.md` contains a sanitized unit example where every optional env file
      uses `EnvironmentFile=-...` (e.g. `opencode-go.env`) and required env remains strict;
      no host paths/IPs/secrets committed.
- [ ] Fresh-host service starts and `/healthz` is OK when the optional AI env file is
      absent; with it present, AI config is loaded; `systemd-analyze verify` passes;
      behavior documented (including that `-` silently ignores unreadable/invalid files).

---

### 3.7 Smoke script temp cleanup

**Gap at `d8ea53e`**

- `scripts/live_transport_smoke.py:30` calls `tempfile.mkdtemp(prefix="rja-transport-")`
  at module import/top level and never removes it: it writes a generated RSA private key
  and certificate (`:31-64`), a `Settings(data_dir=tmp/"data")` SQLite DB and app state
  (`:159-196`), mutates `os.environ["SSL_CERT_FILE"]` / `RJA_ALLOW_PRIVATE_SMTP`
  (`:156-157`), and exits after printing `live_transport_smoke: PASS` (`:205`) with no
  `finally`/cleanup. Any assertion failure also leaks the sensitive temp directory; CI
  runs this script (`.github/workflows/ci.yml:23`).
- **Primary evidence:** Python `tempfile` docs distinguish high-level
  `TemporaryDirectory`/`TemporaryFile` (context managers with automatic cleanup) from
  low-level `mkdtemp()`/`mkstemp()` which require manual cleanup; directories are
  created with secure permissions in shared temp locations
  ([tempfile](https://docs.python.org/3/library/tempfile.html)). `shutil.rmtree` docs
  describe explicit cleanup/error handling ([shutil](https://docs.python.org/3/library/shutil.html)).

**Implementation guidance**

- Wrap the whole probe in `def main() -> int:` and `if __name__ == "__main__":
  raise SystemExit(main())`; use `with tempfile.TemporaryDirectory(prefix="rja-transport-") as
  tmp_str:` (or `try/finally` with `shutil.rmtree(tmp, ignore_errors=False)`/logged
  cleanup) so success, assertion failure, and exception all remove key/cert/DB. Close/
  shutdown the local SMTP/HTTPS servers/sockets in `finally`; restore/delete the modified
  env vars in `finally`; keep output contract `live_transport_smoke: PASS`. Do not place
  generated secrets anywhere persistent; CI runs same command.
- Add a smoke/test check (or extend existing script verification) that no
  `/tmp/rja-transport-*` directory remains after success and after a forced failure; temp
  dir mode 0700.

**Acceptance criteria**

- [ ] `scripts/live_transport_smoke.py` exits 0 with `live_transport_smoke: PASS` and
      leaves no `rja-transport-*` key/cert/SQLite temp dir (cleanup runs in `finally`/
      context manager on both success and failure).
- [ ] Env mutations are restored/cleaned; servers/sockets closed; generated private key
      is not left on disk; CI still passes the script offline; ruff/pytest clean.

---

### 3.8 CI Node24 + full-length SHA pinning

**Gap at `d8ea53e`**

- `.github/workflows/ci.yml:16-17` uses mutable tags `actions/checkout@v4` and
  `astral-sh/setup-uv@v5`. Their manifests declare `runs.using: node20`
  (`actions/checkout@v4/action.yml`, `astral-sh/setup-uv@v5/action.yml`). GitHub's
  changelog says Node20 reaches EOL April 2026, runners begin defaulting to Node24 on
  **June 16, 2026**, and Node20 is removed **September 23, 2026**
  ([changelog](https://github.blog/changelog/2025-09-19-deprecation-of-node-20-on-github-actions-runners/));
  at this snapshot date (2026-12-26) Node20-based actions are past removal while CI still
  pins them by mutable tag. The workflow does have least-privilege `permissions:
  contents: read`, a 10-minute timeout, and runs sync/ruff/pytest/offline smoke
  (`ci.yml:3-4,13-23`), which should be kept.
- **Primary evidence:** GitHub Actions hardening guidance recommends pinning actions to a
  full-length commit SHA from the action's repository (not a fork), or adopting workflow
  dependency lockfiles (now GA, strongest); tags can be moved if a maintainer account is
  compromised ([security hardening](https://docs.github.com/en/actions/security-for-github-actions/security-guides/security-hardening-for-github-actions)).
  Verified Node24 manifests: `actions/checkout@v5/action.yml:116` (`using: node24`);
  `astral-sh/setup-uv@v10.4.2/action.yml:121` (`using: "node24"`); tags verified
  2026-12-26 as commit SHAs via GitHub API:
  `actions/checkout v5` = `fbc6f3992d24b796d5a048ff273f7fcc4a7b6c09`,
  `astral-sh/setup-uv v10.4.2` = `36300bab3f61b84e19f32b6bd26b7897f3c7e951`
  (re-verify latest SHA before committing; pin the commit object, not an annotated tag).

**Implementation guidance**

- Update to Node24-capable action releases; pin each `uses:` to full 40-character commit
  SHA with a version comment (or adopt a workflow dependency lockfile if chosen), e.g.
  `actions/checkout@fbc6f3992d24b796d5a048ff273f7fcc4a7b6c09 # v5` and
  `astral-sh/setup-uv@36300bab3f61b84e19f32b6bd26b7897f3c7e951 # v10.4.2` at this snapshot
  (confirm upstream current release/SHA during implementation). Keep `permissions:
  contents: read`, timeout, Python 3.12, `uv sync --locked`, ruff, pytest, smoke step.
- Verify manifests declare `node24`; verify checksum/integrity as applicable; run CI on
  push/PR and confirm green; optionally document dependency/secret scan/browser job as
  separate residuals (not part of this slice).

**Acceptance criteria**

- [ ] `.github/workflows/ci.yml` has no mutable action tags: each `uses:` references a
      full-length commit SHA (with comment) whose upstream `action.yml` declares `node24`,
      or a workflow lockfile covers dependencies; SHA is from the official action repo.
- [ ] Existing CI steps/permissions/timeout preserved and green on push/PR; offline smoke
      temp cleanup (§3.7) passes in CI; no secrets added.

---

## 4. Sources

**Primary external sources fetched/verified 2026-12-26 UTC**

- GOV.UK Design System: [Error summary](https://design-system.service.gov.uk/components/error-summary/) ·
  [Error message](https://design-system.service.gov.uk/components/error-message/) ·
  [Recover from validation errors](https://design-system.service.gov.uk/patterns/validation/) ·
  [Passwords](https://design-system.service.gov.uk/patterns/passwords/) ·
  [Colour](https://design-system.service.gov.uk/styles/colour/)
- W3C WAI WCAG 2.2 Understanding: [3.3.1 Error Identification](https://www.w3.org/WAI/WCAG22/Understanding/error-identification.html) ·
  [3.3.2 Labels or Instructions](https://www.w3.org/WAI/WCAG22/Understanding/labels-or-instructions.html) ·
  [3.3.3 Error Suggestion](https://www.w3.org/WAI/WCAG22/Understanding/error-suggestion.html) ·
  [4.1.3 Status Messages](https://www.w3.org/WAI/WCAG22/Understanding/status-messages.html) ·
  [1.4.3 Contrast (Minimum)](https://www.w3.org/WAI/WCAG22/Understanding/contrast-minimum.html) ·
  [2.4.7 Focus Visible](https://www.w3.org/WAI/WCAG22/Understanding/focus-visible.html) ·
  [WCAG 2.2](https://www.w3.org/TR/WCAG22/)
- OWASP Cheat Sheets: [Authentication](https://cheatsheetseries.owasp.org/cheatsheets/Authentication_Cheat_Sheet.html) ·
  [Password Storage](https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html)
- Starlette: [Requests docs](https://github.com/Kludex/starlette/blob/main/docs/requests.md) ·
  [`RequestBodyLimitMiddleware` source](https://github.com/Kludex/starlette/blob/main/starlette/middleware/body_limit.py)
  (installed `starlette 1.11.2`, `uv.lock:743-745`)
- FastAPI: [Request Body Limits](https://fastapi.tiangolo.com/advanced/request-body-limits/) ·
  [Concurrency and async / await](https://fastapi.tiangolo.com/async/)
  (installed `fastapi 0.168.3`, `uv.lock:275-286`; `FastAPI(max_body_size=...)` and
  per-router/route limits)
- systemd: [`systemd.exec` `EnvironmentFile=`](https://www.freedesktop.org/software/systemd/man/latest/systemd.exec.html#EnvironmentFile=)
- SQLite: [Foreign Key Support](https://www.sqlite.org/foreignkeys.html) ·
  [Transactions](https://www.sqlite.org/lang_transaction.html)
- Python stdlib: [tempfile](https://docs.python.org/3/library/tempfile.html) ·
  [shutil](https://docs.python.org/3/library/shutil.html) ·
  [threading](https://docs.python.org/3/library/threading.html)
- GitHub: [Node 20 deprecation/migration dates](https://github.blog/changelog/2025-09-19-deprecation-of-node-20-on-github-actions-runners/) ·
  [Security hardening for GitHub Actions](https://docs.github.com/en/actions/security-for-github-actions/security-guides/security-hardening-for-github-actions) ·
  action manifests: [checkout v5](https://github.com/actions/checkout/blob/v5/action.yml),
  [checkout v4](https://github.com/actions/checkout/blob/v4/action.yml),
  [setup-uv v10.4.2](https://github.com/astral-sh/setup-uv/blob/v10.4.2/action.yml),
  [setup-uv v5](https://github.com/astral-sh/setup-uv/blob/v5/action.yml)

**Repository evidence (`d8ea53e`)**

- Login UX: `src/remote_jobs_agent/web/templates/auth/login.html:5-37`,
  `partials/error_summary.html:1-16`, `web/auth_routes.py:163-190,334-394`,
  `web/static/css/tokens.css:3-14,20-39`,
  `web/static/css/app.css:58-61,316-370,388-414,440-476,531-541,1271-1273`,
  `web/static/js/app.js:77-82,163-175`, `web/i18n/{en,id}.json:72-73,99,362-363,830-832`,
  `tests/web/test_foundation_auth.py:715-736`,
  `tests/web/test_ui_polish.py:526-550`, `README.md:257-263`, `docs/user-flow.md:264-272`.
- Body ceiling: `web/headers.py:16,26-75`, `web/app.py:201-215`,
  `web/profile_routes.py:668-670,883-885`, `spec/SPEC-foundation.md:140`,
  `README.md:433-437`, `uv.lock:275-286,743-745`.
- Re-auth/throttles/Argon2: `auth/throttles.py:11-82`, `services/accounts.py:119-126,183-213,390-409`,
  `auth/passwords.py:10-41`, `web/privacy_routes.py:150-220`,
  `web/auth_routes.py:553-587`, `services/privacy.py:481,490-496,858-862`,
  `services/delivery.py:280,712-717`, `storage/migrations/002_identity.sql:48-55`,
  `spec/SPEC-identity.md:129-130`, `spec/SPEC-privacy-data.md:235-236`,
  `tests/web/test_foundation_auth.py:227-300`.
- Data deletion/orphans: `services/privacy.py:741-781,949-969`,
  `services/profiles.py:456-464,624,627,651-662`, `vault/service.py:180-183`,
  `storage/migrations/003_vault.sql:2-15`, `tests/test_privacy_data.py:133-200`,
  `spec/SPEC-privacy-data.md:163-197,232-241`.
- Scan/locks/rate limiter: `services/scan.py:759-865`, `web/scan_routes.py:17-50`,
  `scheduler.py:303-319`, `scheduler_worker.py:35-55`, `sources/rate_limit.py:14-39`,
  `cli.py:362-377`, `storage/migrations/008_scheduler_delivery.sql:15-20`,
  `tests/test_sources_scan.py:142-157`.
- LLM budgets: `services/llm/service.py:139-152,262-365,369-512,514-618`,
  `services/scan.py:220-222,652-679,789-790`, `services/drafts.py:144-155`,
  `storage/migrations/005_llm_agent.sql:2-17`, `spec/SPEC-llm-agent.md:201-203`,
  `tests/test_llm_agent.py:184-337`.
- Ops/CI/smoke: `docs/operations.md:3-6,20,47-67`,
  `docs/research/remaining-work-review-2026-12-26.md:313-327`,
  `scripts/live_transport_smoke.py:30-64,156-205`, `.github/workflows/ci.yml:3-4,13-23`,
  `docs/architecture.md:3-7,131-140`, `docs/README.md:1-5`.
- Prior snapshot: [remaining-work-review-2026-12-26.md](remaining-work-review-2026-12-26.md),
  [readiness-review-2026-12-24.md](readiness-review-2026-12-24.md),
  [ui-polish-validation-i18n-2026-12-24.md](ui-polish-validation-i18n-2026-12-24.md).

**Claim limits:** static source/docs/tests inspection, CSS arithmetic/contrast calculation,
and primary-source document review only; no fresh test suite/browser/axe/screen-reader/
host-systemd/live-network run for this note, and no runtime exploitation claim. “Open” at
`d8ea53e` means implementation/verification evidence was absent at that snapshot; concurrent
V1.4 work seen in the working tree should be verified independently against each acceptance
checklist before being called closed.
