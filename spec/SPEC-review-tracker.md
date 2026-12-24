# Spec: review-tracker — Web App v1 (inbox, evidence, draft review-only, tracker)

**Module id:** `review-tracker` (capability map: `spec/capability-map.md`)
**Status:** Implemented — Web App v1, verified 2026-12-24. Code and tests are authoritative; see delta specs `SPEC-ui-flow-clarity.md`, `SPEC-ui-polish.md`, `SPEC-followup-hardening.md` for post-v1 changes.
**Version:** Web App v1 (Phase 2/3)
**Depends on:** `foundation`, `vault`, `profiles`, `sources-scan`, `llm-agent`

---

## 1. Objective

Menyediakan antarmuka review hasil scan per Profile yang proper, paginated, dan review-only:
- **Home dashboard** (`/`) ringkas per profile/akun (nama UI: "Home"/"Beranda").
- **Inbox** per profile: daftar match terbaru dengan filter/sort/pagination server-side URL-synced, status/unread, evidence sheet/panel (flags/caveat/provenance), tautan apply yang aman.
- **Draft packet review-only** per job: deterministik atau AI-assisted (berlabel `AI-generated — review required`), menampilkan `MISSING — user input required`, tersimpan terenkripsi; tidak ada submit.
- **Tracker appends-only** per profile: event status lokal (`saved`, `skipped`, `needs_user_input`, `draft_preview`, `ready_for_manual_action`, `user_reported_applied`) dengan konfirmasi user; tidak pernah auto-claim applied/submitted.

**Non-goal:** scan/fetch (sources-scan), auth (identity), eksekusi jadwal/delivery (scheduler-delivery), submit/apply/form filling, browser automation, Markdown HTML rendering tak aman.

---

## 2. Tech Stack

- FastAPI/Jinja2 + minimal JS + `foundation` (tokens/i18n/pagination/partials/security headers); SQLite via `storage/db.py`; `vault` untuk enkripsi draft; `profiles`, `sources-scan`, `llm-agent` services.
- Migration `storage/migrations/007_review_tracker.sql`.
- `report.py` diperluas untuk draft packet berbasis profile (tetap review-only).

---

## 3. Commands

```bash
uv sync --locked
uv run pytest tests/test_review_tracker.py tests/web/test_ui_flow.py tests/web/test_ui_polish.py tests/web/test_web_flow.py -q
uv run ruff check .
uv run remote-jobs-agent web --host 127.0.0.1 --port 8765 --data-dir data/ --demo
```

---

## 4. Project Structure

```text
src/remote_jobs_agent/
  services/
    inbox.py          # InboxService: latest matches + state/unread + filters/sort/pagination + tracker events
    drafts.py         # DraftService: deterministic + optional LLM, encrypt/save/decrypt
  tracker.py          # V0 append-only JSONL CLI helper
  web/
    review_routes.py  # /, /profiles/{id}/inbox, /profiles/{id}/jobs/{job}, /drafts/..., /tracker
    templates/review/
      dashboard.html, inbox.html, job_detail.html, _evidence.html,
      _profile_shelf.html, _scan_strip.html, draft_preview.html, tracker.html
  storage/migrations/007_review_tracker.sql
tests/
  test_review_tracker.py
  web/test_ui_flow.py, web/test_ui_polish.py, web/test_web_flow.py
```

`tracker.py` V0 (append-only JSONL CLI) tetap untuk CLI; modul web memakai `InboxService` (`services/inbox.py`) + tabel `tracker_events` (tidak ada `tracker_service.py`).

---

## 5. Data Schema (`007_review_tracker.sql`)

- `profile_job_state`:
  - `profile_id TEXT NOT NULL REFERENCES profiles(id) ON DELETE CASCADE`,
  - `account_id TEXT NOT NULL REFERENCES accounts(id) ON DELETE CASCADE`,
  - `job_id TEXT NOT NULL REFERENCES jobs(job_id) ON DELETE CASCADE`,
  - `status TEXT NOT NULL CHECK (status IN ('new','saved','skipped','needs_user_input','draft_preview','ready_for_manual_action','user_reported_applied')) DEFAULT 'new'`,
  - `unread INTEGER NOT NULL DEFAULT 1 CHECK (unread IN (0,1))`,
  - `updated_at TEXT NOT NULL`,
  - `PRIMARY KEY (profile_id, job_id)`; index `(account_id, profile_id)`, `(account_id, status)`.
