# Spec: vault — Web App v1 (enkripsi at-rest & secret store lokal)

**Module id:** `vault` (capability map: `spec/capability-map.md`)
**Status:** Implemented — Web App v1, verified 2026-12-24. Code and tests are authoritative; see delta specs `SPEC-ui-flow-clarity.md`, `SPEC-ui-polish.md`, `SPEC-followup-hardening.md` for post-v1 changes.
**Version:** Web App v1 (Phase 2)
**Depends on:** `foundation` (`spec/SPEC-foundation.md`)

---

## 1. Objective

Menyediakan satu lapisan aman untuk enkripsi data sensitif at-rest dan penyimpanan secret lokal (API key OpenCode Go, kredensial SMTP/webhook, file CV) sehingga modul lain tidak menulis kriptografi/secret store sendiri. Password akun **tidak** ditangani di sini (tetap Argon2id di `identity`).

**Prinsip:** authenticated encryption (AES-256-GCM), kunci master 32 byte dari env/key file 0600, per-account data key yang di-wrap, AAD mengikat `account_id`+`purpose`+`record_id`, tidak ada plaintext secret di DB/log/export, error tidak membocorkan detail kriptografis.

**Non-goal:** HSM/KMS cloud, hardware key/WebAuthn, backup otomatis, streaming file sangat besar, manajemen password akun (identity), token sesi (identity).

---

## 2. Tech Stack

- `cryptography` (AESGCM) + stdlib `secrets`, `base64`, `os`, `pathlib`, `json`.
- SQLite via `storage/db.py`; migration `storage/migrations/003_vault.sql`.
- Tidak ada dependency kripto lain.

---

## 3. Commands

```bash
uv sync --locked
uv run pytest tests/test_vault.py tests/web/test_web_flow.py -q
uv run ruff check .
env RJA_DATA_KEY="$(python -c 'import base64,secrets;print(base64.b64encode(secrets.token_bytes(32)).decode())')" \
  uv run remote-jobs-agent web --host 127.0.0.1 --port 8765 --data-dir data/
```

- Untuk dev/local default, jika `RJA_DATA_KEY` tidak ada, key file `data/.master.key` dibuat otomatis (mode `0600`, isi base64 32 byte).
- CLI `remote-jobs-agent rotate-master-key --data-dir <dir> --new-key-file <file>` tersedia untuk file key source: re-wrap account keys, update `.master.key` atomik (0600), verifikasi key check; mode `RJA_DATA_KEY` env ditolak otomatis (rotasi env manual) agar tidak lockout.

---

## 4. Project Structure

```text
src/remote_jobs_agent/
  vault/
    __init__.py
    crypto.py          # AES-GCM primitive, key parsing/validation, AAD builder
    keys.py            # master key resolution/file permissions, account key wrap/unwrap, rotation
    secrets.py         # account_secrets CRUD (ciphertext only), masked metadata
    service.py         # VaultService public facade
  storage/migrations/003_vault.sql
tests/
  test_vault.py
  test_vault_keys.py
```

---

## 5. Data Schema (`003_vault.sql`)

- `account_keys`:
  - `account_id TEXT PRIMARY KEY` (tanpa FK ke `accounts` agar modul `identity`/`vault` tetap bisa dikerjakan paralel; cleanup eksplisit oleh `privacy-data`/`VaultService.delete_account_data`)
  - `wrapped_key TEXT NOT NULL` — base64(nonce 12 byte + AES-GCM ciphertext data key 32 byte)
  - `created_at TEXT NOT NULL`, `updated_at TEXT NOT NULL`
- `account_secrets`:
  - `account_id TEXT NOT NULL`
  - `name TEXT NOT NULL` (pola `^[a-z][a-z0-9_.-]{0,63}$`, contoh `llm.opencode_go_api_key`, `smtp.password`, `webhook.endpoint_secret`)
  - `value_ciphertext TEXT NOT NULL` — format `v1:<base64(nonce||ciphertext)>`
  - `updated_at TEXT NOT NULL`
  - `PRIMARY KEY (account_id, name)`
- `vault_meta`:
  - `key TEXT PRIMARY KEY`, `value TEXT NOT NULL`; menyimpan `key_check` (ciphertext dari known plaintext `rja-vault-check-v1` dengan AAD `vault:key_check:v1`) untuk mendeteksi master key salah saat startup/pertama dipakai.

Semua nilai secret/ciphertext tidak pernah masuk log, error message, HTML, JSON response non-internal, atau export data.

---

## 6. Interface Contracts

### 6.1 Key management (`vault/keys.py`)

