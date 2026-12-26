# Spec: foundation — Web App v1 (local-first, multi-account)

**Module id:** `foundation` (capability map: `spec/capability-map.md`)
**Status:** Implemented — Web App v1, verified 2026-12-24. Code and tests are authoritative; see delta specs `SPEC-ui-flow-clarity.md`, `SPEC-ui-polish.md`, `SPEC-followup-hardening.md` for post-v1 changes.
**Version:** Web App v1 (implemented; baseline `spec/SPEC-v0.md` plus deltas `SPEC-ui-flow-clarity.md`, `SPEC-ui-polish.md`, `SPEC-followup-hardening.md`).
**Depends on:** —

---

## 1. Objective

Menyediakan pondasi aplikasi web lokal yang aman dan konsisten untuk semua modul lain: app factory FastAPI, konfigurasi, SQLite/migration runner, security headers, i18n bilingual `en`/`id`, design tokens CSS, komponen HTML dasar (base shell, error/empty/loading, pagination), serta command `remote-jobs-agent web` dan `maintenance` dasar.

**Yang termasuk (in scope):**
- App runtime lokal: FastAPI + Uvicorn + Jinja2 + minimal vanilla JS (no HTMX), bind default `127.0.0.1`.
- Konfigurasi `Settings` dari env/CLI, validasi host/port/data dir.
- SQLite connection/migration runner (`storage/db.py`, `storage/migrations/`), WAL/FK/busy timeout, file permission data dir/DB.
- Security headers middleware, request size limit, generic error handling.
- i18n `en`/`id` dengan fallback English, helper `t()`, locale resolution, JS `Intl` formatter hooks.
- Design tokens (`tokens.css`), base layout `base.html` (skip link, header/footer, aria-live), partials pagination/empty/error/loading, minimal `app.js`.
- Route `GET /healthz`, static files, template setup, CLI subcommand `web` (dan `maintenance` scaffold yang dipanggil modul `privacy-data`).
- Test offline untuk semua di atas.

**Non-goal:** auth/akun (modul `identity`), enkripsi/secret (modul `vault`), fitur profil/scan/LLM/review/scheduler/privacy (modul masing-masing). Foundation tidak mengimpor modul bisnis; modul bisnis mendaftarkan router/template/scope mereka sendiri.

---

## 2. Tech Stack

- Python 3.12, `uv`, runtime stdlib-first.
- Dependency runtime baru yang dibenarkan: `fastapi`, `uvicorn`, `jinja2`, `python-multipart`, `argon2-cffi` (identity), `cryptography` (vault). Foundation hanya membutuhkan `fastapi`, `uvicorn`, `jinja2`; modul lain menambah sesuai spec-nya. Test: `pytest`, `ruff`, `httpx2` (untuk TestClient; dev dependency).
- Tidak ada Node build step/CDN eksternal; aset lokal (CSS/JS/gambar) di-host di `static/`. Font memakai token stack dengan fallback sistem (V1 tidak membundel file woff2; tidak ada CDN).
- SQLite via stdlib `sqlite3`; migration berupa file SQL bernomor.

---

## 3. Commands

```bash
uv sync --locked
uv run pytest tests/web/test_foundation_auth.py tests/test_scaffold.py -q
uv run ruff check .
uv run remote-jobs-agent --help
uv run remote-jobs-agent web --host 127.0.0.1 --port 8765 --data-dir data/
# opsional:
uv run remote-jobs-agent web --host 127.0.0.1 --port 8765 --data-dir data/ --no-scheduler --demo
uv run remote-jobs-agent maintenance --once --data-dir data/
```

- `web` harus menolak start jika `data_dir` tidak bisa dibuat/aman; membuat data dir mode `0700`.
- `--no-scheduler` menonaktifkan worker scheduler (modul `scheduler-delivery`); default scheduler aktif setelah modul itu ada.
- `--demo` hanya untuk dev/test: memicu seed sintetis eksplisit (modul `profiles`), tidak pernah default.
- `maintenance --once` menjalankan retention cleanup (`privacy-data`), mencetak ringkasan count tanpa PII, dan exit non-zero saat error.

---

## 4. Project Structure (current shared baseline)

