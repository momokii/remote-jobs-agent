# Spec: profiles — Web App v1 (Account → banyak Profile, criteria v2, data terenkripsi)

**Module id:** `profiles` (capability map: `spec/capability-map.md`)
**Status:** Implemented — Web App v1, verified 2026-12-24. Code and tests are authoritative; see delta specs `SPEC-ui-flow-clarity.md`, `SPEC-ui-polish.md`, `SPEC-followup-hardening.md` for post-v1 changes.
**Version:** Web App v1 (Phase 2/3)
**Depends on:** `foundation`, `identity`, `vault`

---

## 1. Objective

Menyediakan pengelolaan **banyak Profile per akun**. Setiap Profile menyimpan identitas/data lamaran yang diisi user (terenkripsi), criteria v1/v2 tervalidasi, CV/resume lokal terenkripsi, preferensi LLM/consent, serta konfigurasi sumber/jadwal/delivery (non-secret) yang dipakai modul scan/scheduler. Tidak ada jawaban yang dikarang; field kosong tetap kosong dan ditandai missing saat draft.

**User stories:**
- Akun A membuat Profile "Backend Go ID" dan Profile "Platform Engineer"; akun B tidak bisa melihat/mengubahnya.
- User mengisi data profil/answer bank sedikit demi sedikit; data tersimpan terenkripsi; UI tahu field mana yang missing.
- User import/export `criteria.json` v1 atau v2; unknown key ditolak dengan error jelas; criteria v2 menambah filter salary/employment/exclusions.
- User upload CV (PDF/DOCX/TXT, ≤5 MiB); file disimpan terenkripsi; bisa diganti/dihapus.
- User mengatur LLM opt-in/budget, schedule, delivery prefs per profile; default LLM off sampai consent.
- Demo/test memakai seed sintetis eksplisit (`--demo`), bukan data nyata.

**Non-goal:** scan/fetch (sources-scan), eksekusi jadwal/delivery (scheduler-delivery), generate draft (review-tracker), UI auth (identity), enkripsi primitive (vault), parsing isi CV.

---

## 2. Tech Stack

- FastAPI/Jinja2 + minimal JS + `foundation`; SQLite via `storage/db.py`; `vault` untuk enkripsi field/file; `criteria.py` diperluas untuk v2 + ISO 3166-1/4217 ketat; `python-multipart` untuk upload form.
- Migration `storage/migrations/004_profiles.sql`.
- Tidak ada parsing PDF/DOCX/LLM di modul ini.

---

## 3. Commands

```bash
uv sync --locked
uv run pytest tests/test_profiles.py tests/test_criteria_v2.py tests/web/test_ui_polish.py tests/web/test_web_flow.py -q
uv run ruff check .
uv run remote-jobs-agent web --host 127.0.0.1 --port 8765 --data-dir data/ --demo
```

---

## 4. Project Structure

```text
src/remote_jobs_agent/
  criteria.py                 # extended: v1+v2 parser/validator, normalized Criteria v2
  models.py                   # Criteria fields baru; Profile/Resume DTOs (domain)
  services/
    profiles.py               # ProfileService, schedule/delivery config validation, seed_demo
  web/
    profile_routes.py         # /profiles, /profiles/new, /profiles/{id}/* actions
    templates/profiles/
      list.html, new.html, dossier.html (sections inline)
  storage/migrations/004_profiles.sql
examples/
  candidate_profile.example.json  # synthetic preview-draft profile
  criteria.example.json           # v1 example
tests/
  test_criteria_v2.py
  test_profiles.py
  web/test_ui_polish.py, web/test_web_flow.py
```

---

> **Post-v1 delta:** strict ISO country/currency validation, 10-region/5-source
> checkbox groups, check-answers preference summary, localized placeholders, and
> server-side typed `DELETE` profile confirmation are implemented in
> `SPEC-followup-hardening.md` / `SPEC-ui-polish.md` and tested in
> `tests/web/test_ui_polish.py`.