- Master key resolution order:
  1. Env `RJA_DATA_KEY` (base64 string yang decode ke tepat 32 byte) — error `VaultConfigError` bila format salah.
  2. File `<data_dir>/.master.key` (base64 32 byte); jika belum ada, buat atomik (`os.open` `O_CREAT|O_EXCL` 0600) dengan `secrets.token_bytes(32)`; jika sudah ada, validasi panjang; **tolak** file dengan permission group/world-readable (`mode & 0o077 != 0`) dengan pesan perbaikan (`chmod 600`).
- Per-account key: 32 byte acak dibuat saat pertama dibutuhkan; di-wrap dengan master key: `nonce = secrets.token_bytes(12)`, `AESGCM(master_key).encrypt(nonce, data_key, aad=f"vault:account_key:v1:{account_id}")`, simpan base64.
- `VaultService.ensure_account_key(account_id)` idempotent (unique constraint atomik; dua request paralel aman).
- `rotate_master_key(new_master_key: bytes) -> int`: validasi 32 byte; dalam satu transaksi DB (`BEGIN IMMEDIATE`) unwrap semua `account_keys` dengan master key lama lalu wrap dengan master key baru; update `key_check`; return jumlah akun; test memastikan data tetap bisa didekripsi setelah rotasi. Backup key lama didokumentasikan; kehilangan master key = data sensitif tidak bisa dipulihkan.
- Key file tidak pernah di-commit; `.gitignore` sudah memblokir `data/`.

### 6.2 Field/file encryption (`vault/crypto.py`, `service.py`)

```python
class VaultService:
    def __init__(self, db: Database, data_dir: Path, master_key: bytes | None = None): ...

    def encrypt_field(self, account_id: str, purpose: str, record_id: str, plaintext: str) -> str: ...
    def decrypt_field(self, account_id: str, purpose: str, record_id: str, token: str) -> str: ...
    def seal_bytes(self, account_id: str, purpose: str, record_id: str, data: bytes) -> bytes: ...
    def open_bytes(self, account_id: str, purpose: str, record_id: str, data: bytes) -> bytes: ...

    def set_secret(self, account_id: str, name: str, value: str) -> None: ...
    def get_secret(self, account_id: str, name: str, *, env_var: str | None = None) -> str | None: ...
    def has_secret(self, account_id: str, name: str) -> bool: ...
    def list_secret_names(self, account_id: str) -> list[str]: ...   # hanya nama, tanpa nilai
    def delete_secret(self, account_id: str, name: str) -> None: ...
    def delete_account_data(self, account_id: str) -> None: ...     # hapus keys + secrets akun
```

- `purpose` yang diizinkan (konstanta) antara lain: `profile.sensitive`, `draft.content`, `llm_cache`, `delivery.channel`, `secret` (dipakai internal). Caller tidak boleh memakai purpose kosong/aneh; validasi `^[a-z][a-z0-9_.-]{0,63}$`.
- `record_id` string stabil (mis. UUID profile/job/draft/name); AAD field: `v1|{account_id}|{purpose}|{record_id}`; AAD file: `v1|file|{account_id}|{purpose}|{record_id}`.
- Format field token: `v1:<base64(nonce(12) + ciphertext)>`; format file: magic `b"RJA1"` + nonce(12) + ciphertext (plaintext maks 10 MiB, error jelas bila melebihi).
- Dekripsi dengan akun/purpose/record salah atau ciphertext diubah → `VaultDecryptError` dengan pesan generik (`"vault data cannot be decrypted"`), tidak menyertakan ciphertext/key/plaintext; dipetakan route menjadi error 500/400 sesuai konteks tanpa detail internal.
- `get_secret`: cek `account_secrets` (decrypt); bila tidak ada dan `env_var` diberikan dan env tersebut ada/non-empty, kembalikan nilai env (tanpa menulis DB); nilai plaintext hanya di memori; jangan pernah masuk log/exception/template. `list_secret_names` tidak pernah mengembalikan nilai; UI hanya `configured: true/false`.
- `set_secret` untuk update/upsert (`INSERT ... ON CONFLICT DO UPDATE`), value disimpan terenkripsi dengan per-account key; AAD `v1|{account_id}|secret|{name}`.
- `delete_account_data`: hapus `account_secrets` akun dan `account_keys` akun; idempotent; file CV terenkripsi dihapus oleh `privacy-data`/`profiles` (bukan vault karena vault tidak tahu path file); test memastikan secret/key tidak bisa didekripsi lagi.

### 6.3 Error classes

