# Spec: scheduler-delivery — Web App v1 (scheduler configurable + delivery digest)

**Module id:** `scheduler-delivery` (capability map: `spec/capability-map.md`)
**Status:** Implemented — Web App v1, verified 2026-12-24. Code and tests are authoritative; see delta specs `SPEC-ui-flow-clarity.md`, `SPEC-ui-polish.md`, `SPEC-followup-hardening.md` for post-v1 changes.
**Version:** Web App v1 (Phase 4)
**Depends on:** `foundation`, `vault`, `profiles`, `sources-scan`, `review-tracker`

---

## 1. Objective

Menjalankan scan periodik yang **bisa disetup** per Profile dan mengirim ringkasan hasil ke user:
- Scheduler lokal per profile: `manual`, `interval`, `daily`, `weekly` + timezone IANA; worker tunggal dengan DB lock anti-overlap; retry/backoff untuk error transient.
- Delivery **in-app digest** default (selalu dibuat untuk setiap run scan) + halaman digest paginated.
- Delivery opsional **email (SMTP)** dan **webhook (HTTPS + HMAC)** yang dikonfigurasi user di Settings, dengan secret di `vault`, outbox retry/backoff, idempotensi, dan consent.
- Tidak pernah mengirim email ke employer, tidak pernah mengirim CV/answer bank/secret ke channel eksternal, tidak ada submit/apply.

**Non-goal:** cron terdistribusi/queue eksternal, push notification mobile, SMS/WhatsApp/Telegram khusus (bisa lewat generic webhook), attachments CV/email ke employer, pengiriman lamaran.

---

## 2. Tech Stack

- Python stdlib `smtplib`, `email.message.EmailMessage`, `http.client`/`json`/`hmac`/`hashlib`/`socket`/`ipaddress`/`ssl`, `zoneinfo`; SQLite via `storage/db.py`; `vault` untuk config channel & payload outbox terenkripsi; `sources-scan.ScanService`; `profiles.ProfileService`; migration `storage/migrations/008_scheduler_delivery.sql`.
- Worker thread daemon di lifespan aplikasi (single-process, dinonaktifkan `--no-scheduler`/`RJA_SCHEDULER_ENABLED=false`); test memakai `run_due_scans(now=...)` deterministik tanpa thread/network.
- Dependency test transport palsu (SMTP/HTTP) — tidak ada network default. Delivery outbox retry maks 3 kali dengan backoff 60s/300s; test-send rate limit 60 detik per channel. Digest detail menampilkan data terstruktur terjemahan + teks mentah terlipat (lihat `SPEC-ui-polish.md`).

---

## 3. Commands

```bash
uv sync --locked
uv run pytest tests/test_scheduler_delivery.py tests/web/test_web_flow.py tests/web/test_ui_polish.py -q
uv run ruff check .
uv run remote-jobs-agent web --host 127.0.0.1 --port 8765 --data-dir data/
uv run remote-jobs-agent web --host 127.0.0.1 --port 8765 --data-dir data/ --no-scheduler
```

- Worker default aktif saat `web` (poll `RJA_SCHEDULER_POLL_SECONDS` default 30s); log start/stop tanpa PII.
- `--no-scheduler` mematikan thread worker (manual scan tetap bisa); test memanggil service langsung.

---

## 4. Project Structure

```text
src/remote_jobs_agent/
  services/
    delivery.py        # DeliveryService: digest, channel config (vault), email/webhook send, outbox
    scheduler.py       # SchedulerService/run_due_scans, compute_next_run, locks, validation helper
  scheduler_worker.py  # thread loop + graceful shutdown (dipanggil app lifespan)
  web/
    delivery_routes.py # /profiles/{id}/digests..., /settings/delivery..., test/toggle endpoints
    templates/delivery/
      digests.html, digest_detail.html, delivery_settings.html
  storage/migrations/008_scheduler_delivery.sql
tests/
  test_scheduler_delivery.py
  web/test_web_flow.py, web/test_ui_polish.py
```

