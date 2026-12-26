# User Flow — remote-jobs-agent (local-first review workbench)

Dokumen ini menjelaskan alur end-to-end aplikasi dari first-run sampai aksi
manual, arti setiap status/flag, batas keamanan, serta validasi dan tampilan
ramah pengguna. Source of truth untuk detail teknis tetap kode + `spec/SPEC-*.md`
(termasuk delta `spec/SPEC-ui-polish.md` dan `spec/SPEC-followup-hardening.md`);
ringkasan desain historis ada di `docs/plans/ui-flow-clarity-design-2026-12-20.md`.
Indeks dokumentasi lengkap: `docs/README.md`.

> **Aturan utama:** aplikasi ini **tidak pernah mengirim lamaran**, tidak
> membuat akun ATS, tidak mengisi form eksternal, dan tidak melewati
> CAPTCHA/OTP. Semua aksi melamar dilakukan manual oleh user di luar aplikasi.

## 1. Alur end-to-end (5 langkah)

```text
[1 Set job preferences] → [2 Find jobs] → [3 Review matches] → [4 Check & prepare] → [5 My applications]
   /profiles/new       Find jobs         Inbox + evidence       Evidence + draft       Tracker
```

| 1 | Atur preferensi kerja / Set job preferences | Beri tahu posisi yang Anda cari dan lokasi kerja yang memungkinkan. Bisa diubah kapan saja. |
| 2 | Cari lowongan / Find jobs | Cari lowongan dari sumber gratis dan simpan yang sesuai preferensi Anda. |
| 3 | Tinjau lowongan cocok / Review matches | Buka lowongan, baca kenapa cocok, lalu simpan atau lewati. |
| 4 | Periksa & siapkan / Check & prepare | Periksa lowongan di halaman lamaran perusahaan, lalu siapkan draft untuk Anda tinjau. |
| 5 | Lamaran saya / My applications | Lamar sendiri di situs perusahaan jika Anda mau, lalu catat di sini. |

UI default dibuat ramah pengguna non-teknis: filter lanjutan & catatan badge dilipat,
"why it matched" tampil di kartu lowongan, detail teknis/provenance ada di bagian
tertulis terpisah, error kriteria memakai bahasa manusia, dan pilihan bahasa tersedia
sebelum login. Route yang sama ditampilkan sebagai **"Your steps"** di dashboard,
profile dossier, halaman profile baru, inbox, evidence/job detail, draft
preview, scan run detail, dan tracker. Langkah aktif ditandai
`aria-current="step"`; langkah lain bisa diklik.

### 0) First run & login
- `accounts == 0`: `/`, `/login`, dan `/setup` mengarah ke halaman setup owner
  pertama (`Create the owner account`). Buat email (dipakai sebagai username),
  display name, dan password (minimal 12 karakter) + consent.
- Setelah owner ada: `/setup` terkunci (redirect `/login`), user login lewat
  `/login`. Tidak ada akun default.
- Owner mengundang member di `/accounts`: tautan undangan ditampilkan sebagai
  URL absolut; daftar undangan tertunda bisa dilihat dan dicabut (revoke) lalu
  dibuat ulang tanpa menunggu 7 hari. Status akun ditampilkan Active/Disabled.

### 1) Set job preferences (`/profiles/new` → `/profiles/{id}`, Dossier)
- Isi nama profil dan opsional import criteria JSON v1/v2.
- Di **Profile**: identitas & application data (terenkripsi), preferensi kerja
  yang dikelompokkan menjadi **What you want / Where & job age / Pay & type
  (optional) / More preferences (optional) / Advanced filters (optional)**
  (titles/skills/seniority/remote/max age/salary/employment/exclusions), resume
  (PDF/DOCX/TXT ≤ 5 MiB, terenkripsi), **AI help (optional)** (butuh `enabled` +
  `allow_profile_data` untuk draft AI; budget label diterjemahkan), jadwal
  pencarian, dan preferensi delivery.
- Kriteria menentukan filter lokal: title/skill/seniority/location/age/
  salary/employment/company/keyword; pipeline tetap otoritatif. Negara wajib
  kode ISO 3166-1 alpha-2 valid (datalist saran umum) dan mata uang wajib kode
  ISO 4217 valid (dropdown umum + nilai kustom). Seniority (8), employment type
  (6), wilayah (10), dan sumber dikecualikan (5) dipilih lewat checkbox; error
  preferensi menampilkan ringkasan bertaut ke field + pesan di bawah field
  terkait, membuka `<details>` yang relevan, dan mempertahankan nilai.
