# Repo GitHub untuk lowongan remote: mana yang paling valid, fresh, dan direkomendasikan? (snapshot 2026-12-19 UTC)

> **Historical snapshot (2026-12-19).** This file records research/planning/audit evidence
> as of that date/commit, not a current contract. Current guides: [docs index](../README.md),
> [architecture](../architecture.md), [user-flow](../user-flow.md); counts/labels may have
> changed since this snapshot.

**Pertanyaan:** Dari repo-repo GitHub seperti `remote-jobs` / `remote working` tadi, mana yang paling valid dan memang terbaru (fresh), dan mana yang kamu rekomendasikan dan kenapa?
**Snapshot data:** 2026-12-19, 02:36–02:56 UTC. Semua tanggal/waktu di catatan ini UTC.
**Melanjutkan:** `remote-jobs-github-repos-2026-12-18.md` (angka bintang/fork/commit diverifikasi ulang; beberapa angka freshness dikoreksi di bawah).
**Sumber utama:** GitHub REST API (`X-GitHub-Api-Version: 2026-03-10`) untuk metadata, commit, tree, workflow, Actions runs; file mentah README/company profile/script via `raw.githubusercontent.com` dan tarball `codeload.github.com`; HTTP GET publik ke sampel tautan lowongan/halaman karier (timeout 12–15 dtk, redirect diikuti, UA browser, konkurensi 4–8); dokumentasi resmi GitHub.
**Metode token:** token GitHub di `~/.git-credentials` dibaca di dalam script untuk GET publik, hanya di memori proses, dan **tidak pernah dicetak/ditulis ke catatan ini**. Pemeriksaan HTTP ke situs non-GitHub tidak memakai token.
**Batas klaim:** tidak ada klaim “nol scam”, “nol lowongan mati”, atau “semua remote”. Semua persentase adalah hasil sampel atau isi repo pada snapshot, bukan sensus seluruh lowongan di dunia.

---

## 1. Ringkasan dan rekomendasi

1. **Pemenang freshness untuk daftar lowongan bervolume besar di antara repo yang disebut: `maurobonfietti/remote-jobs`.** README memuat **1.422 baris** lowongan bertanggal **2026-11-21 s.d. 2026-12-18**. Pada snapshot 19 Des: **1.112 baris (78,2%) ≤7 hari**, **1.421 (99,9%) ≤8 hari** (satu-satunya baris lebih tua adalah 1 baris 21 Nov), sisanya 100% ≤30 hari. Commit **30/30 hari** (terbaru 18 Des 14:00 UTC, harian). Tapi ini **agregator** ke `opentoworkremote.com` (bukan tautan langsung ke ATS), **58,1% baris lokasinya tidak mengandung kata “remote”**, ada 61 baris duplikat company+position, dan otomasi tidak terlihat di repo (tidak ada `.github/workflows`).
2. **`Nithur-M/work-from-anywhere` rajin commit tapi tidak valid sebagai daftar fresh.** Commit 45/30 hari, tetapi daftar saat ini hanya **18 lowongan**; semuanya diberi label `0 days ago` di repo. Saat halaman dicek: **2/18 HTTP 404**, **8/18 halaman 200 bertuliskan “This job posting has expired and no longer accepting applications”** (posted 6 bulan lalu, deadline Agu/Sep 2026), dan hanya **8/18** masih aktif — dari 8 itu hanya **5** yang diposting ≤7 hari lalu. **10/18 URL sudah ada di commit 90 hari lalu**, jadi label “0 days ago” tidak bisa dipercaya. Ini bukan sumber fresh yang direkomendasikan.
3. **`remoteintech/remote-jobs` bukan daftar lowongan.** Isinya **877 profil perusahaan remote-friendly** (397 fully-remote, 252 remote-friendly, 136 hybrid, 92 remote-first). Profil tidak fresh: **0 profil diperbarui ≤90 hari**, hanya **20/833 (2,4%)** punya `updatedAt` ≤365 hari (terbaru 2026-09-09). Commit repo 25/30 hari, tetapi yang menyentuh `src/companies/` hanya **1/30 hari dan 13/90 hari**; sisanya update situs/dependensi. Pakai untuk **company discovery**, bukan lowongan.
4. **`lukasz-madon/awesome-remote-job` adalah direktori resource, bukan papan lowongan, dan sudah stale.** 56.345 ⭐, 73 tautan job board + 15 aggregator + ratusan resource lain; commit terakhir **2026-09-21** (0/30 hari, 1/90 hari), dengan **261 PR terbuka + 22 issue terbuka**. Tautan job board-nya masih banyak hidup (25/25 sampel 200), tetapi sebagai sumber lowongan tidak fresh.
5. **Repo regional/niche bukan kandidat lowongan harian global.** `remote-jp/remote-in-japan` = direktori perusahaan Jepang (208-an baris; update terakhir 3 Des); `greatghoul/remote-working` = kompilasi resource China (aktif, tetapi bukan listing lowongan); `speedyapply/2027-SWE-College-Jobs` = fresh dan otomatis harian, tetapi untuk **internship/new-grad SWE** dan **bukan remote-only** (hanya 95 dari 2.971 baris (3,2%) yang kolom lokasinya menyebut remote/anywhere); `strelov1/freehire` = **aplikasi search engine lowongan open-source** (situs `freehire.me` hidup), bukan daftar lowongan di Git.
6. **Tidak ada repo baru berbintang tinggi yang lebih baik yang terlewat.** Dari 20 query GitHub Search (2 batch; 389 + 121 repo unik di halaman teratas), kandidat fresh yang menarik justru kecil: `zeroghostjobs/daily-remote-tech-jobs` (82 lowongan, tautan langsung ke Ashby/Greenhouse, GitHub Actions harian sukses, 12/12 sampel 200) — tetapi baru dibuat **2026-12-13** dan **1 ⭐**, jadi statusnya *watchlist*, belum mapan. `dreamworkhq/Remote-Tech-Jobs` (600 baris, semua `0d`, tautan ke `dreamworkhq.com`), `angelnikolov/remote-jobs` (177 baris, tautan ke jaringan remotebackendjobs.com dsb.), dan `inventionsbyhamid/work-from-home` (28 ⭐, 295 hitungan kategori/149 slug unik, tautan ke `trueworkfromhome.com`) semuanya agregator/mirror beradopsi rendah.

### Rekomendasi singkat