---

## 5. Data Schema (`008_scheduler_delivery.sql`)

- `schedule_state`:
  - `profile_id TEXT PRIMARY KEY REFERENCES profiles(id) ON DELETE CASCADE`,
  - `account_id TEXT NOT NULL REFERENCES accounts(id) ON DELETE CASCADE`,
  - `next_run_at TEXT NULL` (UTC ISO; NULL untuk manual/paused),
  - `last_scheduled_at TEXT NULL`, `last_run_id TEXT NULL REFERENCES scan_runs(id) ON DELETE SET NULL`,
  - `last_status TEXT NULL CHECK (last_status IN ('succeeded','partial','failed') OR last_status IS NULL)`,
  - `updated_at TEXT NOT NULL`; index `(next_run_at)`.
- `scheduler_locks`:
  - `lock_name TEXT PRIMARY KEY`, `owner_id TEXT NOT NULL`, `acquired_at TEXT NOT NULL`, `expires_at TEXT NOT NULL`.
- `delivery_channels`:
  - `account_id TEXT NOT NULL REFERENCES accounts(id) ON DELETE CASCADE`,
  - `kind TEXT NOT NULL CHECK (kind IN ('email','webhook'))`,
  - `enabled INTEGER NOT NULL DEFAULT 0 CHECK (enabled IN (0,1))`,
  - `config_ciphertext TEXT NOT NULL` (vault `purpose="delivery.channel"`, `record_id="{account_id}:{kind}"`; berisi JSON config),
  - `updated_at TEXT NOT NULL`, `PRIMARY KEY (account_id, kind)`.
- `delivery_config` JSON terenkripsi:
  - email: `{"host":str,"port":int,"username":str,"password":str,"from_address":str,"security":"starttls"|"ssl","to_address":str}` — `to_address` default/validasi email user; tidak pernah dikirim ke employer; boleh diisi alamat user terverifikasi.
  - webhook: `{"url":str,"secret":str}` — `url` wajib `https://` host publik (blokir IP privat/loopback/link-local/metadata; tanpa redirect); secret ≥16 char untuk HMAC-SHA256.
- `digests` (in-app):
  - `id TEXT PRIMARY KEY`, `account_id TEXT NOT NULL REFERENCES accounts(id) ON DELETE CASCADE`,
  - `profile_id TEXT NOT NULL REFERENCES profiles(id) ON DELETE CASCADE`, `run_id TEXT NOT NULL REFERENCES scan_runs(id) ON DELETE CASCADE`,
  - `trigger TEXT NOT NULL CHECK (trigger IN ('manual','schedule'))`,
  - `content_text TEXT NOT NULL` (ringkasan publik: profile name, run stats, warnings, daftar match title/company/flags/caveat; **tanpa** email/phone/answer bank/CV/secret),
  - `created_at TEXT NOT NULL`, `UNIQUE (profile_id, run_id)`; index `(account_id, profile_id, created_at DESC)`.
- `delivery_outbox`:
  - `id TEXT PRIMARY KEY`, `account_id TEXT NOT NULL REFERENCES accounts(id) ON DELETE CASCADE`,
  - `profile_id TEXT NOT NULL REFERENCES profiles(id) ON DELETE CASCADE`,
  - `run_id TEXT NOT NULL REFERENCES scan_runs(id) ON DELETE CASCADE`,
  - `digest_id TEXT NOT NULL REFERENCES digests(id) ON DELETE CASCADE`,
  - `channel_kind TEXT NOT NULL CHECK (channel_kind IN ('email','webhook'))`,
  - `payload_ciphertext TEXT NOT NULL` (vault `purpose="delivery.payload"`, `record_id=outbox.id`; JSON body/email),
  - `status TEXT NOT NULL CHECK (status IN ('pending','sent','failed'))`,
  - `attempts INTEGER NOT NULL DEFAULT 0`, `next_attempt_at TEXT NULL`, `last_error_code TEXT NULL`,
  - `created_at TEXT NOT NULL`, `sent_at TEXT NULL`,
  - `UNIQUE (profile_id, run_id, channel_kind)`; index `(status, next_attempt_at)`.