- Ringkasan **"Your preferences at a glance"** di atas form preferensi
  menampilkan nilai tersimpan (posisi, skill, level, negara, wilayah, umur,
  gaji, tipe kerja, sumber dikecualikan, jadwal) dengan tautan **Change** yang
  membuka bagian tertutup dan memfokuskan targetnya.
- Hapus profil permanen membutuhkan ketikan persis `DELETE` dan diperiksa di
  server; salah ketik menampilkan error kolom tertaut tanpa menghapus data.

### 2) Find jobs (tombol `Find jobs` di Dossier/Inbox/Dashboard; `Scan all` di Dashboard)
- Sumber V1: freehire public JSON API (`/api/v1/jobs/search`, hanya
  `work_mode=remote`, `source_type=ats`) dan zeroghostjobs `jobs.json`.
- Satu scan membuat `scan_run` + `scan_run_profiles`: fetch source bersama
  (allowlist/SSRF guard, rate limit, cache, budget request per run) → pipeline
  filter/dedupe/rank per profil → match per profil → digest in-app → opsional
  explain dengan LLM (jika aktif). Tombol menampilkan status sibuk dan live
  region `aria-live`; hasil scan tampil di halaman run detail (`/runs/{id}`).
- Scan run detail menampilkan stats: **total** (diambil), **shortlisted**
  (lolos filter dan masuk limit), **excluded** (difilter kriteria/ranking),
  **duplicates** (perusahaan/judul/lokasi sama). Warning source/caveat
  ditampilkan apa adanya; jangan dianggap jaminan lowongan masih buka.

### 3) Review matches (`/profiles/{id}/inbox`)
- Flow rail menunjukkan langkah aktif **Review matches**.
- Filter default: Search (judul/company), Status, Sort. Filter lanjutan
  dilipat di **More filters**: freshness, link kind, ascending/descending
  order, dan per_page (20/25/50/100, default 25). Semua URL-synced dan
  dipertahankan saat membuka evidence, menyimpan status, dan pagination.
- Setiap row menampilkan judul, company, lokasi, umur, status, serta label flag
  ramah. Legend badge (dilipat default) menjelaskan flag yang muncul di halaman
  tersebut lengkap dengan kode asli; technical details menyimpan kode mentah.
- Banner scan strip menampilkan status run, waktu, next run, ringkasan stats,
  warning, dan link ke run detail.
- **Pilih match** untuk membuka Evidence Sheet (deep-link `?job=...`). Di layar
  kecil, panel evidence tampil sebelum pagination dan memiliki tombol
  **"Back to results"** yang menjaga filter/halaman lalu menuju `#matches-list`.
  Panel evidence kosong memberi orientasi 3 langkah dan tombol "Open the first
  match". Setelah match dipilih, fokus keyboard berpindah ke heading Evidence;
  detail teknis (source_id, URL, skills, matched fields, LLM, provenance)
  dilipat di **"Technical details & provenance"**, dan status aktif dijelaskan
  di **"What does this status mean?"**.
- **Unread** ditandai di row sampai match dibuka; jika tidak ada hasil, UI
  membedakan **"No matches in this scan"** (tawarkan ubah preferensi/scan lagi)
  dari **"No jobs match these filters"** (tawarkan Clear).

### 4) Check & prepare (Evidence / Job Detail / Draft Preview)
- Evidence Sheet menampilkan sumber & source_id, posted_at, umur, remote
  confidence, link kind, URL, flags (label + kode + penjelasan), matched
  skills/titles, salary, skills, seniority, provenance, caveat, dan checklist
  **Verify before applying**.
- Link apply:
  - `aggregator_redirect` (freehire) → label jelas "freehire redirect — not
    direct employer link"; freehire public tidak punya URL asli employer
    (butuh paket berbayar).
  - `direct_ats` → link ATS/employer langsung; tetap verifikasi.
  - `link_unknown` / link tidak aman → tanpa link aktif + peringatan.
- Aksi status: **Save**, **Skip**, **I need to add info** (`needs_user_input`),
  **Ready to apply** (`ready_for_manual_action`), dan **I applied — record it**
  (`user_reported_applied`, butuh checkbox konfirmasi eksplisit). **Tidak ada
  tombol submit/apply**; tombol "Open job page" membuka situs perusahaan di tab
  baru (atau menampilkan peringatan bila link belum terverifikasi).
