# Repo GitHub untuk remote jobs: apakah `remoteintech/remote-jobs` yang paling populer? (snapshot 2026-12-19 UTC)

> **Historical snapshot (2026-12-18).** This file records research/planning/audit evidence
> as of that date/commit, not a current contract. Current guides: [docs index](../README.md),
> [architecture](../architecture.md), [user-flow](../user-flow.md); counts/labels may have
> changed since this snapshot.

**Pertanyaan:** `remoteintech/remote-jobs` dan repo sejenis sedang ramai dibicarakan; apakah `remoteintech/remote-jobs` benar-benar repo GitHub paling populer/ramai untuk remote jobs, atau ada yang lain?
**Snapshot data:** 2026-12-19, 02:08–02:18 UTC. Verifikasi ganda metrik 31 repo: **02:12:16Z dan 02:13:35Z** (semua angka identik); cross-check akhir untuk dua repo teratas: **02:17:54Z**.
**Sumber utama:** GitHub REST API publik (API version `2026-03-10`) dan dokumentasi resmi GitHub. Tidak ada sumber sekunder untuk angka-angka utama.
**Metode token:** token GitHub dibaca dari `~/.git-credentials` di dalam script, hanya dipakai untuk GET publik, dan **tidak pernah dicetak/ditulis ke catatan ini**.

---

## 1. Ringkasan

1. **Bukan yang paling populer menurut bintang.** `lukasz-madon/awesome-remote-job` memimpin dengan **56.345 ⭐** vs **41.417 ⭐** milik `remoteintech/remote-jobs` (selisih 14.928 ⭐; 36% lebih banyak). `lukasz` juga memimpin fork (5.403 vs 3.990) dan subscriber/watcher (1.148 vs 1.063). `remoteintech` adalah **#2** di ketiga metrik tersebut.
2. **Bukan yang paling ramai commit.** Di antara kandidat remote-specific yang dicek, `Nithur-M/work-from-anywhere` memimpin dengan **45 commit/30 hari dan 143/90 hari**, diikuti `remote-jp/remote-in-japan` (33/57) dan `maurobonfietti/remote-jobs` (30/90). `remoteintech` ada di **25/56**. Namun di antara lima repo dengan bintang tertinggi, `remoteintech` memang yang paling aktif commit.
3. **Bukan live job board.** `remoteintech/remote-jobs` adalah source code situs `remoteintech.company` berisi **877 profil perusahaan** di `src/companies/` — bukan daftar lowongan aktif. Tidak ada field posisi, gaji, atau tanggal posting; yang ada `careers_url`, `remote_policy`, `region`, `company_size`, `technologies`, `addedAt/updatedAt`.
4. **Bukan yang paling banyak lowongan.** Karena tidak memuat lowongan sama sekali, `remoteintech` tidak bisa memimpin kategori ini. Contoh pembanding: `maurobonfietti/remote-jobs` memuat **1.422 baris link lowongan** (README, update 18 Des 2026), meski hanya **394 ⭐**.
5. **Yang sedang naik bintang justru `lukasz`.** Star-history API menunjukkan `lukasz` mendapat **+5.603 ⭐ dalam 30 hari** (termasuk 1.419 + 1.768 ⭐ pada 6–7 Des 2026), sedangkan `remoteintech` **+274 ⭐** pada periode yang sama. Klaim bahwa `remoteintech` yang “trending belakangan ini” tidak didukung data star velocity.
6. **Koreksi metodologis:** premis bahwa GitHub API tidak punya data historis bintang **sudah tidak akurat** untuk API versi `2026-03-10`. GitHub sekarang mendokumentasikan endpoint **`GET /repos/{owner}/{repo}/stargazers/history`** (“Get repository star history”) yang mengembalikan total mingguan dan hitungan harian. Yang tidak ada adalah endpoint feed global “trending repositories” seperti halaman web `github.com/trending`; data per-repo sekarang bisa diukur langsung.

