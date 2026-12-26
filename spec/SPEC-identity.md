# Spec: identity — Web App v1 (multi-account auth & isolation)

**Module id:** `identity` (capability map: `spec/capability-map.md`)
**Status:** Implemented — Web App v1, verified 2026-12-24. Code and tests are authoritative; see delta specs `SPEC-ui-flow-clarity.md`, `SPEC-ui-polish.md`, `SPEC-followup-hardening.md` for post-v1 changes.
**Version:** Web App v1 (Phase 2/3)
**Depends on:** `foundation` (`spec/SPEC-foundation.md`)

---

## 1. Objective

Menyediakan multi-akun yang aman untuk web app: first-run owner setup, login/logout, session server-side, CSRF/Origin/Host protection, manajemen akun/invite/role, ganti password, preferensi locale, rate limit login, audit event keamanan, dan kontrak isolasi data berbasis `account_id` yang wajib dipakai semua modul data.

**User stories:**
- Owner pertama kali membuka app → membuat akun owner (hanya sekali).
- Owner membuat undangan untuk member (email + role) dan member menyelesaikan setup password lewat link sekali pakai.
- Setiap akun login, logout, mengganti bahasa (`id`/`en`), mengganti password; semua akses data dibatasi ke `account_id` milik sesi.
- Akses ke profile/data akun lain selalu 404 (tidak membocorkan keberadaan); role member tidak bisa mengelola akun/invite.
- Percobaan login berulang dibatasi/di-backoff; password disimpan Argon2id; cookie sesi aman.

**Non-goal:** OAuth/SSO, email verification/reset via SMTP (hosted Phase 5), multi-instance session store, fitur profil/scan/LLM.

---

## 2. Tech Stack

- FastAPI/Starlette + Jinja2 templates dari `foundation`.
- `argon2-cffi` untuk hashing password Argon2id; stdlib `secrets`, `hashlib`, `hmac` untuk token/CSRF/rate limit key.
- SQLite via `storage/db.py`; migration `storage/migrations/002_identity.sql`.
- Session server-side (bukan JWT), cookie `rja_session`; pre-auth cookie `rja_preauth` untuk form login/setup/invite.

---

## 3. Commands

```bash
uv sync --locked
uv run pytest tests/web/test_foundation_auth.py tests/web/test_web_flow.py tests/web/test_ui_polish.py -q
uv run ruff check .
uv run remote-jobs-agent web --host 127.0.0.1 --port 8765 --data-dir data/
```

---

## 4. Project Structure

```text
src/remote_jobs_agent/
  auth/
    __init__.py
    passwords.py          # hash_password, verify_password, password policy
    sessions.py           # session create/lookup/touch/revoke, cookie helpers
    throttles.py          # login failure throttle (DB-backed, fake clock injectable)
  services/
    accounts.py           # AccountService: setup_owner, invite_member, accept_invite,
                          # authenticate, change_password, list/disable accounts, roles
  web/
    auth_routes.py        # /locale/{locale}, /setup, /login, /logout, /invite/{token}, /account/*, /accounts/*
    templates/auth/
      setup.html, login.html, invite.html, account.html, accounts.html
  storage/migrations/002_identity.sql
tests/
  web/test_foundation_auth.py, test_web_flow.py, test_ui_polish.py
```

---

## 5. Data Schema (`002_identity.sql`)

- `accounts`:
  - `id TEXT PRIMARY KEY` (UUID4 string)
  - `email TEXT NOT NULL UNIQUE COLLATE NOCASE`
  - `display_name TEXT NOT NULL` (1–80 chars)
  - `password_hash TEXT NOT NULL` (Argon2id encoded string)
  - `role TEXT NOT NULL CHECK (role IN ('owner','member'))`
  - `locale TEXT NOT NULL DEFAULT 'en' CHECK (locale IN ('en','id'))`
  - `terms_consent_version TEXT NOT NULL`, `terms_consent_at TEXT NOT NULL`
  - `disabled_at TEXT NULL`
  - `created_at TEXT NOT NULL`, `updated_at TEXT NOT NULL`
