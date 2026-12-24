# Readiness — pipeline agent untuk cari & lamar remote jobs atas nama user (2026-12-19)

> **Historical snapshot (2026-12-19).** This file records research/planning/audit evidence
> as of that date/commit, not a current contract. Current guides: [docs index](../README.md),
> [architecture](../architecture.md), [user-flow](../user-flow.md); counts/labels may have
> changed since this snapshot.

**Pertanyaan:** Berdasarkan hal-hal yang sudah dibuat/diriset, apakah semuanya sudah ready dan siap digunakan, atau masih ada yang perlu diperhatikan?
**Snapshot live:** 2026-12-19, 11:26 UTC (retry IPv4 setelah timeout Cloudflare/GitHub pada percobaan sebelumnya).
**Ruang lingkup:** kesiapan sumber data dan pipeline agent untuk mencari lowongan remote sesuai kriteria user lalu membantu **mendaftar/melamar atas nama user**.
**Batas:** penilaian read-only. Tidak ada lamaran, submit form, login ATS, pembuatan akun, CAPTCHA bypass, atau perubahan kode/konfigurasi. Bukan nasihat hukum dan tidak ada klaim “nol risiko”.

---

## 1. Verdict singkat

**Riset dan sumber lowongan: siap digunakan sebagai bahan keputusan dan pencarian read-only. Pipeline untuk benar-benar melamar atas nama user: BELUM READY.**

Yang sudah ada hanyalah **tiga catatan riset** di `~/cybersec/research/` (bukan kode pipeline, bukan profil user, bukan konfigurasi kriteria, bukan tracker, bukan sesi ATS):

- `remote-jobs-github-repos-2026-12-18.md` — perbandingan popularitas repo.
- `remote-jobs-freshness-recommendation-2026-12-19.md` — kualitas freshness/lowongan mati.
- `remote-jobs-application-source-2026-12-19.md` — perbandingan sumber untuk pipeline apply.

Tidak ditemukan file kode/konfigurasi/tracker terkait remote-jobs di luar catatan tersebut. `~/cybersec` bukan git repository, jadi tidak ada commit untuk catatan ini.

**Yang bisa langsung dipakai hari ini:** query API publik freehire untuk **mencari dan memfilter** lowongan (read-only), serta membaca `jobs.json` zeroghostjobs sebagai pilot list berisi tautan ATS langsung. **Yang belum boleh:** menyuruh agent mengirim lamaran tanpa kriteria, profil, persetujuan, dan mekanisme submit yang disepakati.

---

## 2. Matriks kesiapan

| Lapisan | Status | Bukti / kenyataan | Yang masih diperlukan |
|---|---|---|---|
| **Riset & pemilihan sumber** | **READY** | 3 catatan riset sudah ditulis dan diverifikasi; rekomendasi: `freehire` sebagai backend filter, `zeroghostjobs` sebagai watchlist direct-ATS | Tidak ada untuk tahap riset; keputusan user atas rencana |
| **Backend pencarian `strelov1/freehire`** | **READY WITH CAVEATS** | Live `GET /api/v1/jobs/search?work_mode=remote&source_type=ats&posted_within_days=7&limit=1` → HTTP 200, 0.37 dtk; header `x-ratelimit-limit: 300` / remaining 299; `meta.total` = **25.446** (berubah dinamis dari 24.352 beberapa jam sebelumnya); field penting tersedia (`title`, `company`, `location`, `remote`, `work_mode`, `source_type`, `posted_at`, `last_seen_at`, `apply_url`) | Plan berbayar untuk link asli (`/data/jobs/*`); memahami batas robots `/api/v1/go/`; jangan scrape HTML/beyond API; katalog campur ATS+aggregator, filter `source_type=ats` dan validasi tiap lowongan; terms tidak menjamin lowongan masih buka |
| **Pilot direct-ATS `zeroghostjobs/daily-remote-tech-jobs`** | **READY AS WATCHLIST** | Repo metadata live: dibuat 2026-12-13, pushed 2026-12-18, 1 ★, MIT; 82 lowongan, **82/82 link direct ATS** (Ashby 47, Greenhouse 31, Stripe 4); Actions run 16–18 Des `completed/success` | Baru 6 hari, cakupan kecil (~26 perusahaan; 399 total matched, hanya 82 ditampilkan); flag remote noisy (Ashby `isRemote` bisa `true` untuk Hybrid) dan umur Greenhouse memakai `updated_at`; bukan sumber tunggal |
| **Kriteria user** | **NOT READY** | Belum ada kriteria yang diberikan/dikonfigurasi: role, skill, seniority, definisi remote (anywhere vs country/timezone), negara, gaji, tipe kerja, tanggal maksimum, exclusion agency/hybrid, target jumlah, prioritas | User harus memberikan kriteria dan aturan dedupe/exclusion; agent perlu validasi/konfirmasi |
| **Profil & data pribadi user** | **NOT READY** | Belum ada CV/resume, kontak, work authorization, ekspektasi gaji, answer bank, atau portofolio yang tersedia untuk agent; tidak ada penyimpanan aman yang disepakati | Sediakan profil/CV terbaru; tentukan penyimpanan lokal aman (izin akses minimum), data apa yang boleh dipakai/dibagikan ke ATS; jangan taruh kredensial di repo/chat |
| **Akun/sesi ATS & verifikasi** | **NOT READY** | Tidak ada akun/sesi ATS, email/OTP handling, atau login yang diotorisasi; tidak ada login yang dilakukan dalam riset | User harus login sendiri/mengotorisasi; keputusan apakah agent boleh mengisi form atau hanya menyiapkan draft; never create accounts/bypass CAPTCHA |
| **Automasi & submission** | **NOT READY** | Belum ada kode browser automation/selector/form-filler, belum ada uji submit kering; ATS public API read-only; submit Greenhouse butuh API key employer; form umumnya CAPTCHA/privacy consent/legal attestation | Rancang alur human-in-the-loop: draft → review user → submit; mulai dari 1–3 lowongan pilot tanpa submit; hormati robots/ToS; tangani CAPTCHA dengan user, bukan bypass |
| **Tracker, audit & privasi** | **NOT READY** | Belum ada job tracker/log, bukti screenshot, status lamaran, retensi data, atau kebijakan PII | Tentukan lokasi tracker (lokal), field status, timestamp, bukti link, dan kebijakan hapus/retensi |
| **Monitoring/alerting** | **N/A untuk sekarang** | Belum diminta; pipeline belum berjalan | Bisa ditambahkan setelah pilot berjalan (mis. ringkasan harian, alert job baru) |

