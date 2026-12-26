# Spec: privacy-data — Web App v1 (Data Inventory, consent, export, delete, retention)

**Module id:** `privacy-data` (capability map: `spec/capability-map.md`)
**Status:** Implemented — Web App v1, verified 2026-12-24. Code and tests are authoritative; see delta specs `SPEC-ui-flow-clarity.md`, `SPEC-ui-polish.md`, `SPEC-followup-hardening.md` for post-v1 changes.
**Version:** Web App v1 (Phase 2–4)
**Depends on:** `foundation`, `identity`, `vault`, `profiles`, `llm-agent`, `sources-scan`, `review-tracker`, `scheduler-delivery`

---

## 1. Objective

Memenuhi kebutuhan transparansi dan kontrol data user:
- **Data Inventory** yang jelas dan dapat diakses di UI: data apa saja yang disimpan, di mana (lokal), untuk apa, berapa lama, apakah diekspor/dihapus — mencakup semua modul/tabel/file.
- **Consent & onboarding notice:** user diberi tahu sebelum menyimpan data profil/CV/answer bank, sebelum memakai LLM, dan sebelum delivery email/webhook; consent dapat ditarik.
- **Export data** akun (ZIP/JSON) yang lengkap untuk data user, **tanpa** secret/key/password hash/session token/akun lain, dengan re-autentikasi password.
- **Delete profile/account** yang benar-benar menghapus data terkait (DB cascade, file terenkripsi, key/secret vault) dan idempoten.
- **Retention cleanup** terjadwal/manual (job cache, LLM cache/usage, digest/outbox, security log, session expired) dengan default wajar dan configurable dalam batas.
- **Log redaction** memastikan PII/secret/prompt/answer bank/CV tidak masuk log; tidak ada telemetry/cloud sync default.

**Non-goal:** kepatuhan hukum formal/GDPR portal, hosted multi-tenant deletion workflow, backup otomatis eksternal, DLP, enkripsi export (user bisa enkripsi sendiri; export plaintext hanya setelah re-auth + warning).

---

## 2. Tech Stack

- Python stdlib `zipfile`, `io`, `json`, `hashlib`, `shutil`, `pathlib`, `logging`; FastAPI/Jinja2 + minimal JS + `foundation`; SQLite via `storage/db.py`; `vault`; semua service modul (identity, profiles, llm-agent, sources-scan, review-tracker, scheduler-delivery).
- Migration `storage/migrations/009_privacy_data.sql`.
- Tidak ada dependency baru.

---

## 3. Commands

```bash
uv sync --locked
uv run pytest tests/test_privacy_data.py tests/web/test_web_flow.py tests/web/test_ui_polish.py -q
uv run ruff check .
uv run remote-jobs-agent web --host 127.0.0.1 --port 8765 --data-dir data/
uv run remote-jobs-agent maintenance --once --data-dir data/
```

- `maintenance --once` menjalankan satu pass `RetentionService.cleanup(now=UTC now)` dan print ringkasan COUNT tanpa PII; exit 0; error → exit 1; command selalu single-pass (flag `--once` dipertahankan untuk kompatibilitas) dan memasang log redaction. Worker scheduler juga memanggil cleanup periodik. Export ZIP dibatasi 100 MiB dan dikecualikan dari backup penuh; password re-auth wajib untuk export/delete.

---

## 4. Project Structure

```text
src/remote_jobs_agent/
  services/
    privacy.py          # DataInventory registry, RetentionService, ExportService, DeleteService, ConsentService
  web/
    privacy_routes.py   # /settings/data-privacy, export, delete-account, retention, consent withdraw
    templates/privacy/
      data_privacy.html
  services/privacy.py   # includes install_log_redaction() installed at app startup
  storage/migrations/009_privacy_data.sql
tests/
  test_privacy_data.py
  web/test_web_flow.py, web/test_ui_polish.py
```

---

## 5. Data Schema (`009_privacy_data.sql`)