- **Generate Draft lamaran** (deterministik) atau **Generate Draft with AI**
  (hanya jika consent AI aktif). Draft selalu banner "DRAFT FOR USER REVIEW
  ONLY — NOT SUBMITTED", berisi missing inputs; AI section diberi label
  "AI-generated suggestions — review required". Preview menampilkan Markdown
  aman sebagai HTML (tanpa HTML mentah), download `.md` tersedia, dan field yang
  kosong ditampilkan sebagai missing input dengan panduan.
- AI yang gagal/tidak tersedia/over budget fallback ke draft deterministik
  dengan peringatan.

### 5) My applications (`/profiles/{id}/tracker`)
- Tracker berisi event append-only (status change, draft preview, dll.) dengan
  link ke job, label status ramah, dan guide **"What does this status mean?"**
  yang menegaskan aplikasi tidak pernah mengirim lamaran.
- User melamar manual di luar aplikasi (jika memilih), lalu mencatat hasilnya
  di sini. Tidak ada upload ke ATS dan tidak ada status "submitted by app".

### Delivery & privacy (opsional)
- In-app digest dibuat untuk scan sukses/partial; email/webhook hanya untuk
  scan terjadwal dan channel yang diaktifkan user (secret di vault).
- **Delivery clarity:** `/settings/delivery`, digests, dan Dossier menjelaskan
  bahwa digest in-app selalu lokal; email/webhook opsional hanya untuk scan
  terjadwal dan tidak pernah dikirim ke employer.
- **Data & Privacy** (`/settings/data-privacy`): inventory data (kategori,
  penyimpanan, tujuan, retensi; log tercatat sebagai `journald (systemd) /
  stderr`), consent status/riwayat/withdraw, retention dalam batas aman
  (default: cache lowongan 30h, cache AI 7h, digest 30h, outbox 30h, pemakaian
  AI 90h, log keamanan 90h; setelah `job_cache_days` match/fetch/scan run lama
  dibersihkan kecuali metadata run yang masih ditautkan ke digest aktif), export ZIP
  (plaintext data pribadi — UI memberi peringatan; perlu password ulang, cooldown
  sukses 10 detik + throttle gagal; ≤100 MiB; mengecualikan password hash,
  token/session, invite, throttle, security event, kunci/secret vault, cache, lock
  scheduler, config/secret channel, payload outbox, dan akun lain; **termasuk**
  metadata non-secret channel `kind`/`enabled`/`updated_at`), dan delete
  profile/account (cascade; last-owner dilindungi; hapus profil butuh ketik `DELETE`;
  hapus akun butuh password saat ini **dan** ketik persis `DELETE` di server, plus
  dialog konfirmasi JS; withdraw consent LLM/delivery mematikan fitur opsional dan
  menambah audit record).
- **Halaman error** (400/401/403/404/405/409/422/429/500) hanya menampilkan
  detail yang dikenal di katalog i18n; teks exception mentah yang tidak dikenal
  tidak pernah ditampilkan di HTML/JSON. Bahasa mengikuti akun/cookie/
  Accept-Language.

## 2. Arti status

| Status | Arti |
|---|---|
| `new` | Match baru yang belum disimpan/dilewati. |
| `saved` | Masuk daftar pendek untuk ditinjau. |
| `skipped` | Disembunyikan dari review aktif; tetap tercatat di tracker. |
| `needs_user_input` | User perlu melengkapi data profil/jawaban yang kurang. |
| `draft_preview` | Draft packet khusus review sudah dibuat. |
| `ready_for_manual_action` | User sudah verifikasi dan siap melamar manual di luar app. |
| `user_reported_applied` | User melapor sudah melamar sendiri; hanya catatan lokal, butuh konfirmasi. |

## 3. Kamus flag / badge (lengkap)

Label & penjelasan di bawah diambil dari katalog UI (`en`/`id`) dan kode
`src/remote_jobs_agent/web/presentation.py`; sumber makna ada di
`src/remote_jobs_agent/models.py`, `pipeline.py`, dan adapter sources.

