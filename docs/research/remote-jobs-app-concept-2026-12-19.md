# Ide & Arsitektur App — dari V0 dry-run ke aplikasi remote-jobs-agent (snapshot 2026-12-19)

> **Historical snapshot (2026-12-19).** This file records research/planning/audit evidence
> as of that date/commit, not a current contract. Current guides: [docs index](../README.md),
> [architecture](../architecture.md), [user-flow](../user-flow.md); counts/labels may have
> changed since this snapshot.

**Pertanyaan:** "$research secara sekarang berarti secara ide gimana jadi appnya?" — dengan kondisi repo saat ini, bagaimana ide/ bentuk aplikasi yang masuk akal dan jalur bertahap dari V0 dry-run ke app yang bisa dipakai?

**Snapshot:** 2026-12-19; repo `remote-jobs-agent` di commit `35bc178` (V0 dry-run T2–T7 selesai).
**Metode:** membaca artefak repo (README, SPEC, architecture, tasks, kode `src/remote_jobs_agent/`, tests) lalu verifikasi read-only ke sumber primer (freehire robots/terms/API docs, docs Greenhouse/Ashby/Lever, robots Ashby, satu sampel halaman job publik Greenhouse). Tidak ada login, submit lamaran, pembuatan akun, paid API, atau scraping `/api/v1/go/`.
**Batas klaim:** ini catatan konsep/arsitektur, bukan implementasi dan bukan jaminan liveness/lowongan valid. Sampel verifikasi kecil (mis. 1 halaman job Greenhouse) dan tidak mewakili semua ATS/tenant.

> **Update keputusan user (2026-12-19):** snapshot ini adalah konsep awal. Keputusan terbaru mengubah beberapa hal: app mendukung **multi-akun + banyak profile per akun**, UI **bilingual ID/EN**, stack web secure (FastAPI/Jinja2/HTMX/SQLite), dan **LLM agent boleh dipakai** dengan langganan OpenCode Go + model `deepseek-v4.1-flash` (bukan out-of-scope lagi). Lihat `docs/plans/web-app-design-engineering-plan-2026-12-19.md` §0 dan `docs/research/remote-jobs-web-app-e2e-2026-12-19.md` §5 untuk keputusan terkini.

---

## 1. Ringkasan jawaban

**V0 sekarang adalah mesin/CLI dry-run lokal, belum aplikasi.** Yang sudah ada: validasi kriteria, adapter sumber read-only, filter/dedupe/ranking deterministik, shortlist JSON/Markdown, draft packet review-only, tracker JSONL, dan CLI (`src/remote_jobs_agent/cli.py`; `README.md`).

**Ide app yang paling masuk akal: "local-first job-search & application-readiness workbench" untuk satu user**, bukan SaaS auto-apply:

1. **Local web app** (server lokal di `127.0.0.1`) yang memakai ulang core V0 yang sama dengan CLI.
2. **Alur utama:** onboarding kriteria + profil lokal → tombol "Run search" (freehire/zeroghostjobs) → review shortlist ber-flag dan bercaveat → buka draft packet per job → user verifikasi manual di ATS → tandai keputusan di tracker.
3. **Batas aman V0.5:** tidak ada tombol submit, tidak ada browser automation, tidak ada akun/sesi ATS, tidak ada LLM, tidak ada data pribadi di git.
4. **Jalur ke lamaran nyata (V1/V2) baru setelah user memberi kriteria, profil/CV, aturan persetujuan, dan desain disetujui:** app boleh membantu verifikasi read-only dan preview/autofill form di browser milik user, tetapi CAPTCHA/OTP/legal attestation/consent dan keputusan submit tetap di tangan user. Auto-submit server-side bukan jalur yang didukung API publik ATS.

Alasan utamanya: sumber gratis menyembunyikan link asli dan tidak menjamin lowongan masih buka; API publik ATS pada dasarnya read-only untuk lamaran (submit butuh kredensial employer atau form hosted dengan CAPTCHA/consent); dan data lamaran adalah PII sensitif yang lebih aman tetap lokal.

---

## 2. Fakta V0 saat ini (dasar app)

