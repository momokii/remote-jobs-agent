# Sumber lowongan untuk pipeline lamaran agent: repo GitHub mana yang paling proper sebagai backend? (snapshot 2026-12-19 UTC)

> **Historical snapshot (2026-12-19).** This file records research/planning/audit evidence
> as of that date/commit, not a current contract. Current guides: [docs index](../README.md),
> [architecture](../architecture.md), [user-flow](../user-flow.md); counts/labels may have
> changed since this snapshot.

**Pertanyaan:** Nanti agent harus mendaftarkan/melamar lowongan atas nama user berdasarkan kriteria yang user masukkan. Dari repo-repo remote-jobs yang dibahas (`maurobonfietti/remote-jobs`, `Nithur-M/work-from-anywhere`, `remoteintech/remote-jobs`, `lukasz-madon/awesome-remote-job`, `strelov1/freehire`, `speedyapply/2027-SWE-College-Jobs`, `zeroghostjobs/daily-remote-tech-jobs`, `remote-jp/remote-in-japan`), mana yang paling proper sebagai sumber/backend workflow itu, dan kenapa?
**Snapshot data:** 2026-12-19, 03:08–03:35 UTC. Semua angka adalah snapshot live pada jendela itu; API/count live bisa berubah antar panggilan (freehire remote count berubah 432.282 → 430.896 dalam beberapa menit).
**Melanjutkan:** `remote-jobs-github-repos-2026-12-18.md` dan `remote-jobs-freshness-recommendation-2026-12-19.md` (beberapa angka diverifikasi ulang; koreksi ada di §3).
**Sumber utama:** GitHub REST API (`X-GitHub-Api-Version: 2026-03-10`) untuk metadata/commit/workflow/tree; raw README, `jobs.json`, workflow, dan tarball repo; API publik nyata `freehire.me/api/v1`; HTTP GET publik ke halaman lowongan/ATS (timeout 20–25 dtk, redirect diikuti, UA browser); robots.txt dan docs/terms resmi ATS serta freehire.
**Metode token:** token GitHub di `~/.git-credentials` dibaca di dalam proses Python, hanya di memori, untuk GET publik; **tidak pernah dicetak/ditulis ke catatan ini**. Pemeriksaan non-GitHub tidak memakai token.
**Batas klaim:** tidak ada klaim “nol scam”, “nol lowongan mati”, “semua remote”, atau “bebas risiko”. Ini penilaian kesesuaian sumber data untuk pipeline agent, bukan jaminan bahwa setiap lowongan/lamaran valid. Tidak ada lamaran, form submit, login, atau bypass CAPTCHA yang dilakukan di sini; semua pemeriksaan read-only.

---

## 1. Ringkasan & jawaban tegas

1. **Tidak ada satu repo daftar lowongan pun yang cukup sebagai backend penuh untuk filter + apply.** Repo GitHub pada dasarnya adalah *listing source*; tidak ada yang menyediakan submission lamaran ke ATS perusahaan. Untuk melamar, agent tetap harus membuka halaman ATS/company career page, dan form di sana yang menentukan field, consent, CAPTCHA, dan aturan.
2. **Jika harus memilih satu backend paling proper, pilih `strelov1/freehire`** (pakai hosted API `https://freehire.me/api/v1` atau self-host MIT-nya). Alasan: hanya kandidat yang punya **API terstruktur + filter lengkap** (remote, region/country, seniority, skills, salary, tanggal), **siklus freshness** (`last_seen_at`, `closed_at`, `closed_reason`, change feed `/jobs/changes`), **dedupe** berbasis `public_slug`/cluster, **MCP/CLI untuk agent**, dan **alur apply hosted yang memang dirancang untuk agent dengan gerbang izin eksplisit**. Repo ini adalah *software/backend*, bukan README daftar lowongan.
3. **Caveat utama freehire:** (a) API publik gratis **menyembunyikan link asli perusahaan** — `url` kosong dan `apply_url` adalah redirect `freehire.me/api/v1/go/...`; link asli `url`/`source_url` hanya lewat `/data/jobs/*` yang butuh **API plan ($39/bln) atau Data plan ($129/bln)** (klaim docs, per Nov 2026). (b) Katalognya mencampur ATS, company career site, aggregator, dan social source — untuk “direct ATS only” gunakan filter `source_type=ats` (dan `via_recruiter`, `company_type_exclude=agency,outstaff`). (c) Klaim README “8.2M+ live postings … no recruiters, no reposts, no dead links” adalah **klaim README**; docs/terms-nya sendiri menyatakan listing berasal dari third-party dan tidak menjamin masih buka. (d) robots freehire melarang `/api/v1/go/`, jadi agent jangan crawl endpoint redirect itu.
4. **Jika tidak mau bayar API plan dan ingin direct link ATS 100%:** tidak ada repo tunggal yang siap pakai. Arsitektur terbaik adalah **kumpulan company/board** (dari `remoteintech/remote-jobs` atau daftar kurasi di kode `zeroghostjobs`, atau board catalog freehire) **+ query API publik ATS** (Greenhouse/Ashby/Lever/SmartRecruiters) **+ normalisasi/filter/dedupe sendiri**. Ini memberi link asli dan `publishedAt`/`first_published` langsung dari sumber, tetapi Anda memelihara classifier seniority/stack/salary dan menghormati rate limit/ToS tiap ATS.
5. **Fallback statis (tanpa API/backend):** `zeroghostjobs/daily-remote-tech-jobs` adalah satu-satunya kandidat yang punya **`jobs.json` terstruktur + 82/82 link direct ATS + GitHub Actions harian**; tetapi baru dibuat 2026-12-13, 1 ⭐, remote flag-nya noisy (`isRemote` Ashby bisa `true` untuk `workplaceType: Hybrid`), dan umur Greenhouse dihitung dari `updated_at`. Statusnya **watchlist**, bukan sumber tunggal.
6. **Kandidat yang ditolak untuk pipeline ini:** `Nithur-M/work-from-anywhere` (semua link aggregator + label “0 days ago” palsu; 8/18 expired, 2/18 404), `lukasz-madon/awesome-remote-job` (direktori resource, stale sejak 2026-09-21), `remote-jp/remote-in-japan` (direktori perusahaan Jepang), `remoteintech/remote-jobs` (direktori 877 profil perusahaan, tanpa lowongan, `updatedAt` stale — hanya untuk company discovery), `maurobonfietti/remote-jobs` (1.422 baris tapi 100% wrapper `opentoworkremote.com`; 58,1% lokasi tidak mengandung “remote”; tanpa file terstruktur — hanya lead harian yang wajib dibersihkan), `speedyapply/2027-SWE-College-Jobs` (direct ATS dan fresh, tetapi khusus new-grad/internship SWE; hanya 95/2.971 baris (3,2%) yang lokasinya menyebut remote).

### Rekomendasi singkat per kebutuhan

| Kebutuhan | Pilihan | Alasan |
|---|---|---|
| **Backend/sumber utama untuk filter kriteria user + siap dihubungkan ke agent** | **`strelov1/freehire`** (API/MCP) | Schema konsisten, filter remote/seniority/skills/salary/date/source_type, freshness lifecycle + change feed, dedupe, MCP/CLI, self-host MIT. Perlu plan berbayar untuk original link. |
| **Direct ATS link tanpa biaya API pihak ketiga** | Arsitektur DIY: company/board list + public ATS APIs (Greenhouse/Ashby/Lever/SmartRecruiters) | Link langsung ke ATS/company; tidak ada single repo yang lengkap. Wajib verifikasi live + patuhi terms/rate limit. |
| **Kalau harus satu repo statis saja** | `zeroghostjobs/daily-remote-tech-jobs` (watchlist) | `jobs.json` + direct ATS + Actions harian; volume kecil (82), repo umur 6 hari, remote flag noisy. |
| **Lead volume harian (gratis) lalu verifikasi manual/agent** | `maurobonfietti/remote-jobs` | 1.422 rows, commit harian, tanggal fresh; tetapi 100% aggregator wrapper, 41,9% remote-ish, 61 duplikat. |
| **Niche new-grad/internship SWE (bukan remote-only)** | `speedyapply/2027-SWE-College-Jobs` | 2.971 direct ATS links, salary untuk tabel US, Actions harian; hanya 3,2% remote. |
| **Company discovery / mapping perusahaan → careers URL** | `remoteintech/remote-jobs` (877 profil) atau `boards` catalog freehire | Profil remote policy/technologies; `updatedAt` stale, verifikasi `careers_url` dulu. |
| **Referensi job board/komunitas** | `lukasz-madon/awesome-remote-job` | 74 job board + 16 aggregator; stale, bukan feed lowongan. |

---

## 2. Metode, sampel, dan batas