- `sessions`: `id TEXT PK`, `account_id TEXT NOT NULL REFERENCES accounts(id) ON DELETE CASCADE`, `token_hash TEXT NOT NULL UNIQUE`, `csrf_token TEXT NOT NULL`, `created_at`, `last_seen_at`, `expires_at`, `revoked_at NULL`; index `(account_id)`, `(expires_at)`.
- `pre_auth_sessions`: `id TEXT PK`, `token_hash TEXT UNIQUE`, `csrf_token TEXT`, `created_at`, `expires_at`; untuk form pra-login (setup/login/invite) agar CSRF tetap synchronizer token tanpa cookie unsigned.
- `account_invites`: `id TEXT PK`, `email TEXT NOT NULL COLLATE NOCASE`, `role TEXT NOT NULL CHECK ('member','owner')`, `token_hash TEXT NOT NULL UNIQUE`, `created_by TEXT NOT NULL REFERENCES accounts(id) ON DELETE CASCADE`, `expires_at`, `used_at NULL`, `created_at`.
- `auth_throttles`: `key_hash TEXT PRIMARY KEY`, `email_hash TEXT NOT NULL`, `failures INTEGER NOT NULL`, `window_started_at`, `locked_until NULL`; `email_hash = SHA-256(email.lower())`, `key_hash = SHA-256(email_hash + '|' + SHA-256(client_host))` (tidak menyimpan email/IP mentah); index `(email_hash)` untuk cleanup akun.
- `security_events`: `id TEXT PK`, `account_id TEXT NULL REFERENCES accounts(id) ON DELETE SET NULL`, `event_type TEXT NOT NULL`, `metadata_json TEXT NOT NULL DEFAULT '{}'`, `created_at`; metadata tanpa PII/secret; retention oleh `privacy-data` (default 90 hari).

---

## 6. Interface Contracts

### 6.1 Password & policy (`auth/passwords.py`)

```python
def hash_password(password: str) -> str: ...       # Argon2id, parameter default aman
def verify_password(password: str, encoded_hash: str) -> bool: ...  # constant-time verify
def validate_password_policy(password: str) -> None: ...           # raise ValidationError
```

- Panjang password minimal **12 karakter**, maksimal 256; tolak kosong/whitespace-only; tidak ada aturan komposisi kaku yang mengganggu passphrase; pesan error i18n.
- Hash hanya lewat Argon2id; password plaintext tidak pernah disimpan/log/return; test memastikan hash tidak mengandung plaintext dan verify benar/salah.

### 6.2 Session & CSRF (`auth/sessions.py`, `web/auth_routes.py`)

- Cookie `rja_session`: nilai token acak 32 bytes `secrets.token_urlsafe(32)`; DB menyimpan `SHA-256(token)`; atribut `HttpOnly`, `SameSite=Lax`, `Path=/`, `Secure` bila `settings.cookie_secure`, request HTTPS, atau peer tepercaya di `RJA_TRUSTED_PROXIES` mengirim `X-Forwarded-Proto: https`; `Max-Age` sesuai expiry absolut. Nama cookie tetap `rja_session`/`rja_preauth` (bukan `__Host-`) karena deployment private-network/Tailscale HTTP memakai `RJA_COOKIE_SECURE=false`; atribut/nama ditinjau ulang jika HTTPS diwajibkan.
- Expiry: idle **12 jam** (update `last_seen_at` maksimal tiap 5 menit), absolut **7 hari**; sesi expired/revoked/di-disable → hapus cookie + redirect login.
- `PreAuth` cookie `rja_preauth` untuk GET login/setup/invite: token acak disimpan hash di `pre_auth_sessions`, expiry 30 menit; form mengirim hidden `csrf_token`; POST memvalidasi cookie + hidden token + `Origin`/`Host`; setelah login sukses pre-auth dihapus dan session baru dibuat (session fixation dicegah; selalu rotasi ID).
- Semua request state-changing (POST/PUT/PATCH/DELETE) wajib lolos `validate_csrf(request)`:
  - Untuk sesi login: bandingkan hidden `csrf_token` atau header `X-CSRF-Token` dengan `sessions.csrf_token` (constant-time).
  - Untuk form pra-auth: cocokkan pre-auth session.
  - Gagal → 403 JSON/HTML error.