| Kebutuhan | Rekomendasi | Alasan |
|---|---|---|
| **Feed lowongan fresh dari repo GitHub, volume besar** | **`maurobonfietti/remote-jobs`** | Satu-satunya repo besar di daftar ini yang benar-benar berisi ratusan lowongan bertanggal dan di-commit harian; 78,2% ≤7 hari. **Wajib difilter** ke lokasi yang menyebut remote dan diverifikasi ke ATS sebelum melamar. |
| **“Remote/anywhere” yang valid dan langsung dari ATS** | **Belum ada repo mapan.** Watchlist: `zeroghostjobs/daily-remote-tech-jobs` (82 lowongan, direct ATS, Actions harian) | Sampel 12/12 200 dan direct Greenhouse/Ashby/Stripe, tetapi umur repo 6 hari dan 1 ⭐. Jangan jadikan satu-satunya sumber. |
| **Pencarian/verifikasi lowongan lintas sumber** | **`strelov1/freehire` / `freehire.me`** (aplikasi, bukan daftar) | Open-source MIT, 635 commit/30 hari, situs hidup; klaim 8,2 juta lowongan adalah klaim README dan belum diverifikasi di sini. |
| **Company discovery (bukan lowongan)** | **`remoteintech/remote-jobs`** | 877 profil; filter `fully-remote` (397) berguna, tetapi `updatedAt` sangat jarang diperbarui; verifikasi `careers_url` dulu. |
| **Referensi job board/komunitas** | **`lukasz-madon/awesome-remote-job`** (umum) / `greatghoul/remote-working` (China) / `remote-jp/remote-in-japan` (Jepang) | Direktori resource yang berguna, tetapi stale atau bukan listing aktif; bukan feed lowongan. |
| **Internship/new-grad SWE (bukan remote-only)** | `speedyapply/2027-SWE-College-Jobs` | Diperbarui GitHub Actions harian, tautan langsung ke ATS, tetapi fokus US/internasional dan bukan remote-only. |

**Jawaban tegas:** kalau harus memilih **satu repo GitHub untuk lowongan fresh**, pilih **`maurobonfietti/remote-jobs`** dengan syarat: perlakukan sebagai *lead harian*, filter lokasi yang benar-benar remote, dan cek ulang di halaman ATS. Kalau prioritasnya **remote/anywhere yang tervalidasi**, repo mapan yang ada belum memenuhinya; gunakan `zeroghostjobs` hanya sebagai watchlist, dan untuk real-time/verified listings papan lowongan di luar GitHub atau halaman karier/ATS perusahaan tetap lebih baik karena GitHub README pada dasarnya adalah snapshot/agregator.

### Koreksi dari catatan 2026-12-18
- Catatan sebelumnya menyebut `maurobonfietti` “1.421 dari 1.422 bertanggal dalam 7 hari terakhir” pada snapshot 18 Des. Pada snapshot **19 Des**, hitungannya: **≤7 hari = 1.112 baris (78,2%)**, **≤8 hari = 1.421 baris (99,9%)** karena baris 11 Des sudah berumur 8 hari. Angka “Total: 1422 jobs” dan header “Last updated: December 18, 2026” tetap terverifikasi.
- `Nithur-M/work-from-anywhere` sebelumnya “13 entri” (snapshot 18 Des); pada snapshot ini ada **18 entri** aktif di 16 file kategori. Jumlah berubah; kualitasnya justru menunjukkan masalah di bawah.

---

## 2. Metode, sampel, dan batas

### 2.1 GitHub API dan isi repo
- Metadata repo: `GET /repos/{owner}/{repo}` untuk semua kandidat utama; tree rekursif; daftar `.github/workflows`; daftar commit (`per_page=30`) dan hitungan commit 7/30/90/365 hari lewat `GET /commits?since=...&per_page=1` + header `Link` (`rel="last"`).
- Workflow: isi file workflow diambil via `raw.githubusercontent.com`; status run lewat `GET /repos/{owner}/{repo}/actions/workflows/{workflow}/runs`.
- Isi:
  - `maurobonfietti/remote-jobs`: README 290 KB diparse dengan regex baris tabel (`| Company | Position | Location | Published.Date. |`); juga README pada commit 30 hari lalu (`c9228d45...`, 2026-11-18T14:00:13Z, 1.403 baris) dan 90 hari lalu (`ea99567a...`, 2026-09-19T14:00:11Z, 1.502 baris).
  - `Nithur-M/work-from-anywhere`: 16 file kategori `.md` di root (README hanya menautkan sebagian); setiap file diparse untuk `<h5>` perusahaan, `<h3>` posisi, `<text>` umur, dan tautan Apply; juga file pada commit 30 hari (`f0a8f420...`, 2026-11-18T03:36:24Z, 23 baris) dan 90 hari (`34ef0d79...`, 2026-09-19T02:36:24Z, 18 baris).
  - `remoteintech/remote-jobs`: tarball `main` di ekstrak ke `/tmp`; 877 file `.md` di `src/companies/` diparse `updatedAt`, `addedAt`, `remote_policy`, `careers_url`; commit yang menyentuh `src/companies` dihitung terpisah.
  - `remote-jp`, `greatghoul`, `lukasz`, `speedyapply`, `freehire`, kandidat baru: README, workflow, tree, dan untuk `speedyapply`/kandidat juga file tabel/data.

### 2.2 Sampel tautan HTTP
- Metode: `GET` dengan `User-Agent` browser, `Accept` HTML, timeout 12–15 detik, redirect diikuti; klasifikasi memakai status HTTP + isi halaman (bukan hanya status):
  - `maurobonfietti`/`opentoworkremote.com`: meta `<meta name="robots" ...>`, catatan terlihat “This job was posted more than 45 days ago”, `datePosted`, `validThrough`, meta description (`Remote ...` vs `Based in ...`).
  - `Nithur`/`realworkfromanywhere.com`: HTTP 404 dan teks terlihat **“This job posting has expired and no longer accepting applications.”**, plus “Posted … / Apply before …”.
- Ukuran sampel (bukan sensus):
  - Mauro: **60 halaman acak dari 1.422 baris saat ini** (semua dicek `robots`/catatan stale; 38 di antaranya deskripsi “Based in”); **25 halaman berlabel lokasi remote** dan **25 berlabel lokasi non-remote** untuk perbandingan deskripsi remote; **25 tautan dari README 30 hari lalu** dan **25 dari README 90 hari lalu**. Sebelumnya 50 halaman saat ini juga dicek (25+25) dengan hasil kompatibel.
  - Nithur: **semua 18 tautan saat ini** (bukan sampel); 15 tautan dari commit 30 hari dan 15 dari 90 hari untuk melihat link rot.
  - Remoteintech: **15 `careers_url`** acak dari 606 profil yang punya URL; remote-jp: **15 tautan rekrutmen**; lukasz: **25 job board + 10 aggregator**; greatghoul: **15 tautan README**; speedyapply: **15 baris ber-kata-remote + 10 baris non-remote**; `zeroghostjobs` 12 dan `angelnikolov` 12.