### 2.1 Pemeriksaan data
- Metadata 8 repo via GitHub REST API (snapshot 03:08–03:20 UTC).
- Isi repo:
  - `maurobonfietti/remote-jobs`: parse 1.422 baris tabel README; hitung host, tanggal, lokasi remote-ish, duplikat; ambil 12 baris acak (seed 20261219) dan cek halamannya.
  - `Nithur-M/work-from-anywhere`: ambil 16 file kategori `.md`, parse entri; hitung URL unik; cek **semua 18 URL unik** yang ada.
  - `remoteintech/remote-jobs`: unduh tarball `main` (2,6 MB), parse 877 file `src/companies/*.md` (frontmatter); tidak mengklaim cek semua `careers_url`.
  - `lukasz-madon/awesome-remote-job`: hitung link di section Job boards/aggregators; commit terakhir.
  - `strelov1/freehire`: baca README, `docs/API.md`, `docs/features.md`, `freehire-mcp` README, terms, robots, llms.txt; panggil API publik live (`/jobs`, `/jobs/search`, `/agent/jobs/search`, `/jobs/{slug}`, `/apply-form`, `/data/jobs/search` tanpa kunci); cek 1 redirect `apply_url` (tanpa follow ke form).
  - `speedyapply/2027-SWE-College-Jobs`: parse 4 file tabel, hitung baris ber-`Apply`, host, lokasi remote, salary, duplikat; baca workflow `get-jobs.yml`.
  - `zeroghostjobs/daily-remote-tech-jobs`: parse README + `jobs.json`, baca `scripts/update_jobs.py` dan `daily-update.yml`, cek 3 run terakhir; cek 16 sampel URL direct ATS.
  - `remote-jp/remote-in-japan`: hitung baris tabel README, commit terakhir.
- Pemeriksaan ATS primary source: `robots.txt` Greenhouse/Ashby/Lever/Workday/freehire/opentoworkremote/realworkfromanywhere; docs Greenhouse Job Board API, Lever Postings API, Ashby Public Job Posting API; GET contoh API publik (`boards-api.greenhouse.io/v1/boards/gitlab/jobs`, `api.ashbyhq.com/posting-api/job-board/openai`, `api.lever.co/v0/postings/leverdemo?mode=json`, `api.smartrecruiters.com/v1/companies/SmartRecruiters/postings`); GET 1 halaman job Greenhouse (GitLab) dan 1 halaman Ashby (OpenAI), tanpa submit/klik form.
- **Batas sampel:** 12 halaman `opentoworkremote` (0,84% dari 1.422), 18/18 URL Nithur, 16/82 URL zeroghostjobs. Angka HTTP 200 bukan bukti lowongan masih menerima lamaran; 429/403/503 bukan bukti lowongan mati. Pemeriksaan tidak login, tidak menyentuh CAPTCHA, tidak mengirim lamaran.
- **Batas ATS:** terms/robots yang dicek adalah milik vendor ATS dan halaman publik, bukan nasihat hukum. Kebijakan tiap perusahaan (mis. batas jumlah lamaran per 180 hari) bisa berbeda per posting.

### 2.2 Batas kesimpulan
- Tidak ada sensus seluruh internet atau seluruh lowongan remote; tidak ada klaim “semua link hidup”. Penilaian “paling proper” adalah terhadap kriteria pipeline: kelengkapan field, kualitas link, freshness, otomasi, dan jalur apply yang bisa dipertanggungjawabkan.

---

## 3. Perbandingan utama (snapshot 2026-12-19)