| Kode | Label UI (ID / EN) | Arti & yang harus dilakukan |
|---|---|---|
| `age_unknown` | Umur tidak diketahui / Age unknown | Tanggal posting tidak tersedia. Periksa tanggalnya di halaman perusahaan. |
| `age_exceeds_limit` | Melewati batas umur / Older than your limit | Lebih tua dari batas umur maksimum Anda; biasanya difilter. |
| `age_weak` | Umur perkiraan / Age is approximate | Sumber bisa menghitung umur dari update terakhir (umum di Greenhouse), bukan tanggal publish pertama. Anggap perkiraan dan periksa halaman perusahaan. |
| `fake_freshness` | Tanggal posting mungkin tidak akurat / Posting date may be inaccurate | Sumber memperingatkan tanggal posting bisa diperbarui lagi; pastikan tanggal aslinya. |
| `remote_weak` | Remote perlu dicek / Remote needs checking | Sumber menandai remote tetapi teks lowongan tidak memastikan. Periksa halaman perusahaan. |
| `remote_unknown` | Remote tidak jelas / Remote unknown | Lowongan tidak jelas menyebut remote; pastikan di halaman perusahaan. |
| `non_remote` | Bukan remote / Not remote | Lowongan terlihat hybrid atau on-site; difilter sebagai non-remote. |
| `source_not_ats` | Bukan halaman perusahaan / Not a company page | Sumber ini bukan halaman lamaran perusahaan; periksa tujuannya. |
| `source_excluded` | Sumber dikecualikan / Excluded source | Cocok dengan sumber yang Anda kecualikan; disembunyikan dari daftar. |
| `aggregator_redirect` | Halaman perantara / Redirect page | Tombol lamaran membuka halaman perantara freehire, bukan halaman perusahaan. Hasil publik freehire tidak bisa menampilkan link asli; ini memang perilakunya. |
| `link_unknown` | Link belum terverifikasi / Unverified link | Kami tidak mengenali situs ini. Periksa tujuan link sebelum mempercayainya. |
| `duplicate_of` | Duplikat / Duplicate | Perusahaan, judul, dan lokasi sama dengan match lain; disembunyikan dari shortlist. |
| `title_excluded` | Judul dikecualikan / Excluded title | Judul mengandung kata yang Anda hindari; disembunyikan dari daftar. |
| `title_not_matched` | Judul tidak cocok / Title mismatch | Judul tidak cocok dengan posisi yang Anda cari; disembunyikan dari daftar. |
| `skill_missing` | Skill tidak cocok / Skills not matched | Skill wajib tidak ditemukan di data lowongan; periksa halaman perusahaan. |
| `seniority_mismatch` | Level tidak cocok / Seniority mismatch | Level pengalaman tidak cocok dengan preferensi; disembunyikan dari daftar. |
| `seniority_unknown` | Senioritas tidak jelas / Seniority unknown | Level pengalaman tidak bisa ditentukan, jadi lowongan disembunyikan. Hapus filter level pengalaman untuk menyertakannya. |
| `agency_excluded` | Agency dikecualikan / Agency excluded | Perusahaan terlihat seperti agency/outstaff dan Anda mengecualikan agency. |
| `location_mismatch` | Lokasi tidak cocok / Location mismatch | Lokasi tidak cocok dengan preferensi negara/wilayah; disembunyikan dari daftar. |
| `location_unknown` | Lokasi tidak jelas / Location unclear | Lokasi tidak bisa dipastikan dari lowongan; periksa apakah negara Anda diterima. |
| `closed` | Ditutup / Closed | Sumber menandai lowongan sudah ditutup; difilter. |
| `limit_exceeded` | Di luar batas yang disimpan / Beyond your saved limit | Lolos filter, tetapi kalah peringkat karena batas daftar pilihan Anda. Naikkan batas untuk melihatnya. |
| `salary_unknown` | Gaji tidak diketahui / Salary unknown | Gaji atau mata uang tidak ada atau berbeda; periksa gajinya di halaman perusahaan. |
| `salary_below_min` | Di bawah minimum gaji / Below salary minimum | Gaji yang tercantum di bawah minimum Anda; difilter. |
| `employment_type_mismatch` | Tipe kerja tidak cocok / Employment type mismatch | Tipe kerja tidak cocok dengan kriteria; difilter. |
| `employment_type_unknown` | Tipe kerja tidak jelas / Employment type unknown | Jenis kerja tidak tersedia; periksa halaman perusahaan. |
| `company_excluded` | Perusahaan dikecualikan / Company excluded | Perusahaan cocok dengan daftar kecualian Anda; difilter. |
| `keyword_excluded` | Kata kunci dikecualikan / Excluded keyword | Lowongan mengandung kata kunci yang Anda kecualikan; difilter. |