## 5. Data Schema (`004_profiles.sql`)

- `profiles`:
  - `id TEXT PRIMARY KEY` (UUID4)
  - `account_id TEXT NOT NULL REFERENCES accounts(id) ON DELETE CASCADE`
  - `name TEXT NOT NULL` (1–80 chars)
  - `slug TEXT NOT NULL` (lowercase `[a-z0-9-]{1,64}`; unik per akun)
  - `criteria_json TEXT NOT NULL` (canonical criteria v1/v2; bukan PII; untuk export)
  - `profile_data_ciphertext TEXT NULL` (vault `purpose="profile.sensitive"`, `record_id=profile.id`)
  - `llm_settings_json TEXT NOT NULL DEFAULT '{"enabled":false,"allow_profile_data":false,"ranking_enabled":false}'`
  - `schedule_json TEXT NOT NULL DEFAULT '{"mode":"manual"}'`
  - `delivery_json TEXT NOT NULL DEFAULT '{"in_app":true,"email_enabled":false,"webhook_enabled":false}'`
  - `consent_version TEXT NULL`
  - `created_at TEXT NOT NULL`, `updated_at TEXT NOT NULL`, `archived_at TEXT NULL`
  - `UNIQUE (account_id, slug)`; index `(account_id, archived_at)`.
- `profile_resumes`:
  - `id TEXT PRIMARY KEY`
  - `account_id TEXT NOT NULL REFERENCES accounts(id) ON DELETE CASCADE`
  - `profile_id TEXT NOT NULL REFERENCES profiles(id) ON DELETE CASCADE`
  - `storage_path TEXT NOT NULL` (relatif terhadap `data_dir`, mis. `accounts/<account_id>/profiles/<profile_id>/resumes/<resume_id>.enc`)
  - `content_type TEXT NOT NULL CHECK (content_type IN ('application/pdf','application/vnd.openxmlformats-officedocument.wordprocessingml.document','text/plain'))`
  - `size_bytes INTEGER NOT NULL`, `sha256 TEXT NOT NULL`, `created_at TEXT NOT NULL`
  - index `(profile_id)`; maksimal 1 resume aktif per profile (upload baru menggantikan yang lama).
- Tidak ada kolom plaintext untuk `profile_data`/answer bank/CV. `criteria_json`, `llm_settings_json`, `schedule_json`, `delivery_json` tidak berisi secret (secret SMTP/webhook/LLM disimpan di `vault`).

### 5.1 Bentuk `profile_data` (JSON terenkripsi)

Semua field opsional; tidak ada nilai default karangan; batas total JSON ≤ 64 KiB:

```json
{
  "full_name": "",
  "email": "",
  "phone": "",
  "location": "",
  "timezone": "",
  "links": [],
  "work_authorization": "",
  "salary_expectation": "",
  "earliest_start_date": "",
  "standard_answers": {},
  "notes": ""
}
```

- Validasi: tipe string/list/dict; `links` list URL http/https maks 5; `standard_answers` dict string→string maks 50 key, value maks 2000 char; `notes`/string maks 4000 char; email bila diisi format dasar; field kosong tetap disimpan tanpa diisi otomatis.
- `llm_settings_json`: `{enabled: bool=false, allow_profile_data: bool=false, ranking_enabled: bool=false, max_calls_per_run?: int, max_tokens_per_run?: int, max_tokens_per_call?: int}`; default off; `allow_profile_data` hanya boleh true jika user consent; budget opsional dibatasi di `llm-agent` spec (`max_tokens_per_call` default 3000, range 200–4000).

### 5.2 Konfigurasi schedule/delivery (validasi di profiles, dieksekusi scheduler)