- Semua tabel ber-account_id difilter account; secrets tidak pernah plaintext DB/log/export.

---

## 6. Interface Contracts

### 6.1 Schedule computation & validation (`services/scheduler.py`, memakai config profiles)

```python
def validate_schedule_config(schedule: dict) -> dict: ...      # dipakai profiles + scheduler
def compute_next_run(schedule: dict, now: datetime) -> datetime | None: ...  # UTC aware

class SchedulerService:
    def __init__(self, db, profiles, scans: ScanService, delivery: DeliveryService,
                 clock: Callable[[], datetime] | None = None): ...
    def run_due_scans(self, *, now: datetime | None = None, limit: int = 20) -> SchedulerTickResult: ...
    def ensure_schedule_state(self, account_id: str, profile_id: str) -> ScheduleState: ...
    def pause_profile(self, account_id: str, profile_id: str) -> None: ...
```

- `validate_schedule_config` sesuai `SPEC-profiles.md` §5.2; timezone via `zoneinfo.ZoneInfo`; unknown key/range invalid → `ValidationError`.
- `compute_next_run`:
  - `manual` atau `enabled=false` → `None`.
  - `interval`: `now` (UTC) + `interval_minutes` (15..10080).
  - `daily`: occurrence berikutnya pada `time` lokal `timezone` setelah `now` (jika sekarang sebelum time hari ini → hari ini; kalau tidak → besok).
  - `weekly`: occurrence berikutnya pada weekday (0=Senin..6=Minggu) + time lokal setelah now.
  - **DST-safe:** hitung local candidate dengan `ZoneInfo`; konversi ke UTC; jika local time tidak ada (spring-forward), majukan ke menit valid berikutnya; jika ambigu (fall-back), pilih `fold=0` (occurrence pertama); test dengan `America/New_York`/`Europe/Berlin` dan fixed `now` UTC.
  - Return UTC aware datetime; simpan ISO UTC.
- `run_due_scans`:
  1. Acquire lock global `scheduler:global` di `scheduler_locks` secara atomik (`BEGIN IMMEDIATE`; insert atau update jika expired `expires_at < now`); owner random; TTL 60 menit (diperpanjang sebelum tiap scan due, dilepas finally; single-worker); jika gagal → return `skipped_locked`.
  2. Pastikan `schedule_state` ada untuk profile non-archived (compute next_run jika NULL dan schedule enabled); query profile dengan `next_run_at <= now` (across akun; sorted `next_run_at`, `profile_id`; limit).
  3. Untuk tiap profile (sequential agar hemat rate limit):
     - Re-check profile schedule enabled; panggil `ScanService.start_scan(account_id, profile_ids=[profile_id], trigger="schedule", now=now)`.
     - `DeliveryService.on_scan_finished(account_id, profile_id, run_id, trigger="schedule", now=now)` → buat digest + enqueue outbox channel enabled.
     - Update `schedule_state`: `last_scheduled_at=now`, `last_run_id`, `last_status`, `next_run_at=compute_next_run(schedule, now)`; simpan walau scan failed (status failed) agar tidak loop.
     - Error tak terduga ditangkap per profile → status failed, lanjut profile lain; log error code/server tanpa PII.
  4. Release lock; return ringkasan `{processed:[...], skipped_locked, errors}`.
- Worker loop `SchedulerWorker`: thread daemon `while not stop_event.wait(poll_seconds): service.run_due_scans()`; catch exception log; stop event di lifespan shutdown; tidak multi-worker (DB lock tetap melindungi jika ada proses lain).
- Cross-account: scheduler hanya memproses `account_id` milik profile; UI actions wajib check ownership.