- `consent_records` (append-only audit; status terkini tetap di tabel modul masing-masing):
  - `id TEXT PRIMARY KEY` (UUID4), `account_id TEXT NOT NULL REFERENCES accounts(id) ON DELETE CASCADE`,
  - `profile_id TEXT NULL REFERENCES profiles(id) ON DELETE CASCADE`,
  - `consent_type TEXT NOT NULL CHECK (consent_type IN ('terms','profile_storage','llm_profile_data','llm_drafting','email_delivery','webhook_delivery'))`,
  - `version TEXT NOT NULL`, `granted INTEGER NOT NULL CHECK (granted IN (0,1))`,
  - `event_at TEXT NOT NULL`, `metadata_json TEXT NOT NULL DEFAULT '{}'` (non-PII), `recorded_at TEXT NOT NULL`;
  - index `(account_id, consent_type, event_at DESC)`.
- `retention_settings`:
  - `account_id TEXT PRIMARY KEY REFERENCES accounts(id) ON DELETE CASCADE`,
  - `job_cache_days INTEGER NOT NULL DEFAULT 30 CHECK (job_cache_days BETWEEN 1 AND 365)`,
  - `llm_cache_days INTEGER NOT NULL DEFAULT 7 CHECK (llm_cache_days BETWEEN 0 AND 365)`,
  - `digest_days INTEGER NOT NULL DEFAULT 30 CHECK (digest_days BETWEEN 1 AND 365)`,
  - `delivery_outbox_days INTEGER NOT NULL DEFAULT 30 CHECK (delivery_outbox_days BETWEEN 1 AND 365)`,
  - `llm_usage_days INTEGER NOT NULL DEFAULT 90 CHECK (llm_usage_days BETWEEN 1 AND 365)`,
  - `security_log_days INTEGER NOT NULL DEFAULT 90 CHECK (security_log_days BETWEEN 1 AND 365)`,
  - `updated_at TEXT NOT NULL`.
- Tidak ada tabel baru untuk audit deletion; penghapusan akun menghapus data account-scoped (lihat §6.4). Tabel publik `jobs`/`source_query_cache` dibersihkan oleh retention, bukan milik akun.

---

## 6. Interface Contracts

### 6.1 Data Inventory registry (`services/privacy.py`)

```python
@dataclass(frozen=True)
class DataScope:
    id: str
    title_key: str              # i18n key
    description_key: str        # i18n key
    storage: tuple[str, ...]    # nama tabel/file/dir relatif
    purpose_key: str
    retention_key: str          # i18n key atau reference retention setting
    exportable: bool
    deletable: bool
    sensitive: bool

DATA_INVENTORY: tuple[DataScope, ...] = (...)
def get_data_inventory(account_id: str) -> list[DataScopeView]: ...
```

- Minimal scope yang wajib terdaftar (mapping ke tabel/dir):
  1. `account` — `accounts`: email, display_name, role, locale, password_hash (hash **tidak** diekspor), terms_consent_version/at, timestamps; retensi sampai akun dihapus.
  2. `sessions_security` — `sessions`, `pre_auth_sessions`, `auth_throttles`, `security_events`: hash token/CSRF/throttle/security event (tanpa PII mentah); retensi session expiry + security log `security_log_days` (default 90 hari).
  3. `vault_keys_secrets` — `account_keys`, `account_secrets`, `vault_meta`, file `.master.key`: kunci/secret terenkripsi; **tidak** diekspor; retensi sampai dihapus/rotasi.
  4. `profiles` — `profiles`, `profile_resumes`, file `data/accounts/<id>/profiles/.../resumes/*.enc`: nama profile, criteria, data pribadi/answer bank (terenkripsi), CV (terenkripsi), preferensi LLM/schedule/delivery (non-secret); retensi sampai profile/akun dihapus.
  5. `scan_data` — `scan_runs`, `scan_run_profiles`, `scan_fetches`, `jobs`, `profile_matches`, `source_query_cache`: metadata run/warning/rate-limit, data lowongan publik, matches; cache publik; retensi `job_cache_days`/TTL cache; export hanya data match/run milik akun (bukan cache publik mentah).
  6. `llm` — `llm_usage`, `llm_cache`: usage agregat (tanpa prompt/response), cache terenkripsi; retensi `llm_usage_days`/`llm_cache_days`; export usage/manifest not cache/prompt.
  7. `review_tracker` — `profile_job_state`, `draft_packets`, `tracker_events`: status/unread, draft terenkripsi, tracker append-only; retensi sampai profile/akun dihapus; export drafts/tracker/state.
  8. `scheduler_delivery` — `schedule_state`, `scheduler_locks`, `delivery_channels`, `digests`, `delivery_outbox`: jadwal, config channel terenkripsi, digest, outbox terenkripsi; retensi `digest_days`/`delivery_outbox_days` (locks stale dibersihkan); export digest/schedule/status channel (bukan secret).
  9. `privacy` — `consent_records`, `retention_settings`: consent audit, retensi; exportable; retensi sampai akun dihapus.
  10. `logs` — log aplikasi via **journald (systemd) / stderr** (deployment lokal; tidak ada file log aplikasi default): metadata error/security tanpa PII/secret; retensi dirotasi journald / `security_log_days`; tidak diekspor dan tidak dihapus dari aplikasi.