- `schedule_json`:
  - `{"mode":"manual"}` (default)
  - `{"mode":"interval","interval_minutes": 15..10080, "timezone":"Area/City", "enabled":bool}`
  - `{"mode":"daily","time":"HH:MM","timezone":"Area/City","enabled":bool}`
  - `{"mode":"weekly","weekday":0..6,"time":"HH:MM","timezone":"Area/City","enabled":bool}`
  - `timezone` divalidasi dengan `zoneinfo.ZoneInfo`; `time` format 24 jam `HH:MM`; unknown key ditolak.
- `delivery_json`: `{"in_app": true (wajib true di V1), "email_enabled": bool, "webhook_enabled": bool}`; recipient email dan secret SMTP/webhook berada di `delivery_channels`/`vault` modul `scheduler-delivery`, bukan di JSON profile (menghindari PII plaintext di profiles).

### 5.3 Criteria schema v2 (delta dari V0 v1)

`criteria.py` menerima `version: 1` atau `2` (v3+ ditolak); **v1 tetap backward-compatible**. Bila `version == 1`, key baru v2 ditolak sebagai unknown key; `version == 2` mengizinkan key inti v1 + key tambahan:

| Key v2 | Tipe | Semantik |
|---|---|---|
| `salary_min` | int ≥ 0 | Batas bawah gaji; kirim ke freehire `salary_min` bila didukung + local filter. Jika salary job tidak diketahui → tetap kandidat dengan flag `salary_unknown`; jika diketahui < `salary_min` → exclude `salary_below_min`. |
| `salary_currency` | 3 huruf ISO (uppercase, mis. `USD`) | Wajib menyertai `salary_min` (error bila tanpa `salary_min`); freehire filter hanya bila didukung dokumentasi; local compare hanya saat currency sama, selain itu flag `salary_unknown`. |
| `employment_type` | list: `full_time`, `part_time`, `contract`, `internship`, `fellowship`, `freelance` | OR; jika job punya tipe diketahui dan tidak cocok → exclude `employment_type_mismatch`; tidak diketahui → flag `employment_type_unknown` dan keep. |
| `exclude_companies` | list string non-empty | Normalisasi lowercase; substring match pada `company` → exclude `company_excluded`. |
| `exclude_keywords` | list string non-empty | Normalisasi lowercase; substring match pada title+company+location+skills → exclude `keyword_excluded`. |

- Validasi v1/v2: unknown top-level/remote keys ditolak; list/dedupe/ordering sama seperti v1; `version` int bukan bool; error digabung jelas.
- `export_criteria` selalu menulis `version: 2` dengan field v2 default (`salary_min: null`? JSON boleh menghilangkan key opsional; definisikan `to_dict()` v2 menyertakan list kosong dan `salary_min: null`, `salary_currency: null`). `import_criteria` menerima file JSON v1/v2 (string/bytes/dict), maks 64 KiB.
- **Delta test V0:** test V0 yang mengharapkan `version: 2` ditolak diperbarui: `version: 2` valid, `version: 3`/`0`/bool/string ditolak; semua test V0 lain tetap. `pipeline.py` extension untuk field v2 wajib diimplementasikan bersama spec `sources-scan` sebelum UI expose v2 (jangan silently ignore field).

---

## 6. Interface Contracts

### 6.1 `ProfileService` (`services/profiles.py`)