Catatan penting untuk contoh di screenshot (`age_weak`): flag ini muncul dari
adapter zeroghostjobs untuk job **Greenhouse** ketika `age_days` tersedia;
umur itu bisa dihitung dari `updated_at`, bukan `first_published`, jadi UI
menampilkannya sebagai **"Age is approximate"** dan meminta verifikasi tanggal
posting di ATS. `remote_weak` berarti remote hanya berdasarkan flag source,
bukan teks lowongan; `aggregator_redirect` berarti link apply freehire adalah
redirect, bukan link employer langsung.

## 4. Sumber, batas, dan caveat

- **freehire** public API: rate limit guest 300 req/60s; app memakai limiter
  lebih rendah (default 60 req/min, dapat diatur env), cache, request budget
  per run. Jangan crawl `/api/v1/go/` atau scrape HTML; `apply_url` adalah
  redirect freehire. `meta.ignored_params` / `did_you_mean` penting untuk
  melihat filter yang diabaikan.
- **zeroghostjobs**: watchlist pilot; `isRemote` Ashby bisa true untuk Hybrid;
  Greenhouse `age_days` bisa dari `updated_at` (flag `age_weak`); feed dibatasi
  (mis. 84 dari 446 match) dan bukan satu-satunya sumber kebenaran.
- **Tidak ada jaminan**: lolos filter bukan berarti lowongan masih buka, remote
  valid, atau salary benar. Selalu buka ATS dan verifikasi.

## 5. AI (OpenCode Go) — opt-in

- Model terkunci `deepseek-v4.1-flash`; base URL terverifikasi
  `https://opencode.ai/inference/go/openai/v1`; API key dari environment service
  (`OPENCODE_GO_API_KEY`, file `600` di luar git) atau lookup secret vault
  internal (`llm.opencode_go_api_key`; belum ada UI pengisian); tidak pernah
  ditulis ke git/log/export. Provider mengirim header `x-opencode-session` dan
  menolak URL non-HTTPS kecuali flag dev loopback eksplisit. Status
  configured/not-configured dan pemakaian per profil tampil di Dossier.
- Role: structured query planner (allowlist filter), penjelasan match
  (advisory; tidak mengubah flags/eligibility), saran draft (review-only;
  topik sensitif/legal hanya di `missing_inputs`).
- Perlu `enabled` dan `allow_profile_data` di profil; tanpa itu semua tetap
  deterministik. Kegagalan/limit → fallback deterministik dengan warning.
- Dossier menampilkan status **AI configured / not configured** (`OPENCODE_GO_BASE_URL`
  + `OPENCODE_GO_API_KEY` di env service) dan ringkasan pemakaian per profil;
  tanpa konfigurasi ini AI tetap off dan alur deterministik tetap jalan.

## 6. Scheduler & delivery

- Schedule per profile: manual, interval (15–10080 menit), daily, weekly;
  timezone IANA (DST-safe); worker tunggal dengan lock global 60 menit yang
  diperpanjang sebelum tiap scan due; scan manual/scheduled memakai lease DB per
  akun (run `running` >1 jam ditandai gagal saat scan baru), akun nonaktif
  dilewati dan jadwal berikutnya dikosongkan.
- Digest in-app selalu untuk scan sukses/partial. Email/webhook hanya jika
  trigger `schedule`, profile menandai channel, dan channel akun configured +
  enabled; webhook wajib https + public host + HMAC; secret disimpan di vault.

## 7. Keamanan & data

- Tidak ada submission/ATS account/CAPTCHA bypass/email ke employer.
- Password Argon2id; session server-side; CSRF di semua POST; isolasi akun
  (`account_id`; lintas akun → 404); encrypted vault AES-256-GCM untuk data
  sensitif/CV/draft/cache/secret.
- Data lokal di `data/` (gitignored) atau path `RJA_DATA_DIR`; jangan commit
  `.env`, key, CV, atau data lamaran. Export/delete butuh password re-auth.

## 8. Input, error, dan tampilan yang ramah