- Semua POST memeriksa `Origin` (bila ada) cocok dengan host app; bila `Origin` tidak ada, `Referer` fallback; `Sec-Fetch-Site` harus `same-origin`/`none` bila header ada; `Origin: null`/`Referer` beda host/cross-site ditolak; request tanpa metadata browser tetap wajib token synchronizer. `TrustedHostMiddleware` dari foundation; hanya peer di `RJA_TRUSTED_PROXIES` (IP/CIDR) yang boleh memengaruhi HTTPS cookie/HSTS via `X-Forwarded-Proto`.
- Dependency FastAPI `get_current_account(request) -> Account` (401/redirect login bila tidak ada sesi) dan `require_owner(...)` (403 bila bukan owner).

### 6.3 `AccountService` (`services/accounts.py`)

```python
class AccountService:
    def has_any_account(self) -> bool: ...
    def setup_owner(self, *, email: str, display_name: str, password: str, consent_accepted: bool = False) -> Account: ...
    def authenticate(self, *, email: str, password: str, client_host: str | None, now: datetime | None = None) -> Account: ...
    def create_invite(self, *, actor: Account, email: str, role: str = "member", now: datetime | None = None) -> InviteCreated: ...
    def accept_invite(self, *, token: str, display_name: str, password: str, consent_accepted: bool = False, now: datetime | None = None) -> Account: ...
    def change_password(self, *, actor: Account, current_password: str, new_password: str) -> None: ...
    def set_locale(self, *, actor: Account, locale: str) -> None: ...
    def list_accounts(self, *, actor: Account) -> list[AccountSummary]: ...  # owner only, tanpa hash/PII sensitif
    def disable_account(self, *, actor: Account, account_id: str) -> None: ...  # owner only; revoke sessions
```

- `setup_owner`: hanya bisa dipanggil bila belum ada akun; role `owner`; ukuran/format email sederhana yang wajar; password policy; consent checkbox wajib (version `CONSENT_VERSION = "2026-12-19"`) disimpan di `accounts.terms_consent_version`/`terms_consent_at` + audit event; `privacy-data` membaca/mengekspor nilai ini dan mengelola detail consent lainnya.
- `authenticate`: throttle check first (locked until now → 429 generic with Retry-After); verify email/password; unknown/disabled email menjalankan dummy Argon2 verify untuk menyamakan timing; on failure increment; on success clear failures, create session via `sessions.py`; audit `login_succeeded`/`login_failed`; return generic error. Re-auth export/delete/password-change memakai action throttle DB-backed (5 gagal/15 menit, lock 15 menit, `Retry-After`, localized error).
- Throttle: max **5 failed attempts per (email+client_host_hash) per 15 menit**; lock **15 menit**; reset on success; tests with injected `now`.
- `create_invite`: owner only; generate random token 32 bytes; store hash; expiry 7 hari; return invite URL/token **sekali** (UI menampilkan link; tidak ada email sender di V1); invite email unik (tidak boleh akun existing/invite pending duplikat → 409).
- `accept_invite`: valid token belum dipakai/expired; email dari invite; buat akun role dari invite; password policy; consent checkbox wajib; mark invite `used_at`; token single-use; audit.
- `change_password`: verify current; new password policy; hash baru; revoke semua sesi lain (atau semua lalu buat sesi baru) — spec: revoke semua sesi lalu buat sesi baru untuk aktor; audit.
- `disable_account`: owner only; tidak bisa disable diri sendiri/owner terakhir (409); set `disabled_at`; revoke semua sesi; akun nonaktif tidak bisa login; data tetap ada sampai dihapus oleh privacy.
- `list_accounts`: owner only; mengembalikan id/email/display_name/role/locale/disabled_at/created_at; **tidak** mengembalikan password_hash/token/content profile akun lain. Owner tidak boleh melihat data profile/draft akun lain (isolasi data tetap; admin hanya manajemen akun).
- Semua method publik menerima `actor`/`account_id`; repository mengikat query ke `account_id`.