| Repo | Tipe | ⭐ | Isi saat snapshot | Bentuk data | Link apply | Freshness | Commit 30h/90h | Automasi terlihat |
|---|---|---:|---|---|---|---|---:|---|
| [`strelov1/freehire`](https://github.com/strelov1/freehire) | Search engine/API/MCP (Go, MIT) | 4.045 | Katalog live via API; klaim README 8,2jt+ posting, 1jt+ perusahaan, 486 sumber | **JSON API + MCP + CLI** + Postgres/Meilisearch | Publik: redirect `freehire.me/api/v1/go/...`; asli via `/data/jobs/*` (plan berbayar) | `last_seen_at`, `closed_at`, `closed_reason`, `/jobs/changes`; situs hidup | **633 / 2.406** (28 workflow) | Actions CI/codegen/release; worker crawl/enrich terpisah; self-host Docker Compose |
| [`zeroghostjobs/daily-remote-tech-jobs`](https://github.com/zeroghostjobs/daily-remote-tech-jobs) | Feed lowongan remote tech/AI (MIT, baru) | 1 | **82 baris**, 26 perusahaan, 78 company+title unik; klaim 399 fresh roles/56 companies | README + **`jobs.json`** | **82/82 direct ATS** (Ashby 47, Greenhouse 31, Stripe 4) | Umur `Today`–`14d`; workflow harian; 16/16 sampel 200 tanpa teks expired | 7 / 7 (sejak 13 Des) | Actions `daily-update.yml` cron `0 7 * * *`, 3 run terakhir sukses; script Python stdlib |
| [`speedyapply/2027-SWE-College-Jobs`](https://github.com/speedyapply/2027-SWE-College-Jobs) | Daftar internship/new-grad SWE | 9.735 | **2.971 baris** ber-`Apply` di 4 file; 2.637 company+title unik; 636 host unik | Markdown tables | **2.971/2.971 direct ATS/company** (Workday 1.129, Greenhouse 291, SmartRecruiters 203, Amazon 193, Ashby 185, iCIMS 163, Lever 113, …) | Actions harian 12:00 UTC; commit terakhir 18 Des 17:34 UTC | 29 / 89 | Actions `get-jobs.yml`; data via Supabase (secrets) |
| [`maurobonfietti/remote-jobs`](https://github.com/maurobonfietti/remote-jobs) | Daftar lowongan agregator | 394 | **1.422 baris**; 749 perusahaan; 1.361 company+title unik (61 duplikat) | Satu README table | **1.422/1.422 wrapper `opentoworkremote.com/view/...`**; 0 direct ATS | Tanggal 11–18 Des (1.417/1.422) + 4 blank + 1 baris 21 Nov; commit harian | 30 / 90 | Tidak ada workflow di repo; commit owner ~14:00 UTC |
| [`Nithur-M/work-from-anywhere`](https://github.com/Nithur-M/work-from-anywhere) | Daftar kecil + situs sendiri | 954 | 16 file kategori; **18 URL unik**; semua label `0 days ago` | HTML/Markdown per kategori | **18/18 ke `realworkfromanywhere.com/jobs/...`**; 0 direct ATS | **2/18 404, 8/18 expired**, 8/18 aktif; hanya **5/18 aktif & ≤7 hari** | 45 / 143 | Hanya workflow pages-build-deployment; commit harian owner |
| [`remoteintech/remote-jobs`](https://github.com/remoteintech/remote-jobs) | Direktori profil perusahaan remote | 41.417 | **877 profil** `.md`; 397 fully-remote, 252 remote-friendly, 136 hybrid, 92 remote-first; 606 `careers_url` | Frontmatter YAML per perusahaan | Tidak ada lowongan; hanya `careers_url` | `updatedAt` terbaru **2026-09-09**; **0/833 ≤90 hari**, 20/833 (2,4%) ≤365 hari | 25 / 56 total; **1 / 13** menyentuh `src/companies` | CI, validasi profil, CodeQL; tidak ada scraper lowongan |
| [`lukasz-madon/awesome-remote-job`](https://github.com/lukasz-madon/awesome-remote-job) | Direktori resource/job board | 56.346 | 74 link job board + 16 aggregator + resource lain | README prose/list | Bukan listing lowongan | Commit terakhir **2026-09-21** | 0 / 1 | Workflow check di PR/push; tidak ada jadwal |
| [`remote-jp/remote-in-japan`](https://github.com/remote-jp/remote-in-japan) | Direktori perusahaan remote Jepang | 2.176 | 208 baris perusahaan (deskripsi + link rekrutmen); tanpa tanggal lowongan | README table | Link rekrutmen perusahaan | Commit terakhir **2026-12-03** | 33 / 57 | CI generate halaman; tidak ada scraper lowongan |

**Catatan angka:** `lukasz` commit 30 hari = 0 karena commit terakhir 2026-09-21; `maurobonfietti` total 1.422 baris ber-link; 4 baris tanpa tanggal (Upstart x2, Kalepa, Flohealth) dan 1 baris bertanggal 2026-11-21.

---

## 4. Pemeriksaan per repo (field, link, freshness, otomasi)

### 4.1 `strelov1/freehire` — paling proper sebagai backend, dengan syarat

**Apa yang terverifikasi langsung:**
- `GET https://freehire.me/api/v1/jobs?limit=2` (03:15 UTC) → HTTP 200, `meta.total: 10.616.839`, rate header `X-RateLimit-Limit: 300` per 60 detik untuk guest. Dua hasil pertama adalah lowongan retail Walmart Canada (`source: radancy`, `work_mode: null`) — jadi katalog tidak otomatis “tech-only”; gunakan filter `category`/`is_tech`.
- `GET /api/v1/jobs/search?work_mode=remote` → `meta.total` **432.282** (panggilan pertama) lalu **430.896** beberapa menit kemudian. Rincian source saat snapshot:
  - remote + `source_type=ats`: **283.248**
  - remote + `source_type=aggregator`: **146.181**
  - remote + `source_type=company`: **1.489**
  - remote + `source_type=social`: **708**
  - remote + `source_type=ats` + `seniority=senior` + `posted_within_days=7`: **4.222**
- `GET /api/v1/jobs/search` dan `/api/v1/agent/jobs/search` tidak butuh kunci; `/agent/jobs/search` mengembalikan `description` penuh (sampel 3.397 dan 2.977 karakter). `GET /api/v1/jobs` **mengabaikan semua filter** (docs: hanya `limit`/`offset`); filter harus lewat `/jobs/search` atau `/agent/jobs/search` dan cek `meta.ignored_params`.
- **Field yang tersedia di job publik:** `public_slug`, `title`, `company`, `company_slug`, `source`, `location`, `countries`, `regions`, `work_mode`, `skills`, `posted_at`, `created_at`, `updated_at`, `last_seen_at`, `closed_at`, plus `enrichment` (`seniority`, `category`, `employment_type`, `salary_min`, `salary_max`, `salary_currency`, `experience_years_min`, `english_level`, `education_level`, `visa_sponsorship`, `company_type`, `company_size`, `domains`) dan `reality` (`class`, `age_days`, `repost_count`, `mass_posting_count`, `fake_freshness`). Ini memenuhi hampir semua kriteria user: title, company, remote/location, tanggal, seniority, stack/skills, salary, dedupe, dan sinyal kualitas.
- **Link apply publik:** `apply_url` = `https://freehire.me/api/v1/go/{public_slug}?src=web`; pada sampel `GET /jobs`, `/jobs/search`, `/jobs/{slug}` **`url` kosong dan `source_url` tidak ada** (docs: job reads publik menjatuhkan keduanya saat `apply_url` diset; pengecualian: posting Adzuna tetap membawa `url`). Saya cek header redirect satu `apply_url`: HTTP 302 ke `https://rapanui.hiringroom.com/jobs/get_vacancy/...?utm_source=freehire.me` (ATS employer, di luar freehire). Jadi redirect bekerja, tetapi itu tetap link freehire, bukan link asli di data.
- **Original link:** docs `docs/API.md` §“Original job links” menyebut `GET /api/v1/data/jobs/search` dan `GET /api/v1/data/jobs/{slug}` mengembalikan `url` + `source_url`; butuh akun dengan API plan/Data plan. Tanpa kunci, `GET /api/v1/data/jobs/search?...` → **HTTP 401** di uji ini; docs menyebut akun tanpa paid plan **403**. Harga yang didokumentasikan (Nov 2026): API plan **$39/bln** (1.200 req/60 dtk), Data plan **$129/bln** (6.000 req/60 dtk di `/data/jobs/*`).
- **Freshness/lifecycle:** docs menjelaskan `last_seen_at` (crawl terakhir), `closed_at`/`closed_reason`, penutupan default 48 jam unseen (beberapa source sampai 35 hari), dan change feed `GET /jobs/changes` (cursor, `seq`) untuk sinkronisasi buka/tutup/buka lagi. `posted_within_days` mengikuti tanggal dari source (bisa di-restate oleh board), sedangkan `open_within_days` dihitung sejak first seen — ini penting untuk menghindari “fake freshness”. Ada filter `reality=fresh|stale|likely-evergreen` dan field `fake_freshness`.
- **Dedupe:** `public_slug` unik; `GET /jobs/{slug}/copies` mengembalikan cluster lowongan per-kota; README menyebut dedupe berbasis stable key. Saya tidak mengaudit seluruh algoritma dedupe.
- **API/MCP untuk agent:** hosted MCP `https://freehire.me/api/v1/mcp` (OAuth; remote connector) dan local server `npx -y freehire-mcp` (API key). Tools lokal antara lain `search`, `facets`, `job`, `check_jobs_open` (cek sampai 50 slug), `similar_jobs`, `company`, `apply` (menandai sudah melamar di tracking), `cv_tailor`, `cv_edit`, `experience_add_*`, `subscribe`; tool `auto_apply_*` **butuh OAuth** dan setting akun yang mengizinkan connected agent melamar. README MCP menyatakan: *“employer submission is a separate OAuth workflow that requires explicit permission and review”*. Ini satu-satunya kandidat yang punya jalur apply agent-native dengan gerbang izin.
- **Apply-form capture:** `GET /jobs/{slug}/apply-form` hanya tersedia untuk sebagian lowongan (docs: kira-kira seperenam platform ATS teknis yang bisa dibaca); satu sampel saya → HTTP 404. Jadi bahkan freehire tidak selalu tahu pertanyaan form employer.
- **Rate limit/pagination (docs):** guest 300 req/60 dtk per IP untuk read biasa + 300 terpisah untuk `/agent/jobs/search`; free account 300/akun; page max 100; `offset + limit ≤ 10000`; ada limit nginx 2 req/detik untuk request ber-`offset` atau `company_slug`. Batas ini cukup untuk polling personal, tetapi bukan untuk crawl agresif.
- **Self-host:** MIT; stack Go/Fiber + Postgres/pgvector + Meilisearch + Redis + S3; `make up` via Docker Compose; server terpisah dari worker (`cmd/ingest <provider>`, `enrich`, `search-drain`, `reindex`, `tg-ingest`, `capture-apply-form`, dll.); `JWT_SECRET` wajib, LLM opsional. Repo sangat aktif: **633 commit/30 hari, 2.406/90 hari, 28 workflow** (CI, CodeQL, codegen, container smoke, dll.).
- **Klaim vs kenyataan:** README hero mengklaim “8.2M+ live postings pulled directly from company career pages — no recruiters, no reposts, no dead links” dan “Every listing is crawled directly from a company's own ATS”. Namun README bagian Sources (snapshot 2026-12-03) menyebut **8.296.795 unique open postings**, **1.026.809 companies**, **486 sumber**: 176 ATS platforms (5.672.182 posting), **173 aggregator/job board dengan posting (2.597.090 posting, termasuk 97 channel Telegram)**, 60 company career feeds (34.151 posting). API live saya juga menunjukkan `source_type=aggregator` untuk remote = 146.181, dan hasil teratas `work_mode=remote` berasal dari `djinni`/`whatjobs-ph`. Terms freehire (last updated 28 Okt 2026) eksplisit: *“Job postings are aggregated from third-party sources. We don't control their content or accuracy, we don't guarantee a listing is still open, and applying is between you and the employer”*. Jadi klaim “no dead links”/“straight from source” adalah **klaim marketing README yang tidak terverifikasi**; untuk pipeline yang butuh directness, filter `source_type=ats` dan verifikasi ulang.
- **Terms/robots:** terms melarang *“scraping beyond our documented API”*, bypass rate limit/auth, dan penggunaan data untuk produk komersial tanpa plan; data licence plan mengizinkan menyimpan/menampilkan data selama plan aktif, melarang redistribusi raw dataset/feed. `robots.txt` freehire: `User-agent: * Allow: /`, `Disallow: /my/`, `/buddies`, `/signin`, discussion/people pages, **`Disallow: /api/v1/go/`**; robots juga menyatakan katalog tersedia lewat API publik dan meminta User-Agent yang menyebut proyek. Artinya: gunakan API (bukan scrape HTML), dan untuk link asli gunakan `/data/jobs` (plan) alih-alih crawl `/api/v1/go/` yang dilarang robots. Untuk pemakaian pribadi/non-komersial API publik gratis diizinkan; jika agent/tool dipakai orang lain atau komersial, perlu plan.

**Penilaian freehire:** backend paling lengkap untuk **filter kriteria user + status freshness + agent tooling**. Kelemahan: direct link asli berbayar, katalog mencampur aggregator/recruiter/lowongan non-tech, klaim README berlebihan, dan auto-apply hosted adalah fitur Pro (klaim README: **$5/bln**) dengan syarat izin akun/OAuth. Bukan “satu repo daftar lowongan” melainkan “satu repo aplikasi sumber lowongan”.

### 4.2 `zeroghostjobs/daily-remote-tech-jobs` — watchlist direct ATS (terbaik di antara daftar statis)

- Metadata: dibuat **2026-12-13T20:18:23Z**; 1 ⭐, 0 fork, 0 subscriber; MIT; 7 commit sejak dibuat; latest push 2026-12-18T13:30:32Z.
- Isi:
  - README: **82 baris**, 26 perusahaan, 78 pasangan company+title unik (4 duplikat).
  - `jobs.json`: `updated_at: "2026-12-18 13:30 UTC"`, `total_matched: 399`, `max_age_days: 14`, `jobs[82]`; tiap job hanya berisi `company`, `title`, `location`, `ats`, `age_days`, `apply_url` (tidak ada description/salary/seniority/skills).
  - Host link: `jobs.ashbyhq.com` 47, `job-boards.greenhouse.io` 31, `stripe.com/jobs/search?gh_jid=...` 4 — **82/82 direct ATS** (Stripe memakai Greenhouse job id). Label ATS: Ashby 47, Greenhouse 35.
  - Distribusi umur: `Today` 28, `1d` 11, `2d` 11, `3d` 7, `8d` 6, `10d` 6, `9d` 4, `6d` 3, `14d` 3, `13d` 2, `7d` 1.
- **Verifikasi live:** 16 URL sampel (dipilih merata dari 82) → **16/16 HTTP 200**, tidak ada teks `no longer accepting`/`expired`/`position has been filled`. (Sampel 19,5% dari daftar; bukan jaminan sisa 66.)
- **Cara generatornya bekerja (`scripts/update_jobs.py`):**
  - Daftar 56 perusahaan hardcoded (OpenAI, Anthropic, Perplexity, Cohere, Vercel, Supabase, GitLab, Stripe, Ramp, …); fetch Ashby `https://api.ashbyhq.com/posting-api/job-board/{slug}` dan Greenhouse `https://boards-api.greenhouse.io/v1/boards/{slug}/jobs`.
  - Filter judul tech regex; filter remote: Ashby `isRemote` **atau** `"remote" in location`; Greenhouse `"remote" in location`. Filter umur ≤14 hari: Ashby `publishedAt`; Greenhouse **`updated_at`** (bukan `first_published`!).
  - Sort terbaru, maksimal 4 per perusahaan, ambil 82 (meski `MAX_JOBS_SHOWN=100`, cap 4/company membuat 82).
  - Workflow `daily-update.yml` cron `0 7 * * *`; 3 run terakhir (16, 17, 18 Des) **sukses**; commit tanggal 18 Des 13:30 UTC (schedule GitHub meleset dari 07:00).
- **Cacat validitas yang terlihat dari kode + data:**
  - **Remote flag noisy:** 46/82 lokasi mengandung literal “remote”; sisanya lokasi seperti Singapore, Seoul, San Francisco, London, Poland. Penyebabnya, Ashby `isRemote` bisa `true` bersamaan dengan `workplaceType: "Hybrid"` — contoh nyata dari API Ashby OpenAI: job “Technical Program Manager, Compute Infrastructure”, `location: "San Francisco"`, `isRemote: true`, `workplaceType: "Hybrid"`. Jadi jangan percaya klaim “remote” tanpa cek `workplaceType`/deskripsi/negara.
  - **Freshness Greenhouse pakai `updated_at`:** lowongan lama yang diedit bisa tampak “Today”/muda; `first_published` tersedia di API Greenhouse dan lebih tepat untuk umur posting.
  - Klaim “Zero ghost jobs” tidak diaudit di sini; yang terverifikasi hanya link hidup dan sumber board ATS.
- **Penilaian:** bagus sebagai **alamat `jobs.json` untuk watchlist/benchmark** dan contoh pola `cron → ATS API → jobs.json`; belum matang sebagai satu-satunya sumber (umur repo 6 hari, 1 ⭐, 82 job, field minim, remote noisy). Jika dipakai: wajib cross-check `workplaceType`/deskripsi dan `first_published` di ATS.

### 4.3 `maurobonfietti/remote-jobs` — volume & tanggal fresh, tapi 100% aggregator wrapper

- README (290 KB, 1.484 baris): `Total: 1422 jobs found`, `Last updated: December 18, 2026`; commit terakhir `1e72b55...` (2026-12-18T14:00:10Z, “Update Jobs Openings”); commit **30/30 hari, 90/90 hari**; **tidak ada `.github/workflows`** — commit harian owner ~14:00 UTC mengindikasikan scheduler eksternal yang tidak bisa diaudit dari repo.
- Isi: **1.422 baris** tabel `Company | Position | Location | Published.Date`; 749 perusahaan unik; **1.361 company+title unik → 61 baris duplikat** (sebagian multi-lokasi).
- **Tanggal (snapshot 19 Des):** 2026-12-11 = 308; 12-12 = 84; 12-13 = 64; 12-14 = 255; 12-15 = 247; 12-16 = 226; 12-17 = 196; 12-18 = 37; 2026-11-21 = 1; **4 baris kosong** (Upstart x2, Kalepa, Flohealth). Jadi **1.109/1.422 (78,0%) bertanggal 12–18 Des (≤7 hari)**; **1.417/1.422 (99,6%) bertanggal 11–18 Des**; 4 blank; 1 baris lama 21 Nov.
- **Lokasi:** hanya **596/1.422 (41,9%)** yang mengandung `remote`/`worldwide`/`anywhere`/`:earth_americas:`; 826 (58,1%) lokasi biasa (Warszawa, Sacramento, Mysuru, Singapore, …). Daftar ini mencampur remote dengan on-site/hybrid.
- **Link:** **1.422/1.422** mengarah ke `www.opentoworkremote.com/view/{id}?utm_source=github.com...` — **0 direct ATS**. Dari 12 halaman acak yang saya cek: semuanya HTTP 200, tanpa `noindex`/catatan “more than 45 days ago”; tombol apply di HTML berupa `/apply/{id}?url=<encoded destination>`. Destinasi yang diekstrak dari href (bukan saya fetch, karena robots `opentoworkremote.com` melarang `/apply/` dan `/api/`):
  - **6 direct ATS**: 3× `job-boards.greenhouse.io`, 1× `job-boards.eu.greenhouse.io`, 1× `jobs.lever.co`, 1× `jobs.ashbyhq.com`
  - **1 company page dengan gh_jid** (`liftoff.io/job/...?gh_jid=`)
  - **2 company careers** (`digitalocean.com`, `simplepractice.com`)
  - **3 aggregator lain** (`himalayas.app`, `weworkremotely.com`, `tryremotely.com`)
  Rincian 12: Digital Ocean (company), Liftoff (company+gh_jid), AlertMedia (GH), Deluxe (Himalayas), Bazaarvoice (Lever), SGS (WeWorkRemotely), Openly (Ashby), xDesign (GH EU), Bandwidth (GH), SimplePractice (company), TripAdvisor (GH), Pure Storage (tryremotely). Jadi bahkan di dalam wrapper, tujuan apply tidak selalu ATS.
- **Robots:** `opentoworkremote.com` melarang `/apply/` dan `/api/`, hanya mengizinkan halaman `/view/`; `apply` tidak boleh di-crawl agent.
- **Keusangan link lama (dari catatan sebelumnya, bukan diulang):** 25 tautan dari README commit 90 hari lalu semuanya 200 tetapi 21/25 `noindex` + catatan >45 hari; 25 tautan dari commit 30 hari lalu 200 dan masih indexable. Snapshot 12 halaman acak saat ini belum menemukan halaman mati, tetapi itu hanya 0,84% dari 1.422.
- **Penilaian:** berguna sebagai *lead harian* bervolume; **bukan** sumber/backend yang proper untuk agent apply karena tidak ada data terstruktur, 100% wrapper, 58% bukan remote, 61 duplikat, dan resolusi ke ATS harus lewat halaman aggregator yang robots-nya melarang endpoint apply-nya.

### 4.4 `Nithur-M/work-from-anywhere` — label fresh palsu, link aggregator

- 16 file kategori `.md` di root; parse menghasilkan 21 entri dengan **18 URL unik**; **18/18** link ke `www.realworkfromanywhere.com/jobs/{slug}` (agregator), **0 direct ATS**, padahal README mengklaim kurasi langsung dari halaman karier perusahaan. Semua entri ditulis `<text>0 days ago</text>`.
- **Cek semua 18 URL (bukan sampel) pada snapshot:**
  - **2× HTTP 404**: `senior-web-design-engineer-games-ui-crytek-477` (Crytek), `senior-site-reliability-engineer-airalo-486` (Airalo).
  - **8× HTTP 200 dengan teks “This job posting has expired and no longer accepting applications.”** dan “Posted 6 months ago / Apply before Aug–Sep 2026”: Clearer, Parity, CloudLinux, LiveKit, Camunda x2, Lido, VRChat.
  - **8× aktif**: Supabase (3 hari lalu), Atlas/CoinMarketCap (1 hari), Raya (1 bulan), Defuse Labs (11 hari), Canonical (3 hari), Winona (16 hari), OpenZeppelin Solutions (1 hari), OpenZeppelin Protocol (2 hari). Yang aktif **≤7 hari hanya 5/18 (27,8%)**.
- Label `0 days ago` terbukti tidak valid: halaman yang sudah 6 bulan lalu kedaluwarsa tetap ditulis 0 days ago. (Catatan sebelumnya juga menemukan 10/18 URL sudah ada di commit 90 hari lalu.)
- Automasi: hanya workflow `pages-build-deployment`; commit **45/30 hari, 143/90 hari** oleh owner; tidak ada scraper yang bisa diaudit.
- **Penilaian:** tolak sebagai feed fresh/pipeline.

### 4.5 `remoteintech/remote-jobs` — direktori perusahaan, bukan lowongan

- 877 file `.md` di `src/companies/`; frontmatter: `title`, `slug`, `website`, `careers_url` (606 non-kosong), `region`, `remote_policy`, `company_size`, `technologies`, `addedAt`, `updatedAt`. Distribusi `remote_policy`: fully-remote 397, remote-friendly 252, hybrid 136, remote-first 92.
- Tidak ada field posisi, gaji, tanggal lowongan, seniority, atau stack per lowongan. Ini direktori perusahaan untuk **company discovery/seed board** + filter preferensi perusahaan (mis. `fully-remote`, `technologies`).
- Kesegaran profil: 833 punya `updatedAt`, 44 tidak; `updatedAt` max **2026-09-09**, min 2018-04-16; **0/833 ≤90 hari**, **20/833 (2,4%) ≤365 hari**. `addedAt` max 2026-08-30.
- Aktivitas repo: commit 25/30 hari, 56/90 hari total; tetapi yang menyentuh `src/companies/` hanya **1/30 hari, 13/90 hari** (sisanya maintenance situs/dependensi); workflow `ci.yml`, `validate-companies.yml`, `codeql-analysis.yml`, tidak ada scraper lowongan.
- **Penilaian:** bukan sumber lowongan; berguna terbatas sebagai daftar perusahaan untuk dipetakan ke ATS/board (`careers_url` harus diverifikasi karena URL karier bisa rusak).

### 4.6 `lukasz-madon/awesome-remote-job`

- 56.346 ⭐; commit terakhir **2026-09-21T15:00:51Z**; 0 commit dalam 30 hari, 1 dalam 90 hari. Isi: 74 link job board + 16 aggregator + resource lain; bukan daftar lowongan, tidak ada tanggal posting/gaji. **Tolak untuk pipeline lowongan**; hanya referensi direktori.

### 4.7 `speedyapply/2027-SWE-College-Jobs` — direct ATS, niche new-grad

- 4 file tabel (`README`, `INTERN_INTL`, `NEW_GRAD_USA`, `NEW_GRAD_INTL`); total **2.971 baris** ber-`Apply` (README 692, INTERN_INTL 555, NEW_GRAD_USA 844, NEW_GRAD_INTL 880). Header README mengklaim 3.880 — tidak cocok dengan baris yang bisa diparse (konsisten dengan catatan sebelumnya).
- **Link:** 2.971/2.971 menuju direct ATS/company career portal; 636 host unik. Terbanyak: Workday (`*.wdN.myworkdayjobs.com`) 1.129, Greenhouse 291, SmartRecruiters 203, Amazon Jobs 193, Ashby 185, iCIMS 163, Lever 113, Workable 105, Dover 62, applytojob 61, Apple 42, Microsoft 15, Google 18, stripe 14, Roblox 13, TikTok 3, dll. Tidak ada redirect aggregator. Nama host menandakan link langsung ke ATS (bukan API terstruktur).
- **Field:** Company, Position, Location, Salary (hanya tabel US: 248/2.971 baris berisi salary; README 82 + NEW_GRAD_USA 166), Apply link, Age. Tidak ada description/skills/seniority terpisah.
- **Remote:** hanya **95/2.971 (3,2%)** baris yang kolom lokasinya menyebut remote/anywhere (README 6, INTERN_INTL 10, NEW_GRAD_USA 36, NEW_GRAD_INTL 43). Ini daftar new-grad/internship SWE, bukan remote-only.
- **Freshness/otomasi:** commit terakhir 2026-12-18T17:34:49Z; commit 29/30 & 89/90 hari; Actions `get-jobs.yml` cron `0 12 * * *`, sukses; data diambil lewat Supabase (secrets `SUPABASE_URL`/`SUPABASE_KEY`). Duplikasi: 2.637 company+title unik dari 2.971 baris.
- **Penilaian:** hanya cocok untuk kriteria “new-grad/internship SWE” (terutama US); bukan sumber remote general. Untuk apply, link langsung ke Workday/Greenhouse dll. adalah nilai plus, tetapi beberapa ATS (Workday/iCIMS) bisa merespons 429/504 ke bot (catatan sebelumnya) — jangan bypass.

### 4.8 `remote-jp/remote-in-japan`

- 208 baris perusahaan di README; deskripsi Jepang + tautan rekrutmen; tidak ada tanggal posting/gaji/seniority. Commit terakhir 2026-12-03T11:04:25Z; commit 33/30, 57/90; CI generate halaman. Hanya company discovery Jepang; bukan feed lowongan.

### 4.9 Kandidat lain dari catatan sebelumnya

- `dreamworkhq/Remote-Tech-Jobs` (600 baris, semua label `0d`, 1.204/1.207 link ke `dreamworkhq.com`), `angelnikolov/remote-jobs` (177 baris, link ke `remotebackendjobs.com` dkk.), `inventionsbyhamid/work-from-home` (link ke `trueworkfromhome.com`) — mirror/aggregator beradopsi rendah; tidak ada yang lebih proper dari freehire atau zeroghostjobs untuk pipeline direct-ATS. Tidak diaudit ulang mendalam di catatan ini; detail ada di catatan freshness sebelumnya.

---

## 5. Kualitas link & kelayakan apply: primary source ATS

### 5.1 Ringkasan link per sumber (snapshot)

| Sumber | Total item | Direct ATS/company | Aggregator/wrapper | Catatan |
|---|---:|---:|---:|---|
| `zeroghostjobs` | 82 | **82 (100%)** | 0 | Ashby 47, Greenhouse 31+Stripe 4 |
| `speedyapply` | 2.971 | **2.971 (100%)** | 0 | 636 host; Workday 1.129, Greenhouse 291, dll. |
| `Nithur-M` | 18 URL unik | **0** | **18 (100%)** | `realworkfromanywhere.com` |
| `maurobonfietti` | 1.422 | **0** (di data); sampel 12 halaman: 6 direct ATS + 1 company+gh_jid + 2 company career, 3 aggregator lain | **1.422 (100%) wrapper `opentoworkremote.com`** | `/apply/` dilarang robots |
| `freehire` (hosted, public) | 430.896 remote | `source_type=ats` 283.248 (65,7%) | `source_type=aggregator` 146.181 (33,9%) + social 708 + company 1.489 | Link publik redirect `freehire.me/api/v1/go/...` (kecuali posting Adzuna yang membawa `url`); original `url` butuh plan |
| `remoteintech` | 877 perusahaan | 606 `careers_url` (bukan lowongan) | 0 | Direktori |
| `lukasz` / `remote-jp` | 74+16 link / 208 perusahaan | Bukan listing | — | Direktori/resource |

**Implikasi:** untuk kriteria “harus direct ATS”, hanya `zeroghostjobs` dan `speedyapply` yang 100% direct di antara daftar statis; freehire bisa mencapai direct ATS via `source_type=ats` tetapi link publiknya masih lewat redirect freehire sampai Anda membayar plan `/data/jobs` atau mengikuti redirect saat klik user. `maurobonfietti` dan `Nithur-M` tidak memenuhi syarat link langsung.

### 5.2 Apa yang ATS izinkan/butuhkan (primary sources)

- **Repo GitHub bukan sistem submission.** Tidak ada repo di atas yang mengirim lamaran. Lamaran dikirim lewat form employer di ATS/company site; endpoint/field/consent diatur ATS tersebut.

**Greenhouse**
- Docs Job Board API: `GET https://boards-api.greenhouse.io/v1/boards/{board_token}/jobs` (dan endpoint offices/departments/job) memberi JSON lowongan publik; “Requests may be rate limited for security and traffic reasons.”
- **Submission butuh Basic Auth employer:** docs: *“Only the application submission endpoint (`POST https://boards-api.greenhouse.io/v1/boards/{board_token}/jobs/{id}`) requires Basic Auth. The Job Board API Key must be Base64 encoded before it can be used to post applications.”* Jadi pihak ketiga tidak bisa submit lamaran lewat public job board API tanpa API key milik perusahaan.
- Respons API job GitLab memuat `absolute_url`, `updated_at`, `first_published`, `application_deadline`, `data_compliance` (GDPR: `requires_consent`, `requires_processing_consent`, `requires_retention_consent`, `retention_period`). `first_published` tersedia untuk umur posting; `updated_at` bisa berubah karena edit.
- Halaman job contoh (`job-boards.greenhouse.io/gitlab/jobs/8976624002`, HTTP 200) memuat **reCAPTCHA** dan link **Recruitment Privacy Policy** employer. robots: `boards.greenhouse.io` hanya melarang `/embed/`; `job-boards.greenhouse.io` tidak membatasi.
- **Implikasi:** membaca lowongan publik OK dengan rate limit; apply otomatis hanya mungkin melalui form hosted employer (dengan reCAPTCHA + privacy consent), bukan API publik.

**Ashby**
- Docs Public Job Posting API: `GET https://api.ashbyhq.com/posting-api/job-board/{JOB_BOARD_NAME}?includeCompensation=true` untuk “currently published Job Postings for your organization” guna membangun careers page; field mencakup `applyUrl`, `isRemote`, `workplaceType`, `publishedAt`, `employmentType`, `location`, `secondaryLocations`, `descriptionHtml`, dan compensation jika diminta.
- Uji API publik OpenAI (`https://api.ashbyhq.com/posting-api/job-board/openai`) → HTTP 200; job contoh: `isRemote: true` tetapi `workplaceType: "Hybrid"`, `location: "San Francisco"` — bukti bahwa `isRemote` saja tidak cukup untuk klaim remote.
- Halaman job OpenAI (`jobs.ashbyhq.com/openai/cd843946-...`, HTTP 200) memuat **reCAPTCHA**, link applicant privacy policy OpenAI, dan callout batas lamaran khusus perusahaan tersebut (“Candidates may not apply more than 5 times in any 180 day span”). Batas itu milik perusahaan di config Ashby, bukan limit global Ashby, tetapi menunjukkan form bisa punya aturan anti-spam.
- robots `jobs.ashbyhq.com`: `Disallow: /meeting/`, `/b/`, `/api/` (halaman job board publik diizinkan; API posting publik ada di host `api.ashbyhq.com`).
- **Implikasi:** public posting API read-only; apply harus lewat `applyUrl` (form hosted) dan tunduk pada reCAPTCHA, privacy, serta limit perusahaan.

**Lever**
- Docs Postings API (`github.com/lever/postings-api`): endpoint publik untuk list/detail posting (`GET https://api.lever.co/v0/postings/{site}?mode=json`); docs menyatakan *“all job postings in the published state are publicly viewable. These jobs may be scraped by third parties.”*
- **Apply via API butuh API key perusahaan:** `POST /v0/postings/SITE/POSTING-ID?key=APIKEY`; API key dibuat oleh Super Admin akun Lever. Docs: application POST dibatasi **2 request/detik** (bisa berubah); dokumen menyarankan *“directing candidates to Lever's hosted application form is considered a best practice”*; form kustom wajib retry 429, queue, dan *“implement spam mitigations such as captchas and session or IP based rate limits”*.
- Field application mencakup `consent.marketing`, `consent.store`, `ip`, `timezone`, `userAgent`, `acceptLanguage`, `referer` — artinya consent privasi dan atribusi adalah bagian dari form.
- robots `jobs.lever.co`: mengizinkan halaman umum (`Allow: /`), tetapi **melarang ClaudeBot, Claude-Web, anthropic-ai, GPTBot, CCBot, Bytespider, dsb.** dan `Content-Signal: search=yes, ai-train=no, use=reference`. Jangan crawl dengan bot yang dilarang; pakai API postings resmi untuk data dan form hosted untuk apply.
- **Implikasi:** apply otomatis massal via API tidak tersedia untuk pihak ketiga; form hosted + CAPTCHA/consent adalah jalur yang didukung.

**SmartRecruiters / Workday**
- SmartRecruiters public postings API `https://api.smartrecruiters.com/v1/companies/SmartRecruiters/postings` → HTTP 200 JSON (`releasedDate`, `experienceLevel`, `location`, `typeOfEmployment`, dll.); `jobs.smartrecruiters.com/robots.txt` → 404 (tidak ada robots di host itu); tetap perlu verifikasi ToS per perusahaan/ATS sebelum auto-access agresif.
- Workday: tidak ada public posting API yang saya uji di catatan ini; pengalaman sampel sebelumnya menunjukkan sebagian tenant Workday/iCIMS membalas 429/504 ke request non-browser. Anggap itu anti-bot/hand-off ke user, jangan bypass.

**Aggregator/listing robots yang relevan**
- `opentoworkremote.com/robots.txt`: `Disallow: /apply/`, `/api/`; halaman `/view/` diizinkan (plus sitemap).
- `realworkfromanywhere.com/robots.txt`: `Disallow: /go/`.
- `freehire.me/robots.txt`: `Disallow: /api/v1/go/`; mendorong pemakaian API publik dan menyebut User-Agent proyek. Terms melarang scrape di luar documented API dan bypass rate limit/auth.

### 5.3 Batas hukum/etika (bukan nasihat hukum)
- Form lamaran berisi **attestation/consent** (kebenaran data, privacy policy/GDPR, consent retensi/marketing). Agent tidak boleh mengisi jawaban palsu, memalsukan pengalaman/izin kerja/identitas, atau menyetujui consent atas nama user tanpa review eksplisit.
- **CAPTCHA/reCAPTCHA** ada di halaman Greenhouse dan Ashby yang dicek; itu adalah kontrol anti-bot. Jangan bypass; serahkan ke user bila muncul.
- Batas laju & anti-spam: Lever 2 POST/detik untuk API apply; Ashby/OpenAI dapat punya limit per perusahaan (5 lamaran/180 hari); freehire mensyaratkan setting akun untuk auto-apply; jangan kirim lamaran duplikat.
- Data pribadi (CV, telepon, email, izin kerja, salary expectation) hanya kirim lewat form resmi employer/ATS; jangan kirim ke wrapper aggregator yang tidak perlu. Simpan bukti persetujuan user dan log lamaran.

---

## 6. Penilaian untuk pipeline agent: filter → apply

| Dimensi | freehire | zeroghostjobs | speedyapply | maurobonfietti | Nithur | remoteintech | lukasz/remote-jp |
|---|---|---|---|---|---|---|---|
| Field terstruktur (title, company, location, date, seniority, stack, salary) | **Lengkap** (JSON + enrichment); salary/seniority ada bila terdeteksi | Sebagian (company, title, location, ats, age, url); tanpa salary/skills/desc | Company, position, location, salary (US), age, link; tanpa desc/skills/seniority | Hanya company, position, location, date di Markdown; tanpa salary/skills | Hanya company/title/link/label umur; tanpa lokasi/salary | Profil perusahaan (bukan job); ada remote_policy, technologies, region | Bukan job |
| Remote/lokasi eligibility | `work_mode`, regions/countries, `work_mode_remote_anywhere`, `countries_only`; tetap perlu cek deskripsi | Filter kode noisy (`isRemote` bisa Hybrid); 46/82 lokasi remote | 95/2.971 (3,2%) remote; lokasi teks | 596/1.422 (41,9%) remote-ish; 58% bukan remote | Klaim anywhere, tapi banyak expired | remote_policy perusahaan | — |
| Tanggal/freshness | `posted_at` + `open_within_days` + `last_seen_at` + `closed_at` + change feed | `age_days` dari publishedAt (Ashby) / updated_at (GH); harian | Age + Actions harian | tanggal per baris + commit harian | label `0 days ago` palsu | updatedAt stale | stale/bukan listing |
| Dedupe | `public_slug` + cluster `copies` | 78 unik dari 82 | 2.637 unik dari 2.971 | 1.361 unik dari 1.422 (61 dupes) | 18 URL unik | — | — |
| Link direct ATS | Publik: redirect freehire; asli via plan berbayar; `source_type=ats` filter | **Ya 82/82** | **Ya 2.971/2.971** | Tidak, wrapper aggregator | Tidak, aggregator | Hanya careers_url | — |
| API/otomasi | REST + MCP + CLI + changes feed; self-host MIT | GitHub Actions + `jobs.json`; tidak ada API | GitHub Actions + Markdown | Commit harian tanpa workflow | Commit harian tanpa scraper | CI validasi | CI/static |
| Apply/agent tooling | Tracking, CV tailoring evidence-based, apply-form capture (minoritas), MCP apply/auto-apply dengan OAuth + izin | Tidak ada | Tidak ada | Tidak ada | Tidak ada | Tidak ada | Tidak ada |
| Biaya/izin | API publik gratis personal; original link butuh plan $39/$129 (klaim docs); komersial butuh plan | Gratis (MIT) | Gratis (tanpa lisensi eksplisit di API metadata) | Tidak ada lisensi | Tidak ada lisensi | NOASSERTION/ISC | Tidak ada lisensi |
| Kesiapan produksi | **Tinggi** (umur repo Juni 2026, sangat aktif, hosted + self-host) | **Watchlist** (6 hari, 1 ⭐) | Niche new-grad | Lead source saja | Tolak | Company discovery | Referensi saja |

**Jawaban atas pertanyaan “mana yang paling proper”:** untuk **satu sumber/backend** pipeline agent, **`strelov1/freehire`** adalah yang paling proper karena ia menyediakan lapisan backend yang tidak dimiliki repo daftar mana pun: query terstruktur yang cocok dengan kriteria user, status buka/tutup dan freshness, dedupe, MCP/CLI, serta apply workflow dengan izin eksplisit. Namun **tidak ada satu repo pun yang cukup untuk seluruh pipeline**: Anda tetap perlu **verifikasi ATS langsung** (minimal membuka halaman lowongan/ATS untuk memastikan masih buka, lokasi/remote valid, dan field lamaran), lalu **apply lewat form resmi employer** dengan persetujuan user. Jika tidak mau membayar plan original-link freehire, arsitektur terbaik adalah **kombinasi**: freehire API (untuk discovery/filter/change feed) **atau** board catalog + ATS public APIs (untuk direct link), lalu ATS hosted form (untuk apply).

### 6.1 Arsitektur yang direkomendasikan

**Opsi A — paling cepat & paling agent-native (disarankan bila boleh memakai layanan pihak ketiga):**
1. **Discovery/filter:** `GET https://freehire.me/api/v1/jobs/search` atau `/agent/jobs/search` dengan filter user:
   - `work_mode=remote`, `regions`/`countries` (atau `work_mode_remote_anywhere=true`), `seniority`, `category`, `skills`, `salary_min`/`salary_max`+`salary_currency`, `posted_within_days`/`open_within_days`, `source_type=ats` (jika ingin hindari aggregator), `company_type_exclude=agency,outstaff`, `via_recruiter` (false/true sesuai docs), `is_tech=tech`.
   - Cek `meta.ignored_params` — parameter yang tidak dikenali diabaikan dan bisa memperlebar hasil.
   - Untuk sinkronisasi harian: simpan cursor `GET /api/v1/jobs/changes?since=...`, lalu fetch detail `GET /api/v1/jobs/{slug}` untuk job yang dibuka.
2. **Link asli:** jika memakai API plan, ambil `url`/`source_url` via `GET /api/v1/data/jobs/search` (atau Data plan); jika tidak, buka halaman detail freehire/`apply_url` hanya lewat alur yang diizinkan (perhatikan robots `/api/v1/go/`), atau gunakan Opsi B untuk direct link.
3. **Verifikasi & apply:** buka `url` (ATS/employer) untuk verifikasi final; siapkan field; user review; submit di form hosted ATS. Jika memakai fitur hosted freehire (MCP/extension/auto-apply), aktifkan hanya dengan akun/plan yang sesuai, OAuth, dan setting izin yang eksplisit; tetap review setiap lamaran.

**Opsi B — direct ATS tanpa biaya API pihak ketiga (lebih banyak kerja, kontrol lebih besar):**
1. Kumpulkan daftar `(company, ATS provider, board token)` dari `remoteintech/remote-jobs` (877 profil; 606 careers_url) atau `boards` catalog freehire (kode MIT) atau 56 company di `zeroghostjobs`.
2. Query API publik read-only ATS:
   - Greenhouse: `GET https://boards-api.greenhouse.io/v1/boards/{token}/jobs?content=false` (field `first_published`, `updated_at`, `absolute_url`, `location`, `data_compliance`)
   - Ashby: `GET https://api.ashbyhq.com/posting-api/job-board/{name}?includeCompensation=true` (field `publishedAt`, `isRemote`, `workplaceType`, `location`, `applyUrl`, `descriptionPlain`, compensation)
   - Lever: `GET https://api.lever.co/v0/postings/{site}?mode=json` (field `createdAt`, `categories.location`, `workplaceType`, `salaryRange`, `hostedUrl`, `applyUrl`)
   - SmartRecruiters: `GET https://api.smartrecruiters.com/v1/companies/{company}/postings` (field `releasedDate`, `location`, `experienceLevel`, `typeOfEmployment`)
3. Normalisasi ke schema sendiri, dedupe berdasarkan `(ats, board, job_id)` + fuzzy `(company,title,location)`, filter kriteria user, dan perlakukan semua label remote/salary/seniority sebagai sinyal yang harus diverifikasi dari deskripsi/`workplaceType`/`location`.
4. Hormati rate limit & terms masing-masing ATS; jangan fetch halaman `/apply/` milik aggregator; jangan scrape halaman Lever dengan bot yang dilarang robots; jangan bypass anti-bot.

**Opsi C — kalau hanya boleh satu file JSON statis:** `zeroghostjobs/daily-remote-tech-jobs/jobs.json` (82 job, direct ATS) sebagai watchlist, dengan verifikasi manual/API terhadap `workplaceType`, `first_published`/`publishedAt`, dan status live sebelum apply. Jangan jadikan satu-satunya sumber untuk volume.

### 6.2 Workflow aman yang realistis (fetch → filter → verify → prepare → approve → submit)

1. **Fetch & simpan:** ambil dari API/board ke database lokal; simpan `source`, `source_url`, ATS job id, `first_published`/`publishedAt`, `last_seen_at`, timestamp fetch. Jangan langsung percaya “posted today” dari label repo.
2. **Filter kriteria user:** hard constraints dulu (remote eligibility vs negara/timezone/izin kerja user, seniority, stack, salary minimum, bahasa, tipe kerja), baru ranking. Tandai lokasi yang tidak jelas sebagai `needs_verification`. Ingat geography freehire bersifat OR (region/country/city saling memperlebar) — pilih satu konsep atau baca docs.
3. **Verifikasi live di sumber:** untuk setiap kandidat, cek ATS API/halaman employer: HTTP 200 dan bukan teks `expired/no longer accepting/position filled`; cek `closed_at`/status di freehire; bandingkan umur dengan `first_published`/`publishedAt`; cek `workplaceType`/negara di deskripsi; pastikan host apply adalah domain ATS/employer resmi (bukan wrapper aggregator, atau jika wrapper, resolve hanya lewat halaman resmi yang diizinkan).
4. **Siapkan field lamaran:** gabungkan profil/CV terstruktur user; jika ada pertanyaan tambahan (freehire `apply-form` hanya menangkap sebagian), tampilkan pertanyaan form ke user bila belum yakin — jangan submit dulu. **Jangan pernah mengarang** pengalaman, gelar, izin kerja, salary expectation, atau jawaban attestation; tandai pertanyaan yang butuh input user.
5. **Persetujuan user:** tampilkan ringkasan: lowongan + link asli + sumber + tanggal + lokasi/remote + CV yang dipakai + jawaban tambahan + consent/privacy/legal yang akan disetujui. Minta persetujuan eksplisit per lamaran (atau batch untuk field identik yang sudah disetujui); user dapat mengubah/menolak.
6. **Submit & catat:** isi form resmi employer/ATS (browser session; boleh dibantu autofill), jangan bypass CAPTCHA — jika muncul, hentikan dan minta user menyelesaikannya. Hormati limit aplikasi (mis. batas per perusahaan/180 hari), jangan duplikat. Tandai “applied” hanya setelah ada konfirmasi submission dari ATS/email; simpan bukti dan jangan mengulang tanpa cek.

Prinsip yang tidak boleh dilanggar: **tidak ada auto-submit tanpa verifikasi live**, **tidak ada forging jawaban/kredensial**, **tidak ada CAPTCHA/anti-bot bypass**, **tidak ada spam/duplikasi**, dan **tidak mengirim data pribadi ke pihak yang tidak diperlukan**.

---

## 7. Snippet verifikasi ulang (tanpa token)

Endpoint publik; tanpa autentikasi GitHub kuota lebih kecil (core ±60 req/jam, Search ±10 req/menit). Untuk freehire, hormati rate limit (guest 300/60 dtk) dan jangan panggil `/api/v1/go/` (robots). Ganti tanggal sesuai snapshot.

```bash
UA='research-snapshot/1.0 (job-source-eval)'

# 1) Metadata + commit 30/90 hari (contoh: freehire, zeroghostjobs, mauro)
for r in strelov1/freehire zeroghostjobs/daily-remote-tech-jobs maurobonfietti/remote-jobs; do
  curl -sS -H 'X-GitHub-Api-Version: 2026-03-10' "https://api.github.com/repos/$r" \
    | jq -c '{full_name,stargazers_count,pushed_at,created_at,license:.license.spdx_id,default_branch}'
  for since in 2026-11-19T03:15:00Z 2026-09-20T03:15:00Z; do
    curl -sS -D - -o /dev/null \
      "https://api.github.com/repos/$r/commits?since=$since&per_page=1" \
      | grep -i '^link:' || echo "$r $since: <=1 commit"
  done
done

# 2) freehire API publik: filter remote + ATS + senior + 7 hari (tanpa kunci)
curl -sS -A "$UA" 'https://freehire.me/api/v1/jobs/search?work_mode=remote&source_type=ats&seniority=senior&posted_within_days=7&limit=3' \
  | jq '{meta, jobs:[.data[]|{public_slug,title,company,location,work_mode,posted_at,apply_url,url}]}'
# Cek ignored_params; total remote/ats; link asli butuh plan (401/403)
curl -sS -A "$UA" 'https://freehire.me/api/v1/jobs/search?work_mode=remote&source_type=ats&limit=1' \
  | jq -c '{total:.meta.total, ignored:(.meta.ignored_params // null)}'
curl -sS -A "$UA" 'https://freehire.me/api/v1/data/jobs/search?work_mode=remote&limit=1' -w '\nHTTP %{http_code}\n'

# 3) zeroghostjobs: jobs.json + workflow terakhir
curl -sS https://raw.githubusercontent.com/zeroghostjobs/daily-remote-tech-jobs/main/jobs.json \
  | jq '{updated_at,total_matched,max_age_days,count:(.jobs|length),sample:.jobs[0]}'
curl -sS -H 'X-GitHub-Api-Version: 2026-03-10' \
  'https://api.github.com/repos/zeroghostjobs/daily-remote-tech-jobs/actions/workflows/daily-update.yml/runs?per_page=3' \
  | jq -c '.workflow_runs[]|{created_at,conclusion,event}'

# 4) ATS public read-only (tidak submit lamaran)
curl -sS 'https://boards-api.greenhouse.io/v1/boards/gitlab/jobs?content=false' \
  | jq -c '.jobs[0]|{id,title,absolute_url,first_published,updated_at,location,data_compliance}'
curl -sS 'https://api.ashbyhq.com/posting-api/job-board/openai?includeCompensation=true' \
  | jq -c '.jobs[0]|{title,location,isRemote,workplaceType,publishedAt,applyUrl}'
curl -sS 'https://api.lever.co/v0/postings/leverdemo?mode=json' \
  | jq -c '.[0]|{text,categories,workplaceType,createdAt,hostedUrl,applyUrl,salaryRange}'

# 5) robots primary source (hanya GET teks)
for u in https://freehire.me/robots.txt https://www.opentoworkremote.com/robots.txt \
         https://www.realworkfromanywhere.com/robots.txt https://jobs.ashbyhq.com/robots.txt; do
  echo "=== $u"; curl -sS -m 15 -A "$UA" "$u" | head -30
done
```

Jika memakai token GitHub sendiri, simpan di env/credential helper dan jangan pernah `echo` token ke log atau catatan.

---

## 8. Sumber

**Repo kandidat (diakses 2026-12-19 UTC):**
1. https://github.com/strelov1/freehire — README, `docs/API.md`, `docs/features.md`, `openapi/api.openapi.json`, `scripts`/`cmd`, lisensi MIT.
2. https://freehire.me/docs/api — dokumentasi API (base URL, envelope, pagination, API plans, freshness/closed jobs, filtering/facets, original job links, apply-form, auto-apply).
3. https://freehire.me/llms.txt — ringkasan agent, plan, rate limit, larangan scrape di luar API.
4. https://freehire.me/terms — Terms of Service (last updated 28 Okt 2026): acceptable use, job listings disclaimer, data licence.
5. https://freehire.me/robots.txt — aturan crawl, `Disallow: /api/v1/go/`, ajakan pakai API.
6. https://github.com/strelov1/freehire-mcp — README MCP (hosted/local tools, auto_apply butuh OAuth + setting, employer submission dengan explicit permission & review).
7. Endpoint live `https://freehire.me/api/v1`: `/jobs`, `/jobs/search`, `/agent/jobs/search`, `/jobs/{slug}`, `/jobs/{slug}/apply-form`, `/data/jobs/search`, `/jobs/changes` (snapshot 03:15–03:24 UTC).
8. https://github.com/zeroghostjobs/daily-remote-tech-jobs — README, `jobs.json`, `scripts/update_jobs.py`, `.github/workflows/daily-update.yml`; lisensi MIT.
9. https://github.com/maurobonfietti/remote-jobs — README 1.422 baris; metadata & commits API.
10. https://www.opentoworkremote.com/robots.txt — `Disallow: /apply/`, `/api/`.
11. https://github.com/Nithur-M/work-from-anywhere — README + 16 file kategori; 18 URL unik; halaman `realworkfromanywhere.com/jobs/...` dicek 18/18.
12. https://www.realworkfromanywhere.com/robots.txt — `Disallow: /go/`.
13. https://github.com/remoteintech/remote-jobs — tarball `main`, 877 profil `src/companies/*.md`; workflow.
14. https://github.com/lukasz-madon/awesome-remote-job — README; commit terakhir 2026-09-21.
15. https://github.com/speedyapply/2027-SWE-College-Jobs — README + `INTERN_INTL.md`, `NEW_GRAD_USA.md`, `NEW_GRAD_INTL.md`; `.github/workflows/get-jobs.yml`.
16. https://github.com/remote-jp/remote-in-japan — README (208 baris perusahaan); commit terakhir 2026-12-03.
17. https://github.com/zeroghostjobs/daily-remote-tech-jobs/actions — run workflow terakhir.

**Dokumentasi/robots/API ATS (diakses 2026-12-19 UTC):**
18. https://docs.greenhouse.io/job-board.html — Job Board API: GET publik, rate limit, hanya POST application yang butuh Basic Auth Job Board API Key.
19. https://boards-api.greenhouse.io/v1/boards/gitlab/jobs?content=false — contoh respons publik (`first_published`, `updated_at`, `data_compliance`).
20. https://boards.greenhouse.io/robots.txt dan https://job-boards.greenhouse.io/robots.txt — aturan crawl.
21. https://job-boards.greenhouse.io/gitlab/jobs/8976624002 — halaman job publik; observasi reCAPTCHA + Recruitment Privacy Policy.
22. https://developers.ashbyhq.com/docs/public-job-posting-api — Ashby Job Postings API publik (GET posting, `applyUrl`, `isRemote`, `workplaceType`, `publishedAt`, compensation opsional).
23. https://api.ashbyhq.com/posting-api/job-board/openai?includeCompensation=true — contoh respons publik; menunjukkan `isRemote: true` + `workplaceType: Hybrid`.
24. https://jobs.ashbyhq.com/robots.txt — `Disallow: /meeting/`, `/b/`, `/api/`.
25. https://jobs.ashbyhq.com/openai/cd843946-276d-47ef-a188-f33266c64955 — halaman job publik; observasi reCAPTCHA, privacy policy, callout limit 5 lamaran/180 hari.
26. https://www.ashbyhq.com/resources/terms — Ashby Customer Terms of Service (terms untuk customer/employer).
27. https://github.com/lever/postings-api — Lever Postings API: published jobs public, apply via POST butuh API key perusahaan, rate limit apply 2 req/detik, best practice form hosted, consent fields.
28. https://jobs.lever.co/robots.txt — robots + Content-Signal; disallow ClaudeBot/GPTBot/CCBot dll., `ai-train=no`.
29. https://www.lever.co/legal — Lever Legal Center (agreements/policies).
30. https://api.smartrecruiters.com/v1/companies/SmartRecruiters/postings dan https://developers.smartrecruiters.com/docs/the-smartrecruiters-platform — SmartRecruiters public postings API/docs (contoh HTTP 200).
31. https://www.workday.com/robots.txt — robots situs Workday (bukan tenant career site); sampel sebelumnya menunjukkan sebagian tenant Workday/iCIMS membalas 429/504 ke bot.

**Catatan internal terkait:**
32. `remote-jobs-github-repos-2026-12-18.md` — metrik bintang/fork/commit historis dan koreksi API star-history.
33. `remote-jobs-freshness-recommendation-2026-12-19.md` — sampel freshness 60 halaman Mauro, 18 halaman Nithur, 15 careers_url remoteintech, 25/10 link lukasz, 15 link speedyapply, dan kandidat baru lainnya.

---

## 9. Batas akhir & hal yang belum diverifikasi

- **Klaim volume freehire** (8,2jt+ posting, 1jt+ perusahaan, 184 ATS, 486 sumber, 97 channel Telegram) adalah klaim README/docs; API live menunjukkan `meta.total` 10.616.839 pada `GET /jobs` (mencakup non-tech/retail) dan 430.896 remote, jadi angka README tidak bisa dipakai sebagai angka terverifikasi hari ini.
- **Harga freehire** (Pro $5/bln, API plan $39/bln, Data plan $129/bln) adalah klaim README/docs per Nov 2026; tidak ada pembelian/verifikasi billing yang dilakukan.
- **Klaim “no dead links”/“no recruiters”/“no reposts” freehire** bertentangan dengan bagian Sources/terms mereka sendiri (ada 173 aggregator/job board + 97 Telegram, dan terms menyatakan tidak menjamin listing masih buka). Yang terverifikasi: API/field/filter/lifecycle dan redirect `apply_url`.
- **“Zero ghost jobs” zeroghostjobs** tidak diaudit; hanya link hidup (16 sampel) dan sumber board ATS yang diverifikasi.
- **Cakupan sampel kecil** untuk Mauro (12/1.422 halaman) dan zeroghostjobs (16/82); tidak ada klaim semua lowongan masih buka. Status HTTP 200 + tidak ada teks expired bukan jaminan lowongan masih menerima lamaran sampai form dibuka.
- **Perlindungan anti-bot** (reCAPTCHA, 429/403, limit aplikasi) dapat berbeda per perusahaan dan berubah; jangan pernah menganggap ada jalur “bebas CAPTCHA” atau “pasti terkirim”. Auto-apply hosted freehire pun punya disclaimer “provider-eligibility signal, never a guarantee the submission succeeds” dan butuh izin eksplisit.
- **Kebijakan hukum/ToS** tiap ATS/employer dapat berubah dan berbeda per yurisdiksi; catatan ini bukan nasihat hukum. Sebelum produksi, baca terms/privasi employer/ATS yang dipakai dan terapkan persetujuan (consent) eksplisit dari user.