- **Validasi selalu dari server, pesan selalu tertaut.** Semua form POST memakai
  `novalidate` (tanpa bubble bawaan browser). Kalau ada isian salah, kotak
  ringkasan di atas menampilkan pesan yang bisa diklik ke kolomnya; kolom itu
  menampilkan pesan yang sama, `aria-invalid`, dan `aria-describedby`, lalu fokus
  pindah ke kolom pertama yang bermasalah. Bagian dalam `<details>` (retensi,
  email/webhook, preferensi lanjutan) otomatis terbuka saat error. Nilai yang
  sudah diketik (non-rahasia) dipertahankan.
- **Pilihan kode yang lebih mudah dan tervalidasi ketat.** Negara harus kode
  ISO 3166-1 alpha-2 yang valid (datalist menampilkan saran umum dengan nama
  terlokalisasi; beberapa negara dipisah koma); mata uang harus kode ISO 4217
  yang valid (dropdown berisi mata uang umum dan tetap menyimpan nilai lain
  yang sudah ada). Wilayah dan jenis sumber yang dikecualikan memakai checkbox
  dengan label yang jelas, bukan teks kode mentah. Placeholder mengikuti
  bahasa UI.
- **Ringkasan preferensi.** Di bagian preferensi ada ringkasan “Your
  preferences at a glance” / “Ringkasan preferensi Anda” (posisi, skill, level,
  negara, wilayah, umur lowongan, gaji, tipe kerja, sumber dikecualikan,
  jadwal) dengan tautan **Change/Ubah** ke kolomnya; tautan ke kolom dalam
  bagian tertutup otomatis membuka bagian itu.
- **Hapus profil aman.** Menghapus profil meminta Anda mengetik `DELETE` dan
  diperiksa di server; salah ketik mengembalikan pesan error di kolom dan tidak
  menghapus data. Halaman error tidak pernah menampilkan detail exception mentah
  yang tidak dikenal.
- **Daftar sumber dan wilayah.** Semua 10 wilayah (`global`, `north_america`,
  `latam`, `eu`, `uk`, `mena`, `africa`, `apac`, `cis`, `none`) dan 5 jenis
  sumber (`ats`, `company`, `aggregator`, `social`, `unknown`) tersedia sebagai
  checkbox.
- **Login error ringkas & terpusat.** Halaman login/setup/invite memakai kartu
  terpusat; kegagalan kredensial generik tampil sebagai alert ringkas (judul 16px,
  padding 8–12px) dan fokus berpindah ke alert, bukan menuduh kolom email saja.
  Error validasi field tetap memakai ringkasan bertaut + pesan kolom.
- **Kembali ke hasil di ponsel.** Saat detail lowongan dibuka di layar sempit,
  tombol “Kembali ke daftar” / “Back to results” membawa kembali ke daftar hasil
  dengan filter dan halaman yang sama (`#matches-list`).
- **Ringkasan pencarian terbaca.** Halaman digest menampilkan jumlah yang
  disimpan/dilewati/duplikat, daftar lowongan dengan umur, jenis tautan, dan
  label catatan yang ramah; teks mentah untuk email disimpan di bagian
  “Lihat versi teks mentah” yang tertutup. Kode mentah hanya ada di detail
  teknis/legenda.

## 9. Troubleshooting cepat

| Gejala | Artinya / tindakan |
|---|---|
| Halaman redirect ke `/setup` | Belum ada akun owner; buat owner pertama. |
| `/setup` redirect ke `/login` | Owner sudah ada; login sebagai owner. |
| Inbox kosong setelah scan | Cek Scan Run detail: status fetch, warning, `total`/`excluded`; longgarkan criteria atau cek sumber. |
| Badge `age_weak` muncul di banyak job | Job Greenhouse; verifikasi tanggal posting asli di ATS, jangan andalkan angka umur. |
| Draft AI tidak muncul | Pastikan API key/base URL, AI enabled, `allow_profile_data`, dan budget; cek warning fallback deterministik. |
| Error negara/mata uang saat simpan preferensi | Gunakan kode ISO 3166-1 alpha-2 (mis. ID, SG) / ISO 4217 (mis. USD, IDR) yang valid; lihat pesan kolom dan tautan ringkasan. |
| Hapus profil ditolak | Ketik persis `DELETE` (huruf besar, tanpa spasi tambahan); profil tidak terhapus saat mismatch. |
| Apply link hanya freehire redirect | Expected untuk freehire publik; URL employer asli butuh paid plan. |
| Ingin melihat semua flag | Buka legend "What the badges mean" atau bagian 3 dokumen ini. |