### 6.2 `DeliveryService` (`services/delivery.py`)

```python
@dataclass(frozen=True)
class DigestResult:
    digest_id: str
    run_id: str
    profile_id: str
    enqueued: list[str]   # ['email','webhook']

class DeliveryService:
    def on_scan_finished(self, account_id: str, profile_id: str, run_id: str, *,
                         trigger: Literal["manual","schedule"], now: datetime | None = None) -> DigestResult: ...
    def list_digests(self, account_id: str, profile_id: str, *, page: PageQuery) -> Page[DigestSummary]: ...
    def get_digest(self, account_id: str, profile_id: str, digest_id: str) -> DigestDetail: ...
    def configure_channel(self, account_id: str, kind: str, config: dict, *, enabled: bool) -> None: ...
    def get_channel_status(self, account_id: str, kind: str) -> ChannelStatus: ...   # configured/enabled, tanpa secret
    def process_outbox(self, *, now: datetime | None = None, limit: int = 20) -> OutboxTickResult: ...
    def send_test(self, account_id: str, kind: str) -> None: ...                     # rate-limited, tanpa PII nyata
```

- **Digest in-app:** dibuat untuk setiap scan run (manual atau schedule) yang status `succeeded`/`partial`; konten deterministik dari profile name + run stats/warnings + daftar match (title, company, location, age, flags, link kind ringkas) — **tanpa** contact/email/phone/answer bank/CV/secret; `UNIQUE(profile_id, run_id)` idempotent. Route UI menampilkan paginated.
- **External channels:** hanya di-enqueue saat `trigger == "schedule"` DAN profile `delivery_json` menandai channel enabled DAN channel akun configured+enabled; jika tidak → tidak ada outbox. Untuk `webhook`, profile `webhook_enabled`; untuk `email`, profile `email_enabled`; recipient dari config channel (`to_address`), bukan jawaban form; tidak ada lampiran/CV/answer bank; email subject/body ringkas digest + link local? Link app hanya base URL config bila ada (tanpa token), aman; webhook JSON payload: `{event:"digest.created", digest_id, profile_id, run_id, generated_at, stats, matches:[{title, company, location, age_days, flags, link_kind}]}` — tanpa apply_url? Boleh title/company/flags; tidak ada profil PII/secret; signature HMAC header.
- **Config channel:** validasi; secret disimpan `vault.encrypt_field(account_id, "delivery.channel", f"{account_id}:{kind}", json.dumps(config))`; `get_channel_status` hanya `{configured, enabled, kind, updated_at}` tanpa nilai; UI form password tidak prefill; update password kosong = pertahankan secret lama (untuk email/webhook) atau define form requires all fields; implement safe merge. Webhook URL/secret divalidasi https+public host; email host validasi hostname + port 1..65535 + from/to email valid; blokir IP privat SMTP default (kecuali `RJA_ALLOW_PRIVATE_SMTP=1` dev/test); security hanya `starttls`/`ssl`; timeout 10s; TLS cert verify default (tidak disable). **DNS pinning:** resolve sekali per configure/send, validasi semua IP, koneksi SMTP/SMTP_SSL/webhook dipin ke IP tervalidasi sementara Host/EHLO/SNI/certificate verification tetap hostname asli; test resolver-switch membuktikan tidak ada resolusi kedua.
- **Outbox:**
  - `process_outbox(now, limit)` claim baris `pending` dengan `next_attempt_at <= now` (atomic update status/attempt atau select+update transaction) → decrypt payload → send via transport (`smtplib`/HTTP POST dengan header HMAC) → sukses: `status=sent`, `sent_at=now`; gagal: `attempts += 1`, jika `attempts >= 3` → `failed`, else `pending` dengan backoff `(60s, 300s)[min(attempts-1, 1)]` (max 3 percobaan); `last_error_code` tanpa isi body/secret; idempotency key webhook `X-RJA-Idempotency-Key: {run_id}:{channel_kind}`; tidak retry di call yang sama.
  - `send_test`: hanya jika channel configured; rate limit 1/menit per akun/kind (in-memory/DB); mengirim payload uji tanpa data profil (`{"test": true, "event": "digest.test"}`); error dikembalikan generik, tidak bocor secret.
  - Retry/at-least-once: dokumentasikan email/webhook bisa duplicate bila timeout ambigu; unique constraint mencegah enqueue ganda per run/channel; webhook idempotency key membantu receiver; tidak mengklaim exactly-once.