**Verdict singkat:** jika “paling populer” = bintang, jawabannya **`lukasz-madon/awesome-remote-job`**, bukan `remoteintech`. Jika “paling ramai” = commit, jawabannya **`Nithur-M/work-from-anywhere`** di kandidat yang dicek. Jika “paling banyak lowongan”, `remoteintech` tidak masuk hitungan karena ia direktori perusahaan, bukan papan lowongan.

---

## 2. `remoteintech/remote-jobs`: fakta repo dan isinya

### 2.1 Metadata (GET `/repos/remoteintech/remote-jobs`)

| Field | Nilai |
|---|---|
| `full_name` | `remoteintech/remote-jobs` |
| Deskripsi | `Source for remoteintech.company — a community-maintained directory of remote-friendly tech companies` |
| Homepage | `https://remoteintech.company/` |
| Bintang | **41.417** |
| Fork | **3.990** |
| Subscriber/watcher sebenarnya | **1.063** (`subscribers_count`) |
| Catatan `watchers_count` | 41.417 — di API ini alias dari `stargazers_count`, bukan jumlah watcher |
| `open_issues_count` | **17** = **4 issue terbuka + 13 PR terbuka** (dicek lewat Search Issues API) |
| Dibuat | `2015-10-13T03:49:25Z` |
| `pushed_at` | `2026-12-18T10:13:17Z` |
| `updated_at` | `2026-12-19T00:16:09Z` |
| `archived` | `false` |
| Default branch | `main` |
| Bahasa utama | JavaScript (Eleventy static site) |
| Lisensi | API: `Other` / `NOASSERTION`; README, `package.json`, dan LICENSE menyebut **ISC**, dengan komponen MIT dan SIL |
| Topics | `distributed-companies`, `hacktoberfest`, `jobs-search`, `jobsearch`, `jobseeker`, `remote`, `remote-companies`, `remote-job`, `remote-work` |

Catatan: repo ini **tidak** memakai topic `remote-jobs` (yang ada `remote-job` dan `remote-work`), jadi query `topic:remote-jobs` saja tidak akan menemukannya.

### 2.2 Apa isinya

- README menyebut repo ini adalah **source code** situs `remoteintech.company`; pengunjung diarahkan ke situs untuk melihat direktori.
- `CONTRIBUTING.md` menjelaskan kontribusi utama: menambah file `src/companies/{slug}.md` berisi frontmatter dan tiga bagian wajib (`Company blurb`, `Remote status`, `How to apply`).
- Tree repo di commit `bb6c0eef` berisi **877 file Markdown** di `src/companies/`. Ini profil perusahaan, **bukan lowongan**.
- Definisi yang diterima: “semi to fully remote-friendly companies in or around tech”; bukan hanya fully remote. Sebaran `remote_policy` dari 877 file: **fully-remote 397**, **remote-friendly 252**, **hybrid 136**, **remote-first 92**.
- Tidak ada field lowongan seperti judul posisi, gaji, atau tanggal posting. Satu-satunya tautan pekerjaan adalah `careers_url` milik perusahaan.

### 2.3 Umur data dan aktivitas

- **877 profil**; **833** punya `updatedAt`, **44** tidak punya.
- `updatedAt` paling baru: **2026-09-09**. Hanya **20/833 (2,4%)** profil diperbarui dalam 365 hari terakhir; 49/833 (5,9%) dalam 730 hari; 97/833 (11,6%) dalam 1.095 hari.
- Commit pada default branch: **25 dalam 30 hari**, **56 dalam 90 hari**. Tetapi commit yang menyentuh `src/companies/`: hanya **1 dalam 30 hari**, **13 dalam 90 hari**, **49 dalam 365 hari**.
- 30 commit terakhir di `main` didominasi maintenance situs/dependensi: bump Dependabot, release, redirect/404, deploy. Commit terbaru `bb6c0eef` (16 Des 2026) adalah perbaikan halaman 404; `pushed_at` 18 Des bisa berasal dari push branch lain.
- 4 issue terbuka dan 13 PR terbuka; riwayat Search API menunjukkan 203 issue closed dan 2.018 PR closed.
- `updatedAt` dikelola maintainer dan bukan bukti perusahaan masih aktif/hiring; jadi angka 2,4% adalah sinyal freshness profil, bukan verifikasi lowongan.