```python
class ProfileService:
    def list_profiles(self, account_id: str, *, include_archived: bool = False) -> list[ProfileSummary]: ...
    def get_profile(self, account_id: str, profile_id: str) -> Profile: ...            # 404 jika lintas akun
    def create_profile(self, account_id: str, *, name: str, criteria: Criteria | dict | None = None) -> Profile: ...
    def update_profile(self, account_id: str, profile_id: str, *, name: str | None = None) -> Profile: ...
    def archive_profile(self, account_id: str, profile_id: str, *, archived: bool = True) -> Profile: ...
    def delete_profile(self, account_id: str, profile_id: str) -> None: ...            # hapus file resume + row (cascade)
    def set_profile_data(self, account_id: str, profile_id: str, profile_data: dict) -> Profile: ...
    def get_profile_data(self, account_id: str, profile_id: str) -> dict: ...         # decrypt di memori; jangan log
    def import_criteria(self, account_id: str, profile_id: str, payload: dict | str | bytes) -> Profile: ...
    def export_criteria(self, account_id: str, profile_id: str) -> dict: ...
    def upload_resume(self, account_id: str, profile_id: str, *, filename: str, content_type: str, data: bytes) -> ResumeInfo: ...
    def get_resume_bytes(self, account_id: str, profile_id: str) -> bytes: ...        # 404 jika tidak ada
    def delete_resume(self, account_id: str, profile_id: str) -> None: ...
    def set_llm_settings(self, account_id: str, profile_id: str, settings: dict) -> Profile: ...
    def set_schedule(self, account_id: str, profile_id: str, schedule: dict) -> Profile: ...
    def set_delivery(self, account_id: str, profile_id: str, delivery: dict) -> Profile: ...
    def seed_demo(self, account_id: str) -> list[Profile]: ...                         # hanya --demo/test; nama sintetis
```

- Semua method wajib mengecek `profile.account_id == account_id`; lintas akun → `NotFoundError` (dipetakan 404).
- `create_profile`: slug generate dari name + suffix unik; `criteria` default v2 minimal (semua filter kosong, limit 20) dan warnings ditampilkan UI; name 1–80 char.
- `set_profile_data`: validasi shape/limit → serialisasi JSON → `vault.encrypt_field(account_id, "profile.sensitive", profile_id, json)`; update `updated_at`; plaintext tidak disimpan di DB/log; jika data kosong semua, tetap simpan `{}` terenkripsi/kosong.
- `get_profile_data`: dekripsi; jika belum ada kembalikan `{}`; error dekripsi → error generik, jangan bocorkan ciphertext; pemanggil (UI/draft/LLM) wajib menghormati consent.
- Resume:
  - validasi `content_type` di allowlist, ukuran ≤ 5 MiB, PDF wajib header `%PDF-` + trailer `%%EOF` (2048 byte terakhir), DOCX wajib ZIP valid dengan `[Content_Types].xml`/`word/document.xml`/`_rels/.rels`, tanpa entri terenkripsi/path traversal, batas 2000 member dan 25 MiB total uncompressed, TXT decode UTF-8; tolak selain itu dengan error i18n. Tidak ada renderer/parsing konten atau klaim AV/CDR.
  - `sha256` dihitung; file disimpan `vault.seal_bytes(account_id, "profile.resume", resume_id, data)` ke path relatif `accounts/<account_id>/profiles/<profile_id>/resumes/<resume_id>.enc` (dir 0700/file 0600, parent dibuat aman).
  - upload baru dalam transaksi: tulis file baru + row baru, hapus file/row lama setelah sukses (replace atomik best-effort; jika gagal rollback/hapus file baru).
  - `get_resume_bytes`: baca file + `vault.open_bytes(..., "profile.resume", resume_id, ...)`; jika file hilang → error terkontrol/i18n.
  - `delete_profile`: hapus file resume terkait (best effort dengan error log tanpa PII) lalu row `profiles` (FK cascade ke data profile lain di modul lain); `delete_resume` serupa.
- `seed_demo`: idempoten per akun? Hanya membuat jika belum ada profile dengan slug `demo-*`; membuat 2 profile sintetis dengan nama/criteria/answer bank palsu (`Example Candidate`, `example.invalid`); tidak dipanggil otomatis kecuali CLI `--demo` atau test.

### 6.2 Routes (`web/profile_routes.py`)