---

## 3. Temuan live yang relevan

### 3.1 Freehire

- **Health:** HTTP 200 via `curl -4` pada 2026-12-19 11:26 UTC (pernah timeout pada percobaan Python/agent sebelumnya; retry berhasil). Header rate limit guest **300 request/60 detik**.
- **Query uji:** `work_mode=remote&source_type=ats&posted_within_days=7` → `meta.total = 25.446` (angka bergerak; snapshot sebelumnya 24.352/24.492).
- **Field yang tersedia:** `title`, `company`, `location`, `remote`, `work_mode`, `source_type`, `posted_at`, `last_seen_at`, `apply_url`, ditambah skill/region/country/seniority/salary di respons sesuai dokumentasi.
- **Batasan yang sudah terverifikasi di catatan sebelumnya:**
  - `apply_url` publik adalah redirect `https://freehire.me/api/v1/go/...`; `url`/`source_url` asli kosong di API publik, butuh plan berbayar untuk `/data/jobs/*`.
  - `robots.txt` freehire **melarang crawl `/api/v1/go/`**; gunakan API resmi, bukan scrape endpoint redirect / HTML.
  - Katalog mencampur ATS, company, aggregator, social; `source_type=ats` tetap belum menjamin tidak ada agency/lowongan duplikat/expired.
  - Terms freehire menyatakan posting berasal dari pihak ketiga dan tidak menjamin lowongan masih buka; klaim README “no dead links” tidak boleh dijadikan jaminan.
  - Untuk pemakaian personal/non-komersial API publik tersedia; penggunaan komersial/data plan diatur terpisah.

### 3.2 Zeroghostjobs

- Metadata live: `created_at 2026-12-13T20:18:23Z`, `pushed_at 2026-12-18T13:30:32Z`, 1★, 0 fork, MIT.
- `jobs.json`: 82 jobs, `total_matched: 399`, `max_age_days: 14`, host: `jobs.ashbyhq.com` 47, `job-boards.greenhouse.io` 31, `stripe.com` 4.
- Recent Actions live: 3 run terakhir (16, 17, 18 Des) `completed` + `success`.
- Risiko yang sudah teridentifikasi: repo terlalu baru/kecil untuk jadi satu-satunya sumber; pipeline-nya menghitung umur Greenhouse dari `updated_at`; flag remote Ashby bisa menandai Hybrid; tidak ada jaminan lowongan tidak expired di luar sampel.

### 3.3 Mengapa belum boleh auto-apply