- **Routes (`web/delivery_routes.py`):**
  - `GET /profiles/{profile_id}/digests` (auth, 404 lintas akun) — list digest paginated (foundation Page); `GET /profiles/{profile_id}/digests/{digest_id}` detail digest (escaped/pre-wrap, tanpa HTML mentah), link ke run/match; audit web guidelines.
  - `GET /settings/delivery` (auth) — form email/webhook per akun (config status, enabled toggle, password fields kosong tidak ditampilkan ulang); `POST /settings/delivery/{kind}` (CSRF) — validasi & simpan via vault; `POST /settings/delivery/{kind}/toggle` (CSRF); `POST /settings/delivery/{kind}/test` (CSRF) — send_test; flash messages `aria-live`; error inline; no secrets in HTML/log.
  - Semua halaman i18n `en`/`id`, responsive, audit `web-design-guidelines`.

### 6.3 Integration dengan ScanService/Profiles

- `ScanService.start_scan` atau pemanggil (route manual / scheduler) wajib memanggil `DeliveryService.on_scan_finished(...)` sesuai trigger. Spec: **scheduler-delivery** memanggil on_scan_finished setelah `start_scan` di `run_due_scans`; route manual scan di `sources-scan` memanggil on_scan_finished dengan `trigger="manual"` (dependency route bisa lewat service wiring app factory; hindari circular import: `DeliveryService` interface dipanggil di app layer/route; `sources-scan` tidak import scheduler-delivery). Kontrak: setelah scan sukses/partial, buat digest in-app (idempotent); enqueue eksternal hanya untuk schedule.
- `schedule_state.next_run_at` UI ditampilkan di Profile Dossier/Scan Strip via `profiles` schedule + `SchedulerService` helper read-only; scheduler menghormati profile archived dan akun disabled (skip, clear `schedule_state.next_run_at`); test disabled-account skip.

---

## 7. Code Style

- Ikuti `SPEC-foundation.md` §6; transport SMTP/HTTP dibungkus adapter injectable (`EmailTransport`, `WebhookTransport`) untuk test; payload/secret tidak pernah di-log; error codes tidak memuat isi email/secret; worker loop tipis memanggil service.
- Contoh clock injection:

```python
result = scheduler.run_due_scans(now=datetime(2026, 12, 20, 7, 0, tzinfo=UTC))
assert result.processed_profile_ids == [profile.id]
```

---

## 8. Testing Strategy

- Schedule math (fixed clock, no network): manual → None; interval batas 15..10080; daily before/after time; weekly tiap weekday; timezone conversion; DST spring-forward/fall-back `America/New_York`/`Europe/Berlin`; invalid timezone/time/weekday/unknown key ditolak.
- Scheduler: `run_due_scans` memproses due profile saja (urut deterministic), skip archived/disabled/manual; lock anti-overlap (dua panggilan bersamaan/berurutan → skipped_locked); scan error → status failed, next_run tetap maju; next_run dihitung ulang; limit; fake ScanService/DeliveryService + real SQLite temp.
- Delivery: digest in-app dibuat idempotent per run, tanpa PII/CV/answer; external enqueue hanya trigger schedule + enabled + channel configured; outbox retry backoff/max 3/failed, claim atomik, tidak double-enqueue; `configure_channel` roundtrip lewat vault (config ciphertext di DB, tidak plaintext di dump/log), password/secret tidak dikembalikan status; webhook HMAC signature benar + header idempotency; validasi URL https/public IP/SSRF/no redirect; email transport parsing recipient/from/TLS, menolak host privat default (override dev test); resolver-switch test untuk SMTP/SSL/webhook memastikan hanya satu resolusi dan koneksi ke IP tervalidasi; `send_test` rate limit; payload tidak memuat secret/PII.
- Routes/UI: digests paginated/isolated 404; settings delivery CSRF/auth; password field tidak pernah dirender nilai; toggle/test; i18n; audit `web-design-guidelines` (form labels/error/focus, confirm destructive, pagination).
- Default tests 0 network; clock/transport fakes; worker thread not started in tests.