- `draft_packets`:
  - `id TEXT PRIMARY KEY` (UUID4), `account_id TEXT NOT NULL REFERENCES accounts(id) ON DELETE CASCADE`,
  - `profile_id TEXT NOT NULL REFERENCES profiles(id) ON DELETE CASCADE`, `job_id TEXT NOT NULL REFERENCES jobs(job_id) ON DELETE CASCADE`,
  - `generated_by TEXT NOT NULL CHECK (generated_by IN ('deterministic','llm'))`,
  - `review_required INTEGER NOT NULL DEFAULT 1 CHECK (review_required IN (0,1))`,
  - `content_ciphertext TEXT NOT NULL` (vault `purpose="draft.content"`, `record_id=draft.id`),
  - `created_at TEXT NOT NULL`; index `(account_id, profile_id, job_id, created_at DESC)`.
- `tracker_events` (append-only di aplikasi):
  - `id TEXT PRIMARY KEY` (UUID4), `account_id TEXT NOT NULL REFERENCES accounts(id) ON DELETE CASCADE`,
  - `profile_id TEXT NOT NULL REFERENCES profiles(id) ON DELETE CASCADE`, `job_id TEXT NULL REFERENCES jobs(job_id) ON DELETE SET NULL`,
  - `event_type TEXT NOT NULL CHECK (event_type IN ('status_changed','draft_preview','status_note'))`,
  - `status_before TEXT NULL`, `status_after TEXT NULL`,
  - `metadata_json TEXT NOT NULL DEFAULT '{}'` (hanya non-PII: draft_id/generated_by/run_id/job_source),
  - `created_at TEXT NOT NULL`; index `(account_id, profile_id, created_at DESC)`, `(job_id)`.
  - Repository **tidak menyediakan update/delete**; hanya `insert`/`list`; test append-only. Penghapusan hanya lewat cascade `ON DELETE` saat profile/akun dihapus (`privacy-data`).
- `profile_job_state` baris dibuat saat user pertama kali membuka/mengubah job; job tanpa baris dianggap `new`/`unread` (dihitung via LEFT JOIN di query inbox). Job yang sudah punya state tidak kembali unread hanya karena muncul di run berikutnya.

---

## 6. Interface Contracts

### 6.1 `InboxService` (`services/inbox.py`)

```python
@dataclass(frozen=True)
class InboxQuery:
    page_query: PageQuery
    status: str = "all"            # all|new|saved|skipped|needs_user_input|draft_preview|ready_for_manual_action|user_reported_applied
    freshness: str = "all"         # all|fresh|older|unknown  (fresh: age_days <= 7; older: > 7; unknown: NULL)
    link_kind: str = "all"         # all|direct_ats|aggregator_redirect|unknown
    q: str = ""                    # substring title/company, max 100 char, case-insensitive
    sort: str = "rank"             # rank|age|company|title
    order: str = "asc"             # asc|desc (untuk sort=age default asc; rank default asc)

class InboxService:
    def get_inbox(self, account_id: str, profile_id: str, query: InboxQuery) -> Page[InboxItem]: ...
    def get_job_detail(self, account_id: str, profile_id: str, job_id: str) -> JobDetail: ...
    def mark_viewed(self, account_id: str, profile_id: str, job_id: str) -> None: ...
    def change_status(self, account_id: str, profile_id: str, job_id: str, *,
                      action: str, confirm_applied: bool = False) -> ProfileJobState: ...
    def unread_count(self, account_id: str, profile_id: str) -> int: ...
    def list_tracker_events(self, account_id: str, profile_id: str, *, page: PageQuery,
                            status: str = "all") -> Page[TrackerEvent]: ...
```