```text
src/remote_jobs_agent/
  __init__.py
  cli.py                      # subcommands validate-criteria, search, preview-draft, web, maintenance
  web/
    __init__.py
    app.py                    # create_app(settings, services=...) -> FastAPI; lifespan; routers; exception handlers
    config.py                 # Settings, env parsing/validation
    headers.py                # CSP/security headers, HSTS/cookie rules, body size ceiling
    i18n.py                   # Translator, resolve_locale, en/id catalogs
    templating.py             # Jinja env, globals (t, csrf_token, helpers, pagination/locale)
    pagination.py, presentation.py, form_errors.py
    auth_routes.py profile_routes.py review_routes.py scan_routes.py delivery_routes.py privacy_routes.py
    templates/
      base.html
      partials/{pagination,empty_state,error_state,loading_skeleton,error_summary,flow_rail,flag_legend,form_macros}.html
      errors/error.html       # shared localized HTML error page (status/title/message keys)
    static/
      css/tokens.css, css/app.css, js/app.js
      img/                    # Waypoint logo + favicon/apple/PWA icons
      manifest.webmanifest
    i18n/{en,id}.json
  storage/
    __init__.py
    db.py                     # Database, transaction, migration runner, PRAGMA
    migrations/001_foundation.sql ... 010_draft_warning.sql
tests/
  web/{conftest.py,test_foundation_auth.py,test_web_flow.py,test_ui_flow.py,test_ui_polish.py,test_cli_web.py}
  test_scaffold.py ...        # offline unit/integration suites
```

Modul lain menambahkan file di `web/templates/<feature>/`, `services/`, `storage/migrations/NNN_<module>.sql`, `tests/...` sesuai spec masing-masing. Foundation tidak mendefinisikan route bisnis selain `/healthz` dan aset publik; route `/` (Home dashboard) milik `review-tracker`.

---

## 5. Interface Contracts

### 5.1 `Settings` (`web/config.py`)

```python
@dataclass(frozen=True)
class Settings:
    data_dir: Path = Path("data")
    host: str = "127.0.0.1"
    port: int = 8765
    env: Literal["dev", "prod"] = "dev"
    trusted_hosts: tuple[str, ...] = ("127.0.0.1", "localhost", "testserver")
    cookie_secure: bool = False
    scheduler_enabled: bool = True
    scheduler_poll_seconds: float = 30.0
    db_path: Path | None = None  # default data_dir / "app.sqlite3"
    app_version: str = "0.1.0"
```

- Env: `RJA_DATA_DIR`, `RJA_HOST`, `RJA_PORT`, `RJA_ENV`, `RJA_TRUSTED_HOSTS` (comma-separated), `RJA_COOKIE_SECURE` (`true`/`false`), `RJA_SCHEDULER_ENABLED`, `RJA_SCHEDULER_POLL_SECONDS`; vault master key via file/`RJA_DATA_KEY` in `vault`.
- Validasi: port 1–65535; `env` hanya `dev/prod`; `host` non-loopback diperbolehkan tetapi app log warning bahwa TLS/reverse proxy + `cookie_secure=true` diperlukan untuk akses jaringan; tidak pernah bind publik default.
- `db_path` default `data_dir / "app.sqlite3"`; data dir mode `0700`, DB file mode `0600` (best effort chmod setelah create).

### 5.2 `Database` & migrations (`storage/db.py`)

```python
class Database:
    def __init__(self, path: Path): ...
    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]: ...       # PRAGMA foreign_keys=ON, busy_timeout=5000
    @contextmanager
    def transaction(self, *, immediate: bool = False) -> Iterator[sqlite3.Connection]: ...
    def migrate(self) -> list[str]: ...                           # apply pending .sql sorted by filename
```

- Migration file `NNN_<name>.sql` dieksekusi sekali, dicatat di `schema_migrations(version TEXT PRIMARY KEY, name TEXT NOT NULL, applied_at TEXT NOT NULL)`; gagal → rollback transaksi, error jelas, app tidak start setengah jadi. Splitter SQL aman untuk string/identifier ber-`;`, komentar, dan blok trigger/CASE `BEGIN...END`; DB yang berisi versi migration lebih baru dari kode ditolak dengan error jelas (upgrade path diuji 009→current).
- PRAGMA: `foreign_keys=ON`, `journal_mode=WAL`, `busy_timeout=5000`, `synchronous=NORMAL`.
- Semua modul memakai `Database`; tidak ada koneksi global; satu koneksi per request/transaksi.
- File permission: DB/WAL/SHM `0600`, data dir `0700`; test memeriksa permission (POSIX).

### 5.3 App factory & middleware (`web/app.py`, `web/headers.py`)

```python
def create_app(settings: Settings | None = None) -> FastAPI: ...
```