---

## 9. Boundaries

- **Always do:** validasi schedule/config ketat; lock atomik; transaksi state+audit; secret lewat vault; digest hanya ringkasan publik tanpa CV/PII/secret; opt-in per channel/profile; retry backoff + error code tanpa PII; audit web guidelines; test offline; i18n; batas ukuran payload; rate limit test/outbox.
- **Ask first:** menambah channel lain (Telegram/SMS/push), mengubah default retry/backoff/TTL lock/poll interval, mengubah schema outbox/digest/schedule, menambah dependency email/HTTP, mengizinkan SMTP privat default, mengubah kapan external delivery dikirim (manual vs schedule).
- **Never do:** mengirim email/lamaran ke employer; mengirim CV/answer bank/secret lewat digest/email/webhook; menyimpan secret plaintext; menonaktifkan verifikasi TLS; bypass DNS/IP guard atau resolve ulang host setelah validasi; mengirim tanpa consent/enabled; log payload/secret/PII; mengklaim exactly-once; auto-submit; commit secret/PII.

---

## 10. Success Criteria

1. Schedule per profile `manual/interval/daily/weekly` tervalidasi + `compute_next_run` timezone/DST benar; UI Profile Dossier/Delivery settings menyimpan pilihan; worker hanya memproses profile due dengan DB lock anti-overlap.
2. `run_due_scans` memanggil ScanService per profile due, membuat digest in-app (idempotent), enqueue email/webhook hanya bila trigger schedule + enabled + configured, dan selalu memajukan `next_run_at` walau gagal.
3. Digest in-app paginated/isolated; tidak memuat PII sensitif/CV/secret; halaman lolos audit web guidelines/i18n.
4. Email/webhook config tersimpan terenkripsi via vault; status tidak membocorkan secret; webhook https/public IP/HMAC/idempotency valid; email TLS/recipient valid; `send_test` rate-limited.
5. Outbox retry/backoff/max attempts/idempotent enqueue bekerja di test fake transport/clock; tidak ada network default; tidak ada pengiriman ke employer/attachment CV.
6. `uv run pytest` dan `uv run ruff check .` lulus; test default offline.

---

## 11. Out of Scope (Deferred)

- Cron/queue eksternal (Celery/Redis/Postgres), multi-worker scheduling, hosted email provider API (SendGrid/SES), SMS/WhatsApp/Telegram native/push notification.
- Attachment CV/cover letter di email digest; email ke employer/recruiter; form submission.
- Inbox email parser/reply tracking; read receipts; per-job instant notification (V1 digest per scan).
- Timezone UI picker kompleks; cukup input/select timezone valid dari `zoneinfo`.
- Template email HTML kaya; V1 plain-text digest + HTML sederhana escaped.

---

## 12. Open Questions

- **Tidak ada pertanyaan blocking.** Asumsi: email digest dikirim ke alamat yang dikonfigurasi user di channel email (`to_address`) dan bukan otomatis alamat login; external delivery hanya untuk scan terjadwal (manual scan hanya membuat digest in-app) agar tidak mengirim email tak terduga; webhook generik bisa dipakai untuk integrasi lain (termasuk relay Telegram) di luar scope V1; idempotensi outbox per `(profile, run, kind)` dan retry max 3.