- **Source data:** `InboxService` mengambil latest matches profile dari `sources-scan.latest_matches(account_id, profile_id)` (run terbaru profile) dan LEFT JOIN `profile_job_state`; jika belum ada scan sukses → inbox kosong dengan state `no_scan` (UI menampilkan CTA Find jobs).
- **Query/filter/sort** dilakukan di SQL/repository atas gabungan latest matches + jobs + state, dengan `WHERE account_id=? AND profile_id=?`; whitelist `status/freshness/link_kind/sort/order`; invalid → `ValidationError` (400). `q` `<`/`%` di-escape untuk LIKE; tidak pernah interpolasi SQL mentah.
- **Pagination:** memakai `PageQuery`/`Page` dari `foundation`; default 25; allowed 20/25/50/100; page di luar batas diklamp + route redirect 303; total dihitung dari filter yang sama; `per_page`/filter/sort/profile dipertahankan di URL.
- **Sort mapping:** `rank` → `profile_matches.rank ASC` (rank LLM/deterministik yang tersimpan); `age` → `jobs.age_days ASC NULLS LAST`; `company`/`title` → collate NOCASE; tie-break `job_id`; semua deterministic.
- **Unread:** missing state dianggap unread; `mark_viewed` upsert state `new` (jika belum ada) dan set `unread=0` (tidak mengubah status yang sudah ada); dipanggil saat detail/evidence dibuka; `unread_count` = jumlah match latest run dengan state null/unread=1.
- **Status transitions (`change_status`):**
  - `action` ∈ `save`→`saved`, `skip`→`skipped`, `needs_user_input`, `ready_for_manual_action`, `user_reported_applied`, `reset`→`new`? (opsional reset saved/skip; define allowed: `save`, `skip`, `needs_user_input`, `ready_for_manual_action`, `user_reported_applied`; no arbitrary string).
  - Job harus ada di latest matches profile (atau state existing) else 404.
  - `user_reported_applied` **wajib** `confirm_applied=True` (checkbox/konfirmasi eksplisit) dan hanya bisa dari state `saved`/`draft_preview`/`ready_for_manual_action`; tidak pernah dipanggil otomatis dari scan/draft; simpan event `status_changed` metadata `{action}`; UI label "I applied myself (record only)".
  - Semua perubahan status menulis `tracker_events` append-only (`status_before`, `status_after`, `event_type=status_changed`) dalam transaksi yang sama; state `updated_at`; idempotent jika status sama? Tetap catat? Define: jika status sama dan bukan applied, tidak menulis event baru (idempotent, return state); applied same idempotent.
  - Isolasi: profile/job milik akun lain → 404; state/events tidak bocor.
- `list_tracker_events`: paginated; `status` filter pada `status_after` atau current state; join job title/company untuk tampilan (public); tidak ada catatan PII.
- Tidak ada fitur catatan bebas per job di V1 (deferred); semua metadata event non-PII.

### 6.2 `DraftService` (`services/drafts.py`)

```python
@dataclass(frozen=True)
class DraftResult:
    draft_id: str
    generated_by: Literal["deterministic","llm"]
    review_required: bool
    content_markdown: str
    missing_inputs: list[str]

class DraftService:
    def generate(self, account_id: str, profile_id: str, job_id: str, *,
                 use_llm: bool = False) -> DraftResult: ...
    def get_draft(self, account_id: str, profile_id: str, draft_id: str) -> DraftResult: ...
    def list_drafts(self, account_id: str, profile_id: str, job_id: str | None = None) -> list[DraftMeta]: ...
```

- Ambil `Job` (dari `latest_matches`/job repository) + profile data (decrypted lewat `ProfileService.get_profile_data`) + criteria; ambil caveats source (constants `report.SOURCE_CAVEATS`).
- **Deterministik:** panggil/extend `report.render_draft_packet` dengan job dict, criteria dict, profile_data, caveats, generated_at; tetap `DRAFT FOR USER REVIEW ONLY — NOT SUBMITTED`, `MISSING — user input required` untuk field kosong; tidak ada jawaban dikarang; tanpa submit.
- **LLM opsional:** hanya jika `use_llm=True` **dan** profile `llm_settings.enabled` **dan** `allow_profile_data`; panggil `AgentService.suggest_draft(...)`; jika hasil valid → gabungkan bagian `## AI-generated suggestions — review required` (cover letter/summary/saran non-sensitif + missing inputs) dan set `generated_by="llm"`, `review_required=True`; jika None/error → fallback deterministik dengan peringatan UI "AI unavailable — deterministic draft shown"; tidak pernah gagal total.
- **Konten:** Markdown aman (tanpa HTML mentah dari data eksternal/LLM; template preview merender escaped `white-space: pre-wrap`, bukan `|safe`; download `text/markdown`); batas ukuran konten 64 KiB; tidak memuat secret/email/phone yang tidak perlu? Draft deterministic menampilkan field profil yang disediakan user (termasuk contact jika ada) untuk review; LLM payload tetap tidak mengirim email/phone; konten disimpan terenkripsi via `vault.encrypt_field(account_id, "draft.content", draft_id, markdown)`.
- Simpan row `draft_packets`; update/set state `draft_preview` jika status saat ini belum `skipped`/`user_reported_applied` (jangan turunkan status applied); tulis tracker event `draft_preview` metadata `{draft_id, generated_by}`; semua dalam transaksi.
- `get_draft`: validasi account/profile/draft; decrypt; return; lintas akun 404; error decrypt generik.
- Download: route `GET /profiles/{profile_id}/drafts/{draft_id}/download` → attachment `.md`, `Cache-Control: no-store`, `Content-Disposition: attachment; filename="draft-{job_id}.md"`.

