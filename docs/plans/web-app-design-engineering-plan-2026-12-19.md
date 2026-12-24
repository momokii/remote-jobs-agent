# Plan Desain & Engineering Web App — `remote-jobs-agent` (snapshot 2026-12-19)

> **Historical snapshot (2026-12-19).** This file records research/planning/audit evidence
> as of that date/commit, not a current contract. Current guides: [docs index](../README.md),
> [architecture](../architecture.md), [user-flow](../user-flow.md); counts/labels may have
> changed since this snapshot.

**Status:** Revised after user decisions (2026-12-19). Keputusan Phase 0 sudah dijawab; plan siap direview/dieksekusi bertahap. Belum ada kode UI/web.
**Basis riset:** `docs/research/remote-jobs-web-app-e2e-2026-12-19.md`; `docs/research/remote-jobs-app-concept-2026-12-19.md`; `spec/SPEC-v0.md`; `docs/architecture.md`.
**Skills acuan:** `frontend-design` (arah visual, dua-pass), `frontend-ui-engineering` (arsitektur komponen/state/a11y/responsive/testing), `web-design-guidelines` (checklist + audit `file:line`; guidelines di-fetch 2026-12-19 dari <https://raw.githubusercontent.com/vercel-labs/web-interface-guidelines/main/command.md>).
**Non-goal tahap ini:** belum menulis kode UI; tidak ada submit lamaran, pembuatan akun ATS, CAPTCHA/OTP bypass, paid API/freehire `/data/jobs/*`, scraping `/api/v1/go/`, atau integrasi Jobbie berbayar.

---

## 0. Keputusan user yang dikunci (2026-12-19)

| # | Pertanyaan | Keputusan user | Implikasi ke plan |
|---|---|---|---|
| 1 | Definisi akun | **Multi-akun, dan tiap akun bisa punya banyak Profile**; workspace lokal (satu instance) juga tetap bisa dipakai | Model `Account → banyak Profile`; auth + isolasi data per akun wajib; Profile = persona pencarian dengan data/kriteria/tracker sendiri |
| 2 | Bahasa UI | **Dua-duanya (ID + EN)**, minimal English utama jika ada keterbatasan | i18n katalog `id`/`en`, fallback English, pilihan bahasa per akun, tanggal/angka via `Intl` |
| 3 | Arah visual | User tidak punya preferensi; **pilih yang E2E bagus dan sesuai tujuan**, UI rapi, pagination dll proper | Plan memilih konsep **Dispatch Desk** (lihat §3) + aturan pagination/table/state yang proper |
| 4 | Stack web | User percaya pilih yang **secure dan proper** | Rekomendasi: **FastAPI + Uvicorn + Jinja2 + HTMX/minimal JS + SQLite**, auth Argon2id, session server-side, CSRF, enkripsi at-rest (lihat §4.1) |
| 5 | Contoh Profile | Tidak ada; **sintetis dulu** | Seed/demo profile sintetis + fixture; tidak ada PII nyata di git/test |
| 6 | Jadwal scan & delivery | **Bisa disetup** (configurable) | Scheduler per profile: manual/interval/daily/weekly + timezone; delivery default in-app, opsional email/webhook yang dikonfigurasi lokal |
| 7 | Sumber data | Pilih yang **best practice, gratis, dan bisa dipakai secara proper** | Tetap freehire public API + zeroghostjobs; kandidat free read-only ATS publik (Greenhouse/Ashby/Lever/SmartRecruiters) di fase berikut; tanpa paid plan |
| 8 | Jobbie | **Kalau berbayar bisa skip dulu** | Tidak ada integrasi Jobbie; hanya adopsi pola UX (tanpa layanan/paket berbayar) |
| 9 | Data yang disimpan | Pilih yang proper; **wajib diberitahukan data apa saja yang disimpan** | Tambah **Data Inventory** (§4.8) + halaman UI "Data & Privacy" + consent onboarding |
| 10 | Privacy/retensi | Pilih best practice | Local-first, enkripsi data sensitif, retensi/export/delete, log tanpa PII, tanpa telemetry default (§4.8) |
| 11 | Criteria | Pilih best practice | Schema criteria v2 backward-compatible + validasi ketat + mapping filter terdokumentasi (§4.7) |
| 12 | Approval workflow | Pilih best practice | V0.5/V1 review-only; V2 hanya setelah approval eksplisit per lamaran + submit oleh user (§4.9) |
| 13 | ATS/domain | Pilih best practice | Allowlist host/domain, HTTPS-only, anti-SSRF, tanpa fetch `/api/v1/go/` (§4.10) |
| 14 | Freehire paid plan | Pilih best practice | **Skip paid**; public redirect dicatat `aggregator_redirect`; original link opsional nanti |
| 15 | LLM | **Boleh; LLM agent sebagai bagian utama mencari job**, biaya murah, gunakan **langganan OpenCode Go yang sedang berjalan**, dan **model wajib `deepseek-v4.1-flash`** | Tambah LLM Agent layer: query planner terstruktur + penjelasan match/draft, model dikunci `deepseek-v4.1-flash`, guardrail ketat, fallback deterministik, secret lokal (§4.11) |

---

## 1. Tujuan produk & scope web

**Tujuan:** web app local-first yang mudah diakses untuk mengelola **banyak akun**, di mana **setiap akun punya banyak Profile** (persona pencarian kerja). Setiap Profile punya identitas/data lamaran, CV/answer bank, criteria, sumber, jadwal scan, delivery, inbox, draft review-only, dan tracker sendiri. LLM agent membantu merencanakan pencarian, menjelaskan kecocokan, dan menyusun draft review—tetapi **deterministic pipeline V0 tetap menjadi sumber kebenaran** untuk filter/dedupe/flag/provenance.

**Kebutuhan user yang dijawab:**
1. **Web-based** — UI browser; server lokal `127.0.0.1` default, multi-akun dalam satu instance lokal (bisa dibuka dari browser mesin/perangkat jaringan tepercaya bila dikonfigurasi dengan TLS).
2. **Customize per akun/job & banyak profil** — `Account → banyak Profile`; tiap Profile terisolasi dan diproses berdasarkan kriteria/preferensinya sendiri.
3. **Fokus web, kustom, akses mudah** — semua pengaturan lewat UI; tetap import/export `criteria.json` v1/v2; CLI V0 tetap ada.
4. **LLM agent** — memakai OpenCode Go subscription yang ada, model `deepseek-v4.1-flash` saja; tidak ada provider berbayar baru; LLM tidak boleh mengarang data atau submit.

**Non-goal V0.5/V1:** tidak ada submit/apply, pembuatan akun ATS, CAPTCHA/OTP bypass, scraping HTML, paid freehire `/data/jobs/*`, Jobbie integration, atau hosted public SaaS multi-tenant (fase terpisah). "Kirim" = delivery hasil scan ke **inbox/digest user**, bukan email ke employer.

---

## 2. User flow E2E

```text
┌──────────────────────────── Local Web App (127.0.0.1) ────────────────────────────┐
│ First-run: buat owner account → login (session, CSRF)                             │
│                                                                                   │
│ Account A (owner)                              Account B (invited/member)          │
│   ├─ Profile A1: Backend Go, ID/APAC           ├─ Profile B1: Data Eng, SEA       │
│   ├─ Profile A2: Platform Eng, worldwide       └─ Profile B2: ...                 │
│   └─ ...                                                                          │
└───────────────────────────────────┬───────────────────────────────────────────────┘
                                    │  setiap profile punya data terisolasi
                                    ▼
Profile Dossier
  Identity/contact/CV path/answer bank · Criteria (v1/v2) · Sources · Schedule ·
  Delivery (in-app/optional email/webhook) · LLM consent & budget · Consent/retention
                                    │
                                    ▼
Scan Orchestrator (manual / scheduler)
  1. LLM query planner (opsional, structured JSON, model deepseek-v4.1-flash)
       → validasi ketat: source + filter yang didokumentasikan saja
  2. Global rate limiter + cache → fetch ONCE per source/rate window
       freehire public / zeroghostjobs (dan adapter free read-only ATS nanti)
       → shared job pool + provenance + warnings/ignored_params/rate_limit
  3. Deterministic pipeline V0 per Profile
       → filter/dedupe/rank/flags (otoritatif; tanpa network)
  4. LLM match explanation / digest / draft suggestion (opsional, ada guardrail)
       → JSON tervalidasi, harus merujuk job_id/field; tidak mengarang fakta
  5. Simpan profile_matches + run stats + LLM usage lokal
                                    │
                                    ▼
Inbox per Profile → Job detail + Evidence Sheet (flags/caveats/provenance) →
Draft packet review-only (label AI jika disusun LLM) → user verify di ATS
                                    │
                                    ▼
Tracker per Profile (append-only events) + In-app unread/digest
(opsional: email/webhook digest yang disetup user; bukan email ke employer)
```

**Aturan scan lintas profile:** satu fetch per source/rate-limit window → job pool bersama → pipeline dijalankan untuk tiap Profile (hindari request berlipat; freehire guest 300 req/60 detik). Hasil/profile tidak boleh saling bocor; URL dan query selalu menyertakan `account`/`profile` yang sedang aktif dan dicek otorisasinya di server.

**Peran LLM agent:** LLM membantu *merencanakan query*, *menjelaskan kenapa match*, dan *menyusun draft/saran jawaban review*. Ia tidak menggantikan validasi deterministik, tidak mengambil keputusan eligibility, tidak submit, dan tidak mengirim data pribadi tanpa consent/opt-in profile.

---

## 3. Design brief & arah visual (`frontend-design`)

### 3.1 Brief

- **Subject:** meja kerja/dispatch board personal untuk beberapa akun & banyak persona pencarian kerja yang berjalan terjadwal; bukan "AI SaaS landing page" atau growth dashboard.
- **Audience:** job seeker yang mengelola beberapa target karier; desktop-first, mobile untuk cek inbox/digest.
- **Primary job UI:** lihat profile/akun mana yang punya match baru & status scan; review match + evidence flags/caveat; edit kriteria/profil; buka draft packet; catat keputusan tracker.
- **Mood:** tenang, rapi, **dispatch desk / dossier pribadi**; informasi penting (akun/profile, cadence, flags) tampil sebagai struktur, bukan dekorasi.
- **Bahasa:** bilingual ID/EN; copy UI di katalog terpusat; judul lowongan/company/ID tidak diterjemahkan (`translate="no"`).

### 3.2 Token system

**Color (6 named hex; light theme default):**

| Token | Hex | Peran |
|---|---|---|
| `ink` | `#17262A` | Teks utama/heading/ikon; kontras tinggi |
| `mist` | `#EDF2F0` | Canvas halaman (cool mineral, bukan cream) |
| `surface` | `#FBFDFC` | Panel/form/row surface |
| `petrol` | `#1F5C63` | Primary action, link, active profile, focus ring |
| `ochre` | `#A76B2B` | Highlight scan/cadence/new-match; teks kecil pakai varian gelap yang lolos AA |
| `madder` | `#8E3B46` | Warning/destructive/flag kuat; selalu dengan ikon/teks |

- Derived: `line #C5D3CE`, `muted #5A6B6F`; status success/info dicek kontras AA (4.5:1 normal, 3:1 besar).
- Tanpa gradient dekoratif/shadow-heavy; pemisahan pakai border tipis, spacing, tipografi. Fokus: `:focus-visible` outline `2px solid petrol`, `outline-offset: 2px`.
- Dark mode: fase tema terpisah; bila ditambah wajib token pair, `color-scheme: dark`, `<meta name="theme-color">`, style native `<select>`.

**Type:**

| Peran | Family | Catatan |
|---|---|---|
| Display/heading | **Bricolage Grotesque** (fallback system sans) | Judul halaman/profile; line-height 1.1–1.2; `text-wrap: balance`; tidak ALL CAPS |
| Body/UI | **IBM Plex Sans** (fallback system sans) | Form/tabel/tombol; line-height 1.5; prose max 68ch |
| Data/code | **IBM Plex Mono** | Hanya job ID, URL, raw flag/query params; bukan label kecil umum |

Skala tipe 12/13/14/16 (base)/20/26/34/44px; weight 400/500/600; `font-variant-numeric: tabular-nums` untuk angka umur/skor/count.

**Spacing/radius/elevation:** spacing 4/8/12/16/24/32/48/64; radius per peran: `2px` tag/status, `6px` kontrol, `10px` panel/overlay; shadow hanya overlay/sheet dengan opacity rendah.

### 3.3 Layout concept — "Dispatch Desk"

- **Account/Profile Switcher** di header (menampilkan akun aktif + profile aktif); di mobile menjadi selector.
- **Profile Shelf** horizontal di atas: kartu/segmen profile milik akun aktif dengan nama, target singkat, unread count, last/next scan; profile aktif jelas.
- **Scan Strip** (satu-satunya elemen "berani"): ruler cadence per profile/source, status scan terakhir, warning (`ignored_params`, rate limit, caveat sumber), jumlah match baru. Animasi hanya saat scan mulai/selesai; hormati `prefers-reduced-motion`.
- **Dispatch Board (Home):** lane per Profile (horizontal scroll di desktop jika banyak; stack di mobile) berisi criteria chips, status scan, 3 match terbaru, CTA "Open inbox"/"Scan now".
- **Inbox per Profile:** daftar match padat (bukan grid kartu seragam) dengan **server-side pagination**; filter bar URL-synced; klik baris membuka **Evidence Sheet** di kanan (drawer/split) berisi provenance, caveat, matched criteria, link, draft preview.
- **Profile Dossier:** dua kolom: kiri section nav (Identity, Criteria, Sources, Schedule & Delivery, Answer bank, LLM, Consent), kanan form; kanan atas brief preview (criteria chips, missing inputs, validasi). Bukan card grid.
- **Tracker:** tabel/list event per profile, paginated, filter status/tanggal, export.
- **Settings:** Sources, Scheduled Jobs, Delivery channels, Data & Privacy/Data Inventory, Accounts (owner only), Language.
- **Alignment:** kiri/ragged right; kolom angka rata kanan; tidak ada centered hero; prose <80 karakter.

**Wireframe ASCII:**

```text
HOME — Dispatch Board (Account A)
┌──────────────────────────────────────────────────────────────────────────────┐
│ remote-jobs-agent  [Account A ▾] [Profile A1 ▾] [Profile A2]   [ID|EN] 👤  │
├──────────────────────────────────────────────────────────────────────────────┤
│ SCAN STRIP  A1: last 10:02 · next 18:00 · 3 new   A2: last 09:40 · 1 warning│
├──────────────────────────────────────────────────────────────────────────────┤
│ PROFILE A1 — Backend Go, ID/APAC              │ PROFILE A2 — Platform Eng.  │
│ criteria chips · remote · max age 7d          │ criteria chips · max age 14d│
│ [Open inbox] [Scan now]                       │ [Open inbox] [Scan]         │
│ ── latest matches ──                          │ ── latest matches ──        │
│ Senior Go Engineer · Example Robotics · 2d    │ Platform Engineer · ...     │
│ flags: aggregator_redirect · remote explicit  │ flags: remote_weak          │
│ [View all 24 →] (paginated inbox)             │ ...                         │
└──────────────────────────────────────────────────────────────────────────────┘

INBOX — Profile A1 (page 1 of 3, 25/page)
┌──────────────────────────────────────────────────────────────────────────────┐
│ Profile Shelf: [A1 ●3] [A2 ●1]                  Scan Strip: last 10:02 ...  │
├───────────────────────────────────────────────┬──────────────────────────────┤
│ Filter: [All] [New] [Needs input] [Saved]    │ EVIDENCE SHEET — Senior Go  │
│ ── Today ──                                   │ Source: freehire             │
│ Senior Go Engineer · Example Robotics         │ Link: aggregator_redirect    │
│ Remote · 2d · go, kubernetes · [Open]         │ Flags: aggregator_redirect   │
│ ...                                           │ Caveats: verify at ATS ...   │
│                                               │ [Preview draft packet]       │
│ Showing 1–25 of 61   [Prev] 1 2 3 [Next]     │                              │
└───────────────────────────────────────────────┴──────────────────────────────┘

PROFILE DOSSIER — Profile A1
┌──────────────────────────────────────────────────────────────────────────────┐
│ Profile A1 / Edit                    Brief: 3 roles · remote ID/APAC · 7d   │
├─────────────────────┬────────────────────────────────────────────────────────┤
│ Identity            │ Display name [Backend Go ID........]                   │
│ Criteria            │ Titles any   [backend, software engineer.......]        │
│ Sources & Schedule  │ Skills any   [go, kubernetes...................]        │
│ Delivery            │ ... inline errors · [Save Changes]                     │
│ Answer bank         │                                                        │
│ LLM & Consent       │                                                        │
└─────────────────────┴────────────────────────────────────────────────────────┘
```

### 3.4 Pagination, daftar, dan pola proper (keputusan desain)

- **Server-side pagination** untuk Inbox, Tracker, Runs, dan daftar lain yang bisa >25 baris: default **25/page**, opsi 20/25/50/100; parameter URL `page`, `per_page`, filter, sort; `per_page` max 100.
- **Navigasi halaman:** `<nav aria-label="Pagination">`; tombol Prev/Next dengan label jelas + nomor halaman dengan ellipsis; halaman aktif `aria-current="page"`; tombol disabled saat tidak tersedia; tampilkan "Showing X–Y of Z" (via `Intl.NumberFormat`); fokus dipindahkan ke heading/list setelah halaman berubah; jangan reset scroll tanpa alasan.
- **Filter/sort/profile change:** reset `page=1`, pertahankan `per_page`; semua state deep-linkable dan bisa di-back/forward; filter chip aktif bisa dihapus; empty state setelah filter berbeda dari empty state awal.
- **Tabel:** header sticky optional yang tidak menutupi fokus; kolom angka rata kanan/tabular-nums; sort state di URL; di mobile tabel menjadi stacked rows/cards dengan label field (bukan horizontal scroll tak sengaja).
- **Long text:** judul/company/lokasi panjang di-truncate/`line-clamp` dengan `min-w-0`; buka detail untuk teks lengkap; tidak ada layout shift saat data masuk (skeleton dengan ukuran stabil).
- **List >100:** jangan render sekaligus; pagination server-side wajib; jika nanti infinite scroll, tetap sediakan pagination/deep-link dan aksesibilitas keyboard.

### 3.5 Review plan terhadap brief

**Dihindari:** cream + serif display + terracotta; near-black + acid green/vermilion; broadsheet hairline/zero-radius; SaaS card kit radius/shadow seragam; eyebrow ALL-CAPS; middle-dot meta; panah di semua CTA. **Dipilih:** palet mineral–petrol–ochre–madder; Bricolage Grotesque + IBM Plex Sans; Dispatch Desk dengan Profile Shelf + Scan Strip sebagai satu elemen bold; sisanya tenang; struktur lane/daftar/dossier + pagination server-side. **Prinsip:** profile-first, caveats are content, quiet surfaces/loud evidence, sentence clarity.

**Copy/voice:** bilingual ID/EN; heading/tombol Title Case (Chicago) sesuai `web-design-guidelines`; body sentence case; tombol menyebut aksi konkret ("Save Changes"/"Simpan Perubahan", "Scan Now"/"Scan Sekarang"); error menyebut penyebab + langkah perbaikan; tanpa all-caps label.

---

## 4. Rencana engineering (`frontend-ui-engineering` + keamanan)

### 4.1 Stack & struktur file (keputusan)

**Rekomendasi secure/proper:** Python service layer + **FastAPI + Uvicorn + Jinja2 + HTMX/minimal JS + SQLite**; font/aset self-host (tanpa CDN), tanpa build step Node.
- Dependency runtime yang dibenarkan: `fastapi`, `uvicorn`, `jinja2`, `python-multipart` (form upload), `argon2-cffi` (password hashing Argon2id), `cryptography` (AES-GCM untuk field/file sensitif); test: `httpx` (FastAPI TestClient). Core V0 tetap stdlib-first; dependency hanya di layer `web/`/security.
- Server default bind `127.0.0.1`; untuk LAN/hosted di belakang reverse proxy TLS (Caddy/Nginx) dengan `TrustedHostMiddleware`/proxy headers hanya dari proxy tepercaya. Tanpa CDN/telemetry eksternal default; CSP ketat, aset lokal.
- Alternatif tanpa dependency baru (`http.server`) ditolak untuk multi-akun/auth karena risiko CSRF/session/form handling; jika user menolak dependency, itu keputusan baru dengan threat model terpisah.

Struktur konseptual:

```text
src/remote_jobs_agent/
  core V0: models.py criteria.py pipeline.py report.py tracker.py sources/
  auth/
    passwords.py         # Argon2id hash/verify; rate limit login
    sessions.py          # server-side session token (hash di DB), CSRF, expiry
  services/
    accounts.py          # account CRUD/invite/roles; isolasi ketat by account_id
    profiles.py          # CRUD Profile per akun; import/export criteria v1/v2
    scan.py              # ScanOrchestrator: fetch plan, cache, rate limit, per-profile matches
    agent.py             # LLM provider + AgentOrchestrator (query planner/explain/draft)
    inbox.py             # unread, digest, status lokal per profile
    drafts.py            # draft packet review-only per profile/job
    delivery.py          # in-app digest; optional email/webhook (local secrets)
    privacy.py           # data inventory, export, delete, retention cleanup
  storage/
    db.py                # SQLite schema/migrasi; connection per request; WAL; FK
    repositories.py      # semua query wajib account_id; append-only tracker_events
  web/
    app.py               # FastAPI routes lokal; CSRF/Origin/Host checks; security headers
    templates/           # base, dispatch_board, profile_dossier, inbox, job_detail,
                         # tracker, settings, data_privacy, auth pages, partials/
    static/              # tokens.css, app.css, app.js minimal; fonts self-host
    i18n/                # messages id.json + en.json; helper locale/Intl
  scheduler.py           # worker lokal: lock DB, cadence per profile, delivery digest
```

**Komponen UI utama:** `AppShell`, `AccountProfileSwitcher`, `ProfileShelf`, `ScanStrip`, `ProfileBrief`, `ProfileDossierForm`, `MatchList`/`MatchRow`, `EvidenceSheet`, `DraftPacketPreview`, `TrackerTable`, `Pagination`, `FilterBar`, `EmptyState`, `ErrorState`, `LoadingSkeleton`, `InlineFieldError`, `ConfirmDialog`, `LiveRegion`, `DataInventoryPage`. Presentational component menerima data; container/service fetch data; pisahkan fetching dari presentasi.

### 4.2 Multi-akun, auth, dan isolasi data

- **Akun & role:** `Account` (email/username unik, `password_hash` Argon2id, `role` owner/member, `locale`, status aktif/disabled, `consent_versions`). First-run membuat **owner**; pendaftaran publik default **off** (owner membuat undangan/akun member); untuk hosted nanti bisa email verification/reset via email.
- **Sesi:** token acak 256-bit dikirim di cookie `HttpOnly`, `SameSite=Lax` (atau Strict), `Secure` saat HTTPS; yang disimpan di DB hanya hash token; expiry idle (mis. 12 jam) + absolut (mis. 7 hari); logout/disable revoke semua sesi; rotasi sesi saat login.
- **CSRF & origin:** token CSRF per sesi untuk semua request state-changing (POST/PUT/PATCH/DELETE); validasi `Origin`/`Host`; `TrustedHostMiddleware`; tidak ada endpoint GET yang mengubah state.
- **Login security:** rate limit/backoff per akun+IP, lockout sementara, pesan error seragam (tidak membocorkan email ada/tidak), Argon2id parameter wajar, password reset lokal oleh admin/owner untuk V0.5; audit login/security event tanpa password/PII sensitif.
- **Isolasi data:** semua tabel data punya `account_id` (Profile, ScanRun, Match, Draft, TrackerEvent, Delivery, LLMUsage) dan semua query repository wajib filter `account_id` dari sesi; akses profile milik akun lain → 404 (bukan 403 yang membocorkan keberadaan). Test lintas-akun wajib.
- **Enkripsi at-rest:** field sensitif (contact/answer bank/work authorization/salary expectation) dan file CV disimpan terenkripsi AES-GCM dengan kunci per-install di OS keyring atau file secret 0600/env (`RJA_DATA_KEY`), dibungkus per-account data key; password hanya hash; session token hanya hash; kunci tidak pernah di DB/export/git/log. Threat model: local disk compromise; backup lokal terenkripsi; kehilangan kunci = data sensitif tidak bisa dipulihkan (dokumentasikan).
- **Headers/keamanan web:** CSP (`default-src 'self'`; script self/nonce untuk HTMX/JS lokal), `X-Content-Type-Options: nosniff`, `Referrer-Policy: same-origin`, `frame-ancestors 'none'`, HSTS hanya saat HTTPS; rate limit request; upload CV dibatasi tipe/ukuran dan disimpan di luar webroot.
- **File permissions:** direktori data `0700`, DB/file `0600`, CV `0600`; `.gitignore` tetap memblokir `data/`, `profiles/`, `out/`, `.env*`, `criteria.json`, `candidate_profile.json`.

### 4.3 State management & form

- **Server state** = sumber kebenaran (SQLite/files/services); UI tidak menyimpan salinan permanen.
- **URL state** = account/profile aktif, filter (`status`, `freshness`, `link_kind`, `q`), sort, `page`, `per_page`, job terbuka (`?job=...`), tab dossier; deep-linkable dan back/forward jalan.
- **Local UI state** minimal: form dirty, dialog buka/tutup, focus; submit disabled hanya saat request mulai lalu spinner; error inline + fokus ke error pertama; `beforeunload`/route guard untuk unsaved changes.
- **Form:** label eksplisit, `autocomplete` + `name` semantik, `type`/`inputmode` tepat, `autocomplete="off"` untuk field non-auth, tidak blok paste, checkbox/radio satu hit target, placeholder diakhiri `…` + contoh; pesan validasi dari server (`criteria.py`) dipetakan ke field.
- **Destructive actions:** hapus profile/akun/reset data wajib confirm modal atau undo window; export data tersedia sebelum hapus; hapus akun menghapus profile/matches/drafts/tracker/sessions/files sesuai retensi.

### 4.4 Data model & storage SQLite

- `accounts` (id, email, password_hash, role, locale, disabled_at, consent_versions, created_at, updated_at).
- `sessions` (id, account_id, token_hash, csrf_token, created_at, last_seen_at, expires_at, revoked_at).
- `profiles` (id, account_id, name, slug, identity_json encrypted?, criteria_json v2, sources, schedule_json, delivery_json, llm_settings, archived_at, created_at, updated_at) — field sensitif dienkripsi, `criteria_json` boleh plaintext (bukan PII) untuk export.
- `profile_data_encrypted` / kolom terenkripsi untuk contact/answer bank/work auth/salary/education; `resume_files` metadata + file terenkripsi di `data/accounts/<id>/`.
- `scan_runs` (id, account_id, trigger, started_at, finished_at, status, source summary, warnings, rate_limit, error, llm_usage).
- `jobs` (shared per source/source_id + normalized fields + provenance subset; bukan PII) dan `profile_matches` (profile_id, run_id, job_id, rank, flags, matched skills/titles, status, unread).
- `draft_packets` (profile_id, job_id, content/path, generated_by `deterministic|llm`, review_required bool, created_at).
- `tracker_events` (append-only: account_id, profile_id, event, job_id, status, timestamp, metadata non-PII).
- `llm_usage` (account_id, profile_id, model, prompt_tokens, completion_tokens, cached, created_at) untuk budget/audit; isi prompt sensitif tidak disimpan default (atau disimpan terenkripsi bila user opt-in debug).
- `delivery_settings` / `notification_queue` lokal (in-app; optional email/webhook dengan secret terenkripsi).
- Migrasi schema berversi; backup/export JSON/ZIP (tanpa secret/kunci); data retention cleanup job.

### 4.5 Criteria schema v2 (backward-compatible)

Schema v2 tetap menerima v1; field baru opsional; unknown keys fail dengan pesan jelas; tidak ada free-text yang dieksekusi sebagai kode/query.
- **Inti v1:** `version`, `titles_any`, `titles_exclude`, `skills_any`, `skills_all`, `seniority`, `remote` (`worldwide_only`, `countries`, `regions`), `max_age_days`, `exclude_sources`, `exclude_agencies`, `limit` (1–100).
- **Tambahan v2 (best practice):** `salary_min`, `salary_currency` (bila source mendukung; lokal cek salary, kalau tidak ada flag `salary_unknown`), `employment_type`, `exclude_companies`, `exclude_keywords`. Setiap field dipetakan ke filter source hanya jika didokumentasikan (mis. freehire `salary_min`, `salary_currency`, `employment_type`, `company_type_exclude`); **local post-filter tetap otoritatif** untuk title/skill/exclusion/age/location.
- **LLM-generated criteria:** boleh diusulkan oleh agent, tetapi harus dikembalikan sebagai JSON tervalidasi schema v2 dan **ditampilkan ke user untuk dikonfirmasi** sebelum disimpan; LLM tidak bisa menambah field/query di luar schema.
- Validasi/error jelas; versioning; import/export `criteria.json`.

### 4.6 Scan orchestrator + scheduler + delivery

- `ScanOrchestrator.run(account_id, profile_ids=None, trigger)`:
  1. Kumpulkan profile aktif + source config; opsional panggil LLM query planner (validasi schema; fallback plan deterministik dari criteria).
  2. Susun fetch plan global yang **menggabungkan** kebutuhan profile; cek global rate limiter + cache; V0.5 satu request bounded per source per run (cap 100, overfetch 3× `limit`), parameter documented saja.
  3. Fetch freehire/zeroghostjobs/ATS-read-only sesuai allowlist; simpan warnings/`ignored_params`/rate_limit/source_meta di `scan_runs`.
  4. Normalize job pool; untuk tiap profile jalankan `pipeline.run_pipeline(pool, criteria, as_of=run_time)`; simpan `profile_matches`, stats, excluded/duplicates ringkas.
  5. LLM explanation/digest/draft opsional (batch, budget, cache by content hash) → simpan hasil dengan label `llm_generated` + review_required.
  6. Inbox/unread/digest update per profile; tracker event `scan` (non-PII).
- **Rate limit/backoff:** freehire guest 300 req/60s, page max 100, nginx 2 req/s untuk `offset`/`company_slug`; berhenti/backoff saat 429 (`Retry-After` bila ada); jangan parallel agresif; User-Agent `remote-jobs-agent/...`; tidak scrape.
- **Scheduler:** cadence per profile `manual` / every N minutes (minimum wajar) / daily / weekly + timezone + jam; satu worker lokal dengan DB lock (tidak overlap bila ada scan manual); `scan_runs` status queued/running/succeeded/failed; timeout + retry terbatas untuk error transient; pause/resume per profile; log next/last run.
- **Delivery configurable:** default in-app inbox/unread + halaman digest; opsi email (SMTP lokal, secret di keyring/env) dan webhook/Telegram (secret terenkripsi) diatur per profile; hanya mengirim **ringkasan untuk user**, tidak pernah mengirim email ke employer/lamaran; retensi digest/queue diatur; opt-in + test delivery; kegagalan delivery tidak membatalkan scan.

### 4.7 Sumber free & allowlist (keputusan)

- **V0.5:** `freehire` public API (`GET /api/v1/jobs/search` saja; tanpa `/api/v1/go/`, tanpa paid `/data/jobs/*`) + `zeroghostjobs` raw `jobs.json`.
- **Fase berikut (free, documented public read-only):** Greenhouse Job Board API (`boards-api.greenhouse.io` GET), Ashby Public Job Posting API (`api.ashbyhq.com` GET), Lever Postings API (`api.lever.co` GET), SmartRecruiters postings API (`api.smartrecruiters.com` GET) — hanya untuk board token yang dikonfigurasi; tetap fixture-first, rate limit/ToS/robots masing-masing. Tidak ada scraping HTML atau API pihak ketiga berbayar.
- **Domain allowlist/anti-SSRF:** hanya scheme `https`, host exact allowlist (plus path rules); blokir IP private/loopback/link-local/metadata; jangan follow redirect ke host di luar allowlist; tidak fetch URL yang diberikan user mentah-mentah; `apply_url` hanya ditampilkan/dibuka lewat klik user, tidak di-fetch otomatis; cara `freehire.me/api/v1/go/` tetap dilarang.
- **Source registry:** adapter interface `Source` + metadata capabilities/rate limits/caveats; tests offline fixture; live smoke opt-in; `meta.ignored_params`/error surfaces ke UI.

### 4.8 Data inventory, privacy, retensi (wajib ditampilkan di UI)

Halaman **Settings → Data & Privacy** dan onboarding menampilkan daftar data yang disimpan, lokasi lokal, tujuan, retensi, export/delete:

| Data | Isi | Lokasi | Retensi / kontrol |
|---|---|---|---|
| Akun | email/username, role, locale, password hash Argon2id, consent_version/timestamp | SQLite lokal | selama akun aktif; hapus akun = hapus data terkait |
| Sesi & keamanan | hash token sesi, CSRF token, expiry, audit login | SQLite lokal | sesi expire (idle 12 jam/absolut 7 hari); audit 90 hari (configurable) |
| Profil | nama profile, identitas/kontak yang diisi user, lokasi/timezone, link, work authorization, salary expectation, answer bank, CV/resume | SQLite + file lokal terenkripsi, path di `data/` gitignored | sampai profile dihapus; export/delete tersedia; enkripsi at-rest |
| Kriteria & preferensi | criteria v2, sumber, schedule, delivery, setting LLM/consent | SQLite/JSON export | sampai diubah/dihapus |
| Artefak lamaran | draft packet, catatan, tracker events/status, saran LLM (berlabel) | SQLite + `out/`/`data/` lokal | sampai dihapus; append-only event log; bukan bukti submit |
| Data scan/lowongan | job publik, provenance, flags/caveat, run metadata, warnings, rate-limit, LLM usage/cache | SQLite/cache lokal | job cache default 30 hari (configurable); bukan PII user |
| Secret | API key OpenCode Go, kredensial SMTP/webhook, kunci enkripsi | OS keyring / env / file 0600 | tidak di DB/export/git/log; rotasi/hapus manual |
| Log aplikasi | error/security event tanpa PII/secret | file log lokal | rotasi; redaksi ketat; default tanpa telemetry/cloud sync |

**Best practices:** data minimization, consent eksplisit sebelum simpan CV/answer bank/LLM, default no cloud sync/telemetry, export JSON/ZIP, delete akun/profile menghapus file terkait, CSP/security headers, backup lokal terenkripsi opsional, tidak ada PII di test/fixture/git/log. Pengiriman data ke LLM provider dijelaskan eksplisit di UI (field apa yang dikirim, opt-in per profile/akun).

### 4.9 LLM Agent layer (OpenCode Go, `deepseek-v4.1-flash`)

**Keputusan user:** LLM boleh dipakai dan menjadi bagian utama agent mencari job; gunakan langganan **OpenCode Go** yang sedang berjalan; model **wajib `deepseek-v4.1-flash`**; no paid provider baru.

- **Provider config lokal:** adapter `LLMProvider` membaca kredensial OpenCode Go dari env/keyring (`OPENCODE_GO_API_KEY`/base URL; tidak pernah di git/DB/log); **model allowlist hanya `deepseek-v4.1-flash`** — request model lain ditolak; tidak ada fallback ke model lain. Jika subscription/endpoint tidak tersedia, app fallback ke mode deterministik tanpa LLM dan menampilkan status.
- **Peran agent (terbatas & tervalidasi):**
  1. **Query planner:** dari criteria/profile, menghasilkan JSON plan `{source, filters}` yang hanya memakai parameter/enum/range yang didokumentasikan adapter; divalidasi schema/kode; user bisa lihat/edit. Tidak boleh menghasilkan URL/HTTP call/aksi submit.
  2. **Match explanation/ranking assist:** menjelaskan kenapa job cocok/tidak berdasarkan field job yang ada; output JSON harus merujuk `job_id` milik pool + alasan yang bisa dicek; tidak mengarang fakta lowongan. Ranking deterministik tetap default; LLM boost opsional dengan fallback deterministik.
  3. **Draft suggestion:** saran ringkasan/cover letter/jawaban hanya dari data profil yang diberikan user; **selalu ditandai AI-generated + review-required**; tidak pernah mengisi/mengarang work authorization, salary, legal attestation, atau jawaban yang tidak ada di answer bank; tidak pernah submit.
- **Guardrail & biaya:** budget per run/akun (max calls/tokens; configurable), cache berdasarkan hash job+profile+prompt, batch untuk efisiensi, usage dicatat di `llm_usage` lokal, rate limit/backoff, tidak ada background loop tanpa batas. Prompt injection defense: konten lowongan/deskripsi diperlakukan sebagai data tidak tepercaya, bukan instruksi; output divalidasi; tidak ada tool di luar fungsiallowlist (fetch source read-only/deterministik).
- **Privasi:** LLM opt-in per akun/profile; UI menjelaskan field apa yang dikirim ke OpenCode Go; default minimize (kirim job text + criteria; profil/CV/answer bank hanya jika user mengizinkan); jangan kirim secret/session/credential; log prompt/respon default tidak menyimpan PII (opsional debug terenkripsi).
- **Testing:** mock `LLMProvider` di test offline (tidak ada network/LLM call default); test schema rejection (model salah, query plan invalid, output mengarang job_id), budget/cache, fallback deterministik; live LLM smoke opt-in manual.
- **Integrasi fase:** Phase 2 menyiapkan provider/agent + tests mock; Phase 3 UI menampilkan agent run/explanation/draft berlabel; default app tetap bisa berjalan tanpa LLM.

### 4.10 Approval workflow & ATS/domain allowlist

- **V0.5/V1:** tidak ada endpoint submit; draft packet review-only; user klik link apply ATS manual. Approval state machine lokal: `shortlisted → draft_preview → needs_user_input → ready_for_manual_action → user_reported_applied` (hanya ditandai user setelah submit nyata; bukan klaim otomatis).
- **V2 (fase terpisah setelah review desain/consent/ToS):** approval eksplisit per lamaran dicatat (account_id, profile_id, job_id, draft_version, timestamp, user action); rekomendasi tetap user yang menekan submit di ATS; tidak ada batch unattended; CAPTCHA/OTP/consent/legal attestation ditangani user; bukti konfirmasi disimpan lokal (tanpa PII berlebih).
- **Allowlist domain:** daftar host read-only di config (freehire, raw.githubusercontent.com zeroghostjobs, ATS publik terpilih); validasi URL sebelum fetch (HTTPS, host exact/path, blok private IP/redirect); `apply_url` freehire redirect hanya ditampilkan sebagai tautan untuk user; browser automation di fase V1 hanya untuk domain ATS yang di-allowlist + review; JANGAN pernah fetch `/api/v1/go/`, `/data/jobs/*` tanpa plan, atau halaman form otomatis di V0.5.
- **Freehire paid plan:** skip; catat `aggregator_redirect` + caveat; jika nanti butuh original link, keputusan terpisah.

### 4.11 Accessibility, responsive, performance, testing

- **WCAG 2.2 AA:** heading hierarkis, skip link, semantic HTML (`button`, `a`, `label`, `table`), keyboard semua kontrol, focus-visible, focus trap/Esc sheet/dialog, `aria-live="polite"` async/toast, icon-only `aria-label`, dekoratif `aria-hidden`, alt text, kontras ≥4.5:1/3:1, status tidak hanya warna; dialog aksesibel (`<dialog>`/role, restore focus).
- **Responsive:** mobile-first; test 320/768/1024/1440; Profile Shelf → selector/stack; table → stacked rows; touch target ≥44px; `touch-action: manipulation`; safe-area padding (`env(safe-area-inset-*)`).
- **Performance:** server-side pagination default 25/page (max 100) untuk list besar; tidak render >50 item sekaligus tanpa pagination/virtualisasi; no layout reads in render; preload font kritis + `font-display: swap`; gambar explicit width/height + lazy below fold; animation transform/opacity; `prefers-reduced-motion` wajib; HTMX/minimal JS hindari bundle besar.
- **States:** loading skeleton/`aria-busy`; error dengan retry + langkah perbaikan; empty state kontekstual (belum ada profile vs filter kosong vs scan belum jalan); success toast/`aria-live`; 403/404 konsisten tanpa bocor data akun lain.
- **Testing:** unit test service/auth/storage/scan/agent mock offline; integration test route/form/CSRF/session/isolation akun/validasi/pagination/URL state/i18n; test keyboard, fokus, reduced motion, responsive; axe/Playwright opt-in; fixture sintetis; `uv run pytest` + `uv run ruff check .` tiap slice; live LLM/source smoke manual opt-in (bukan CI).

---

## 5. Plan compliance `web-design-guidelines`

**Sumber aturan:** fetch ulang sebelum review/build dari <https://raw.githubusercontent.com/vercel-labs/web-interface-guidelines/main/command.md> (di-fetch 2026-12-19; 191 baris). Output review wajib format **`file:line` terse** per file; skip explanation kecuali fix non-obvious. Karena belum ada kode UI, ini adalah pre-build checklist + Definition of Done tiap PR UI. Audit `web-design-guidelines` juga akan dijalankan ulang saat implementasi Phase 1/3.

### 5.1 Gate review per PR/slice

1. Fetch fresh `command.md` (wajib fresh sesuai skill).
2. Baca semua file UI yang berubah (template, CSS/JS, route/komponen).
3. Audit semua kategori §5.2 + anti-pattern §5.3; tulis temuan `file:line`; **tidak merge** sebelum temuan high-signal selesai atau diputuskan user.
4. Jalankan test offline + keyboard/focus/reduced-motion/responsive smoke + axe/console check jika tersedia; screenshot review 320/768/1024/1440.

### 5.2 Checklist wajib (dipetakan ke komponen/route)

| Kategori | Aturan | Penerapan |
|---|---|---|
| **Accessibility** | icon-only `aria-label`; input `label`/`aria-label`; keyboard handler; `button` untuk aksi, `a` untuk navigasi (bukan `div onClick`); `alt`/decorative `aria-hidden`; async update `aria-live="polite"`; semantic HTML sebelum ARIA; heading hierarkis + skip link; `scroll-margin-top` anchor; media caption/transcript | `AppShell`, `Pagination`, `EvidenceSheet`, `ConfirmDialog`, forms |
| **Focus states** | fokus terlihat (`focus-visible` ring), jangan `outline: none` tanpa pengganti; `:focus-visible` > `:focus`; `:focus-within` compound; sticky header/overlay tidak menutupi fokus | `tokens.css`, header sticky, sheet/dialog |
| **Forms** | `autocomplete` + `name`; `type`/`inputmode`; jangan blok paste; label clickable; `spellCheck=false` untuk email/kode/username; checkbox/radio satu hit target; submit enabled sampai request mulai + spinner; error inline + fokus error pertama; placeholder `…` + contoh; `autocomplete="off"` non-auth; warning navigasi unsaved | `ProfileDossierForm`, login/invite form, `FilterBar`, `InlineFieldError` |
| **Animation** | hormati `prefers-reduced-motion`; hanya `transform`/`opacity`; jangan `transition: all`; `transform-origin` benar; SVG `<g>` `transform-box: fill-box`; animasi interruptible; autoplay motion >5s butuh kontrol; muted loop berhenti saat reduced motion | `ScanStrip` (satu-satunya animasi terencana) |
| **Typography** | `…` bukan `...`; curly quotes; NBSP unit/⌘K/brand; loading `…`; `font-variant-numeric: tabular-nums`; `text-wrap: balance`/`pretty` | semua copy/statistik/umur/skor |
| **Content handling** | long text truncate/line-clamp/break-words; flex child `min-w-0`; empty state; uji judul/company panjang | `MatchRow`, `EvidenceSheet`, `DraftPacketPreview`, `TrackerTable` |
| **Images** | `<img>` width/height eksplisit; below-fold `loading="lazy"`; above-fold `fetchpriority="high"` | logo/avatar/ilustrasi |
| **Performance** | list >50 paginate/virtualize; no layout reads in render; batch DOM reads/writes; controlled input murah; preconnect aset; font preload + swap; video bukan GIF; loop pendek fallback/reduced-motion | `MatchList`, `TrackerTable`, font/CSS |
| **Navigation & state** | URL mencerminkan state (filter/tab/page/sort/panel terbuka); link `<a>` (Cmd/Ctrl+click); deep-link stateful UI; destruktif confirm/undo; pagination `nav aria-label`, `aria-current="page"`, Prev/Next disabled benar, fokus pindah ke heading/list setelah halaman berubah | semua route/profile/filter/pagination |
| **Touch & interaction** | `touch-action: manipulation`; tap highlight disengaja; `overscroll-behavior: contain` sheet/modal; atur `overscroll-behavior` fine pointer; drag punya alternatif keyboard/tap; `autoFocus` jarang | mobile layout, `EvidenceSheet`, dialog |
| **Safe areas & layout** | `env(safe-area-inset-*)` full-bleed; tidak ada horizontal scrollbar tak sengaja; flex/grid bukan JS measurement | mobile header/sheet |
| **Dark mode** | jika aktif: `color-scheme: dark`, `<meta name="theme-color">` cocok, native `<select>` background/color eksplisit | fase tema (light dulu; dark ditambah dengan token pair) |
| **Locale & i18n** | `Intl.DateTimeFormat`/`Intl.NumberFormat`; bahasa dari `Accept-Language`/setting akun; identifier/judul/company `translate="no"`; pesan ID/EN terpusat | semua tanggal/angka/salary/label |
| **Hydration safety** | input `value` + `onChange` (atau uncontrolled `defaultValue`); date/time aman SSR/client; `suppressHydrationWarning` hanya perlu | template/JS |
| **Hover & interactive states** | button/link punya hover; hover/active/focus lebih kontras | `tokens.css`, kontrol |
| **Content & copy** | active voice; Title Case heading/button; numerals untuk count; error menyebut langkah perbaikan; second person; `&` saat space-constrained | copy ID/EN |

### 5.3 Anti-pattern blocklist (wajib nol temuan)

`user-scalable=no`/`maximum-scale=1`; `onPaste` + `preventDefault`; `transition: all`; `outline: none` tanpa focus-visible; navigasi `onClick` tanpa `<a>`; `<div>/<span>` click handler; `<img>` tanpa dimensi; array besar `.map()` tanpa pagination/virtualisasi; input tanpa label; icon button tanpa `aria-label`; format tanggal/angka hardcoded; `autoFocus` tanpa alasan; animated GIF bila video cocok; gesture-only tanpa alternatif; error generik tanpa langkah perbaikan; `scroll` focus hidden di bawah sticky header.

### 5.4 Bukti verifikasi PR UI

- Output audit `web-design-guidelines` (`file:line`) + catatan pass/fix.
- `uv run pytest`, `uv run ruff check .`, test UI/route/auth/pagination/i18n relevan.
- Screenshot desktop 1440px + mobile 320px tiap halaman kunci; keyboard tab order; reduced-motion check; console/axe check jika tersedia.
- Tidak ada network/LLM call di default tests; tidak ada endpoint submit/apply.

---

## 6. Roadmap implementasi + acceptance gates

### Phase 0 — Keputusan produk & desain (SELESAI)

- Keputusan §0 sudah dikunci user; tidak ada pertanyaan blocking.
- Asumsi teknis yang diverifikasi saat implementasi: endpoint/auth OpenCode Go untuk model `deepseek-v4.1-flash` (via env/keyring, tidak ditulis di chat/log); detail SMTP/webhook delivery dipilih saat implementasi channel.

### Phase 1 — Design foundation, i18n, static prototype (UI saja, synthetic)

- Bangun token CSS + i18n `id`/`en` + komponen/halaman statis (Dispatch Board, Profile Dossier, Inbox + Evidence Sheet, Draft Preview, Tracker, Settings/Data & Privacy, Auth pages) memakai seed sintetis tanpa network.
- Terapkan keputusan desain §3, pagination server-side mock, responsive 320/768/1024/1440, keyboard/focus/reduced-motion.
- Audit `web-design-guidelines` awal; screenshot review.
- **Gate:** prototype bisa direview di browser lokal; tidak ada pelanggaran high-signal; tidak ada PII nyata; dua bahasa tampil benar.

### Phase 2 — Core services, auth multi-akun, storage, privacy, LLM adapter

- `accounts/auth/sessions/CSRF` + isolasi `account_id`; SQLite schema/migrasi; profile CRUD; criteria v2 + import/export; data inventory/export/delete; enkripsi field/CV; security headers/rate limit.
- `ScanOrchestrator` (fetch plan, cache, rate limit, per-profile matches) + `agent.py` provider OpenCode Go model `deepseek-v4.1-flash` + structured query planner/explain/draft dengan mock test; fallback deterministik; budget/cache/`llm_usage`.
- Test offline service/auth/isolation/route/agent schema rejection/no submit.
- **Gate:** CLI V0 semua test lulus; test multi-akun/auth/isolasi/CSRF/enkripsi lulus; LLM mock lulus; tidak ada network/LLM call di default tests; tidak ada endpoint submit/PII di git.

### Phase 3 — Web UI fungsional + scan manual + agent + pagination + i18n

- Hubungkan UI ke service: login/akun/Profile Dossier/Scan Now/Profile Shelf/Scan Strip/Inbox/Evidence/Draft/Tracker/Data & Privacy; filter/sort/pagination URL-synced; form validation; LLM explanation/draft berlabel AI review-required; fallback tanpa LLM.
- Audit `web-design-guidelines` per PR + axe/keyboard/responsive/i18n tests + screenshot review.
- **Gate:** 2+ akun dengan 2+ profile masing-masing bisa scan fixture/live read-only, melihat match terisolasi per profile, membuka draft, mencatat skip/save; pagination/filter/deep-link/i18n jalan; caveat/flags/rate-limit/ignored_params tampil; test/ruff lulus; tidak ada submit.

### Phase 4 — Scheduler configurable + delivery

- Scheduler per profile (manual/interval/daily/weekly/timezone), DB lock anti-overlap, fetch plan global + rate limiter/cache, retry/backoff/429; in-app digest/unread; optional email SMTP/webhook dengan secret lokal + consent; pengaturan pause/resume; test fake clock/fixture.
- **Gate:** scan periodik tidak melampaui freehire 300 req/60s; 429 ditangani; profile/akun terisolasi; digest in-app benar; optional delivery gagal tidak merusak scan; test offline lulus.

### Phase 5 — Opsional/deferred (butuh keputusan terpisah)

- Hosted multi-user/internet-facing: TLS/reverse proxy, email verification/reset, backup/retention/privasi/hukum, audit eksternal; desain delta terpisah.
- Adapter read-only ATS publik free (Greenhouse/Ashby/Lever/SmartRecruiters) untuk link direct/verifikasi.
- V1 assisted preparation: browser form preview/autofill dengan sesi user, tanpa submit; CAPTCHA/OTP/consent/attestation user; approval per lamaran.
- V2 approved submission: hanya setelah desain/consent/ToS review eksplisit.
- Freehire paid plan/Jobbie managed auto-apply: **not now**; hanya keputusan terpisah di masa depan.

---

## 7. Ringkasan keputusan & hal non-blocking

**Sudah diputuskan:** multi-akun + banyak profile per akun; bilingual ID/EN (fallback EN); desain Dispatch Desk dipilih planner; stack FastAPI/Jinja2/HTMX/SQLite secure; data sintetis dulu; schedule/delivery configurable; sumber free documented APIs; Jobbie & freehire paid skip; data inventory wajib; privacy/retensi best practice; criteria v2 best practice; approval HITL; allowlist/anti-SSRF; LLM pakai OpenCode Go + `deepseek-v4.1-flash` saja.

**Tidak ada pertanyaan blocking.** Saat masuk implementasi Phase 2, konfigurasi OpenCode Go (endpoint/key) dibaca dari env/keyring yang tersedia di mesin user tanpa meminta secret di chat; pilihan channel delivery eksternal (email SMTP/webhook/Telegram) dapat diaktifkan/diatur di Settings saat Phase 4.

---

## 8. Sumber acuan

- `docs/research/remote-jobs-web-app-e2e-2026-12-19.md` (riset Jobbie + flow multi-profile)
- `docs/research/remote-jobs-app-concept-2026-12-19.md`
- `README.md`, `spec/SPEC-v0.md`, `docs/architecture.md`, `tasks/plan.md`
- `src/remote_jobs_agent/*`, `tests/*` (core V0 yang dipakai ulang)
- Vercel Web Interface Guidelines: <https://raw.githubusercontent.com/vercel-labs/web-interface-guidelines/main/command.md> (di-fetch 2026-12-19)
- Freehire API docs/robots/terms: <https://freehire.me/docs/api>, <https://freehire.me/robots.txt>, <https://freehire.me/terms>
- Jobbie primary docs: <https://jobbie.bot/terms>, <https://jobbie.bot/privacy>, <https://jobbie.bot/pricing>, <https://enterprise.jobbie.bot/enterprise-docs/jobbie-api.md>
- Keputusan user 2026-12-19: multi-account/profile, bilingual, stack secure, synthetic, schedule/delivery configurable, free sources, no Jobbie paid, data inventory, LLM OpenCode Go `deepseek-v4.1-flash`.