### 6.4 Routes (`web/auth_routes.py`)

- `GET /setup` + `POST /setup`: buat owner bila belum ada akun; jika sudah ada redirect `/login`; form email/display_name/password/confirm + checkbox consent; CSRF pre-auth; sukses → session login → redirect `/` (Home dashboard).
- `GET /login` + `POST /login`: form email/password + CSRF pre-auth; sukses rotasi sesi → redirect `/`; gagal redirect/render error generik; 429 saat locked.
- `POST /logout`: butuh sesi + CSRF; revoke sesi; hapus cookie; redirect `/login`.
- `GET /invite/{token}` + `POST /invite/{token}`: validasi token (invalid/expired/used → 404/410 page); form display_name/password/confirm + consent; sukses buat akun + session → `/`.
- `GET /account` + `POST /account/profile` (display_name/locale), `POST /account/password`: butuh sesi + CSRF; form i18n; sukses flash `aria-live`; error inline.
- `GET /accounts` (owner only): daftar akun + form buat invite (`POST /accounts/invites`), tombol disable (`POST /accounts/{id}/disable`, CSRF); menampilkan URL invite sekali setelah dibuat.
- Semua route mengembalikan HTML Jinja; request JSON memakai format error foundation; cookie/session behavior sesuai §6.2. Catatan implementasi: CSRF pre-auth/session ada di `auth_routes.py` (`_validate_preauth`/`validate_session_csrf`), bukan file `csrf.py` terpisah; error field tertaut memakai `web/form_errors.py` + `partials/error_summary.html`.

### 6.5 Isolation contract (wajib untuk semua modul)

- Semua tabel modul data menyimpan `account_id TEXT NOT NULL REFERENCES accounts(id) ON DELETE CASCADE` dan index; semua query publik repository menerima `account_id` dari sesi (bukan dari payload user).
- `get_profile(account_id, profile_id)`, `get_job_state(...)`, `get_draft(...)`, `get_run(...)`, `get_tracker_events(...)` mengembalikan 404/None bila resource milik akun lain (bukan 403).
- Test isolasi (`tests/web/test_foundation_auth.py`, `tests/web/test_web_flow.py`) membuat 2 akun + profile masing-masing, memastikan route/profile/draft/tracker/export/scan menolak akses lintas akun dengan 404 dan tidak membocorkan data di HTML/JSON.
- Owner tidak otomatis bisa membaca data profile akun member; tidak ada impersonation di V1.

---

## 7. Code Style

- Ikuti `SPEC-foundation.md` §6; route tipis, logika di `AccountService`; error validation terstruktur; jangan pernah log password/token/cookie/email mentah di level debug; audit metadata tanpa PII.
- Contoh pemakaian dependency:

```python
@router.get("/account")
def account_page(request: Request, account: Account = Depends(get_current_account)):
    locale = resolve_locale(request, account.locale)
    return templates.TemplateResponse(request, "auth/account.html", {"account": account, "locale": locale})
```

---

## 8. Testing Strategy