### 6.3 Evidence & apply links

> **v1.1 delta (`SPEC-ui-flow-clarity.md`, implemented 2026-12-20):** evidence
> shows friendly flag labels + raw codes + plain-language explanations, humanized
> remote/salary values, an orientation empty state when no match is selected, and
> the ordered review route + badge legend partials. Safety boundary unchanged.

- Evidence Sheet/Job Detail menampilkan: title/company/location/age/posted_at, source & source_id, link_kind, apply_url/url (jika ada), flags, caveats, remote_confidence, skills, seniority, salary, matched criteria/skills/titles, LLM fit/summary (label AI jika ada), provenance subset (tanpa secret; autoescape).
- Link apply:
  - `aggregator_redirect` (freehire) ditampilkan sebagai link **freehire.me redirect** dengan label jelas "freehire redirect — not direct employer link"; tidak pernah di-fetch otomatis; buka di tab baru dengan `rel="noopener noreferrer"`.
  - `direct_ats` ditampilkan sebagai direct ATS; `link_unknown`/kosong ditampilkan tanpa link aktif atau dengan peringatan verifikasi.
  - Checklist "Verify before applying": posting masih buka, remote/workplaceType, lokasi/authorization, salary/age; teks i18n.
- Tidak pernah ada tombol/endpoint submit/apply form; tombol status hanya mencatat keputusan lokal user.

### 6.4 Routes (`web/review_routes.py`)

- `GET /` (Home dashboard; butuh login): profile lanes (maks 6 profile aktif; jika lebih tampilkan link "All profiles"), tiap lane: criteria chips ringkas, scan terakhir/next (dari `profiles` schedule + `sources-scan` run terbaru), unread count, 3 match terbaru, contextual next action (`Find jobs`/review matches/adjust preferences; form POST scan / inbox link), plus `Scan all`; jika belum ada profile → empty state "Create your first profile"; i18n; mengikuti desain tokens.
- `GET /profiles/{profile_id}/inbox` (butuh login, 404 lintas akun): filter bar (status/freshness/link_kind/q/sort/per_page), Profile Shelf + Scan Strip (latest run status/warnings/ignored_params/rate-limit/caveat), match list paginated; `?job={job_id}` membuka Evidence Sheet (deep-linkable); tanpa `job` tetap daftar. Jika tidak ada run → empty state dengan tombol scan dan penjelasan.
- `GET /profiles/{profile_id}/jobs/{job_id}`: halaman detail + evidence (fallback tanpa JS), tombol aksi status/draft; `mark_viewed` dipanggil saat dibuka (idempotent).
- `POST /profiles/{profile_id}/jobs/{job_id}/status`: field `action`, `confirm_applied` opsional; CSRF+session; sukses redirect kembali ke URL asal (query `next` tervalidasi hanya path internal relatif, anti open-redirect) atau 303 inbox; error 400/404.
- `POST /profiles/{profile_id}/jobs/{job_id}/draft`: field `use_llm` opsional checkbox; CSRF; panggil DraftService; sukses redirect `GET /profiles/{profile_id}/drafts/{draft_id}`; error LLM fallback deterministic; 404 lintas akun.
- `GET /profiles/{profile_id}/drafts/{draft_id}` preview (escaped pre-wrap/structured sections, banner review-only/AI review required, tombol download); `GET .../download` attachment.
- `GET /profiles/{profile_id}/tracker`: tabel event paginated (`PageQuery`), filter status opsional; baris: timestamp (Intl), event/status, job title/company, link job jika masih ada; empty state; export tracker? privacy export handles full export; no need export here.
- Semua halaman memakai `base.html`, tokens, i18n `en`/`id`, responsive, loading/error/empty/confirm states; semua POST CSRF; query params URL-synced; `per_page`/filter/sort/page dipertahankan; pagination partial foundation; fokus setelah navigasi halaman; audit `web-design-guidelines` (fresh `command.md`, output `file:line`) sebelum merge.

---

## 7. Code Style

- Ikuti `SPEC-foundation.md` §6; SQL/repository wajib `WHERE account_id = ?`; tidak ada query string interpolation; template autoescape; draft preview tidak render HTML mentah.
- Contoh status transition:

```python
def change_status(self, account_id: str, profile_id: str, job_id: str, *, action: str, confirm_applied: bool = False):
    if action == "user_reported_applied" and not confirm_applied:
        raise ValidationError("confirm_applied_required")
    # ... validasi profile/job match, update state + append tracker_events dalam satu transaksi ...
```

---

## 8. Testing Strategy