- Tidak ada repo yang merupakan sistem pengajuan; semuanya sumber lowongan. Pengajuan terjadi di halaman ATS/company (`Greenhouse`, `Ashby`, `Lever`, `Workday`, `SmartRecruiters`, dll.).
- Form ATS dapat berisi CAPTCHA, pertanyaan legal/authorization, consent privasi, dan attestation yang **harus dijawab benar oleh user**.
- Public API ATS umumnya read-only; submit butuh form resmi atau API key employer. Mengirim lamaran otomatis tanpa persetujuan/verifikasi berisiko melanggar ToS, mengirim data salah, atau spam.
- Karena itu approval gate user adalah syarat, bukan opsional.

---

## 4. Yang perlu disiapkan sebelum lamaran pertama

### P0 — wajib sebelum agent menyentuh form lamaran

1. **Kriteria user** yang eksplisit: role/stack, seniority, remote definition, negara/timezone, gaji, umur maksimum lowongan, exclusion (agency, hybrid, onsite), target jumlah, dan boleh/tidaknya submit otomatis.
2. **Profil lamaran** milik user: CV/resume terbaru, kontak, link, authorization, ekspektasi gaji, jawaban standar; simpan lokal dengan izin ketat, jangan di repo/chat.
3. **Kebijakan submit:** agent hanya boleh **menyiapkan draft** dan user yang menekan/menyetujui submit; tidak ada bypass CAPTCHA/OTP, tidak ada pembuatan akun tanpa izin.
4. **Pilot source**: freehire API read-only untuk filter; zeroghostjobs `jobs.json` untuk uji parser/link direct ATS. Mulai dari daftar kandidat, belum submit.
5. **Tracker lokal**: catat URL/ATS/status/tanggal/bukti; tidak menyimpan password/token.

### P1 — sebaiknya ada sebelum scale

- Putuskan perlu/tidak plan freehire berbayar untuk original link (`/data/jobs/*`); kalau tidak, gunakan redirect API resmi lewat browser dengan persetujuan user, bukan crawl.
- Uji kering 3–5 lowongan direct ATS: parser field, filter kriteria, validasi halaman, form preview, review user — tanpa submit.
- Tentukan domain ATS yang diizinkan dan exclusion source/agency.
- Sepakati retensi data PII dan akses lokal.

### P2 — setelah pilot berjalan

- Strategi penanganan CAPTCHA/workday account/OTP (user-in-the-loop).
- Ringkasan/alert harian, re-check lowongan sebelum submit, dan fallback bila API/ATS berubah.
- Audit berkala link mati dan perubahan terms/robots.

---

## 5. Kesimpulan praktis

- **Sudah ready:** pengetahuan/riset, pemilihan backend, API freehire untuk pencarian read-only, `jobs.json` zeroghostjobs sebagai pilot list, dan dokumentasi sumber.
- **Belum ready:** kriteria, profil/CV, persetujuan submit, sesi/akun ATS, kode automation, tracker, dan kebijakan privasi. Jadi **belum bisa** diminta “langsung daftarkan atas nama saya” secara aman.
- **Langkah paling masuk akal sekarang:** user memberikan kriteria + profil, lalu kita jalankan **dry-run pencarian + shortlist + draft lamaran** untuk 1–3 lowongan direct ATS; setelah user review dan setuju, baru submit dengan pengawasan.

---

## 6. Sumber

**Data live 2026-12-19 11:26 UTC**
- Freehire API: `https://freehire.me/api/v1/jobs/search?work_mode=remote&source_type=ats&posted_within_days=7&limit=1` (HTTP 200; `x-ratelimit-limit: 300`; `meta.total: 25.446`).
- Freehire robots: `https://freehire.me/robots.txt` (`Disallow: /api/v1/go/`).
- Freehire docs/API: `https://freehire.me/docs/api` dan `https://github.com/strelov1/freehire/blob/main/docs/API.md`.
- Zeroghostjobs repo: `https://github.com/zeroghostjobs/daily-remote-tech-jobs` (metadata API; `jobs.json`; `scripts/update_jobs.py`; `.github/workflows/daily-update.yml`; Actions runs 16–18 Des sukses).

**Catatan riset sebelumnya (sudah diverifikasi di dalamnya)**
- `~/cybersec/research/remote-jobs-github-repos-2026-12-18.md`
- `~/cybersec/research/remote-jobs-freshness-recommendation-2026-12-19.md`
- `~/cybersec/research/remote-jobs-application-source-2026-12-19.md`

**Batas verifikasi:** timeout koneksi awal pada 2026-12-19 (Python/agent) tidak dianggap outage permanen; retry `curl -4` berhasil. Tidak ada pemeriksaan login, submit, CAPTCHA, atau pembayaran plan yang dilakukan.
