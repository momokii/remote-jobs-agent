# Riset E2E — Web App Multi-Profile & Evaluasi Jobbie (snapshot 2026-12-19)

> **Historical snapshot (2026-12-19).** This file records research/planning/audit evidence
> as of that date/commit, not a current contract. Current guides: [docs index](../README.md),
> [architecture](../architecture.md), [user-flow](../user-flow.md); counts/labels may have
> changed since this snapshot.

**Pertanyaan:** Kalau user ingin langsung berbentuk web dengan konsep: (1) web-based, (2) customizable per job/account — banyak profil/akun dengan kebutuhan job masing-masing, lalu scan periodik mengirim hasil berdasarkan profil tersebut, (3) fokus web agar kustom dan mudah diakses — bagaimana flow E2E-nya? Lalu, apakah masuk akal mengintegrasikan Jobbie (https://x.com/usejobbie/status/2133608410931412993) atau tetap gunakan stack sekarang?

**Snapshot:** 2026-12-19. Repo `remote-jobs-agent` di commit `35bc178` (V0 dry-run T2–T7 selesai).
**Metode:** membaca artefak repo + verifikasi read-only ke sumber primer: freehire API docs/robots/terms; Web Interface Guidelines Vercel; halaman & dokumen resmi Jobbie (`jobbie.bot`, `/features/auto-apply`, `/features/autopilot`, `/pricing`, `/terms`, `/privacy`, `/robots.txt`, `/llms.txt`, dan Enterprise API reference `enterprise.jobbie.bot/enterprise-docs/jobbie-api.md`); tweet @usejobbie. Tidak ada login, pendaftaran, trial, pembayaran, submit lamaran, atau scraping area terlarang.
**Batas klaim:** Jobbie tidak diuji dengan akun/trial; penilaian berdasarkan dokumen publiknya. Ini bukan nasihat hukum. Klaim marketing Jobbie (mis. "200+ ATS", "2.5M+ roles updated every second") tidak diverifikasi independen.

---

## 1. Ringkasan eksekutif

1. **Ide web app multi-profile adalah arah yang tepat dan bisa dibangun di atas core V0 sekarang.** Bentuk yang disarankan: **local-first web workbench** (server lokal di `127.0.0.1`, dibuka di browser) dengan model `Workspace/Account → banyak Profile`. Setiap Profile punya identitas/lamaran, CV/answer bank, kriteria, sumber, jadwal scan, kanal delivery/inbox, dan tracker sendiri.
2. **"GET/periodik scan dan kirim berdasarkan profil A"** sebaiknya diimplementasikan sebagai **scan orchestrator bersama**: satu kali fetch per source/rate-limit window → normalize/cache job pool → jalankan pipeline deterministik (yang sudah ada) untuk **setiap profile** → tulis match/inbox/digest per profile. Jangan fetch terpisah per profil karena freehire guest limit 300 req/60 detik dan tiap profil bisa boros request. "Kirim" tahap awal = **in-app inbox/unread/digest lokal**, bukan email ke employer dan bukan auto-submit.
3. **Jobbie TIDAK disarankan diintegrasikan sebagai backend/core saat ini.** Jobbie adalah SaaS auto-apply tertutup (AS) yang membuat akun ATS atas nama user, menyimpan password job-board, memakai proxy network + captcha-solving service, dan bisa submit tanpa review kecuali user menyalakan `review-before-submit` — bertentangan dengan aturan non-negosiasi repo ini (tanpa pembuatan akun, tanpa CAPTCHA bypass, tanpa auto-submit tanpa persetujuan eksplisit, PII lokal). API yang tersedia adalah **Enterprise API** untuk organisasi (seat, org API key, profiles, autopilot, webhooks), bukan API personal untuk job seeker; Terms melarang scraping/otomasi di luar official interface dan melarang pemakaian kompetitif.
4. **Rekomendasi:** tetap gunakan stack sekarang (**freehire publik + zeroghostjobs + pipeline lokal + report/tracker + CLI**) lalu bangun web app multi-profile di atasnya. **Adopsi pola UX Jobbie** yang berguna (profil/preferensi, scan terjadwal, ringkasan harian, tracker "apa yang dikirim", opsi review-before-submit) **tanpa integrasi layanan**. Handoff ke Jobbie hanya mungkin sebagai keputusan terpisah yang eksplisit (user mau bayar layanan managed auto-apply dan menerima Terms/Privacy mereka), bukan bagian dari arsitektur inti kita.
5. **Plan desain + engineering web** disusun terpisah di `docs/plans/web-app-design-engineering-plan-2026-12-19.md`, mencakup `frontend-design`, `frontend-ui-engineering`, dan `web-design-guidelines` (rules terbaru di-fetch 2026-12-19).

---

## 2. Fakta V0 yang menjadi fondasi web app

- **Core yang sudah ada dan bisa dipakai ulang:** `models.py` (`Criteria`, `Job`, `FetchResult`, `Flag`, `Salary`), `criteria.py` (validasi `criteria.json` v1), `sources/freehire.py` (hanya `GET /jobs/search` publik; `work_mode=remote`, `source_type=ats`, `open_within_days`, `ignored_params`, rate-limit/429, `apply_url` = `aggregator_redirect`, tidak follow redirect), `sources/zeroghostjobs.py` (watchlist `jobs.json`, direct ATS + caveat), `pipeline.py` (filter/dedupe/rank/flag deterministik), `report.py` (shortlist JSON/MD + draft packet `MISSING — user input required`), `tracker.py` (append-only JSONL), `cli.py` (3 command dry-run) (`README.md`; `src/remote_jobs_agent/*`).
- **Batasan yang sudah tertanam:** tidak ada submit/POST/akun/CAPTCHA/LLM di package; test offline 89 passed + 2 live smoke opt-in; `out/`, `profiles/`, `data/`, `.env*`, `criteria.json`, `candidate_profile.json` gitignored (`tests/test_report_tracker.py`; `.gitignore`).
- **Status produk:** V0 = mesin/CLI dry-run, belum punya UI, storage multi-run, profil nyata, scheduler, atau delivery (`spec/SPEC-v0.md`; `tasks/plan.md`).
- **Catatan konsep sebelumnya:** `docs/research/remote-jobs-app-concept-2026-12-19.md` sudah mengusulkan local-first workbench; catatan ini memperluasnya untuk kebutuhan web multi-profile + evaluasi Jobbie.

---

## 3. Evaluasi Jobbie

### 3.1 Apa yang Jobbie klaim/janjikan (sumber primer)

- **Tweet @usejobbie (17 Des 2026):** "Introducing Auto Apply across 200+ ATS platforms. Tailor your resume to 2.5M+ roles updated every second. Set your job, salary & location preferences once. Let Jobbie apply for you on Autopilot. Try it out for $0.00 today @ getajob.now" ([status](https://x.com/usejobbie/status/2133608410931412993); teks diambil via mirror publik fxtwitter karena halaman X berupa JS shell).
- **Situs resmi:** `getajob.now` redirect ke `jobbie.bot`; deskripsi: upload resume, Jobbie mencari role yang cocok dan mengisi lamaran; fitur Auto-Apply (klaim 200+ ATS), Autopilot (submit terjadwal 24/7), Resume Tailor, Smart Matching, Application Tracking, Private Email ([jobbie.bot](https://jobbie.bot/); [features/auto-apply](https://jobbie.bot/features/auto-apply); [features/autopilot](https://jobbie.bot/features/autopilot); [llms.txt](https://jobbie.bot/llms.txt)).
- **Harga:** halaman pricing menampilkan 3-day free trial ($0 today), lalu paket berbayar; contoh yang terlihat: Turbo Monthly **$67.99/month, 500 applications/month**; "Applications that don't go through are refunded" ([pricing](https://jobbie.bot/pricing)). Artinya "$0.00 today" di tweet adalah trial, bukan layanan gratis permanen.
- **Cara kerja auto-apply:** Jobbie membuka hiring system employer, mengisi form dari profil, upload resume, menjawab screening question dengan AI, lalu submit; klaim mendukung Workday/Greenhouse/Lever/Indeed/Ashby/Workable/Paylocity/JazzHR/BambooHR ([features/auto-apply](https://jobbie.bot/features/auto-apply)).
- **Review-before-submit:** ada setting agar application menunggu approval user; jika dimatikan, user menginstruksikan Jobbie submit tanpa review lagi ([Terms §7ish / "Review before submit"](https://jobbie.bot/terms)).
- **Akun ATS & password:** user memberi otorisasi Jobbie membuat/mengelola akun di career site/ATS memakai nama user, alamat email Jobbie privat, dan password yang Jobbie generate, lalu menyimpan kredensial untuk login ([Terms, "Accounts on employer sites"](https://jobbie.bot/terms); [Privacy](https://jobbie.bot/privacy) menyebut password disimpan terenkripsi dan bisa di-reveal di app).
- **Proxy & captcha-solving:** Privacy Policy menyatakan application traffic lewat proxy network providers, dan captcha-solving services menerima captcha challenge + halaman terkait (bukan profil) ([Privacy §5](https://jobbie.bot/privacy)).
- **Data & retensi:** data diproses/disimpan di AWS us-east-1 (US) dan provider lain; Jobbie menyimpan profil, resume, application records, inbox (dihapus 30 hari), akun ATS + password terenkripsi; consent fields termasuk work authorization, visa/sponsorship, clearance, demographic opsional ([Privacy](https://jobbie.bot/privacy)).
- **Enterprise API:** tersedia `https://api.jobbie.bot/v1` dengan organization API key (Bearer), base untuk organisasi/coach/university/bootcamp; endpoint mencakup seats/managed users, profiles per member (list/add/activate/delete), autopilot start/pause, applications, webhooks; key scopes termasuk `credentials:read` yang bisa reveal password job-board member dan "never granted by default"; org key **tidak** memberi akses ke personal Jobbie endpoints ([Enterprise API reference](https://enterprise.jobbie.bot/enterprise-docs/jobbie-api.md); [enterprise](https://jobbie.bot/enterprise)).
- **Terms penting:** satu orang boleh satu akun ("You may hold one account"; "do not create more than one account"); dilarang membuat akun ganda/memakai identitas orang lain; dilarang scrape/bot/headless access kecuali lewat official interface yang didokumentasikan; ada **No Competitive Use** (tidak boleh memakai Service/data untuk membangun produk kompetitor) dan **No Circumvention** (tidak boleh bypass CAPTCHA/rate limit/robots); API/webhook org hanya untuk seat holders yang diotorisasi ([Terms §2, §8, §16A, §19](https://jobbie.bot/terms)).

### 3.2 Kesesuaian dengan kebutuhan kita

| Kebutuhan / aturan kita | Jobbie | Verdict |
|---|---|---|
| **Web-based, mudah diakses** | Ya: web + iOS/Android; dashboard, profiles, tracker, daily summary | Cocok sebagai *produk referensi* / alternatif eksternal, bukan komponen lokal kita |
| **Multi-profile per akun/persona** | Personal: Terms satu akun per orang; Enterprise API punya endpoint profiles per member (list/add/activate/delete) tetapi untuk managed org seats | Tidak cocok untuk kebutuhan personal lokal kita; multi-profile native kita lebih tepat |
| **Scan periodik + kirim berdasarkan profil A** | Autopilot: scan terjadwal dan apply otomatis berdasarkan preferensi; daily summary; pause/tweak | Pola UX-nya bagus untuk diadopsi; mesinnya milik Jobbie, bukan API publik kita |
| **Discovery/matching lokal & transparan** | Engine tertutup; klaim 2.5M+ roles; Terms melarang scraping/redistribution/competitive use | Tidak bisa dijadikan data source/engine yang transparan; kita sudah punya freehire/zeroghostjobs + pipeline deterministik |
| **Tanpa pembuatan akun ATS / tanpa CAPTCHA bypass / tanpa auto-submit tanpa approval** | Jobbie membuat akun ATS + password, memakai proxy + captcha-solving, dan bisa submit tanpa review jika setting dimatikan | **Konflik langsung dengan non-negotiable rules repo** (`AGENTS.md`) |
| **PII/CV/sesi lokal, tidak bocor ke cloud** | Data di cloud AS (AWS us-east-1), password/ATS credentials disimpan di Jobbie | Konflik dengan default local-first; butuh keputusan eksplisit user + review privasi/hukum bila ingin memakai Jobbie |
| **Integrasi API** | Hanya Enterprise API (org API key, managed seats, autopilot, webhooks); tidak ada API personal publik untuk job seeker; org key tidak bisa akses personal endpoints; ToS melarang otomasi di luar official interface | **Tidak ada jalur integrasi personal yang resmi & cocok** untuk app lokal kita |
| **Biaya** | Trial 3 hari; contoh harga Turbo $67.99/mo 500 applications; enterprise "book a demo" | Biaya berulang + ketergantungan vendor; bukan stack gratis/self-hosted |

### 3.3 Kesimpulan Jobbie

**Jangan integrasikan Jobbie sebagai backend/pipeline utama sekarang.** Alasan:

1. **Konflik aturan keselamatan:** model bisnis intinya (auto-apply, create ATS accounts, generated passwords, proxy + captcha-solving, submit tanpa review kecuali setting diubah) bertentangan dengan `AGENTS.md` repo kita (no submit, no account creation, no CAPTCHA/OTP bypass, no secrets/PII di git) dan fokus V0/V0.5 kita (review-only, human-in-the-loop).
2. **Tidak ada API personal resmi:** yang ada adalah Enterprise API untuk organisasi/seat management (dengan API key org, billing/contract, compliance seat holder). Menggunakannya berarti kita menjadi operator managed seats dengan kewajiban data/consent berat, bukan sekadar integrasi ringan.
3. **Multi-profile yang user inginkan lebih baik dibangun native:** Jobbie personal terkunci satu akun; Enterprise API multi-profile hanya di dalam model organisasi. Kebutuhan "Akun A punya Profil A, scan dan kirim berdasarkan profil A" adalah fitur inti yang harus kita kontrol dan simpan lokal.
4. **Privasi & transparansi:** pipeline lokal kita mempertahankan provenance, flags, caveat sumber, dan aturan deterministik; Jobbie adalah black box cloud dengan AI answer generation, proxy, dan captcha-solving. Untuk penggunaan pribadi/non-komersial, risiko dan ketidakpastiannya tidak sebanding dengan nilai tambah integrasi.
5. **Yang layak diadopsi dari Jobbie hanyalah pola UX/operasional:** onboarding profil/preferensi, jadwal scan, ringkasan harian per profil, tracker yang menampilkan apa yang dikirim, serta gerbang review-before-submit (kita buat lebih ketat: tidak ada submit di V0.5/V1 tanpa desain & persetujuan eksplisit).

**Kapan Jobbie mungkin dipertimbangkan lagi?** Hanya jika user secara eksplisit memutuskan: (a) ingin layanan managed auto-apply berbayar di luar aplikasi kita, (b) menerima Terms/Privacy Jobbie (cloud AS, ATS accounts, proxy/captcha-solving, biaya), dan (c) ingin kita sekadar menyediakan tautan/ekspor atau (nanti) memakai Enterprise API dengan perjanjian organisasi. Itu keputusan produk terpisah, bukan bagian V0.5/V1 kita.

---

## 4. Flow E2E web app multi-profile yang disarankan

### 4.1 Model konseptual

```text
Workspace (single-owner local install; hosted multi-user nanti)
  └── Account? (opsional: login/owner; default lokal = 1 owner)
        └── banyak Profile (persona/pencarian)
              ├── identitas & data lamaran (nama, kontak, CV path, answer bank, consent)
              ├── criteria (titles, skills, seniority, remote/geo, max age, exclusions, limit)
              ├── sources + schedule (freehire, zeroghostjobs; manual/daily/weekly)
              ├── delivery (in-app inbox, unread, digest; email/Telegram nanti opsional)
              ├── matches/inbox (hasil scan khusus profile ini)
              ├── draft packets (review-only)
              └── tracker events (append-only, per profile)
```

**Klarifikasi istilah "akun":** user menyebut "akun a ada terkait profil a". Plan teknis mendukung dua level: **Account/Workspace** (pemilik app/login; lokal default satu owner) dan **Profile** (persona lowongan dengan data & preferensi sendiri). Jika nanti web app di-host untuk banyak user, setiap Account login hanya boleh melihat Profile miliknya; untuk lokal, satu owner bisa membuat banyak Profile tanpa login cloud. Ini menjawab "customize per job/account" tanpa memaksa multi-tenant cloud di tahap awal.

### 4.2 Flow utama

```text
[1] Buka web app lokal
      │
      ├─ belum ada profile → empty state: "Buat profile pertama" / import criteria contoh
      ▼
[2] Profile Dossier
      ├─ Identity & application data (boleh kosong; UI tandai MISSING)
      ├─ Criteria (form + validasi criteria.py)
      ├─ Sources (freehire/zeroghostjobs; opsi offline/fixture untuk demo)
      ├─ Schedule (manual / harian / mingguan) & Delivery (in-app inbox/unread/digest)
      └─ Consent/simpan lokal
      ▼
[3] Scan manual atau scheduler tick
      ├─ Planner: tentukan source & parameter; GABUNGKAN fetch lintas profile
      ├─ Source fetch ONCE per source/rate window (rate limiter, 429 backoff,
      │   catat ignored_params/warnings/caveats, User-Agent, no /api/v1/go/)
      ├─ Normalize + cache raw jobs ke pool/run
      ├─ Untuk SETIAP profile: jalankan pipeline V0 (filter/dedupe/rank/flags)
      │   → simpan profile_matches + run stats + caveats
      └─ Delivery: update inbox/unread per profile; tulis digest lokal
      ▼
[4] Inbox profile A (dan B, C, ...)
      ├─ tampilkan fresh matches, flags (remote_weak, age_weak, aggregator_redirect, ...)
      ├─ link kind: aggregator_redirect vs direct_ats; checklist verify at ATS
      ├─ aksi: open detail/draft, save, skip, needs_user_input
      └─ draft packet review-only (tidak submit)
      ▼
[5] Tracker & digest
      ├─ per profile: status lokal (shortlisted, draft_preview, skipped, saved, ...)
      └─ "kirim" = in-app notifikasi/digest; email/Telegram/webhook nanti opsional
          dan hanya atas konfigurasi user (bukan email ke employer)
```

### 4.3 Scan orchestrator: kenapa fetch sekali untuk banyak profile

- **Rate limit freehire:** guest 300 request/60 detik; `/jobs/search` page max 100; `offset`/`company_slug` punya limit nginx 2 req/detik; `meta.ignored_params` harus dicek ([freehire API docs](https://freehire.me/docs/api); `src/remote_jobs_agent/sources/freehire.py`). Jika 10 profile scan sendiri-sendiri, request bisa cepat membengkak dan hasil antar-profile tidak konsisten.
- **Rancangan:** `ScanOrchestrator` menyusun **fetch plan** dari semua profile aktif (mis. query union / per source parameter set yang berbeda; untuk V0.5 cukup satu request per source per run dengan limit bounded, lalu filter lokal per profile; bila profile butuh query server-side berbeda, jadwalkan per source dengan budget dan cache). Job pool dinormalisasi sekali, disimpan dengan `fetched_at`, source meta, warnings, rate-limit headers. Pipeline V0 (deterministik, cepat, tanpa network) dijalankan untuk tiap profile terhadap pool yang sama; hasilnya `profile_matches` terpisah + `run_stats`.
- **Freshness:** cache/run history menyimpan `last_seen_at`/`posted_at`/`age_days` seperti model sekarang; scan berikutnya bisa reuse cache untuk job yang sama dan hanya append perubahan; tidak mengklaim liveness.
- **Delivery:** V0.5 cukup **in-app inbox + unread count + digest harian lokal** (halaman/ringkasan per profile). Email/Telegram/webhook adalah fase berikutnya, opt-in, dengan consent dan rate limit sendiri. **Tidak ada pengiriman lamaran/email ke employer.**

### 4.4 Web/local vs hosted

- **Rekomendasi awal: local web app** — server Python listen `127.0.0.1`, buka di browser; data profiles/matches/tracker/resume path di folder lokal gitignored; mudah diakses dari browser mesin sendiri, privacy tinggi, dan tetap "web-based" untuk UI. Bisa dijalankan lewat `uv run remote-jobs-agent web` (nama command konsep).
- **Hosted multi-user web** baru dipertimbangkan setelah user menilai perlu akses dari perangkat lain/banyak akun. Itu menambah auth, session, enkripsi at-rest, tenant isolation, backup/retention, privasi/hukum, dan biaya infra — bukan V0.5. Karena service layer/API dipisah dari UI, migrasi ke hosted tidak perlu menulis ulang pipeline.
- **Web UI harus tetap jalan saat offline** (fixture/seed mode) untuk demo/test; live scan tetap opt-in.

### 4.5 Batasan yang tetap berlaku di web app

- Tidak ada endpoint submit/apply di V0.5; tidak ada pembuatan akun ATS; tidak ada CAPTCHA/OTP bypass; tidak ada LLM di V0.5 (jika nanti, opt-in dan tidak mengarang data).
- Freehire public link tetap redirect (`aggregator_redirect`); original link butuh plan berbayar; jangan crawl `/api/v1/go/`.
- Zeroghostjobs tetap watchlist kecil dengan caveat Hybrid/`updated_at`.
- PII/CV/answer bank disimpan lokal; tidak masuk git/log; tampilkan `MISSING — user input required`, bukan jawaban karangan.
- Verifikasi liveness/remote/salary tetap di ATS; jangan klaim zero-risk.

---

## 5. Keputusan user (2026-12-19) & risiko yang tersisa

Jawaban user atas pertanyaan terbuka (menggantikan open questions awal; detail teknis di `docs/plans/web-app-design-engineering-plan-2026-12-19.md` §0):

- **Multi-akun + banyak profile:** app mendukung multi-akun, tiap akun bisa punya banyak Profile; workspace lokal tetap bisa dipakai. Isolasi data per `account_id` wajib, auth/session/CSRF/rate limit + enkripsi data sensitif direncanakan di Phase 2.
- **Bahasa:** bilingual Indonesia + English (fallback English bila terbatas); UI string terpusat, tanggal/angka via `Intl`.
- **Desain/stack:** user menyerahkan pilihan; plan memilih konsep Dispatch Desk + pagination server-side yang proper, stack FastAPI + Jinja2/HTMX + SQLite dengan Argon2id/session/CSRF/security headers.
- **Data & contoh profile:** mulai dari data sintetis; tidak ada PII nyata di fixture/test.
- **Jadwal & delivery:** configurable per profile (manual/interval/daily/weekly + timezone); delivery default in-app inbox/unread/digest, opsi email/webhook yang disetup lokal.
- **Sumber:** hanya sumber gratis dengan API publik terdokumentasi: freehire public `/jobs/search`, zeroghostjobs `jobs.json`, dan kandidat free read-only ATS publik (Greenhouse/Ashby/Lever/SmartRecruiters) di fase berikut; freehire paid `/data/jobs/*` di-skip.
- **Jobbie:** karena berbayar, di-skip dulu; tidak ada integrasi layanan—hanya adopsi pola UX (profil/preferensi, scan terjadwal, ringkasan, tracker, review-before-submit).
- **Data inventory & privasi:** wajib menampilkan data apa saja yang disimpan (akun, sesi, profil/CV/answer bank, kriteria, draft, tracker, cache scan, secrets lokal, log) beserta lokasi, retensi, export/delete; consent onboarding; data minimization; log tanpa PII/secret.
- **Criteria:** schema v2 backward-compatible + validasi ketat + mapping filter terdokumentasi; LLM hanya boleh mengusulkan criteria tervalidasi yang dikonfirmasi user.
- **Approval:** V0.5/V1 review-only; V2 hanya setelah desain/consent/ToS review dengan approval eksplisit per lamaran; user yang submit di ATS; tanpa CAPTCHA/OTP bypass/akun ATS otomatis.
- **ATS/domain allowlist:** HTTPS-only, allowlist host/path, anti-SSRF, tanpa fetch `/api/v1/go/` atau form otomatis di V0.5.
- **LLM:** boleh dan menjadi bagian utama agent mencari job; gunakan langganan **OpenCode Go** yang sedang berjalan, model **wajib `deepseek-v4.1-flash`** (tanpa model lain/fallback model lain); provider config dari env/keyring lokal; LLM berperan sebagai query planner terstruktur, penjelas match, dan penyusun draft review—dengan validasi schema, guardrail anti-hallucination/prompt-injection, budget/cache, dan fallback deterministik bila tidak tersedia. Prompt/response default tidak menyimpan PII; field yang dikirim dijelaskan di UI dan opt-in per profile.

**Risiko yang tetap ada (bukan pertanyaan blocking):** liveness/remote validity lowongan tetap tidak dijamin (harus verifikasi ATS); freehire link asli tetap redirect tanpa paid plan; rate limit/terms sumber bisa berubah; kualitas/ketersediaan LLM `deepseek-v4.1-flash` dan endpoint OpenCode Go perlu diverifikasi saat implementasi Phase 2 tanpa menulis secret di chat/log; delivery eksternal (email/webhook) perlu consent dan penyimpanan secret lokal; browser automation/submission tetap di luar V0.5/V1.


---

## 6. Sumber primer

**Repo:**
- `README.md`, `spec/SPEC-v0.md`, `docs/CONTEXT.md`, `docs/architecture.md`, `tasks/plan.md`
- `src/remote_jobs_agent/{models,criteria,pipeline,report,tracker,cli}.py`, `src/remote_jobs_agent/sources/{freehire,zeroghostjobs,http,links}.py`
- `docs/research/remote-jobs-app-concept-2026-12-19.md` (catatan konsep sebelumnya)
- `tests/test_report_tracker.py`, `tests/test_live_smoke.py`

**Sumber eksternal yang dicek 2026-12-19:**
- Tweet Jobbie: <https://x.com/usejobbie/status/2133608410931412993> (teks via mirror publik fxtwitter)
- Jobbie site/features/pricing/terms/privacy/robots/llms:
  - <https://jobbie.bot/>
  - <https://jobbie.bot/features/auto-apply>
  - <https://jobbie.bot/features/autopilot>
  - <https://jobbie.bot/pricing>
  - <https://jobbie.bot/terms>
  - <https://jobbie.bot/privacy>
  - <https://jobbie.bot/robots.txt>
  - <https://jobbie.bot/llms.txt>
  - <https://jobbie.bot/enterprise>
- Jobbie Enterprise API reference: <https://enterprise.jobbie.bot/enterprise-docs/jobbie-api.md>
- Freehire API docs: <https://freehire.me/docs/api> / <https://github.com/strelov1/freehire/blob/main/docs/API.md>
- Freehire robots: <https://freehire.me/robots.txt>; terms: <https://freehire.me/terms>
- Vercel Web Interface Guidelines (untuk plan desain): <https://raw.githubusercontent.com/vercel-labs/web-interface-guidelines/main/command.md>