- Batas: sampel kecil, situs bisa memblokir bot (429/503/504 bukan bukti lowongan mati), tidak ada login/captcha, tidak ada pengecekan satu per satu pada 1.422 baris, dan tidak ada klaim cakupan seluruh lowongan. `robots`/tanda stale adalah sinyal halaman, bukan verifikasi bahwa lowongan masih menerima lamaran.

### 2.3 Pencarian GitHub
- Dua batch query `GET /search/repositories` pada 02:36–02:50 UTC:
  - Batch 1: 14 query (sort `updated`), 50 item/query → **389 repo unik**. Contoh query: `topic:remote-jobs pushed:>2026-11-01`, `remote-jobs in:name pushed:>2026-11-01`, `remote jobs in:name,description pushed:>2026-11-01`, `"remote job board" in:description,readme pushed:>2026-11-01`, `remote-jobs created:>2026-01-01 pushed:>2026-11-01`, `jobs in:name,description topic:remote-work pushed:>2026-11-01`.
  - Batch 2: 6 query (sort `stars`), 30 item/query → 121 repo unik. Contoh: `topic:remote-jobs pushed:>2026-11-01` (324 hasil total), `remote jobs in:name,description pushed:>2026-11-01` (1.378 hasil), `topic:job-board pushed:>2026-11-01` (807 hasil), `"remote jobs" in:description,readme pushed:>2026-11-01 stars:>100` (93 hasil).
- Batas Search API: fork dikecualikan default, maksimum 1.000 hasil per query, dan catatan ini hanya memeriksa halaman teratas dari tiap query. `topic:remote-jobs` tidak memuat `remoteintech/remote-jobs` (topic-nya `remote-job`/`remote-work`) dan banyak hasilnya adalah tool/aplikasi, bukan daftar lowongan. Jadi temuan “tidak ada yang lebih baik” dibatasi pada pencarian ini, bukan bukti tidak ada repo lain di luar sana.

---

## 3. Tabel utama: isi, freshness, dan otomasi