- `create_app` melakukan: load settings → buat data dir & DB → `migrate()` → setup Jinja (`autoescape=True`, globals `t`, `csrf_token`, `format_*`, `url_for` helper) → mount static `/static` → middleware security headers + request size ceiling (6 MiB `MAX_BODY_BYTES`; upload profil tetap dibatasi 5 MiB di `profiles`) → daftar router modul (auth, profiles, scan, review, delivery, privacy) → exception handlers HTML/JSON → `/healthz`.
- `GET /healthz` → `200` JSON `{"status":"ok","version":"0.1.0","db":"ok"}` setelah cek DB `SELECT 1` + vault key check; error → `503` (JSON error menyertakan `vault`/`db` status). Body limit 6 MiB kini di-enforce streaming oleh `BodySizeLimitMiddleware` (termasuk chunked, sebelum parsing multipart).
- Header wajib pada semua response dinamis:
  - `Content-Security-Policy: default-src 'self'; img-src 'self' data:; style-src 'self'; script-src 'self'; font-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'`
  - `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: same-origin`, `Permissions-Policy: camera=(), microphone=(), geolocation=()`
  - `Cache-Control: no-store` untuk halaman terautentikasi/sensitif dan response error; static asset boleh cache dengan fingerprint/ETag.
  - `Strict-Transport-Security` hanya bila request HTTPS/`cookie_secure=true`.
- Tidak ada inline `<script>`/`<style>`/`on*=` di template; semua JS/CSS dari `/static`.
- Error handling konsisten: HTML route → halaman error i18n (`errors/error.html`); JSON → `{"error": {"code": "...", "message": "..."}}`; 400/401/403/404/409/422/429/500; hanya detail yang dikenal di katalog yang ditampilkan (HTML/JSON), detail exception mentah tidak pernah dibocorkan; locale mengikuti akun/cookie/Accept-Language. 429 menyertakan `Retry-After` bila ada.
- TrustedHostMiddleware aktif untuk `settings.trusted_hosts`.

### 5.4 i18n contract (`web/i18n.py`, `web/i18n/*.json`)

- Locale yang didukung: `en` (fallback utama) dan `id`. Key flat snake/namespace (`nav.dashboard`, `pagination.previous`, `errors.404.title`), placeholder `{name}`.
- `translator.t(locale, key, **params)`: cari locale → fallback `en` → key; interpolasi aman (html escape di Jinja).
- `resolve_locale(request, account_locale=None) -> str`: prioritas `account_locale` valid → cookie `rja_locale` valid → parsing `Accept-Language` (`id`/`en`) → `en`.
- Template: `<html lang="{locale}">`, semua string UI lewat `t(...)`; identifier/judul lowongan/company/ID/URL memakai `translate="no"`.
- Format tanggal/angka: template emit `<time datetime="{iso}" data-intl-datetime="medium">{iso}</time>` dan `<span data-intl-number="{value}">{value}</span>`; `static/js/app.js` memformat via `Intl.DateTimeFormat(localeTag)` / `Intl.NumberFormat(localeTag)` (`id`→`id-ID`, `en`→`en-US`); fallback server tetap terbaca tanpa JS. Tidak ada format tanggal/angka hardcoded di template/logika.
- Test wajib: katalog `en` dan `id` punya himpunan key identik; semua key di template ada di katalog; `t('id',...)` dan `t('en',...)` tidak kosong.

### 5.5 Design tokens & komponen dasar (`tokens.css`, `app.css`, `base.html`, partials)

> **v1.1 delta (`SPEC-ui-flow-clarity.md`, implemented 2026-12-20):** adds
> `partials/flow_rail.html` (ordered review route with `aria-current="step"`) and
> `partials/flag_legend.html` (page-level badge dictionary) rendered using
> `web/presentation.py`; see that delta for acceptance criteria.
>
> **Brand delta (implemented 2026-12-21):** `static/img/` carries the Waypoint
> logo mark + favicon SVG/ICO/PNG/Apple touch icon; `base.html` links favicons
> and renders the mark beside the wordmark (`alt=""`, wordmark supplies the
> name); see `docs/brand.md` and `docs/research/logo-identity-2026-12-21.md`.