- **Completeness test:** test mengintrospect semua tabel di `sqlite_master` (setelah semua migrasi) dan memastikan setiap tabel ada di `storage` minimal satu `DataScope`; file dirs/data dirs juga terdaftar; gagal jika ada tabel tak terdaftar.
- `DataScopeView` menyertakan `id/title/description/storage/retention` (localized via i18n) + apakah tersedia export/delete; UI menampilkan tabel lengkap dengan link ke pengaturan terkait.
- Tidak ada PII/secret di `DataScope` deskripsi/contoh; ini hanya metadata.

### 6.2 Consent & notice (`ConsentService`)

```python
class ConsentService:
    def status(self, account_id: str, profile_id: str | None = None) -> ConsentStatus: ...
    def record(self, account_id: str, consent_type: str, *, granted: bool,
               profile_id: str | None = None, version: str = CONSENT_VERSION, metadata: dict | None = None) -> None: ...
    def withdraw(self, account_id: str, consent_type: str, *, profile_id: str | None = None) -> None: ...
```

- Consent yang ditampilkan/status:
  - `terms`/`profile_storage`: dari `accounts.terms_consent_version/at` dan `profiles.consent_version` (checkbox wajib di form setup/invite/profile); privacy menampilkan status & versi; withdrawal profile_storage = hapus profile atau akun (link ke delete) bukan toggle.
  - `llm_profile_data`/`llm_drafting`: dari `profiles.llm_settings` (`enabled`, `allow_profile_data`); withdraw → panggil `ProfileService.set_llm_settings(enabled=false, allow_profile_data=false, ranking_enabled=false)` untuk profile terkait + catat consent record granted=0.
  - `email_delivery`/`webhook_delivery`: dari channel enabled + profile delivery flags; withdraw → disable channel/profile flags + record.
- `record` append-only ke `consent_records`; `withdraw` memanggil modul terkait (privacy depends all) lalu mencatat event; idempotent; tidak menghapus data kecuali user memilih delete.
- UI Data & Privacy menampilkan notice singkat "Data disimpan lokal di perangkat ini" + tabel inventory + consent statuses + link Settings/Language; onboarding/profile form juga menampilkan ringkasan notice + link.
- Semua copy i18n `en`/`id`; aksesibel.

### 6.3 Export (`ExportService`)

```python
class ExportService:
    def export_account(self, account_id: str, *, now: datetime | None = None) -> ExportArchive: ...
    # ExportArchive: filename, content_bytes (ZIP), manifest
```