**Kesimpulan bagian ini:** `remoteintech/remote-jobs` adalah direktori profil perusahaan remote-friendly yang cukup besar (877 perusahaan), tetapi bukan job board dan bukan indikator lowongan yang masih buka. Bintang tingginya mengukur perhatian pada direktori, bukan jumlah atau kesegaran lowongan.

---

## 3. Mencari pembanding

### 3.1 Query yang dijalankan

GitHub Search API: `GET https://api.github.com/search/repositories`, `sort=stars`, `order=desc`, `per_page=50`. Total **26 query** pada 02:09–02:15 UTC; semua respons yang diperiksa `incomplete_results=false`.

```text
remote jobs in:name,description,readme
"remote jobs" in:name,description,readme
topic:remote-jobs
topic:remote-work
topic:remote-job
topic:job-board
"awesome remote job" in:name,description,readme
"remote job board" in:name,description,readme
"remote jobs" in:description
remote-jobs in:name
"remote friendly companies" in:description,readme
topic:remote
topic:remote-companies
"job board" in:description
"remote work" in:name,description
"remote job" in:name,description
remote companies in:name,description
awesome remote in:name
remote jobs in:name,description
"work from home" in:name,description
remote in:name stars:>10000
"remote" "jobs" in:description
remote jobs created:>2026-01-01 in:name,description
remote work created:>2026-01-01 in:name,description
topic:remote-work created:>2026-01-01
topic:remote-jobs created:>2026-01-01
```

Kandidat langsung yang dicek dan hasilnya **HTTP 404** pada 02:10 UTC: `getmanfred/awesome-remote-job`, `jasonhsu/awesome-remote-job`, `remoteio/remote-jobs`, `github/remote-jobs`.

### 3.2 Batasan pencarian

- Pencarian repositori GitHub **mengecualikan fork secara default**; perlu `fork:true` atau `fork:only` untuk memasukkannya. Hasil yang diperiksa berisi repo `fork=false`. Repo **archived tetap muncul**; hanya `lerrua/remote-jobs-brazil` yang sengaja dipertahankan di tabel sebagai catatan.
- Search API dibatasi **1.000 hasil per query**; saya hanya mengambil **50 teratas** per query. Query teks seperti `remote jobs in:name,description,readme` sangat bising (total 539.578 hasil) karena token `remote` dan `jobs` cocok dengan banyak repo umum; `topic:remote-work` juga mencampur remote desktop/admin tools.
- Karena itu, daftar ini adalah **kandidat terbaik yang teridentifikasi**, bukan bukti bahwa tidak ada repo lain di luar 50 teratas tiap query. Query tambahan untuk repo yang dibuat pada 2026 tidak menemukan kandidat remote-specific baru dengan bintang tinggi; yang muncul sebagian besar general job tools.
- `topic:remote-jobs` tidak memuat `remoteintech/remote-jobs`; `topic:remote-work` memuat `coder/code-server` (80.115 ⭐, bukan job board). Ini menunjukkan topic saja tidak cukup.

---

## 4. Tabel metrik kandidat remote-specific

Diurutkan berdasarkan bintang. Semua angka dari `GET /repos/{owner}/{repo}` pada snapshot, kecuali kolom commit dan `+30h`.