- `GET /profiles`: daftar profile milik akun (paginated memakai `foundation` Page; default 25); tombol New Profile; arsip.
- `GET /profiles/new` + `POST /profiles`: form nama + (opsional) import criteria JSON/file; validasi inline i18n; sukses redirect dossier.
- `GET /profiles/{profile_id}`: halaman **Profile Dossier** (section nav kiri: Identity, Criteria, Sources/Schedule, Delivery, Answer bank, LLM & Consent; form kanan; brief preview ringkas di kanan atas); semua data PII dirender dari service (autoescape; tidak pernah di log).
- `POST /profiles/{profile_id}/identity`: update `profile_data`; `POST /profiles/{profile_id}/criteria`: update criteria via form (atau import file); `POST /profiles/{profile_id}/criteria/import`; `GET /profiles/{profile_id}/criteria/export` JSON download `application/json` attachment; `POST /profiles/{profile_id}/llm`; `POST /profiles/{profile_id}/schedule`; `POST /profiles/{profile_id}/delivery`; `POST /profiles/{profile_id}/resume` (multipart upload ≤5 MiB); `POST /profiles/{profile_id}/resume/delete`; `POST /profiles/{profile_id}/archive`; `POST /profiles/{profile_id}/delete` (CSRF + wajib ketik persis `DELETE`; mismatch → 400 field error, sukses → hapus).
- Semua POST butuh session + CSRF dari `identity`; unauthorized → login redirect; profile milik akun lain → 404; validasi error → render ulang form dengan error inline + fokus error pertama (tanpa kehilangan input non-sensitive), status 400/422; sukses redirect 303/flash `aria-live`.
- Form fields: label eksplisit, `autocomplete` semantik untuk kontak (`name`, `email`, `tel`, `url`), `type`/`inputmode` tepat, `autocomplete="off"` untuk answer bank/notes, `spellCheck=false` untuk email/URL; textarea panjang punya batas/tampilan count; tombol aksi jelas (`Save Changes`, `Upload Resume`, `Delete Profile`); destructive pakai `ConfirmDialog`/konfirmasi.
- Halaman menampilkan notice **Data & Privacy**: link ke `/settings/data-privacy`, dan penanda field missing. Tidak ada field yang diisi otomatis; LLM settings default off.
- Semua copy via i18n `en`/`id`; ikuti `web-design-guidelines` (audit `file:line` sebelum merge).

### 6.3 `criteria.py` public API (extended)

```python
def parse_criteria(data: Any) -> Criteria: ...       # v1/v2; raise CriteriaError dengan daftar error
def load_criteria(path: str | Path) -> Criteria: ...
def criteria_warnings(criteria: Criteria) -> list[str]: ...
def export_criteria_dict(criteria: Criteria) -> dict[str, Any]: ...  # canonical v2
```

- `Criteria` dataclass ditambah field v2 dengan default aman (`salary_min=None`, `salary_currency=None`, `employment_type=()`, `exclude_companies=()`, `exclude_keywords=()`); `to_dict()` menyertakan version 2 canonical.
- Validasi field v2 sesuai §5.3; pesan error menyebut field & nilai; `CriteriaError.errors` lengkap.

---

## 7. Code Style

- Ikuti `SPEC-foundation.md` §6; PII hanya di service/vault boundary; template autoescape; tidak ada `|safe` untuk data user/job.
- Contoh enkripsi data profile:

```python
def get_profile_data(self, account_id: str, profile_id: str) -> dict:
    row = self._repo.get_profile_row(account_id, profile_id)
    if row.profile_data_ciphertext is None:
        return {}
    raw = self._vault.decrypt_field(account_id, "profile.sensitive", profile_id, row.profile_data_ciphertext)
    return json.loads(raw)
```

---

## 8. Testing Strategy