- **Re-auth wajib:** route `POST /settings/data/export` menerima `current_password`; verifikasi via `identity` (`verify_password` akun aktif); salah → 403 generik (tanpa bocor); CSRF+session; rate limit (mis. 3/menit per akun) untuk mencegah abuse; tidak ada export otomatis tanpa aksi user.
- Isi ZIP (plaintext hanya setelah re-auth; user diberi warning bahwa file berisi PII):
  - `manifest.json`: `schema_version`, `exported_at`, `account_id`, `app_version`, `inventory` (ringkasan DataScope), `counts`, `exclusions` (hash/secret/key/session/cache publik) — tanpa secret.
  - `account.json`: email, display_name, role, locale, consent versions/timestamps, consent_records, retention_settings, delivery channel status (`configured/enabled`, **tanpa** config secret), summary LLM usage? (usage in separate).
  - `profiles/<slug>/profile.json`: name, slug, criteria_json (decoded), **decrypted** profile_data, llm_settings, schedule_json, delivery_json, consent_version, resume metadata.
  - `profiles/<slug>/resume.<ext>`: file CV terdekripsi (jika ada), ext sesuai content_type.
  - `profiles/<slug>/drafts/<draft_id>.md`: isi draft terdekripsi + metadata generated_by/review_required/created_at.
  - `profiles/<slug>/tracker.json` dan `inbox.json` (state/latest matches milik akun; job public subset).
  - `profiles/<slug>/digests.json`, `llm_usage.json`; `scan_runs.json` milik akun.
- **Wajib dikecualikan:** `password_hash`, `sessions`/`pre_auth_sessions` token/CSRF, `auth_throttles`, `account_keys`, `account_secrets`, `delivery_channels.config_ciphertext` nilai secret, `llm_cache` response, `source_query_cache` raw response, `.master.key`, logs, data akun lain. Test melakukan dump ZIP dan memastikan tidak ada token/hash/secret/key/secret strings.
- Batas ukuran: total ZIP maks 100 MiB; jika melebihi → error jelas tanpa membuat file; implementasi boleh in-memory `io.BytesIO` dan/atau temp file mode 0600 yang selalu dihapus di `finally`; response `application/zip`, `Content-Disposition: attachment; filename="rja-export-<timestamp>.zip"`, `Cache-Control: no-store`.
- Export dijalankan dalam read transaction konsisten; error tidak membocorkan internal; audit security event `export_generated` tanpa PII.
- Profil yang diarsipkan tetap diekspor (data user); profile yang sudah dihapus tidak ada.

### 6.4 Delete (`DeleteService` / routes)

- **Delete profile:** route `POST /profiles/{profile_id}/delete` (milik `profiles`; CSRF + ketik persis `DELETE`, cek server-side) memanggil `DeleteService.delete_profile`; memastikan: filesystem cleanup errors dicatat (tidak lagi silent `ignore_errors=True`), dan delete akun menghapus `account_keys`/`account_secrets` dalam transaksi yang sama dengan row akun.
  - file CV terenkripsi dihapus (file & direktori kosong bila perlu);
  - row `profiles` terhapus → FK cascade: `profile_resumes`, `profile_matches`, `profile_job_state`, `draft_packets`, `tracker_events`, `digests`, `delivery_outbox`, `consent_records` profile, `llm_usage` profile cascade; `schedule_state` cascade; `delivery_channels`/`account_keys` tetap milik akun;
  - vault values yang terkait profile hanya ada di baris DB terenkripsi (sudah cascade) atau file resume (dihapus); tidak ada orphan file;
  - idempotent (delete sudah tidak ada → 404/atau no-op terkontrol sesuai route).
- **Delete account:** `POST /settings/data/delete-account` (password confirmation + typed confirmation string `DELETE`/email + CSRF):
  - verifikasi password; `owner` terakhir tidak boleh menghapus akun jika masih ada akun lain (409 `last_owner`) untuk mencegah instance tanpa admin — owner harus hapus/disable akun lain dulu; member boleh hapus akunnya sendiri; owner boleh hapus jika hanya akun itu.
  - dalam satu transaksi DB: hapus `security_events` milik akun, `auth_throttles` dengan `email_hash` login (`SHA-256(email.lower())`) dan action subject hash (`SHA-256("action:"+account_id)`), `account_secrets`, `account_keys`, lalu hapus row `accounts` → cascade semua tabel ber-FK (`profiles`, `profile_resumes`, `scan_runs`, `scan_fetches`, `profile_matches`, `profile_job_state`, `draft_packets`, `tracker_events`, `digests`, `delivery_outbox`, `delivery_channels`, `schedule_state`, `llm_cache`, `llm_usage`, `consent_records`, `retention_settings`, `sessions`, `account_invites` yang dibuat akun; `jobs`/`source_query_cache` tetap karena publik); setelah commit, hapus direktori `data/accounts/<account_id>/` secara aman (cek path di bawah data dir; tanpa follow symlink) dan catat warning bila filesystem gagal (tidak silent); `jobs`/`source_query_cache` publik tetap sampai retention.
  - revoke semua sesi, clear cookie via response redirect `/login`; idempotent; error tidak bocor; audit minimal di memory/log tanpa PII (tidak menyimpan tombstone PII).
  - Test: seed 2 akun dengan profile/CV/draft/keys/secrets/events; delete akun A; verifikasi semua tabel account-scoped A kosong, file/dir A terhapus, key/secret A hilang, akun B utuh; last-owner rule diuji.