- **CLI yang ada:** `validate-criteria`, `search --source {freehire,zeroghostjobs}` dengan `--fixture`/`--offline`/`--as-of`, dan `preview-draft --job-id --out [--profile]`; tidak ada command submit (`src/remote_jobs_agent/cli.py`; `README.md` bagian "CLI usage").
- **Core yang bisa dipakai ulang apa adanya:**
  - `models.py`: `Criteria`, `Job`, `FetchResult`, `PipelineResult`, `Salary`, `Flag`, stable job ID.
  - `criteria.py`: validasi `criteria.json` v1, unknown key ditolak, alias `mid`→`middle`, warning jika tidak ada filter positif.
  - `sources/freehire.py`: hanya `GET /jobs/search` publik; selalu `work_mode=remote` + `source_type=ats`; `max_age_days`→`open_within_days`; satu request dibatasi (overfetch 3× `limit`, cap 100); `meta.ignored_params` dan header rate-limit/429 surfaced; `apply_url` freehire ditandai `aggregator_redirect`; HTTP helper tidak mengikuti redirect.
  - `sources/zeroghostjobs.py`: baca `jobs.json`; klasifikasi link ATS langsung (`jobs.ashbyhq.com`, `job-boards.greenhouse.io`, `jobs.lever.co`, `stripe.com` + `gh_jid`, dsb.); caveat Hybrid Ashby dan `age_weak` Greenhouse.
  - `pipeline.py`: filter deterministik (judul, skill, seniority, remote/geografi, umur, source, agency), flag, dedupe (`duplicate_of`, prefer direct ATS), ranking stabil, limit.
  - `report.py`: payload shortlist + caveat sumber + draft packet review-only dengan placeholder `MISSING — user input required`.
  - `tracker.py`: append-only `out/tracker.jsonl` (event `search`, `draft_preview`).
- **Output saat ini:** `out/shortlist.json`, `out/shortlist.md`, `out/draft-<id>.md`, `out/tracker.jsonl`; semuanya gitignored bersama `criteria.json`, `candidate_profile.json`, `profiles/`, `data/`, `.env*` (`.gitignore`; `README.md` bagian "Outputs").
- **Kualitas saat ini:** 89 test offline lulus + 2 live smoke test opt-in (skipped default); live smoke manual 2 request read-only lulus pada snapshot; tidak ada jalur submit/POST di package (`tests/test_report_tracker.py::test_package_has_no_submission_or_post_code_paths`; `tests/test_live_smoke.py`; `tasks/plan.md`).
- **Yang belum ada (memang di luar V0):** UI, database/riwayat multi-run, penyimpanan profil/CV nyata, sesi/akun ATS, browser automation, verifikasi liveness, alur persetujuan submit, notifikasi/scheduling, dan penggunaan LLM (`spec/SPEC-v0.md` §9; `docs/CONTEXT.md` §2 & §6).

---

## 3. Batasan sumber & ATS yang menentukan bentuk app

### 3.1 Freehire (sumber utama discovery)