- Criteria v2: valid v1/v2; v3/bool/string ditolak; unknown key v1 vs v2; salary/currency warnings/errors; employment_type/exclude lists; export/import roundtrip canonical v2; JSON size limit; existing V0 criteria tests adjusted only for v2 acceptance.
- Profiles unit/integration (temp DB + migrations + vault test key):
  - CRUD + slug unik per akun + name validation; isolasi lintas akun (404/None).
  - Profile data encrypt/decrypt roundtrip; DB/fixture dump tidak mengandung plaintext `full_name`/answer bank; missing fields tetap kosong; size limits.
  - Resume upload valid PDF/DOCX/TXT; magic/type/size reject; file terenkripsi di disk (bukan plaintext magic), mode 0600; replace/delete hapus file lama; lintas akun tidak bisa baca; corrupted ciphertext error terkontrol.
  - LLM settings default off; schedule/delivery validation (timezone invalid, time invalid, email required); archive/delete cascade; `seed_demo` hanya membuat data sintetis idempoten.
- Route/UI: create/edit/import/export/upload/delete via TestClient; CSRF required; login required; profile isolation 404; validation inline; i18n `en`/`id`; audit `web-design-guidelines` (labels, autocomplete, focus/error, destructive confirm, pagination list).
- Semua test offline; tidak ada network/LLM.

---

## 9. Boundaries

- **Always do:** enkripsi `profile_data`/CV via `vault`; validasi input di route/service; cek ownership `account_id`; autoescape; i18n; audit web guidelines; jalankan pytest+ruff; dokumentasikan field criteria v2 di README/spec; jangan silently ignore field criteria baru (pipeline wajib dukung).
- **Ask first:** menambah field criteria v3/schema profile; mengubah batas ukuran/tipe resume; menambah dependency parser PDF/DOCX; mengubah cara enkripsi/slug; menambah seed data nyata.
- **Never do:** simpan PII/answer bank/CV plaintext di DB/log/export git; mengarang nilai field/answer; menampilkan `|safe` data user/job; memberi akses profile lintas akun; auto-enable LLM; commit PII/fixture nyata; endpoint submit.

---

## 10. Success Criteria

1. Akun dapat membuat/edit/arsip/hapus banyak Profile; slug unik per akun; akses lintas akun 404; list profile paginated.
2. `profile_data` dan CV tersimpan terenkripsi (DB/disk tidak mengandung plaintext; decrypt roundtrip); field kosong tidak diisi otomatis; batas ukuran/tipe divalidasi.
3. Criteria v1 dan v2 diterima/divalidasi; unknown key ditolak; export canonical v2; import/export roundtrip; error jelas; test V0 diperbarui hanya untuk version 2 acceptance.
4. Resumes: upload/replace/delete bekerja, file terenkripsi 0600, delete profile menghapus file; invalid type/size/magic ditolak.
5. Schedule/delivery/LLM settings tervalidasi; LLM default off; delivery in_app true; form/route menggunakan i18n `en`/`id`; CSRF/login/isolasi teruji.
6. Audit `web-design-guidelines` high-signal untuk halaman profile/dossier bersih; bukti dilampirkan.
7. `uv run pytest` (seluruh suite, termasuk V0) dan `uv run ruff check .` lulus; `--demo` hanya membuat seed sintetis.

---

## 11. Out of Scope (Deferred)

- Parsing CV/PDF/DOCX untuk ekstraksi otomatis (LLM/OCR) — tidak di V1; CV hanya file terenkripsi.
- Multi-resume per profile/versi CV; portfolio file upload.
- Criteria v3+ (mis. bahasa, visa, domain industri) — dapat ditambah sebagai delta spec.
- Sync/cloud profile, share profile antar akun, impersonation admin.
- Scan/LLM/draft/scheduler execution (modul lain).

---

## 12. Open Questions

- **Tidak ada pertanyaan blocking.** Asumsi: satu CV aktif per profile cukup untuk V1; `profile_data` disimpan sebagai satu blob JSON terenkripsi (bukan kolom terpisah) agar minim skema PII; `salary_currency` menerima kode ISO 3 huruf, tetapi pengiriman filter freehire hanya untuk nilai yang didokumentasikan (`USD/EUR/GBP/RUB`) dan ditangani di `sources-scan`.