### 6.5 Retention cleanup (`RetentionService`)

```python
class RetentionService:
    def cleanup(self, *, now: datetime | None = None) -> RetentionReport: ...
    def get_settings(self, account_id: str) -> RetentionSettings: ...
    def update_settings(self, account_id: str, settings: dict) -> RetentionSettings: ...
```

- Default per akun dari `retention_settings`; `cleanup` (dipanggil `maintenance --once` dan worker periodik scheduler/loop):
  - `sessions`/`pre_auth_sessions`: expired/revoked lebih dari expiry → hapus; `auth_throttles` window/locked lewat > 24 jam → hapus.
  - `security_events` per akun lebih tua dari `security_log_days` → hapus (akun null/terhapus ikut).
  - `llm_cache`: `expires_at < now` → hapus; `llm_usage`: lebih tua dari `llm_usage_days` → hapus.
  - `source_query_cache`: `expires_at < now` → hapus.
  - `scan_data`: untuk threshold `job_cache_days`, hapus `profile_matches` dan `scan_fetches` milik run lama; hapus `scan_runs` lama yang tidak direferensikan digest/outbox (cascade `scan_run_profiles`); run yang masih punya digest/outbox dipertahankan (metadata run-profile tetap untuk halaman digest) sampai digest/outbox-nya kedaluwarsa. `source_query_cache` dibersihkan berdasarkan `expires_at`.
  - `jobs`: hapus job yang `updated_at` lebih tua dari `job_cache_days` **dan** tidak direferensikan `profile_matches`, `draft_packets`, `profile_job_state`, atau `tracker_events` (dengan FK, job yang masih direferensikan tidak dihapus).
  - `digests` lebih tua dari `digest_days` → hapus (outbox FK cascade? outbox rows linked; hapus outbox lebih dulu/ cascade sesuai FK; define digest delete cascade outbox or outbox retention handled; ensure FK `ON DELETE CASCADE`); `delivery_outbox` status sent/failed lebih tua dari `delivery_outbox_days` → hapus; pending tidak dihapus.
  - `scheduler_locks` expired → hapus.
  - Orphan sweep idempotent: hapus `account_keys`/`account_secrets` yang `account_id` tidak ada di `accounts`; hapus file resume orphan di `data/accounts/<account_id>/profiles/*/resumes/*.enc` yang tidak ada row `profile_resumes`; hapus direktori akun orphan di bawah `accounts/` (skip symlink/entri non-direktori, resolve harus di bawah root, error filesystem dicatat warning bukan silent).
  - Drafts/tracker/profile/consent tidak dihapus oleh retensi (retensi sampai user delete/sesuai akun).
- `RetentionReport`: counts per kategori/table (tanpa PII); dicatat log info non-PII; test fake clock dengan baris sebelum/sesudah batas; update_settings validasi bounds; default row dibuat lazy saat akun dibuat/first read.
- Test `maintenance --once` CLI memanggil cleanup, exit 0, output counts.

### 6.6 Log redaction (`services/privacy.py` `install_log_redaction`)

- `install_log_redaction()` dipanggil `create_app` (foundation) atau `privacy_routes` saat startup; logging filter pada handler/logger aplikasi:
  - Redaksi nilai untuk key sensitif: `password`, `passwd`, `secret`, `token`, `api_key`, `authorization`, `cookie`, `set-cookie`, `csrf`, `session`, `private_key`, `master_key`, `answer_bank`, `work_authorization`, `salary_expectation`, `cv`, `resume`.
  - Jangan pernah log request body/form, query string penuh (cukup path tanpa query), header auth/cookie, prompt/response LLM, payload email/webhook, ciphertext/plaintext vault.
  - Error handler 500 generic; exception trace hanya ke log internal tanpa request body/PII; filter berlaku juga untuk exception message (mis. error validation tidak memuat secret).