- Token CSS persis dari plan §3.2: `--color-ink #17262A`, `--color-mist #EDF2F0`, `--color-surface #FBFDFC`, `--color-petrol #1F5C63`, `--color-ochre #A76B2B`, `--color-madder #8E3B46`, plus derived `--color-line #C5D3CE`, `--color-muted #5A6B6F`; tipografi `--font-display: "Bricolage Grotesque", ...`, `--font-body: "IBM Plex Sans", ...`, `--font-mono: "IBM Plex Mono", ...`; spacing scale 4/8/12/16/24/32/48/64; radius `2px` tag, `6px` kontrol, `10px` panel/overlay; focus ring `2px solid var(--color-petrol)` offset `2px`.
- Tidak ada gradient dekoratif/shadow-heavy; tidak ada style inline di template; warna/ukuran memakai token.
- `base.html`: `<a class="skip-link" href="#main">`, header slot (account/profile switcher), `<main id="main" tabindex="-1">`, flash/error region `role="status" aria-live="polite"`, footer; block `title`, `content`, `head_extra`; tidak ada heading level skip.
- Partials wajib:
  - `partials/empty_state.html`: ikon opsional `aria-hidden="true"`, heading + penjelasan + action link/button.
  - `partials/error_state.html`: pesan + langkah perbaikan + retry.
  - `partials/loading_skeleton.html`: `aria-busy="true"`, `role="status"`, teks loading berakhir `…`.
  - `partials/pagination.html`: macro `pagination_nav(pagination, url_builder)`; render `<nav aria-label="...">`, tombol Prev/Next (`aria-disabled`/disabled state), nomor halaman + ellipsis, halaman aktif `aria-current="page"`, `rel="prev"/"next"`, teks "Showing X–Y of Z" dengan `data-intl-number`; tidak menampilkan link ke halaman di luar 1..pages.
- Komponen CSS dasar yang disediakan: `.btn`, `.btn-primary`, `.btn-secondary`, `.btn-danger`, `.field`, `.label`, `.input`, `.error-text`, `.panel`, `.tag`, `.table`, `.pagination`, `.visually-hidden`, `.skip-link`, `.stack`, `.cluster`, `.grid-2`, `.muted`.
- `app.js`: locale formatter Intl, focus management helper untuk pagination/partial swap, reduced-motion aware; progressive enhancement; tidak wajib untuk konten dasar.

### 5.6 Pagination contract (dipakai `review-tracker`, `scheduler-delivery`, dll.)

```python
@dataclass(frozen=True)
class PageQuery:
    page: int = 1
    per_page: int = 25   # allowed: 20, 25, 50, 100

@dataclass(frozen=True)
class Page(Generic[T]):
    items: list[T]
    page: int
    per_page: int
    total: int
    pages: int
    has_prev: bool
    has_next: bool
    start_index: int  # 1-based; 0 jika kosong
    end_index: int
```

- Parser query string: `page` int ≥1 (default 1), `per_page` ∈ `{20,25,50,100}` (default 25); nilai invalid → 400 dengan pesan error i18n.
- `pages = max(1, ceil(total / per_page))` untuk total > 0; jika `page > pages` dan total > 0: service klamp ke halaman terakhir dan route HTML melakukan redirect `303` ke URL kanonik (mempertahankan filter/sort) agar URL benar.
- List endpoint/route wajib paginated; tidak ada query tanpa `LIMIT`/`OFFSET` untuk daftar user-facing.
- Partial pagination menerima `url_builder(page)` yang mempertahankan semua query lain (profile/filter/sort/per_page).

### 5.7 CLI contract (`cli.py`)

- `remote-jobs-agent web --host 127.0.0.1 --port 8765 --data-dir data/ [--no-scheduler] [--demo]`: jalankan Uvicorn single worker dengan `create_app`; exit non-zero dengan error jelas bila port dipakai/data dir gagal/migrasi gagal; tidak auto-reload default (opsional `--reload` khusus dev boleh ditambahkan).
- `remote-jobs-agent maintenance --once --data-dir data/`: jalankan cleanup retention modul `privacy-data`; tanpa modul → pesan dan exit 0.
- Command V0 (`validate-criteria`, `search`, `preview-draft`) tidak boleh berubah perilakunya.

---

## 6. Code Style

- Python 3.12, `from __future__ import annotations`, type hints pada public functions; dataclasses/Protocol untuk kontrak; hindari `Any` liar; line length 100; ruff rules existing (`E,F,I,UP,B,SIM,RUF`).
- Template Jinja: autoescape on; tidak ada HTML mentah dari data eksternal (gunakan `{{ value }}`; bila pernah perlu HTML, sanitasi eksplisit); atribut ARIA/label eksplisit; string copy lewat i18n.
- CSS: token custom properties, kelas semantik/short; tanpa `!important`; tanpa inline style; satu file `app.css` + token; media query mobile-first.
- Contoh gaya (Python route tipis, logika di service/foundation):

```python
@router.get("/healthz", response_class=JSONResponse)
def healthz(request: Request) -> JSONResponse:
    settings: Settings = request.app.state.settings
    db: Database = request.app.state.db
    with db.connect() as conn:
        conn.execute("SELECT 1").fetchone()
    return JSONResponse({"status": "ok", "version": __version__, "db": "ok"})
```