| Repo | Tipe | ⭐ | Fork | Subscriber | Open* | `pushed_at` | Commit 30h/90h | `+30h` ⭐ |
|---|---|---:|---:|---:|---:|---|---:|---:|
| [`lukasz-madon/awesome-remote-job`](https://github.com/lukasz-madon/awesome-remote-job) | Awesome list / resource remote | **56.345** | **5.403** | **1.148** | 283 | 2026-09-21 | 0 / 1 | **+5.603** |
| [`remoteintech/remote-jobs`](https://github.com/remoteintech/remote-jobs) | Direktori 877 perusahaan remote (source situs) | 41.417 | 3.990 | 1.063 | 17 | 2026-12-18 | 25 / 56 | +274 |
| [`greatghoul/remote-working`](https://github.com/greatghoul/remote-working) | Kompilasi resource remote (China) | 11.861 | 900 | 576 | 2 | 2026-12-17 | 19 / 42 | +44 |
| [`yanirs/established-remote`](https://github.com/yanirs/established-remote) | Daftar perusahaan remote mapan | 9.023 | 712 | 364 | 1 | 2026-10-22 | 0 / 2 | +25 |
| [`engineerapart/TheRemoteFreelancer`](https://github.com/engineerapart/TheRemoteFreelancer) | Resource freelance/contract remote | 7.630 | 462 | 314 | 20 | 2026-12-08 | 1 / 1 | +27 |
| [`lerrua/remote-jobs-brazil`](https://github.com/lerrua/remote-jobs-brazil) | Daftar perusahaan remote Brazil (**archived**) | 5.195 | 487 | 4 | 19 | 2026-03-10 | 0 / 0 | +5 |
| [`LinuxSuRen/remote-jobs-in-china`](https://github.com/LinuxSuRen/remote-jobs-in-china) | Daftar perusahaan remote China | 2.926 | 106 | 61 | 7 | 2026-03-25 | 0 / 0 | +15 |
| [`remote-es/remotes`](https://github.com/remote-es/remotes) | Daftar perusahaan remote kontrak Spanyol | 2.857 | 220 | 147 | 6 | 2026-11-15 | 0 / 2 | +22 |
| [`italiaremote/awesome-italia-remote`](https://github.com/italiaremote/awesome-italia-remote) | Daftar 324 perusahaan remote Italia | 2.670 | 306 | 52 | 11 | 2026-10-12 | 0 / 5 | +7 |
| [`remote-jp/remote-in-japan`](https://github.com/remote-jp/remote-in-japan) | Daftar perusahaan remote Jepang | 2.176 | 327 | 79 | 8 | 2026-12-03 | 33 / 57 | +95 |
| [`hugo53/awesome-RemoteWork`](https://github.com/hugo53/awesome-RemoteWork) | Resource remote work | 1.671 | 253 | 68 | 107 | 2025-12-27 | 0 / 0 | +7 |
| [`WorkWorkLabs/Web3-Recruitment-Platform`](https://github.com/WorkWorkLabs/Web3-Recruitment-Platform) | Ringkasan platform/channel remote & Web3 | 1.106 | 60 | 9 | 7 | 2026-11-12 | 0 / 2 | +1 |
| [`Nithur-M/work-from-anywhere`](https://github.com/Nithur-M/work-from-anywhere) | Daftar lowongan harian kecil (13 entri) | 954 | 26 | 37 | 3 | 2026-12-18 | **45 / 143** | 0 |
| [`TheAjinkya/remote-job-sites`](https://github.com/TheAjinkya/remote-job-sites) | Daftar portal lowongan remote (stale) | 857 | 89 | 27 | 15 | 2024-02-19 | 0 / 0 | +3 |
| [`A-Hemeda/Remote-Jobs-List`](https://github.com/A-Hemeda/Remote-Jobs-List) | Daftar lowongan remote | 754 | 44 | 8 | 0 | 2026-10-13 | 0 / 1 | +3 |
| [`maurobonfietti/remote-jobs`](https://github.com/maurobonfietti/remote-jobs) | Daftar 1.422 lowongan (aggregator) | 394 | 14 | 28 | 0 | 2026-12-18 | 30 / 90 | +2 |

\* `open_issues_count` adalah jumlah issue **dan** PR terbuka; untuk `remoteintech` sudah dipisah menjadi 4 issue + 13 PR. `+30h` adalah penjumlahan `days` dari star-history API untuk 30 hari berakhir 19 Des 2026 (pembulatan batas hari/minggu; lihat bagian 6). Commit dihitung pada default branch lewat `commits?since=...&per_page=1` dan `Link: rel="last"`.

Di luar tabel remote-specific, repo job umum yang sering muncul di pencarian dan **bukan** remote-only: `career-ops-hq/career-ops` (89.384 ⭐; AI job-search agent, 1.420/3.709 commit), `poteto/hiring-without-whiteboards` (54.396 ⭐; 4/7), `speedyapply/2027-SWE-College-Jobs` (9.735 ⭐; 29/89), `backend-br/vagas` (8.114 ⭐; 2/16), `strelov1/freehire` (4.044 ⭐; 638/2.406), `emredurukn/awesome-job-boards` (1.141 ⭐; 75/205), dan `tramcar/awesome-job-boards` (1.906 ⭐; 0/0). Memasukkan repo-repo ini akan mengubah peringkat “repo job”, tetapi mereka bukan pembanding langsung untuk “repo remote jobs”.

---

## 5. Siapa memimpin metrik apa

| Metrik | Pemimpin di kandidat remote-specific | Posisi `remoteintech/remote-jobs` |
|---|---|---|
| Bintang | `lukasz-madon/awesome-remote-job` — 56.345 | **#2** — 41.417 |
| Fork | `lukasz-madon/awesome-remote-job` — 5.403 | **#2** — 3.990 |
| Subscriber/watcher | `lukasz-madon/awesome-remote-job` — 1.148 | **#2** — 1.063 |
| Tambahan bintang 30 hari | `lukasz-madon/awesome-remote-job` — +5.603 | **#2** — +274 |
| Tambahan bintang 90 hari | `lukasz-madon/awesome-remote-job` — +7.704 | **#2** — +732 |
| Commit 30 hari | `Nithur-M/work-from-anywhere` — 45 | #4 — 25 |
| Commit 90 hari | `Nithur-M/work-from-anywhere` — 143 | #4 — 56 |
| Lowongan aktual | `maurobonfietti/remote-jobs` — 1.422 link (contoh terverifikasi) | **0 lowongan**; 877 profil perusahaan |

- Di antara **lima repo dengan bintang tertinggi**, `remoteintech` memang yang paling banyak commit dalam 30/90 hari (25/56), dibanding `greatghoul` (19/42), `engineerapart` (1/1), `yanirs` (0/2), dan `lukasz` (0/1).
- Tetapi `lukasz` yang tertinggi bintang justru **0 commit dalam 30 hari dan 1 commit dalam 90 hari**; popularitas bintangnya tidak tercermin di commit. Sebaliknya `Nithur` paling banyak commit tetapi hanya 954 ⭐ dan 13 lowongan pada snapshot.
- `maurobonfietti/remote-jobs` mengklaim “Total: 1422 jobs found” dan README-nya benar-benar berisi **1.422 baris link lowongan** bertanggal 2026-11-21 s.d. 2026-12-18 (1.421 di antaranya bertanggal dalam 7 hari terakhir). Ini contoh konkret bahwa jumlah lowongan/freshness tidak berkorelasi dengan bintang. Caveat: ini agregator pihak ketiga ke `opentoworkremote.com`, dan sebagian baris lokasinya bukan remote murni.

---

## 6. “Trending” dan koreksi soal API historis

Dokumentasi resmi GitHub untuk REST API versi `2026-03-10` sekarang memuat:

- `GET /repos/{owner}/{repo}/stargazers/count` — jumlah bintang saat ini.
- `GET /repos/{owner}/{repo}/stargazers/history` — **“Returns repository stars grouped by calendar weeks, most recent first”**, dengan `week` (epoch awal minggu), `total`, dan `days` (7 angka, Minggu–Sabtu). Dokumentasi mencatat minggu tanpa bintang tetap muncul dengan nol, dan batas minggu/hari **tidak dijamin sejajar UTC**.
- Validasi: jumlah seluruh 584 minggu history `remoteintech` = **41.417**, sama persis dengan `stargazers_count` dan endpoint `stargazers/count`. Untuk `lukasz`, jumlah 625 minggu history = **56.345**, juga sama dengan `stargazers_count` dan `count`.

Jadi **data tren bintang per repo bisa diambil dari API resmi**. Yang tidak ditemukan adalah endpoint REST untuk **leaderboard global “repositori yang sedang trending”** seperti halaman web `https://github.com/trending`; untuk itu tetap perlu data per repo atau observasi halaman web. Karena itu catatan ini tidak mengklaim “trending” tanpa angka; yang dipakai adalah star history per repo.

Lima minggu terakhir (total bintang baru per minggu, mulai hari Minggu):

| Minggu mulai | `lukasz-madon/awesome-remote-job` | `remoteintech/remote-jobs` |
|---|---:|---:|
| 2026-11-15 | 270 | 47 |
| 2026-11-22 | 446 | 36 |
| 2026-11-29 | 274 | 156 |
| 2026-12-06 | **4.298** | 46 |
| 2026-12-13 | 516 | 26 |

- `lukasz` mendapat **1.419 ⭐ pada 6 Des** dan **1.768 ⭐ pada 7 Des** (total 3.187 dalam dua hari). `remoteintech` tidak mengalami lonjakan sebesar itu; hari tertingginya dalam jendela ini adalah 74 ⭐ pada 2 Des.
- Dengan jendela 30 hari berakhir 19 Des 2026: `lukasz` **+5.603 ⭐**, `remoteintech` **+274 ⭐**. Jendela 90 hari: `lukasz` **+7.704**, `remoteintech` **+732**.
- Angka `+30h`/`+90h` adalah penjumlahan harian dari bucket mingguan; karena peringatan dokumentasi soal batas UTC, anggap sebagai **perkiraan berbasis kalender** (bukan presisi per jam). Angka mingguan per bucket konsisten di dua pengambilan.

**Implikasi untuk pertanyaan “ramai lately”:** jika yang dimaksud kenaikan perhatian (bintang), bukti justru menunjukkan `lukasz` yang jauh lebih meledak belakangan ini, bukan `remoteintech`. Tidak ada bukti dari commit atau star history bahwa `remoteintech` adalah yang paling trending.

---

## 7. Jawaban eksplisit

| Pertanyaan | Jawaban | Bukti |
|---|---|---|
| Apakah `remoteintech/remote-jobs` paling populer di GitHub untuk remote jobs? | **Tidak.** Ia #2 di belakang `lukasz-madon/awesome-remote-job`. | 41.417 vs 56.345 ⭐; fork 3.990 vs 5.403; watcher 1.063 vs 1.148 |
| Apakah ia #1 dalam aktivitas/commit frequency? | **Tidak**, jika dibanding semua kandidat remote-specific. `Nithur-M/work-from-anywhere` memimpin 45/143 commit; `remoteintech` 25/56. Ia hanya #1 di antara lima repo dengan bintang tertinggi. | Commits API + `since` 30/90 hari |
| Apakah ia #1 dalam jumlah lowongan? | **Tidak.** Repo ini tidak berisi lowongan; hanya 877 profil perusahaan. `maurobonfietti/remote-jobs` memuat 1.422 link lowongan (394 ⭐). | `src/companies/` 877 file; README `maurobonfietti` |
| Apakah ia repo remote jobs yang “paling ramai” secara umum? | Tergantung definisi. Untuk **direktori perusahaan remote** ia salah satu yang terbesar dan #2 secara popularitas; untuk **job board/live listings** ia bukan pemain utama. | 397 fully-remote + 252 remote-friendly + 136 hybrid + 92 remote-first; 0 lowongan |
| Apakah ia sedang trending? | Tidak sekuat `lukasz`; kenaikan 30 hari +274 vs +5.603 ⭐. | Star-history endpoint, divalidasi terhadap `stargazers_count` |
| Siapa #1 bintang untuk repo remote-specific? | **`lukasz-madon/awesome-remote-job`** — 56.345 ⭐, 5.403 fork, 1.148 watcher, +5.603 ⭐/30 hari. | GET repo + star history |

**Batas scope:** papan lowongan non-GitHub seperti We Work Remotely, Remote OK, Himalayas, dan FlexJobs disebut di README kandidat, tetapi tidak dibandingkan di sini karena pertanyaannya repo GitHub dan metrik bintang/commit tidak berlaku. Pencarian ini juga tidak mengklaim mendata seluruh GitHub; ia menggabungkan 26 query Search API dengan pemeriksaan langsung kandidat yang relevan.

---

## 8. Cara verifikasi ulang (tanpa token)

Endpoint publik di bawah tidak memerlukan token. Tanpa autentikasi, kuota GitHub lebih kecil (core 60 request/jam; Search 10 request/menit), jadi jangan loop besar-besaran.

```bash
# 1) Metadata repo utama
curl -sS -H 'X-GitHub-Api-Version: 2026-03-10' \
  https://api.github.com/repos/remoteintech/remote-jobs \
  | jq '{full_name,stargazers_count,forks_count,subscribers_count,open_issues_count,created_at,pushed_at,updated_at,archived,default_branch,license,topics}'

# 2) Bandingkan dengan pemimpin bintang
curl -sS -H 'X-GitHub-Api-Version: 2026-03-10' \
  https://api.github.com/repos/lukasz-madon/awesome-remote-job \
  | jq '{full_name,stargazers_count,forks_count,subscribers_count,open_issues_count,pushed_at}'

# 3) Star history (5 minggu terakhir; sumber angka +30 hari)
curl -sS -H 'X-GitHub-Api-Version: 2026-03-10' \
  'https://api.github.com/repos/remoteintech/remote-jobs/stargazers/history?per_page=5&page=1' \
  | jq 'map({week, total, days})'

# 4) Cari kandidat lain (contoh; batasi 1 halaman)
curl -sS 'https://api.github.com/search/repositories?q=remote-jobs+in:name,description&sort=stars&order=desc&per_page=20' \
  | jq '.items[] | {full_name,stargazers_count,forks_count,pushed_at,archived}'

# 5) Hitung commit 30 hari pada default branch (ganti tanggal sesuai snapshot)
curl -sS -D - -o /dev/null \
  'https://api.github.com/repos/remoteintech/remote-jobs/commits?since=2026-11-19T02:12:16Z&per_page=1' \
  | grep -i '^link:'
```

Jika memakai token sendiri, simpan di environment/credential helper dan jangan pernah `echo` token ke log atau catatan.

---

## 9. Sumber

**Dokumentasi resmi GitHub (diakses 2026-12-19 UTC):**
1. https://docs.github.com/en/rest/search/search#search-repositories — `sort` hanya `stars`, `forks`, `help-wanted-issues`, atau `updated`; default best match; maksimum 1.000 hasil per query; rate limit Search 30 request/menit (authenticated) / 10 (unauthenticated).
2. https://docs.github.com/en/search-github/searching-on-github/searching-for-repositories — fork tidak disertakan kecuali `fork:true` atau `fork:only`.
3. https://docs.github.com/en/rest/using-the-rest-api/rate-limits-for-the-rest-api — core 5.000 request/jam untuk authenticated request.
4. https://docs.github.com/en/rest/activity/starring#get-repository-star-history — definisi endpoint star history, format mingguan/harian, caveat batas minggu/hari.
5. https://docs.github.com/en/rest/activity/starring#get-stargazer-count — jumlah bintang saat ini.
6. https://docs.github.com/en/rest/repos/repos#get-a-repository — field repo (`stargazers_count`, `subscribers_count`, `open_issues_count`, `pushed_at`, dll.).
7. https://github.com/trending — halaman web trending; bukan endpoint REST yang terdokumentasi untuk leaderboard global.

**Repo utama dan dokumennya:**
8. https://api.github.com/repos/remoteintech/remote-jobs — metadata dan angka utama.
9. https://github.com/remoteintech/remote-jobs — halaman repo.
10. https://github.com/remoteintech/remote-jobs/blob/main/README.md — “source code for the site”, arahkan ke remoteintech.company.
11. https://github.com/remoteintech/remote-jobs/blob/main/CONTRIBUTING.md — template profil, kriteria perusahaan, larangan lowongan/agensi.
12. https://github.com/remoteintech/remote-jobs/tree/main/src/companies — 877 file profil.
13. https://github.com/remoteintech/remote-jobs/blob/main/LICENSE — ISC + komponen MIT/SIL; dibandingkan dengan field `license` API.
14. https://api.github.com/repos/remoteintech/remote-jobs/commits?since=2026-11-19T02:12:16Z&per_page=1 dan `since=2026-09-20T02:12:16Z` — hitungan commit.
15. https://api.github.com/repos/remoteintech/remote-jobs/commits?path=src/companies&since=... — hitungan commit yang menyentuh profil.
16. https://api.github.com/repos/remoteintech/remote-jobs/commits/main — HEAD `bb6c0eef4b0126e65e793f8a3049e76637ca72b2`, 2026-12-16.
17. https://api.github.com/search/issues?q=repo:remoteintech/remote-jobs+is:issue+is:open — 4 issue terbuka; query `is:pr is:open` — 13 PR terbuka.
18. https://codeload.github.com/remoteintech/remote-jobs/tar.gz/refs/heads/main — tarball untuk menghitung 877 profil dan distribusi `updatedAt`/`remote_policy`.

**Pembanding dan sumber angka lain:**
19. https://api.github.com/repos/lukasz-madon/awesome-remote-job dan https://github.com/lukasz-madon/awesome-remote-job — 56.345 ⭐; README/resources.
20. https://api.github.com/repos/Nithur-M/work-from-anywhere dan https://github.com/Nithur-M/work-from-anywhere — 954 ⭐; commit 45/143; README dan 12 file kategori berisi 13 link lowongan.
21. https://api.github.com/repos/remote-jp/remote-in-japan — 2.176 ⭐; commit 33/57.
22. https://api.github.com/repos/maurobonfietti/remote-jobs dan https://github.com/maurobonfietti/remote-jobs/blob/main/README.md — 394 ⭐; README “Total: 1422 jobs found”, 1.422 link lowongan.
23. https://api.github.com/repos/greatghoul/remote-working, https://api.github.com/repos/yanirs/established-remote, https://api.github.com/repos/engineerapart/TheRemoteFreelancer, https://api.github.com/repos/lerrua/remote-jobs-brazil, https://api.github.com/repos/LinuxSuRen/remote-jobs-in-china, https://api.github.com/repos/remote-es/remotes, https://api.github.com/repos/italiaremote/awesome-italia-remote, https://api.github.com/repos/hugo53/awesome-RemoteWork, https://api.github.com/repos/WorkWorkLabs/Web3-Recruitment-Platform, https://api.github.com/repos/TheAjinkya/remote-job-sites, https://api.github.com/repos/A-Hemeda/Remote-Jobs-List — angka tabel remote-specific.
24. https://api.github.com/repos/career-ops-hq/career-ops, https://api.github.com/repos/poteto/hiring-without-whiteboards, https://api.github.com/repos/speedyapply/2027-SWE-College-Jobs, https://api.github.com/repos/backend-br/vagas, https://api.github.com/repos/strelov1/freehire, https://api.github.com/repos/emredurukn/awesome-job-boards, https://api.github.com/repos/tramcar/awesome-job-boards — pembanding job umum (bukan remote-only).
25. Star history: `https://api.github.com/repos/{owner}/{repo}/stargazers/history?per_page=30&page=1` untuk semua repo di tabel; `remoteintech/remote-jobs` halaman 1–20 (584 minggu, total 41.417) dan `lukasz-madon/awesome-remote-job` halaman 1–21 (625 minggu, total 56.345) untuk validasi penuh.