- Test `caplog`/handler: memicu login gagal, upload/profile, LLM call mock, delivery config/secret, vault error; assert password/token/secret/answer bank/CV/email/phone tidak muncul di output log; log tetap punya error code/context non-PII.
- Tidak ada telemetry/analytics/remote logging default; kamus/log lokal saja. Deployment systemd memakai **journald** untuk stdout/stderr (rotasi oleh journald); file handler `RotatingFileHandler` tidak digunakan di V1 agar Data Inventory jujur. Jika file log lokal ditambahkan nanti, sesuaikan inventory/retensi dan pasang rotasi.

### 6.7 Routes `web/privacy_routes.py`

- `GET /settings/data-privacy` (auth): halaman **Data & Privacy** — tabel Data Inventory (kategori, isi, lokasi lokal, tujuan, retensi, export/delete), status consent (terms/profile storage/LLM/email/webhook + link withdraw), retention settings form (batas), tombol Export Data, Danger Zone Delete Account; link ke halaman profile/delete; semua i18n `en`/`id`, aksesibel, audit web guidelines.
- `POST /settings/retention` (CSRF) update retention settings; validasi bounds; flash/error inline.
- `POST /settings/data/export` (CSRF + password field `current_password`): verifikasi; sukses kirim ZIP download (`Content-Type: application/zip`, `Content-Disposition`, `Cache-Control: no-store`); wrong password 403 generik; rate limit.
- `POST /settings/data/delete-account` (CSRF + password + `confirm_text="DELETE"`): validasi + last-owner rule; hapus; redirect `/login` dengan cookie dihapus; error inline.
- `POST /settings/data/consent/withdraw` (CSRF; field `consent_type`, optional `profile_id`): panggil `ConsentService.withdraw`; flash + record; invalid type 400; hanya milik akun.
- `POST /settings/retention`/export/delete tidak bisa lintas akun; semua CSRF; audit `web-design-guidelines` (forms label/autocomplete current-password? `autocomplete="current-password"`, error/focus, konfirmasi ketik `DELETE` server-side, empty states, i18n, responsive).

---

## 7. Code Style

- Ikuti `SPEC-foundation.md` §6; service privacy tidak berisi kriptografi (pakai vault); export/delete logic di service, route tipis; logging filter idempotent; tidak ada `print` data PII.
- Contoh export exclusion test-hook:

```python
EXPORT_EXCLUDED_TABLES = {"sessions", "pre_auth_sessions", "auth_throttles", "account_keys",
                          "account_secrets", "vault_meta", "source_query_cache", "llm_cache"}
EXPORT_EXCLUDED_COLUMNS = {"accounts.password_hash", "delivery_channels.config_ciphertext"}
```

---

## 8. Testing Strategy

- Inventory: completeness test introspect `sqlite_master` tables vs `DATA_INVENTORY` (semua tabel terdaftar; tidak ada scope yang menyebut tabel fiktif); sensitive/deletable/exportable flags benar; UI table i18n `en`/`id` memuat semua scope.
- Export: re-auth password benar/salah (403); ZIP manifest + files lengkap; data profile/draft/CV decrypted; tidak memuat password_hash/session token/CSRF/secret/config ciphertext/llm_cache/key/akun lain/log; header attachment/no-store; batas ukuran; tidak ada temp file tersisa; audit event.
- Delete profile/account: cascade semua tabel/folder/file/key/secret; akun lain utuh; last-owner rule; member self-delete; idempotent; typed confirmation/password/CSRF salah ditolak; tidak ada orphan file/key; symlink/path traversal tidak menghapus luar data dir.
- Retention: fake clock untuk tiap kategori (session, security, llm cache/usage, source cache, scan runs/fetches/matches old vs digest-linked, jobs unreferenced vs referenced, digest/outbox, locks); orphan sweep keys/secrets/account dirs/resume files idempotent + symlink-safe + logged; settings bounds; CLI maintenance output; draft/tracker/profile tidak terhapus retensi. Backup/restore drill script diuji terpisah (SQLite online backup, fresh restore, decrypt, tamper detection, cleanup).
- Consent: status dari modul; withdraw LLM/delivery mematikan setting terkait + record append-only; profile_storage/term ditampilkan; UI akses.
- Log redaction: capture log dari skenario auth/profile/LLM/delivery/vault; tidak ada secret/password/answer bank/CV/email/phone di log; error response generic.
- Routes/UI: auth/CSRF/isolation; export/download; delete dialogs; retention form errors; i18n; audit `web-design-guidelines`.
- Semua test offline (no network/LLM live); fixtures sintetis.