- **API publik read-only tanpa auth:** guest limit **300 request/60 detik**; page max 100; `/jobs/search` memakai filter dan melaporkan parameter tak dikenal di `meta.ignored_params` ([freehire API docs](https://freehire.me/docs/api); docs sumber di [strelov1/freehire/docs/API.md](https://github.com/strelov1/freehire/blob/main/docs/API.md)).
- **Link asli tidak tersedia di API publik:** public job reads mengosongkan `url` dan `apply_url` adalah redirect `freehire.me/api/v1/go/...`; `url`/`source_url` asli ada di `/data/jobs/*` yang butuh API/Data plan berbayar ([docs API bagian "API plans" dan "Original job links" / `/data/jobs`](https://github.com/strelov1/freehire/blob/main/docs/API.md)).
- **Robots & terms:** `robots.txt` melarang `/api/v1/go/` dan meminta User-Agent yang menyebut proyek; terms melarang scraping di luar documented API/bypass rate limit dan menyatakan posting berasal dari pihak ketiga serta **tidak menjamin listing masih buka** ([freehire robots.txt](https://freehire.me/robots.txt); [freehire terms](https://freehire.me/terms)).
- **Implikasi app:** app boleh menampilkan shortlist dan link redirect freehire sebagai bahan review, tetapi tidak boleh mengklaim link asli/status buka dan tidak boleh crawl `/api/v1/go/`. Plan berbayar original link adalah keputusan produk terpisah.

### 3.2 Zeroghostjobs (watchlist pilot)

- `jobs.json` berisi metadata + daftar job dengan `company`, `title`, `location`, `ats`, `age_days`, `apply_url` direct ATS; repo kecil/baru dan hanya sebagian lowongan ditampilkan ([repo asal](https://github.com/zeroghostjobs/daily-remote-tech-jobs); `docs/research/remote-jobs-application-source-2026-12-19.md` §4.2).
- Caveat yang sudah dibawa adapter: Ashby `isRemote` bisa true untuk Hybrid; umur Greenhouse bisa memakai `updated_at`; tetap harus diverifikasi di ATS (`src/remote_jobs_agent/sources/zeroghostjobs.py`; `docs/CONTEXT.md` §1).
- **Implikasi app:** tampilkan sebagai "watchlist" dengan caveat, bukan sumber tunggal; jangan sembunyikan flag `remote_weak`/`age_weak`.

### 3.3 ATS: kenapa submit bukan sekadar panggil API

- **Greenhouse:** GET job board publik boleh; **hanya endpoint POST application** yang butuh Basic Auth dengan Job Board API Key milik employer; requests bisa di-rate-limit ([Greenhouse Job Board API docs](https://docs.greenhouse.io/job-board.html)). Sampel halaman job publik GitLab (HTTP 200, 2026-12-19) memuat reCAPTCHA dan privacy policy; tenant lain bisa berbeda ([sampel halaman](https://job-boards.greenhouse.io/gitlab/jobs/8976624002)).
- **Ashby:** Public Job Posting API publik mengembalikan field seperti `applyUrl`, `isRemote`, `workplaceType`, `publishedAt`, `descriptionHtml`; `isRemote` saja tidak cukup karena ada `workplaceType` ([Ashby Public Job Posting API docs](https://developers.ashbyhq.com/docs/public-job-posting-api)). Robots `jobs.ashbyhq.com` melarang `/api/` ([robots](https://jobs.ashbyhq.com/robots.txt)); form lamaran di-host di halaman apply.
- **Lever:** public postings GET tersedia, tetapi POST application memakai `?key=APIKEY` milik Super Admin dan dibatasi (mis. 2 application POST/detik); docs Lever menyarankan mengarahkan kandidat ke hosted application form, serta mencatat consent (`consent.marketing`, `consent.store`) sebagai bagian form ([Lever Postings API README](https://github.com/lever/postings-api/blob/master/README.md#apply-to-a-job-posting)).
- **Implikasi app:** API publik ATS = bahan discovery/verifikasi read-only atau link ke form hosted. Submit yang bertanggung jawab harus lewat form resmi ATS dengan sesi browser user, bukan API key milik orang lain. CAPTCHA/OTP/consent/legal attestation adalah keputusan user; tidak ada bypass.

---

## 4. Ide app yang masuk akal

### 4.1 Bentuk produk

**Nama kerja:** *Local job-search workbench* — satu aplikasi lokal yang menemani user dari kriteria sampai siap melamar.

- **Single-user, local-first:** server hanya listen di `127.0.0.1`, data disimpan di folder lokal gitignored (`data/`, `out/`, `profiles/`), tidak ada cloud account. Ini cocok dengan PII/CV/izin kerja/ekspektasi gaji dan sesi ATS yang tidak boleh bocor.
- **Web UI lokal** (dibuka di browser) sebagai antarmuka utama; CLI tetap ada untuk otomasi/debug dan test. UI memanggil service layer yang sama dengan CLI, sehingga aturan filter/caveat tidak terduplikasi.
- **Bukan SaaS auto-apply:** multi-user SaaS berarti menyimpan PII semua user, mengelola cookie/sesi ATS, menanggung ToS/anti-bot tiap ATS, dan risiko spam/lamaran salah. Itu memperbesar risiko tanpa kebutuhan V0/V0.5.

### 4.2 Loop user (MVP)

```text
[1] Kriteria lokal ──► [2] Profil/answer bank lokal (opsional, bertahap)
        │                         │
        └──────────┬──────────────┘
                   ▼
        [3] Run search (manual / lokal terjadwal)
             freehire / zeroghostjobs (read-only)
                   ▼
        [4] Shortlist review: rank, flags, caveat, provenance, link kind
                   ▼
        [5] Detail job + draft packet review (MISSING inputs ditampilkan)
                   ▼
        [6] User verifikasi di ATS + putuskan: skip / simpan / siap dipertimbangkan
                   ▼
        [7] Tracker & riwayat (append-only audit lokal)
                   (V1/V2: bantuan preview/autofill form; user yang submit)
```

### 4.3 Layar utama (konsep)

1. **Kriteria:** form edit `criteria.json` (titles, skills, seniority, remote countries/regions/worldwide, max age, exclusions, limit); validasi inline memakai `criteria.py`; tombol import/export file lokal.
2. **Profil lokal (bertahap):** field yang sudah disiapkan di `examples/candidate_profile.example.json` (nama, kontak, lokasi/timezone, path CV, work authorization, salary expectation, answer bank, consent). Field kosong tetap `MISSING`; app tidak mengarang jawaban. Simpan di `data/`/`profiles/` lokal, bukan git.
3. **Cari:** pilih source `freehire` / `zeroghostjobs`, opsi `--fixture` untuk demo offline, tombol run; tampilkan `source_meta`, warnings (`ignored_params`, rate limit), caveats, jumlah sampel/statistik.
4. **Shortlist/Inbox:** tabel/kartu ranked dengan flags (`remote_weak`, `age_weak`, `aggregator_redirect`, `duplicate_of`, dll.), lokasi, umur, sumber, link kind, dan checklist "verify at ATS". Aksi lokal: `skip`, `save`, `needs_user_input`.
5. **Detail & draft:** ringkasan job, criteria match, matched skills/title, flags/caveats, link apply redirect vs direct ATS, draft packet review-only; tombol copy/download Markdown; **tidak ada tombol submit di V0.5**.
6. **Tracker & riwayat:** daftar event lokal (`search`, `draft_preview`, `skipped`, `saved`, `needs_user_input`, nanti `applied_manually` dengan konfirmasi user), filter per job/run, ekspor, hapus data lokal.
7. **Pengaturan/keamanan:** base URL source (read-only), User-Agent, catatan rate limit, folder data, mode offline, reset/delete data; tanpa menyimpan password/API key di git.

---

## 5. Arsitektur konseptual

```text
┌────────────────────────── Local Web UI (127.0.0.1) ──────────────────────────┐
│ Kriteria │ Profil │ Cari/Run │ Shortlist │ Detail+Draft │ Tracker │ Settings │
└───────────────────────────────────┬──────────────────────────────────────────┘
                                    │ HTTP JSON / server-rendered (loopback only)
                                    ▼
                     ┌──────────────────────────────┐
                     │ Local App API / Use Cases    │
                     │ - validate/save criteria     │
                     │ - run_search(source, opts)   │
                     │ - get_shortlist(run)         │
                     │ - build_draft(job_id)        │
                     │ - record_event / tracker     │
                     │ - load/save local profile    │
                     │ (TIDAK ADA endpoint submit)  │
                     └──────────────┬───────────────┘
                                    │
        ┌───────────────────────────┼───────────────────────────────┐
        ▼                           ▼                               ▼
┌───────────────┐        ┌─────────────────────┐        ┌──────────────────────┐
│ Core V0       │        │ Source registry     │        │ Local storage        │
│ criteria.py   │        │ freehire.py         │        │ criteria/profile     │
│ pipeline.py   │        │ zeroghostjobs.py    │        │ runs/jobs/drafts     │
│ report.py     │        │ (future read-only   │        │ tracker JSONL        │
│ models.py     │        │  ATS public APIs)   │        │ (files → SQLite)     │
└───────────────┘        └─────────────────────┘        └──────────────────────┘
```

### 5.1 Modul & tanggung jawab

| Lapisan | Isi | Catatan |
|---|---|---|
| `models.py` | `Criteria`, `Job`, `FetchResult`, `PipelineResult`, `Flag`, `Salary` | Tidak tahu HTTP/UI; tetap dipakai CLI + app. |
| `criteria.py` | Validasi/normalisasi `criteria.json` v1 | Sumber aturan sama untuk form UI dan file lokal. |
| `sources/*` | `freehire.py`, `zeroghostjobs.py`, `links.py`, `http.py` | Adapter read-only; source registry bisa ditambah adapter ATS publik di fase berikut. |
| `pipeline.py` | Filter/dedupe/rank/flags deterministik | Tidak boleh tahu UI; output `PipelineResult` + stats. |
| `report.py` | Shortlist payload/Markdown, draft packet | Draft tetap review-only; placeholder missing inputs. |
| `tracker.py` | Append-only event log | Nanti bisa punya adapter SQLite; audit tetap append-only. |
| **Baru:** `services.py` / use cases | Orkestrasi `search`, `draft`, `criteria`, `profile`, `events` | Tipis; memanggil modul V0; dipakai CLI dan API lokal. |
| **Baru:** `web/` (API + UI) | Route lokal, validasi input, render halaman/JSON | Bind `127.0.0.1`; cek Origin/CSRF untuk request lokal; tanpa endpoint submit di V0.5. |
| **Baru:** storage adapter | Mulai file JSON + `tracker.jsonl`; naik ke SQLite saat butuh multi-run/query | Semua path di folder gitignored; file permission ketat; tanpa PII di log. |

### 5.2 Endpoint/use-case minimum V0.5 (konsep)

- `GET/PUT /api/criteria` — baca/simpan kriteria lokal dan kembalikan warning/error validasi.
- `GET/PUT /api/profile` — baca/simpan profil lokal; field kosong dilaporkan missing, bukan diisi otomatis.
- `POST /api/search` — jalankan satu source (fixture/offline/live read-only); kembalikan run ID + ringkasan warnings/stats.
- `GET /api/runs/{run_id}/shortlist` — baca payload shortlist yang sudah ada.
- `POST /api/draft-preview` — buat/refresh draft packet untuk job ID; tulis file dan event `draft_preview`.
- `GET /api/tracker` — baca event lokal; `POST /api/tracker/events` untuk status lokal (`skipped`, `saved`, `needs_user_input`).
- **Tidak ada** `POST /apply`, `submit`, dan sejenisnya di V0.5.

### 5.3 Pilihan UI & dependency

- **Opsi paling hemat dependency:** server stdlib `http.server` (bind loopback) + halaman HTML/JS ringan yang memanggil JSON API lokal. Cocok dengan konvensi repo "stdlib first" (`AGENTS.md` bagian Engineering conventions).
- **Opsi lebih produktif:** satu framework web ringan (mis. FastAPI + Jinja/HTMX) jika form/route mulai banyak; dependency baru butuh alasan konkret dan test offline.
- **Tidak perlu** Electron/Tauri/mobile di tahap awal: browser lokal sudah cukup, distribusi bisa tetap `uv` + package Python.
- **Scheduling opsional:** systemd user timer/cron lokal yang memanggil CLI/service yang sama; app menampilkan hasil run; tanpa notification service dulu.

### 5.4 Draft generation & LLM

- V0.5 memakai **template deterministik** dari data job + field profil yang benar-benar diberikan user; field kosong tetap `MISSING — user input required` (`report.py`; `SPEC-v0.md` §8.8).
- Belum ada LLM di V0/V0.5 (`SPEC-v0.md` §9). Jika nanti dipakai untuk merangkum/menyusun draft, harus opt-in, tidak boleh mengarang pengalaman/izin kerja/gaji/attestation, dan output tetap draft review.

### 5.5 State machine lamaran (konsep)

```text
shortlisted → draft_preview → needs_user_input → (user review) → ready_for_manual_action
                  │                                                       │
                  └──────────────► skipped / saved ◄──────────────────────┘
(V1/V2 setelah desain disetujui: approved_for_handoff → user submit di ATS → applied_manually)
```

V0.5 hanya mengizinkan state lokal sebelum submit. State `applied_manually` nanti hanya boleh ditandai setelah user mengonfirmasi submission nyata di ATS (bukan klaim otomatis dari 200 HTTP).

---

## 6. Roadmap bertahap

### V0 — Dry-run CLI (SELESAI, commit `35bc178`)

- Scope: validasi kriteria, adapter freehire/zeroghostjobs fixture-first, pipeline, shortlist/draft/tracker, CLI, test offline, live smoke opt-in (`tasks/plan.md`; `README.md`).
- Acceptance saat ini: `uv run pytest` 89 passed/2 skipped; `uv run ruff check .` bersih; fixture CLI smoke menulis shortlist + draft + tracker; tidak ada code path submit/POST.

### V0.5 — Local Review App (next, belum dikerjakan)

**Scope:** tambahkan service layer + local web UI di atas core V0; belum ada browser automation/submit/LLM.

**Fitur wajib:**
- form kriteria + profil lokal dengan status missing yang jelas;
- run search read-only (fixture/offline/live) dan tampilan warnings/caveats/statistik;
- shortlist review (flags, provenance, link kind, checklist verifikasi) dan draft preview + copy/download;
- tracker lokal append-only + tombol skip/save/needs_user_input;
- pengaturan data lokal (hapus/reset/export) dan binding loopback.

**Acceptance gates:**
- semua behavior V0 tetap ada dan CLI tetap lulus test;
- test UI/service offline memakai fixture, tanpa network; tidak ada route/function submit/POST application;
- UI tidak menampilkan `aggregator_redirect` sebagai direct link; semua source caveat dan `ignored_params`/rate-limit terlihat;
- data PII/profil/out tetap gitignored dan tidak masuk log; file permission lokal wajar;
- `uv run ruff check .` dan `uv run pytest` lulus.

### V1 — Verification & Assisted Preparation (BLOCKED sampai input/approval user)

**Prasyarat:** user memberi kriteria, profil/CV, answer bank, kebijakan consent/penyimpanan, daftar ATS/domain yang diizinkan, dan menyetujui desain.

**Kandidat fitur (belum dijanjikan):**
- profil/CV lokal terstruktur + answer bank eksplisit user (bukan jawaban karangan);
- verifikasi read-only tambahan lewat API publik ATS resmi (Greenhouse/Ashby/Lever/SmartRecruiters) atau cek manual user; tidak scrape halaman/aggregator;
- browser preview/autofill dengan sesi user sendiri: tampilkan field form, isi hanya data user yang diberikan, berhenti sebelum CAPTCHA/OTP/consent/legal attestation; user tetap yang submit;
- approval gate per lamaran (review ringkasan job + link + data yang akan dikirim + consent) dan audit log lokal;
- domain ATS allowlist dan rate limit/backoff per sumber.

**Acceptance gates V1:**
- tidak ada bypass CAPTCHA/OTP/anti-bot, tidak ada pembuatan akun, tidak ada submit tanpa aksi eksplisit user;
- semua klaim liveness/remote/salary ditandai belum terverifikasi sampai dicek di ATS;
- test memakai fixture/mock, tidak ada network default; tidak ada PII di git/log.

### V2 — Approved Submission Handoff (desain terpisah; hanya setelah review eksplisit)

- Hanya jika user tetap ingin agent membantu submit: desain baru dengan persetujuan eksplisit per lamaran, kemungkinan user menekan tombol submit akhir sendiri; batas jumlah/duplikasi; bukti konfirmasi; tidak ada batch unattended.
- Alternatif yang lebih aman: tetap di V1 (user submit manual di form hosted) dan app mencatat status setelah konfirmasi user.
- Jalur API submission resmi hanya jika employer/ATS memberi kredensial resmi (mis. Greenhouse/Lever API key milik employer); bukan sesuatu yang bisa diasumsikan untuk pencari kerja biasa.

### Opsi tambahan setelah V0.5 (bukan blocker)

- Source ATS publik read-only (Greenhouse/Ashby/Lever/SmartRecruiters) untuk link direct ATS dan data `first_published`/`workplaceType`, dengan rate limit/ToS masing-masing.
- Plan berbayar freehire (`/data/jobs/*`) jika user butuh original employer link; default tetap redirect publik.
- Notifikasi lokal/ringkasan berkala; tetap lokal-first.

---

## 7. Risiko, batasan, dan keputusan terbuka

- **Liveness & validitas remote tidak terjamin:** freehire terms menyatakan listing dari pihak ketiga dan tidak menjamin masih buka ([terms](https://freehire.me/terms)); zeroghostjobs kecil dan flag remote noisy ([repo](https://github.com/zeroghostjobs/daily-remote-tech-jobs); `docs/CONTEXT.md`). Selalu tampilkan flag/caveat dan minta verifikasi ATS.
- **Link asli freehire:** public API hanya redirect; original link butuh plan berbayar (`docs/API.md`). Jangan crawl `/api/v1/go/` ([robots](https://freehire.me/robots.txt)).
- **ATS form:** reCAPTCHA/privacy/consent/legal attestation dan aturan per perusahaan bisa berubah; CAPTCHA/OTP tidak boleh di-bypass; submit via API publik bukan jalur umum (Greenhouse POST butuh Basic Auth employer; Lever POST butuh API key; [Greenhouse docs](https://docs.greenhouse.io/job-board.html); [Lever README](https://github.com/lever/postings-api/blob/master/README.md#apply-to-a-job-posting)).
- **PII & secrets:** CV, kontak, work authorization, salary expectation, jawaban form, cookie/sesi ATS harus lokal dan tidak masuk git/chat/log. V0 sudah gitignore `profiles/`, `out/`, `data/`, `.env*`, `criteria.json`, `candidate_profile.json`.
- **Rate limit & terms:** freehire guest 300 req/60s dan larangan scrape di luar API; ATS limits/robots bisa berbeda per platform. App harus menghormati batas dan berhenti/backoff saat 429.
- **Tidak ada klaim zero-risk/zero-bug:** verifikasi sampel kecil; API/ATS/terms bisa berubah.

**Keputusan terbuka untuk user:**
1. Kriteria nyata (role/skill/seniority/remote definition/countries/timezone/salary/max age/exclusions/limit).
2. Profil/CV/contact/work authorization/salary expectation/answer bank mana yang boleh disimpan lokal dan dipakai untuk draft.
3. Alur persetujuan: apakah V1 cukup draft + user submit manual, atau ingin assistant mengisi form dengan approval per lamaran.
4. Daftar ATS/domain yang diizinkan dan preferensi UI (localhost web vs desktop/TUI).
5. Perlu tidaknya freehire paid plan untuk original employer link.
6. Apakah ingin scheduling/notifikasi lokal dan apakah LLM boleh dipakai nanti (tetap opt-in, tidak mengarang jawaban).

---

## 8. Sumber primer yang dicek ulang

- Freehire API docs: <https://freehire.me/docs/api> dan <https://github.com/strelov1/freehire/blob/main/docs/API.md>
- Freehire robots: <https://freehire.me/robots.txt>
- Freehire terms: <https://freehire.me/terms>
- Greenhouse Job Board API docs: <https://docs.greenhouse.io/job-board.html>
- Sampel halaman job publik Greenhouse (GitLab, dicek HTTP 200 dan mengandung reCAPTCHA/privacy): <https://job-boards.greenhouse.io/gitlab/jobs/8976624002>
- Ashby Public Job Posting API docs: <https://developers.ashbyhq.com/docs/public-job-posting-api>
- Ashby job board robots: <https://jobs.ashbyhq.com/robots.txt>
- Lever Postings API README: <https://github.com/lever/postings-api/blob/master/README.md>
- Repo zeroghostjobs: <https://github.com/zeroghostjobs/daily-remote-tech-jobs>
- Artefak repo: `README.md`, `spec/SPEC-v0.md`, `docs/CONTEXT.md`, `docs/architecture.md`, `tasks/plan.md`, `src/remote_jobs_agent/*`, `tests/test_report_tracker.py`, `tests/test_live_smoke.py`.
- Riset terdahulu di repo: `docs/research/remote-jobs-application-source-2026-12-19.md`, `docs/research/remote-jobs-pipeline-readiness-2026-12-19.md`.