- Unit/business: inbox latest matches join state/unread; filter status/freshness/link_kind/q; sort whitelist + tie-break; pagination math/out-of-range redirect; invalid query → 400; cross-account profile/job/draft/events 404.
- Status/tracker: semua action valid; `user_reported_applied` tanpa confirm → 400; applied only explicit; idempotent same-status; `tracker_events` append-only (tidak ada update/delete; insert menambah); event metadata non-PII; state unread mark_viewed.
- Drafts: deterministic packet memuat `MISSING — user input required` dan `NOT SUBMITTED`, tidak mengarang field; LLM path hanya jika `use_llm` + consent; LLM invalid/unavailable fallback deterministic; label AI review-required; content encrypted di DB (plaintext tidak muncul di dump); download header attachment/no-store; lintas akun 404; draft_preview event/state.
- Routes/UI: dashboard empty/with profiles; inbox pagination/filter/deep-link `?job=`; evidence sheet link kind/aggregator caveat/checklist; job detail mark viewed; status forms CSRF; draft preview escaped (job title `<script>` tidak execute); tracker paginated; i18n both; audit `web-design-guidelines` (pagination aria, focus, labels, error/empty/loading, confirm destructive).
- Semua test offline (no network/LLM live); fixtures sintetis.

---

## 9. Boundaries

- **Always do:** pagination server-side untuk semua list; URL-sync state; cek ownership `account_id`; CSRF untuk semua POST; enkripsi draft via vault; tampilkan flags/caveats/provenance/link_kind jujur; tandai AI review-required; `MISSING — user input required` untuk data kosong; autoescape; i18n; audit web guidelines; test offline.
- **Ask first:** menambah status/aksi baru, mengubah transition rules, menambah filter/sort, mengubah format draft/LLM merge, mengubah route/URL contract, menambah dependency markdown/sanitizer, mengubah pagination default.
- **Never do:** submit/apply endpoint atau form filling; auto-mark `user_reported_applied`; menyembunyikan caveat/flags; menampilkan `aggregator_redirect` sebagai direct link; fetch apply URL; markdown `|safe`/HTML mentah; simpan draft plaintext; log PII/draft content; memberi akses lintas akun; commit fixture nyata.

---

## 10. Success Criteria

1. Dashboard/inbox/job detail/tracker berfungsi untuk banyak profile/akun; semua route butuh login dan isolasi lintas akun 404; pagination server-side default 25 (opsi 20/25/50/100) + redirect halaman di luar batas; filter/sort/deep-link `?job=` URL-synced; state pagination/filter hilang saat back/forward tidak terjadi.
2. Inbox latest matches per profile menampilkan flags/caveats/provenance/link_kind; `aggregator_redirect` dilabeli jelas sebagai freehire redirect; unread/`mark_viewed` benar.
3. Status transitions + `tracker_events` append-only bekerja; `user_reported_applied` hanya dengan konfirmasi eksplisit; tidak ada jalur otomatis applied/submit.
4. Draft deterministic & AI-assisted (opsional, consent) tersimpan terenkripsi; selalu review-only + label AI; missing inputs tetap `MISSING — user input required`; fallback deterministik saat LLM gagal; download `.md` aman.
5. Halaman/partial lolos audit `web-design-guidelines` high-signal (pagination `nav aria-label`/`aria-current`, focus setelah halaman berubah, form label/error, confirm destructive, empty/loading/error states, keyboard/reduced-motion) dan i18n `en`/`id`.
6. `uv run pytest` dan `uv run ruff check .` lulus; test default offline; tidak ada endpoint submit/PII di git.

---

## 11. Out of Scope (Deferred)

- Submit/apply/form filling/browser automation/account ATS; V1 hanya review-only.
- Markdown-to-HTML rendering/sanitizer library; preview menampilkan teks aman/structured.
- Real-time update/WebSocket/live push; V1 server-rendered Jinja2 + minimal progressive JS (tanpa HTMX).
- Notes/annotations per job (bisa delta spec nanti); cover letter editor rich-text.
- Bulk status actions/selection; export per-profile custom (export penuh di `privacy-data`).
- Infinite scroll; Comparator/dedupe UI manual.

---

## 12. Open Questions

- **Tidak ada pertanyaan blocking.** Asumsi: inbox menampilkan match dari **run terbaru** per profile (riwayat run ada di halaman run); job yang sudah punya state tidak kembali unread saat muncul di run berikutnya; draft preview merender Markdown sebagai teks escaped pre-wrap (tanpa dependency markdown/sanitizer) sampai ada kebutuhan editor yang lebih kaya.