- `VaultError(Exception)` dasar; `VaultConfigError` (key/env/file permission salah); `VaultDecryptError` (gagal autentikasi/dekripsi); `VaultSecretError` (nama secret invalid).
- Semua error message tidak memuat secret, key, ciphertext, plaintext; log hanya `account_id`/`name`/error type (tanpa value).

---

## 7. Code Style

- Ikuti `SPEC-foundation.md` §6; kriptografi hanya di `vault/crypto.py`/`keys.py`; modul lain tidak memanggil `cryptography` langsung.
- Contoh pemakaian:

```python
vault = VaultService(db=db, data_dir=settings.data_dir)
token = vault.encrypt_field(account_id, "profile.sensitive", profile_id, json.dumps(data))
# ... DB simpan token ...
data = json.loads(vault.decrypt_field(account_id, "profile.sensitive", profile_id, token))
```

- Tidak ada key/secret di repr dataclass atau exception string; gunakan helper redaksi.

---

## 8. Testing Strategy

- Unit crypto: roundtrip field/bytes/json; nonce berbeda tiap enkripsi; tamper 1 byte gagal; wrong account/purpose/record gagal; plaintext kosong/unicode; file >10 MiB ditolak; format token invalid ditolak.
- Key management: parse base64 salah/panjang salah; env vs file priority; auto-create key file mode 0600; file permission 0644 ditolak; `rotate_master_key` menukar semua kunci dan data tetap terbaca; key_check mendeteksi master key salah.
- Secret store: set/get/has/list_names/delete; upsert; env fallback; nilai secret tidak muncul di DB dump/representasi error/log/capture; `list_secret_names` tidak membocorkan nilai; `delete_account_data` idempoten.
- Isolasi: secret akun A tidak bisa dibaca dari akun B; ciphertext akun A tidak bisa didekripsi dengan konteks akun B.
- Semua test offline; master key test dibuat fixed base64, tidak pernah memakai key produksi/real secret.

---

## 9. Boundaries

- **Always do:** gunakan AES-256-GCM; AAD mengikat account+purpose+record; validasi panjang key/nama secret; key file 0600; test tamper/wrong context; hapus key/secret saat akun dihapus; redaksi error/log.
- **Ask first:** mengubah algoritma/format ciphertext/AAD/key derivation; mengubah sumber master key (mis. menambah keyring/KMS); menambah tabel/kolom vault; mengubah batas ukuran file; mengubah kebijakan permission key.
- **Never do:** menulis kriptografi sendiri/ECB/static nonce; menyimpan secret/plaintext di DB/log/export/git/chat; menaruh master key di repo/DB; mengembalikan secret value ke UI/API setelah disimpan; memakai key produksi di test; melemahkan permission check tanpa alasan eksplisit.

---

## 10. Success Criteria

1. Field & file encryption roundtrip dengan AES-GCM; tamper/akun/purpose/record salah selalu gagal dengan `VaultDecryptError` generik.
2. Per-account key dibuat sekali, di-wrap master key; `rotate_master_key` berhasil dan semua data lama tetap terbaca; `key_check` mendeteksi key salah.
3. Master key dari `RJA_DATA_KEY` atau file 0600; file permission longgar ditolak; auto-create bekerja dengan mode 0600.
4. `account_secrets` menyimpan ciphertext; `get_secret`/`has_secret`/`list_secret_names` berfungsi; tidak ada nilai secret di log/error/DB dump/export; env fallback bekerja.
5. `delete_account_data` menghapus keys+secrets akun; isolasi lintas akun terbukti di test.
6. `uv run pytest tests/test_vault.py tests/web/test_web_flow.py -q` dan `uv run ruff check .` lulus; tidak ada test yang memakai key/secret nyata.

---

## 11. Out of Scope (Deferred)

- OS keyring/KMS/HSM integration (bisa ditambah sebagai adapter key source di Phase 5).
- Enkripsi database SQLite penuh (SQLCipher) — field/file-level encryption dipilih agar query non-sensitif tetap sederhana.
- Manajemen backup/restore otomatis dan rotasi terjadwal.
- Streaming enkripsi file besar (>10 MiB) / parsing PDF/DOCX.
- Hashing password/session token (tetap di `identity`).

---

## 12. Open Questions

- **Tidak ada pertanyaan blocking.** Asumsi: V1 memakai file key 0600/env; jika nanti ingin OS keyring (Secret Service/Keychain), ditambahkan sebagai adapter `MasterKeySource` tanpa mengubah format ciphertext/AAD; batas file 10 MiB cukup untuk CV PDF/DOCX.