---

## 9. Boundaries

- **Always do:** tampilkan data inventory yang akurat & lengkap (test completeness); re-auth password untuk export/delete akun; konfirmasi ketik + CSRF untuk delete; hapus file/keys/secrets tuntas; retention cleanup + batas valid; redaksi log; i18n; audit web guidelines; test offline; idempoten.
- **Ask first:** menambah/mengubah tabel/scope data, mengubah default retensi/batas, mengubah isi/exclusion export, mengubah aturan last-owner, menambah encryption export/backup, menambah telemetry/cloud.
- **Never do:** mengekspor password hash/session token/CSRF/API key/secret/encryption key/cache mentah/akun lain; menyimpan salinan PII setelah delete; menghapus tanpa re-auth/konfirmasi; log PII/secret/prompt/CV; menambah telemetry/cloud sync default; menonaktifkan completeness test; commit data PII.

---

## 10. Success Criteria

1. Halaman Data & Privacy menampilkan Data Inventory lengkap (semua tabel/scope/file terdaftar; completeness test lulus), status consent, retensi, export, delete account; tersedia `en`/`id`.
2. Export ZIP setelah re-auth berisi semua data user yang ditetapkan (profile/criteria/data/CV/draft/tracker/digest/usage/consent/settings), dan **tidak** berisi password hash/session token/CSRF/secret/config ciphertext/encryption key/cache mentah/akun lain; header aman; tidak ada temp file tertinggal.
3. Delete profile/account menghapus seluruh baris/files/key/secret terkait secara cascade/idempoten; akun lain utuh; last-owner rule; password/konfirmasi/CSRF wajib; tidak ada orphan file.
4. Retention cleanup menghapus data kedaluwarsa sesuai setting/default (fake clock test), mempertahankan profile/draft/tracker, dan CLI `maintenance --once` bekerja.
5. Consent withdraw LLM/delivery mematikan fitur terkait + mencatat consent record append-only; consent profile/terms ditampilkan dari accounts/profiles.
6. Log redaction test lulus: tidak ada secret/PII/prompt/CV/answer bank di log; error response generic; tidak ada telemetry/cloud sync.
7. `uv run pytest` dan `uv run ruff check .` lulus; test default offline; audit web guidelines high-signal bersih.

---

## 11. Out of Scope (Deferred)

- Portal kepatuhan GDPR/DSAR formal, DPO workflow, audit eksternal, retensi legal multi-yurisdiksi.
- Enkripsi export ZIP dengan password/keys (user dapat enkripsi sendiri; export plaintext setelah re-auth + warning).
- Backup/restore otomatis, snapshot, cloud sync, multi-device sync.
- Hosted multi-tenant data deletion orchestration/async jobs; V1 sinkron lokal.
- Penghapusan/rotasi log eksternal (hanya file log lokal).
- Consent granular per field (V1 per fitur/profile).

---

## 12. Open Questions

- **Tidak ada pertanyaan blocking.** Asumsi: default retensi (job cache 30 hari, LLM cache 7, digest/outbox 30, LLM usage/security log 90) dapat diubah dalam batas; export plaintext ZIP hanya setelah re-auth + peringatan PII; owner terakhir tidak bisa menghapus akun selama ada akun lain untuk mencegah instance tanpa admin; last-owner rule dapat direvisi lewat delta spec jika user ingin transfer kepemilikan.