- Unit: password policy/hash/verify (plaintext tidak muncul di hash), session token hash/lookup/expiry/revoke, CSRF pre-auth + session validation, throttle window/lock/reset dengan fake clock.
- Integration (`TestClient`, temp SQLite):
  - first-run `/setup` sukses sekali; `/setup` kedua redirect login.
  - login benar/salah; cookie flags `HttpOnly`/`SameSite`/`Secure` saat config/trusted proxy; forwarded proto dari peer tidak tepercaya diabaikan; session expiry idle/absolut; logout/password-change/disabled revoke; login fixation rotation; cross-account route matrix 404; CSRF Referer/Sec-Fetch-Site/null ditolak.
  - CSRF missing/salah ditolak 403 untuk semua POST; Origin salah ditolak. Pengecualian GET non-sensitif yang terdokumentasi: `/locale/{locale}` (preferensi bahasa) dan penandaan match sudah dilihat saat membuka inbox/job detail; aksi state penting lain tetap POST+CSRF.
  - invite: owner hanya; token sekali pakai; expired/used ditolak; password policy; consent checkbox wajib.
  - role: member tidak bisa akses `/accounts` atau disable akun (403); owner bisa disable member; owner tidak bisa disable diri sendiri/owner terakhir; owner tidak bisa melihat data profile member.
  - lockout 5 gagal → 429/423 dengan Retry-After, fake clock unlock.
  - isolation lintas akun 404 di route profile/scan/inbox/draft/tracker/export.
- Audit `web-design-guidelines` untuk form login/setup/akun: label, autocomplete, error inline/fokus, CSRF hidden field, keyboard, i18n `en`/`id`.
- Semua test offline; tidak ada network.

---

## 9. Boundaries

- **Always do:** hash password Argon2id; simpan hanya hash token sesi; rotasi sesi saat login; CSRF di semua aksi state-changing; validasi Origin/Host; rate limit login; cek `account_id` di setiap query; audit security event tanpa PII; test isolasi lintas akun; i18n kedua locale; jalankan test/ruff.
- **Ask first:** menambah OAuth/SSO/email reset/undangan via email; mengubah masa sesi/kebijakan password/role model; menambah kolom/tabel auth di luar spec; mengubah alur setup owner; menambah dependency auth baru.
- **Never do:** menyimpan password plaintext atau token sesi mentah; cookie tanpa HttpOnly/SameSite; membiarkan owner membaca data profile akun lain; impersonation; membuka pendaftaran publik default; log kredensial/cookie/PII; commit PII/secret; endpoint submit/apply.

---

## 10. Success Criteria

1. First-run setup owner membuat akun Argon2id; setup kedua ditolak; login/logout bekerja dengan cookie aman (`HttpOnly`, `SameSite`, `Secure` saat HTTPS) dan session expiry sesuai.
2. Semua POST menolak request tanpa CSRF valid atau Origin salah (403); form login/setup/invite memakai pre-auth CSRF synchronizer.
3. Invite owner-only, single-use, expiry 7 hari; member tidak bisa akses halaman admin (403); owner tidak bisa disable owner terakhir/diri sendiri.
4. Login throttle: 5 gagal dalam 15 menit → locked 15 menit (fake clock test), reset setelah sukses; pesan error seragam.
5. Test isolasi lintas akun lulus untuk seluruh route data (404 tanpa bocor); owner tidak bisa membaca profile member.
6. Password plaintext/token mentah tidak pernah tersimpan di DB/log/test artifact; hash Argon2id terverifikasi.
7. Halaman auth/akun lolos audit `web-design-guidelines` high-signal; i18n `en`/`id` lengkap.
8. `uv run pytest` dan `uv run ruff check .` lulus.

---

## 11. Out of Scope (Deferred)

- OAuth/SSO/LDAP, email verification, email password reset, MFA/WebAuthn (kandidat Phase 5; MFA bisa ditambah nanti).
- Public signup/self-registration; hosted multi-tenant scaling/rate limit terdistribusi.
- Manajemen profile/data oleh owner untuk akun member (impersonation) — dilarang; dukungan admin terbatas pada akun/disable/invite.
- Session store Redis/eksternal.

---

## 12. Open Questions

- **Tidak ada pertanyaan blocking.** Asumsi: V1 memakai invite-link yang dibagikan owner secara manual (tanpa pengirim email) sampai delivery email Phase 4/5; owner account pertama adalah admin lokal; consent versi awal `2026-12-19` ditampilkan di form setup/invite dan detailnya di modul `privacy-data`.