```html
<nav class="pagination" aria-label="{{ t(locale, 'pagination.label') }}">
  {% if pagination.has_prev %}<a rel="prev" href="{{ url_builder(pagination.page - 1) }}">…</a>{% endif %}
  <span aria-current="page">{{ pagination.page }}</span>
</nav>
```

---

## 7. Testing Strategy

- Framework: `pytest`; `TestClient` FastAPI via `httpx2` dev dependency; temp data dir (`tmp_path`) + fresh SQLite per test; tidak ada network.
- Test unit: Settings env/validation; Database migration idempotent/rollback/PRAGMA/upgrade/newer-version guard/trigger+quoted-semicolon; headers/security middleware; i18n key parity/fallback/params/locale resolution; pagination math/validation/HTML partial; token CSS memuat token wajib; base template punya skip link/main/aria-live; tidak ada inline script/style di template.
- Test integrasi: `create_app` start di temp data dir, `/healthz` 200, static file terserved dengan header benar, 404/500 error page format; CLI `web --help`/`maintenance --once` (tanpa start server nyata).
- Accessibility/guideline: template tests memastikan `lang`, skip link, `aria-label` nav, `aria-current`, no inline handler; review `web-design-guidelines` sebelum merge (fresh `command.md`, output `file:line`).
- Semua test default offline; tidak ada live network/LLM/email.

---

## 8. Boundaries

- **Always do:** jalankan `uv run pytest` + `uv run ruff check .` sebelum commit/merge; validasi input di edge (form/query/env); pakai `Database`/Settings/Headers/i18n/token bersama; semua string UI lewat katalog `en`/`id`; semua route memakai security headers; pagination untuk semua list; test offline; dokumentasikan perubahan kontrak di spec.
- **Ask first:** menambah dependency runtime baru di luar daftar (`fastapi`, `uvicorn`, `jinja2`, `argon2-cffi`, `cryptography`, `python-multipart`); mengubah stack/versi; mengubah schema migration yang sudah dirilis; mengubah arah visual/token; membuat endpoint publik/non-loopback/HTTPS deployment.
- **Never do:** commit secret/PII/data lokal; inline script/style atau CDN eksternal; log request body/PII; menghapus/menonaktifkan test gagal tanpa approval; menambah endpoint submit/apply; memakai font/template berlisensi tanpa self-host yang jelas.

---

## 9. Success Criteria

1. `create_app(Settings(data_dir=tmp))` menjalankan migrasi dan `GET /healthz` mengembalikan 200 JSON; data dir mode `0700`, DB mode `0600` (POSIX).
2. Semua response dinamis memiliki security headers yang ditetapkan; tidak ada inline script/style di template manapun.
3. Katalog i18n `en`/`id` punya key set identik; parity test lulus; halaman dasar merender locale `id` dan `en` (fallback `en`).
4. Partial pagination merender `nav aria-label`, `aria-current="page"`, prev/next disabled benar, ellipsis/nomor halaman; unit test `Page` untuk total 0/1/25/26/61/last page/out-of-range.
5. Komponen/tokens CSS wajib ada dan terpakai; tidak ada nilai warna hardcoded di template/komponen di luar `tokens.css`.
6. `uv run remote-jobs-agent web --help` dan `uv run remote-jobs-agent maintenance --once --data-dir <tmp>` bekerja; `uv run remote-jobs-agent --help` tetap menampilkan command V0.
7. `uv run pytest` (offline, termasuk test V0 yang ada) dan `uv run ruff check .` lulus.
8. Audit `web-design-guidelines` (fresh guidelines) tidak menyisakan temuan high-signal untuk file foundation; bukti ditempel di PR/commit.

---

## 10. Out of Scope (Deferred)

- Auth/session/CSRF/akun → `identity`.
- Enkripsi/secret store → `vault`.
- Fitur profile/criteria/scan/LLM/inbox/tracker/scheduler/privacy → modul masing-masing.
- Hosted deployment/multi-worker/TLS provisioning: deployment ops terpisah (Phase 5); foundation hanya mendukung single-process loopback default.
- Dark theme: token pair dark ditunda; bila ditambah harus memenuhi aturan `web-design-guidelines` dark mode.
- Framework SPA/React/Node build: tidak dipakai di Web App v1.

---

## 11. Open Questions

- **Tidak ada pertanyaan blocking.** Asumsi yang diverifikasi saat implementasi: V1 memakai token stack + fallback sistem tanpa file woff2 (opsional self-host berlisensi di masa depan); versi minimum FastAPI/Uvicorn yang cocok dengan dependency lock; detail deployment reverse proxy TLS (Phase 5) bila dipakai non-loopback.