| Repo | Tipe | ⭐ (snapshot) | Isi saat snapshot | Freshness data | Commit 30h/90h | Automasi terlihat |
|---|---|---:|---|---|---:|---|
| [`maurobonfietti/remote-jobs`](https://github.com/maurobonfietti/remote-jobs) | Daftar lowongan (agregator) | 394 | **1.422 baris** lowongan, 749 perusahaan unik, 1.361 company+position unik (61 duplikat) | Tanggal 2026-11-21..12-18; **≤7h 1.112 (78,2%)**, ≤8h 1.421 (99,9%) | **30 / 90** (367/365h) | Tidak ada `.github/workflows`; commit harian owner ~14:00 UTC (indikasi scheduler eksternal) |
| [`Nithur-M/work-from-anywhere`](https://github.com/Nithur-M/work-from-anywhere) | Daftar lowongan kecil (agregator ke situs sendiri) | 954 | **18 baris** di 16 file kategori (16 perusahaan unik) | Semua label `0 days ago`; kenyataan di halaman: 8 aktif, 8 expired, 2 404; hanya **5/18 aktif & ≤7 hari** | **45 / 143** (1.076/365h) | Tidak ada workflow di repo; commit harian owner ~03:35–06:08 UTC |
| [`remoteintech/remote-jobs`](https://github.com/remoteintech/remote-jobs) | Direktori profil perusahaan | 41.417 | **877 profil** `.md`; 397 fully-remote, 252 remote-friendly, 136 hybrid, 92 remote-first; 606 `careers_url` non-kosong | `updatedAt` terbaru **2026-09-09**; 0/833 ≤90h; **20/833 (2,4%) ≤365h**; 44 tanpa `updatedAt` | 25 / 56 total repo, tetapi **1 / 13** untuk `src/companies` | CI build di push/PR; validasi profil di PR; CodeQL mingguan; Dependabot; tidak ada job scraper |
| [`lukasz-madon/awesome-remote-job`](https://github.com/lukasz-madon/awesome-remote-job) | Direktori resource/job board | 56.345 | 73 job board + 15 aggregator + 428 resource lain (516 link bernomor; 532 link markdown total) | Commit terakhir **2026-09-21**; 0/30h, 1/90h | **0 / 1** (75/365h) | `check.yml` hanya jalan di push/PR; tidak ada jadwal; 261 PR + 22 issue terbuka |
| [`remote-jp/remote-in-japan`](https://github.com/remote-jp/remote-in-japan) | Direktori perusahaan remote Jepang | 2.176 | ~217 baris tabel; 125 baris punya tautan rekrutmen | Update terakhir **2026-12-03** (16 hari sebelum snapshot); tidak ada tanggal per lowongan | **33 / 57** (17/30h menyentuh README) | CI Jekyll + generate halaman dari README; bukan scraping lowongan |
| [`greatghoul/remote-working`](https://github.com/greatghoul/remote-working) | Kompilasi resource remote China | 11.861 | Artikel, tanya-jawab, tim, channel, podcast, video, buku, tool; **bukan daftar lowongan** | Commit terakhir **2026-12-17**; update terutama lewat PR | **19 / 42** | Tidak ada workflow; 69 link di README; `channels` 11/30h commit |
| [`strelov1/freehire`](https://github.com/strelov1/freehire) | Aplikasi/search engine lowongan open-source (Go) | 4.045 | Kode crawler/API/MCP/web; **listing tidak berupa file daftar di README**; situs `freehire.me` hidup (HTTP 200) | Kode sangat aktif; klaim README “8.2M+ live postings”, “1M+ companies”, “184 ATS”, “486 sources” (belum diverifikasi) | **635 / 2.406** | GitHub Actions repo untuk CI/release/banyak workflow; data live di layanan `freehire.me` |
| [`speedyapply/2027-SWE-College-Jobs`](https://github.com/speedyapply/2027-SWE-College-Jobs) | Daftar lowongan internship/new-grad SWE | 9.735 | 4 file tabel; **2.971 baris** ber-`Apply` (header mengklaim 3.880); lokasi remote hanya **95 baris (3,2%)** | Commit terakhir **2026-12-18 17:34 UTC**; Action harian `0 12 * * *` sukses | **29 / 89** | Ya: GitHub Actions `get-jobs.yml`, commit otomatis “chore: update tables”; data via Supabase |

---

## 4. Pemeriksaan per repo

### 4.1 `maurobonfietti/remote-jobs` — paling fresh, tetapi agregator dan tidak remote-only

**Yang benar dari klaimnya:**
- README: `## Total: 1422 jobs found.` dan `### Last updated: December 18, 2026.` Cocok dengan **1.422 baris tabel** hasil parse dan commit terakhir `1e72b55d6d358f885c0faaa1d9482440656315d0` pada **2026-12-18T14:00:10Z** (pesan “Update Jobs Openings”).
- Irama commit: **7/7 hari, 30/30 hari, 90/90 hari, 367/365 hari**, hampir selalu pukul 14:00 UTC (± detik), oleh `maurobonfietti`. Ini konsisten dengan scheduler eksternal harian, tetapi **tidak ada file workflow di repo** (`.github/workflows` → 404), jadi mekanismenya tidak bisa diaudit dari repo.
- Distribusi tanggal: 2026-11-21 = 1 baris; 12-11 = 309; 12-12 = 84; 12-13 = 64; 12-14 = 256; 12-15 = 248; 12-16 = 227; 12-17 = 196; 12-18 = 37. Total 1.422.
- Keunikan: **749 perusahaan**; **1.361 pasangan company+position unik**; **61 baris duplikat** (sebagian jelas multi-lokasi, misalnya TripleTen untuk beberapa negara; bukan otomatis spam, tetapi perlu dedupe saat dipakai).

**Cacat validitas:**
- **Semua 1.422 tautan** mengarah ke `www.opentoworkremote.com/view/{id}?utm_source=github.com...` — tidak ada satu pun tautan langsung ke ATS. Halaman memang menyediakan tombol `/apply/{id}?url=...` ke ATS asal (Ashby, Greenhouse, SmartRecruiters, dll.), tetapi pengguna tetap lewat agregator.
- **Lokasi tidak selalu remote:** hanya **596/1.422 (41,9%)** baris yang kolom lokasinya memuat `remote`/`worldwide`/`anywhere`; **826 (58,1%)** tidak (contoh: “Warszawa, Poland”, “Sacramento - California, CA”, “Mysuru, India”, “Singapore”, “Phoenix, Arizona”). Pada 25 sampel berlabel remote, 23 deskripsi halaman menyebut remote dan 2 “Based in”; pada 25 sampel berlabel non-remote, **25/25** deskripsi berbunyi “Based in …” dan **0** menyebut remote. Dari **60 halaman acak baris saat ini**, **38 (63,3%)** berdeskripsi “Based in”. Jadi daftar ini mencampur lowongan remote dengan on-site/hybrid; filter lokasi `remote` tetap menyisakan risiko 2/25.
- **Status HTTP 200 bukan bukti masih buka.** Dari 25 tautan yang diambil dari README commit **90 hari lalu**, semuanya masih HTTP 200, tetapi **21/25** ber-`robots: noindex, nofollow` dan menampilkan catatan “This job was posted more than 45 days ago”; 4/25 masih indexable. Dari 25 tautan commit **30 hari lalu**, semuanya HTTP 200 dan masih indexable (umurnya ~25–38 hari, di bawah ambang 45 hari). Halaman lama tetap dilayani, hanya di-noindex/ditandai stale.
- **Sampel halaman saat ini:** 60 halaman acak dari 1.422 baris: **60/60 HTTP 200**, `robots: index, follow`, tidak ada catatan stale >45 hari, `datePosted` 11–18 Des 2026; pada 25 sampel pertama `validThrough` ≥ 2027-01-25. Sampel 60 ini tidak menemukan halaman mati, tetapi hanya 4,2% dari daftar dan tidak menjamin tidak ada entri mati/expired di sisa 1.362 baris.

**Cara pakai yang aman:** jadikan sumber lead harian; filter baris yang kolom lokasi mengandung `remote`/`worldwide`/`anywhere` (atau lebih ketat: hanya `Remote, United States`, `Remote. :earth_americas:`, `Remote, LATAM`, `Remote worldwide`); buka halaman `/view/…`, pastikan tidak ada `noindex`/stale note, lalu ikuti tombol Apply ke ATS dan cek lowongan masih terbuka serta batasan negaranya.

### 4.2 `Nithur-M/work-from-anywhere` — commit harian, tetapi label fresh menyesatkan

**Yang diklaim:** “A daily curated list of location independent jobs”, “curated directly from company careers pages”, “This repo is updated daily”, semua lowongan 100% work from anywhere.

**Yang terverifikasi:**
- Metadata: 954 ⭐; commit `42f876c42ce9ce4e76ad50153b358ad043a8ba60` pada 2026-12-18T06:08:05Z (“latest jobs updated”); commit **9/7h, 45/30h, 143/90h, 1.076/365h**. Semua commit oleh akun `Nithur-M`; tidak ada `.github/workflows` (404) — otomasi di luar repo.
- Isi saat snapshot: **18 entri** di 16 file kategori (antara lain `backend-jobs.md` 1, `devops-jobs.md` 2, `software-developer-jobs.md` 2, sisanya 1 per file), 16 perusahaan unik, 18 judul unik. Semua entri bertuliskan `<text>0 days ago</text>`. Semua tautan mengarah ke `www.realworkfromanywhere.com/jobs/{slug}` — **bukan langsung ke halaman karier perusahaan**, meski README mengklaim kurasi langsung dari company careers pages. Halaman tujuan memang menyatakan “100% worldwide remote”, dan beberapa halaman memberi deskripsi itu.
- **Validitas 18/18 entri saat ini** (bukan sampel):
  - **2/18 → HTTP 404**: `senior-web-design-engineer-games-ui-crytek-477` (Crytek) dan `senior-site-reliability-engineer-airalo-486` (Airalo).
  - **8/18 → HTTP 200 tetapi teks halaman: “This job posting has expired and no longer accepting applications.”** Contoh: LiveKit Developer Success Engineer (Posted 6 months ago; Apply before Aug 28, 2026), CloudLinux Head of QA, VRChat Senior Data Scientist, Lido Strategic Project Manager, Parity Software Engineer (AI), Clearer Junior Product Manager, Camunda Software Engineer – Infrastructure, Camunda Engineering Manager – Infrastructure.
  - **8/18 → HTTP 200 dan belum expired.** Umur posting aktual di halaman: 1 hari (2), 2 hari (1), 3 hari (2), 11 hari (1), 16 hari (1), 1 bulan (1). Jadi hanya **5/18 (27,8%)** yang sekaligus **masih aktif dan ≤7 hari**; 3/18 aktif tetapi >7 hari.
- **Penyebab label `0 days ago` tidak valid:** 10 dari 18 URL saat ini sudah ada di snapshot commit **90 hari lalu** (19 Sep 2026), dan 11 dari 18 ada di snapshot **30 hari lalu** (18 Nov 2026). Repo memang berubah setiap hari, tetapi isinya berganti sebagian dan umur di file tidak mencerminkan umur posting; bahkan halaman yang sudah expired 6 bulan tetap ditulis `0 days ago`.
- Sampel commit lama juga menunjukkan pola link mati yang sama: 15 sampel 30 hari lalu = 13×200, 2×404; 15 sampel 90 hari lalu = 13×200, 2×404.

**Penilaian:** tidak direkomendasikan sebagai feed lowongan fresh. Kalaupun ingin memakai situsnya, buka halaman lowongan dan cek “expired”/“Apply before” dulu; repo ini tidak bisa dipakai sebagai bukti lowongan masih buka.

### 4.3 `remoteintech/remote-jobs` — direktori perusahaan, bukan papan lowongan

- **Isi:** `src/companies/` berisi **877 file `.md`** (ditambah 2 file data non-.md: `companies.11tydata.js`, `companies.json`). Ini source situs `remoteintech.company`; README mengarahkan pengunjung ke situs. Field profil mencakup `title`, `careers_url`, `remote_policy`, `region`, `company_size`, `technologies`, `addedAt`, `updatedAt`; **tidak ada field posisi, gaji, atau tanggal posting**.
- **Distribusi `remote_policy`:** 397 fully-remote, 252 remote-friendly, 136 hybrid, 92 remote-first (jumlah 877).
- **Kesegaran profil:** 833 profil punya `updatedAt`; 44 tidak. Rentang `updatedAt`: 2018-04-16 s.d. **2026-09-09**. **0/833 ≤90 hari**; 1/833 ≤180 hari; **20/833 (2,4%) ≤365 hari**; 49/833 (5,9%) ≤730 hari; 97/833 (11,6%) ≤1.095 hari. Distribusi tahun `updatedAt`: 2022 = 235, 2020 = 156, 2018 = 128, 2021 = 84, 2023 = 69, 2019 = 66, 2024 = 46, 2025 = 29, 2026 = 20.
- **Aktivitas repo vs aktivitas data:** total commit 25/30h dan 56/90h, tetapi commit yang menyentuh `src/companies/` hanya **1/30h, 13/90h, 49/365h**. HEAD `bb6c0eef...` (2026-12-16T19:00:49Z) adalah “fix: handle old company addresses on the 404 page…”, bukan penambahan/verifikasi lowongan; 30 commit terakhir didominasi release, Dependabot, dan perbaikan situs.
- **Workflow:** `ci.yml` build situs di push/PR (sukses); `validate-companies.yml` validasi profil di `pull_request_target` (5 run terakhir tercatat `startup_failure`, sebelumnya sukses — layak dipantau); `codeql-analysis.yml` mingguan. Tidak ada workflow berkala yang mengecek lowongan atau memperbarui `updatedAt`.
- **Sampel tautan:** 15 `careers_url` acak dari 606 profil yang punya URL: **12/15 HTTP 200**, **1/15 HTTP 404** (`jobs.lever.co/lifen`), **2/15 gagal DNS** (`www.aimincorp.com`, `careers.packlink.com`). Dua di antaranya redirect; satu URL 200 berakhir di halaman kontak, bukan halaman karier. Sampel 15 kecil; tetap menunjukkan URL karier perlu diverifikasi.
- **Kesimpulan:** berguna untuk mencari perusahaan remote-friendly (terutama filter `fully-remote`), tetapi **bukan** sumber lowongan fresh dan tidak cocok untuk jawaban “lowongan terbaru”.

### 4.4 `lukasz-madon/awesome-remote-job` — direktori resource yang stale

- 56.345 ⭐ (tertinggi di antara semua kandidat), 5.403 fork, 1.148 subscriber; tetapi **bukan** papan lowongan dan tidak aktif di branch utama.
- Commit terakhir `d7c1d773...` pada **2026-09-21T15:00:51Z** (merge PR #1095); hitungan commit **0/7h, 0/30h, 1/90h, 75/365h**. Ada **261 PR terbuka + 22 issue terbuka**; workflow `check.yml` (awesome_bot) hanya dipicu push/PR, dan run terbaru pada PR adalah `action_required` — antrean PR tidak otomatis ter-merge.
- Isi: bagian `## Job boards` berisi **73 tautan** (termasuk `realworkfromanywhere.com` dan `remoteintech/remote-jobs`), `## Job boards aggregators` **15 tautan**, total 516 tautan bernomor di seluruh README (532 link markdown termasuk badge/link lain). Ada cacat ketik yang lolos, misalnya `https//devtooljobs.com/` (tanpa titik dua).
- Sampel: **25/25 tautan job board → HTTP 200**; **9/10 aggregator → HTTP 200** (satu 503 untuk `remote.io`, kemungkinan sementara/blokir bot). Jadi tautan referensinya masih banyak hidup, tetapi daftar ini tidak memberi lowongan terbaru; umur konten dan merge terakhir 89 hari.
- **Kesimpulan:** referensi direktori job board yang luas; bukan feed fresh. Untuk 2026, banyak job board di dalamnya sudah digantikan/berubah, dan PR baru tidak cepat masuk.

### 4.5 Regional dan niche

- **`remote-jp/remote-in-japan`** (2.176 ⭐): direktori perusahaan remote di Jepang, README ~217 baris tabel (208-an perusahaan) dengan deskripsi Jepang, tech stack, dan tautan rekrutmen (125 baris punya tautan rekrutmen). Commit terakhir `000c055c` **2026-12-03T11:04:25Z**; commit 33/30h, 57/90h (banyak commit hasil generate halaman CI). CI (`ci.yml`) menjalankan Jekyll, `rake upsert_data_by_readme`, test, lalu auto-commit halaman `en`/`ja`; tidak ada job scraping. Sampel 15 tautan rekrutmen: **13×200**, **1×404** (`corp.wamazing.com/recruit`), **1×403** redirect ke tenant HERP lain. Berguna hanya untuk company discovery Jepang; tidak ada tanggal lowongan.
- **`greatghoul/remote-working`** (11.861 ⭐): kompilasi resource remote China (artikel, masalah, tim, channel, podcast, video, buku, dll.), bukan daftar lowongan. Commit terakhir `33a0c74f` **2026-12-17T01:39:00Z**; commit 19/30h, 42/90h; tidak ada workflow; update lewat PR. Sampel 15 tautan README: **14×200**, **1 gagal DNS** (`remotefrom.cn`). Aktif dan berguna untuk resource China, tetapi bukan fresh job feed.
- **`strelov1/freehire`** (4.045 ⭐; MIT; Go): aplikasi open-source (crawler, API, MCP server, web app, ekstensi) dengan situs hidup `https://freehire.me/` (HTTP 200; title “freehire — the open-source search engine for tech jobs”). README mengklaim **8,2 juta+ live postings dari 1.000.000+ perusahaan, 184 ATS, 486 sumber, 97 channel Telegram**; fitur remote/work-format tersedia; klaim ini **belum diverifikasi** di catatan ini. Aktivitas kode sangat tinggi: **635 commit/30h, 2.406/90h**; 81/7h. Ini tool/search engine, bukan daftar lowongan yang bisa di-diff di README. Cocok kalau ingin self-host atau query API; bukan bukti “repo GitHub daftar lowongan paling fresh”.
- **`speedyapply/2027-SWE-College-Jobs`** (9.735 ⭐): daftar internship/new-grad SWE 2027 (US + internasional) yang di-update otomatis lewat GitHub Actions `get-jobs.yml` (`cron: '0 12 * * *'`), commit “chore: update tables” oleh `cullenwatson`, **29/30h dan 89/90h**, run terjadwal terakhir sukses (18 Des 17:34 UTC). Isi: 4 file tabel; hitungan baris ber-`<img alt="Apply">` = **2.971** (INTERN_INTL 555, NEW_GRAD_USA 844, NEW_GRAD_INTL 880, README 692) sedangkan header mengklaim **3.880** (844+1.136+681+1.219) — ada ketidaksesuaian angka header vs baris yang bisa diparse. Tautan apply langsung ke Greenhouse/Lever/Workday/BambooHR/iCIMS. Hanya **95 dari 2.971 baris (3,2%)** yang kolom lokasinya menyebut `remote`/`anywhere` (120 baris jika penyebutan remote dihitung di kolom mana pun); ini bukan repo remote. Sampel 15 baris ber-kata-remote (kata remote bisa di judul/deskripsi): 11×200, 4×429; 10 baris non-remote: 5×200, 3×429, 2×504. 429/504 berasal dari Workday/iCIMS yang biasanya memblokir bot, bukan bukti lowongan mati. Berguna hanya untuk freshgrad/internship SWE, bukan untuk lowongan remote.

---

## 5. Kandidat baru dari pencarian GitHub

Dari 20 query (lihat §2.3), tidak muncul repo remote-only ber-bintang tinggi dan harian yang lebih baik dari yang sudah dibahas. Yang layak dicatat sebagai kandidat kecil:

| Repo | ⭐ | Dibuat | Isi / sampel | Automasi & link | Catatan |
|---|---:|---|---|---|---|
| [`zeroghostjobs/daily-remote-tech-jobs`](https://github.com/zeroghostjobs/daily-remote-tech-jobs) | 1 | 2026-12-13 | **82 baris**; umur `Today` 28, `1d` 11, `2d` 11, `3d` 7, `8d` 6, dst (klaim ≤14 hari); 47 link Ashby, 31 Greenhouse, 4 Stripe | Workflow `daily-update.yml` (`0 7 * * *`), 3 run terjadwal terakhir (16–18 Des) sukses; commit 7/30h; **12/12 sampel 200** langsung ke ATS | Paling menarik untuk “direct ATS + remote-only”, tetapi umur repo 6 hari dan 1 ⭐ → watchlist, belum mapan; klaim “zero ghost jobs/zero agencies” belum diaudit |
| [`dreamworkhq/Remote-Tech-Jobs`](https://github.com/dreamworkhq/Remote-Tech-Jobs) | 9 | 2026-07-07 | **600 baris**; **semua 600 berumur `0d`**; 1.204 dari 1.207 link ke `www.dreamworkhq.com` (agregator) | Workflow `update.yml` (`23 10 * * *`), 3 run terakhir sukses; commit 30/30h | Volume bagus tetapi label umur seragam `0d` patut dicurigai; bukan tautan direct ATS |
| [`angelnikolov/remote-jobs`](https://github.com/angelnikolov/remote-jobs) | 5 | 2026-11-14 | **177 baris** (README klaim “177 jobs, updated December 18, 2026”); 133 link `remotebackendjobs.com`, 24 `remotefrontendjobs.com`, 23 `remotejavajobs.com` | Tidak ada workflow; commit 25/30h; 12/12 sampel 200 | Tautan ke jaringan situs sendiri, bukan direct ATS; adopsi rendah |
| [`inventionsbyhamid/work-from-home`](https://github.com/inventionsbyhamid/work-from-home) | 28 | 2025-10-12 | 27 file kategori; jumlah angka di README 295, slug unik 149 (duplikat antar-kategori); link semua ke `trueworkfromhome.com` | Tidak ada workflow; commit **945/30h** (commit per kategori, terbaru 19 Des 00:01 UTC) | Klaim “100% remote”; low-adoption mirror/agregator; beberapa peran sama dengan yang ada di Nithur (OpenZeppelin, CoinMarketCap, Defuse Labs) |
| [`Tivrin/global-remote-jobs-2026`](https://github.com/Tivrin/global-remote-jobs-2026) | 0 | 2026-12-03 | 220 baris; contoh tanggal di README 11 Des & 4 Des; 241 link ke `tivrin.com` | Workflow `daily-update.yml` (`30 4 * * *`), commit 21/30h | 0 ⭐, link ke situs sendiri, tanggal tidak sampai 18/19 Des; belum layak |

Kandidat lain yang muncul di pencarian tetapi **bukan** papan lowongan remote-only yang lebih baik: `speedyapply/2027-SWE-College-Jobs` (sudah dibahas), `backend-br/vagas` (8.114 ⭐; lowongan backend Brazil lewat issue, pushed 30 Nov), `readytotouch/readytotouch` (2.121 ⭐; daftar perusahaan produk, pushed 18 Des), `rebase-network/who-is-hiring` (1.948 ⭐; hiring China/Web3 lewat issue, pushed 18 Des), `remote-es/remotes` (2.857 ⭐; daftar perusahaan remote Spanyol, pushed 15 Nov), `emredurukn/awesome-job-boards` (1.141 ⭐; daftar job board, pushed 14 Des), `matildaexp/remote-latam` (367 ⭐; diklaim kurasi lowongan US untuk LATAM, pushed 1 Des). Ini hanya metadata dari Search API dan tidak diuji mendalam di sini; yang jelas mereka bukan kandidat “daftar lowongan remote harian” yang lebih unggul.

---

## 6. Penilaian validitas + freshness

| Dimensi | `maurobonfietti/remote-jobs` | `Nithur-M/work-from-anywhere` | `remoteintech/remote-jobs` | `lukasz-madon/awesome-remote-job` | `remote-jp` / `greatghoul` | `zeroghostjobs` (watchlist) |
|---|---|---|---|---|---|---|
| Lowongan aktual bertanggal | Ya: 1.422 baris, 21 Nov–18 Des | Ya, 18 baris, tapi label umur palsu | Tidak (profil) | Tidak | Tidak | Ya: 82 baris, umur Today–8d+ |
| Freshness update repo | Harian (30/30h) | Harian (45/30h) | 25/30h total; 1/30h profil | Stale (0/30h) | 19–33/30h, isi resource/direktori | 7/30h, 7 hari sejak dibuat |
| Lowongan ≤7 hari | 1.112/1.422 (78,2%) | 5/18 (27,8%) yang aktif & ≤7h | 0 profil ≤90h | 0 | Bukan listing | Mayoritas (Today/1d/2d/3d) |
| Lowongan mati/expired | 0/60 sampel acak saat ini (tapi 21/25 tautan 90h lalu noindex/stale) | **10/18** (8 expired + 2 404) | 3/15 URL karier gagal + 1 halaman kontak | 1/35 tautan gagal (503) | 1/15 (remote-jp 404), 1/15 (greatghoul DNS) | 0/12 sampel (langsung ATS) |
| Remote-valid | Hanya 596/1.422 (41,9%) lokasi bertanda remote; 60,3% lainnya “Based in” di sampel | Situs klaim 100% anywhere, tetapi banyak expired | Direktori campuran: 397 fully-remote dari 877 | Job board bisa difilter remote, bukan listing | Jepang/China, direktori/resource | Klaim remote-only + ATS; belum audit |
| Otomasi | Commit harian konsisten; workflow tidak terlihat | Commit harian; workflow tidak terlihat | CI/validasi/Dependabot; tidak ada scrape | Workflow cek link di PR; tidak ada jadwal | CI generate halaman (remote-jp); greatghoul PR | GitHub Actions harian, run sukses |
| Risiko utama | Agregator, non-remote rows, tautan tidak langsung | Banyak expired/404, label fresh menyesatkan | Profil stale, URL karier rusak | Stale, PR menumpuk, bukan listing | Scope regional, bukan listing | Baru, sepi, klaim belum teraudit |

**Alasan `maurobonfietti` tetap rekomendasi utama untuk feed harian:** hanya repo ini yang menggabungkan (a) volume ribuan baris, (b) tanggal per lowongan yang cocok dengan commit harian, dan (c) sampel halaman saat ini yang semuanya live/indexable. **Alasan tidak bisa disebut “remote jobs tervalidasi”:** 58,1% baris tidak berlabel remote, 100% tautan lewat agregator, dan keandalan link lama tidak bisa disamakan dengan status HTTP 200.

**Di luar GitHub:** untuk real-time/verified listings, papan lowongan di luar GitHub dan halaman karier/ATS perusahaan tetap lebih baik daripada repo daftar. Repo-repo di atas pun pada akhirnya mengarah ke ATS (Greenhouse, Ashby, Lever, Workday, SmartRecruiters, iCIMS) atau ke agregator milik sendiri (`opentoworkremote.com`, `realworkfromanywhere.com`, `dreamworkhq.com`, `trueworkfromhome.com`). Pemeriksaan langsung ke URL ATS (sumber primer) menemukan 12/12 sampel `zeroghostjobs` dan 11/15 sampel remote `speedyapply` merespons 200; sebagian Workday/iCIMS membalas 429/504 karena perlindungan bot. Jadi untuk lamaran nyata: dapatkan lead dari repo, lalu verifikasi di ATS perusahaan.

---

## 7. Snippet verifikasi ulang (tanpa token)

Semua perintah di bawah memakai endpoint publik dan tanpa token; batas tanpa autentikasi GitHub: core ±60 request/jam dan Search ±10 request/menit. Untuk halaman lowongan, sertakan `-A` agar tidak dianggap bot.

```bash
# 1) Metadata dan aktivitas commit 30/90 hari repo utama (contoh: maurobonfietti)
curl -sS -H 'X-GitHub-Api-Version: 2026-03-10' \
  https://api.github.com/repos/maurobonfietti/remote-jobs \
  | jq '{full_name,stargazers_count,forks_count,subscribers_count,open_issues_count,pushed_at,updated_at,default_branch}'

for d in 2026-11-19T02:45:00Z 2026-09-20T02:45:00Z; do
  curl -sS -D - -o /dev/null \
    "https://api.github.com/repos/maurobonfietti/remote-jobs/commits?since=$d&per_page=1" \
    | grep -i '^link:' || echo "no Link header (<=1 commit)"
done

# 2) Hitung baris, tanggal, dan proporsi lokasi ber-kata remote di README Mauro
curl -sS https://raw.githubusercontent.com/maurobonfietti/remote-jobs/main/README.md -o /tmp/mauro.md
grep -cE '^\|.*opentoworkremote\.com/view/' /tmp/mauro.md          # 1422
grep -oE '2026-[0-9]{2}-[0-9]{2}' /tmp/mauro.md | sort | uniq -c    # sebaran tanggal
grep -cE '^\|.*\|\s*Remote[^|]*\|' /tmp/mauro.md                  # pendekatan lokasi berawalan Remote

# 3) Cek status halaman lowongan Mauro (bukan hanya HTTP 200)
curl -sS -A 'Mozilla/5.0' \
  'https://www.opentoworkremote.com/view/1519170?utm_source=github.com&ref=github.com&' \
  | grep -oE '<meta name="robots" content="[^"]+"|"datePosted":"[^"]+"|"validThrough":"[^"]+"' | head -3

# 4) Cek label expired di halaman Nithur
curl -sS -A 'Mozilla/5.0' \
  'https://www.realworkfromanywhere.com/jobs/developer-success-engineer-livekit-8689' \
  | grep -o 'This job posting has expired' | head -1

# 5) Cek 18 tautan Nithur saat ini tanpa hardcode daftar (parse file kategori)
python3 - <<'PY'
import re, urllib.request
base='https://raw.githubusercontent.com/Nithur-M/work-from-anywhere/main/'
cats=['developer-jobs.md','devops-jobs.md','backend-jobs.md','data-science-jobs.md',
      'design-jobs.md','devops-and-sysadmin-jobs.md','frontend-jobs.md','fullstack-jobs.md',
      'product-jobs.md','product-manager-jobs.md','project-manager-jobs.md',
      'quality-assurance-jobs.md','site-reliability-engineer-jobs.md',
      'software-developer-jobs.md','software-engineer-jobs.md','ui-ux-jobs.md']
for f in cats:
    t=urllib.request.urlopen(urllib.request.Request(base+f,headers={'User-Agent':'r'}),timeout=30).read().decode()
    for m in re.finditer(r'<h5>(.*?)</h5>\s*<h3>(.*?)</h3>.*?<text>(.*?)</text>.*?<a href="(.*?)"', t, re.S):
        print(m.group(1).strip(), '|', re.sub(r'\s+',' ',m.group(2)).strip()[:50], '|', m.group(3), '|', m.group(4))
PY

# 6) Freshness profil remoteintech (tarball -> updatedAt)
curl -sSL https://codeload.github.com/remoteintech/remote-jobs/tar.gz/refs/heads/main \
  | tar -xz -C /tmp
grep -h '^updatedAt:' /tmp/remote-jobs-main/src/companies/*.md \
  | sed -E 's/^updatedAt:[[:space:]]*//' | cut -c1-10 | sort | uniq -c | tail

# 7) Commit yang benar-benar menyentuh data lowongan/profil (bukan commit situs)
curl -sS -D - -o /dev/null \
  'https://api.github.com/repos/remoteintech/remote-jobs/commits?path=src/companies&since=2026-11-19T02:45:00Z&per_page=1' \
  | grep -i '^link:'
curl -sS -D - -o /dev/null \
  'https://api.github.com/repos/Nithur-M/work-from-anywhere/commits?since=2026-11-19T02:45:00Z&per_page=1' \
  | grep -i '^link:'
```

Catatan snippet: `grep -cE '^\|.*\|\s*Remote[^|]*\|'` hanyalah pendekatan kasar untuk lokasi berawalan “Remote”; angka yang dilaporkan di catatan ini (596/1.422) dihitung dengan regex `remote|worldwide|anywhere` pada kolom lokasi. Jika ingin memakai API dengan token dari `~/.git-credentials`, baca di dalam script dan jangan pernah `echo` token; catatan ini sendiri tidak membutuhkannya.

---

## 8. Sumber

**Dokumentasi resmi GitHub (diakses 2026-12-19 UTC):**
1. https://docs.github.com/en/rest/search/search#search-repositories — parameter `sort`, `q`, batas hasil 1.000 per query, rate limit Search.
2. https://docs.github.com/en/search-github/searching-on-github/searching-for-repositories — fork dikecualikan default; perlu `fork:true`/`fork:only`.
3. https://docs.github.com/en/rest/using-the-rest-api/rate-limits-for-the-rest-api — batas core/Search untuk request publik vs authenticated.
4. https://docs.github.com/en/rest/commits/commits#list-commits — parameter `since`, `path`, `per_page`; header `Link` untuk pagination.
5. https://docs.github.com/en/rest/actions/workflow-runs#list-workflow-runs-for-a-workflow — status run workflow/schedule.
6. https://docs.github.com/en/rest/repos/repos#get-a-repository dan https://docs.github.com/en/rest/repos/contents#get-repository-content — field metadata dan isi file.

**Repo utama dan data mentah:**
7. https://github.com/maurobonfietti/remote-jobs ; https://raw.githubusercontent.com/maurobonfietti/remote-jobs/main/README.md ; https://api.github.com/repos/maurobonfietti/remote-jobs/commits?since=2026-11-19T02:45:00Z&per_page=1 ; commit 30h `c9228d45968844fe84af706c398e867d817c97e5`, commit 90h `ea99567ab992ecc3361d03ec48db69b378ddeaa6`; contoh halaman https://www.opentoworkremote.com/view/1508324?utm_source=github.com&ref=github.com& dan https://www.opentoworkremote.com/view/1519170?utm_source=github.com&ref=github.com&
8. https://github.com/Nithur-M/work-from-anywhere ; https://raw.githubusercontent.com/Nithur-M/work-from-anywhere/main/README.md ; file kategori `backend-jobs.md`, `devops-jobs.md`, `software-developer-jobs.md`, dll.; commit 30h `f0a8f420a4c76340f4729ac5c2911b3d76e32106`, commit 90h `34ef0d79b83fc5e40cdc06ce259fb8bd08d21a03`; contoh halaman expired https://www.realworkfromanywhere.com/jobs/developer-success-engineer-livekit-8689 dan https://www.realworkfromanywhere.com/jobs/software-engineer-infrastructure-camunda-461
9. https://github.com/remoteintech/remote-jobs ; https://raw.githubusercontent.com/remoteintech/remote-jobs/main/README.md ; https://codeload.github.com/remoteintech/remote-jobs/tar.gz/refs/heads/main ; workflow `.github/workflows/ci.yml`, `.github/workflows/validate-companies.yml`, `.github/workflows/codeql-analysis.yml`; `scripts/check-links.sh`; commits `path=src/companies`
10. https://github.com/lukasz-madon/awesome-remote-job ; https://raw.githubusercontent.com/lukasz-madon/awesome-remote-job/master/README.md ; `.github/workflows/check.yml`; pencarian PR terbuka `https://api.github.com/search/issues?q=repo:lukasz-madon/awesome-remote-job+is:pr+is:open`
11. https://github.com/remote-jp/remote-in-japan ; https://raw.githubusercontent.com/remote-jp/remote-in-japan/main/README.md ; `.github/workflows/ci.yml`
12. https://github.com/greatghoul/remote-working ; https://raw.githubusercontent.com/greatghoul/remote-working/master/README.md
13. https://github.com/strelov1/freehire ; https://raw.githubusercontent.com/strelov1/freehire/main/README.md ; https://freehire.me/
14. https://github.com/speedyapply/2027-SWE-College-Jobs ; https://raw.githubusercontent.com/speedyapply/2027-SWE-College-Jobs/main/README.md ; `INTERN_INTL.md`, `NEW_GRAD_USA.md`, `NEW_GRAD_INTL.md` ; `.github/workflows/get-jobs.yml`, `.github/workflows/add-or-update-job.yml`

**Kandidat baru dan pembanding pencarian:**
15. https://github.com/zeroghostjobs/daily-remote-tech-jobs — README, `jobs.json`, `.github/workflows/daily-update.yml`, Actions runs 16–18 Des 2026.
16. https://github.com/dreamworkhq/Remote-Tech-Jobs — README, `.github/workflows/update.yml`; https://github.com/angelnikolov/remote-jobs — README, `JUNIOR.md`; https://github.com/inventionsbyhamid/work-from-home — README + file kategori; https://github.com/Tivrin/global-remote-jobs-2026 — README, `.github/workflows/daily-update.yml`.
17. Metadata Search API (2 batch) untuk `topic:remote-jobs`, `remote jobs`, `topic:job-board`, `"remote job board"`, `remote-jobs created:>2026-01-01`, `topic:remote-work`, dan query terkait; kandidat pembanding yang disebut di §5: `backend-br/vagas`, `readytotouch/readytotouch`, `rebase-network/who-is-hiring`, `remote-es/remotes`, `emredurukn/awesome-job-boards`, `matildaexp/remote-latam`.
