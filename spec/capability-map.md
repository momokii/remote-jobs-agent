# Capability Map: remote-jobs-agent Web App (multi-account, multi-profile)

**Status:** Approved and implemented (Web App v1 local-first dry-run; see module specs
`spec/SPEC-*.md`, `README.md`, and `tasks/plan.md`). No submission/V2 paths exist.
**Basis:** user decisions 2026-12-19 (`docs/plans/web-app-design-engineering-plan-2026-12-19.md` §0), V0 dry-run core (`spec/SPEC-v0.md`, implemented T2–T7), research (`docs/research/remote-jobs-web-app-e2e-2026-12-19.md`).
**Scope:** web app local-first, multi-account (`Account → banyak Profile`), bilingual ID/EN, scan manual/terjadwal dari sumber gratis, LLM agent dengan OpenCode Go model `deepseek-v4.1-flash`, review-only (tanpa submit/akun ATS/CAPTCHA bypass/paid API).

| Module id | Responsibility | Depends on |
|---|---|---|
| `foundation` | App runtime lokal (FastAPI/Jinja2/HTMX/SQLite base), config, migration runner, design tokens/CSS primitives, i18n `id`/`en`, base shell/layout, komponen pagination/error/loading primitives, security headers, dev/test commands | — |
| `identity` | Accounts, invite/role owner/member, Argon2id passwords, server-side sessions, CSRF/Origin/Host checks, login rate limit, account isolation policy (`account_id` di semua query), audit security event | `foundation` |
| `vault` | Secret store lokal (env/keyring/file 0600), AES-GCM encryption at rest untuk field sensitif + file CV, key management/rotasi/wrapped per-account key, tidak pernah mengekspor secret | `foundation` |
| `profiles` | CRUD Profile per akun; identitas/contact/answer bank/CV terenkripsi; criteria schema v1/v2 validation + import/export; consent & LLM opt-in/budget prefs; sources/schedule/delivery settings storage; seed sintetis | `foundation`, `identity`, `vault` |
| `llm-agent` | Provider OpenCode Go (model allowlist tunggal `deepseek-v4.1-flash`), structured query planner, match explanation/ranking assist, draft suggestions berlabel AI/review-required, schema validation, guardrail prompt-injection/anti-hallucination, budget/cache/usage, fallback deterministik | `foundation`, `vault`, `profiles` |
| `sources-scan` | Source registry + allowlist/anti-SSRF; adapter freehire public `/jobs/search` + zeroghostjobs `jobs.json` (+ kandidat ATS publik free di fase berikut); rate limiter/cache/backoff; ScanOrchestrator fetch plan global lintas profile; pipeline V0 per profile; scan_runs + shared job pool + profile_matches | `foundation`, `profiles`, `llm-agent` |
| `review-tracker` | Inbox/shortlist per profile dengan pagination/filter/sort URL-synced, evidence sheet flags/caveat/provenance, draft packet review-only (deterministik/LLM berlabel), tracker append-only events, status lokal (`shortlisted`, `draft_preview`, `needs_user_input`, `saved`, `skipped`, `user_reported_applied`), export | `foundation`, `vault`, `profiles`, `sources-scan`, `llm-agent` |
| `scheduler-delivery` | Scheduler configurable per profile (manual/interval/daily/weekly + timezone) dengan DB lock anti-overlap, retry/backoff/429; delivery in-app unread/digest default; optional email SMTP/webhook dengan secret `vault` + consent; pause/resume; riwayat run | `foundation`, `vault`, `profiles`, `sources-scan`, `review-tracker` |
| `privacy-data` | Halaman Data & Privacy/Data Inventory (data apa saja, lokasi, retensi), consent onboarding, export/delete account/profile/files, retention cleanup, audit log redaction, verifikasi tidak ada secret/PII di export/git/log | `foundation`, `identity`, `vault`, `profiles`, `llm-agent`, `sources-scan`, `review-tracker`, `scheduler-delivery` |

## Build order

```text
foundation
  ├── identity ──┐
  └── vault ─────┴──► profiles ──► llm-agent ──► sources-scan ──► review-tracker ──► scheduler-delivery
                                                                                              │
                                                                                              ▼
                                                                                        privacy-data
```

- Setelah `foundation`: `identity` dan `vault` bisa dikerjakan paralel (tidak saling bergantung).
- `profiles` menunggu keduanya karena butuh ownership/isolation + enkripsi.
- `llm-agent` sebelum `sources-scan` karena scan memanggil planner/explainer secara opsional (fallback deterministik bila LLM off/tidak tersedia).
- `privacy-data` dibangun terakhir karena mengintegrasikan inventory/export/delete/retensi semua modul; hook registrasi data tetap disiapkan sejak modul awal.
- Tidak ada dependency cycle; interface antar-modul akan dikunci di spec masing-masing sebelum implementasi.

## Module specs (drafted untuk review)

- `spec/SPEC-foundation.md`
- `spec/SPEC-identity.md`
- `spec/SPEC-vault.md`
- `spec/SPEC-profiles.md`
- `spec/SPEC-llm-agent.md`
- `spec/SPEC-sources-scan.md`
- `spec/SPEC-review-tracker.md`
- `spec/SPEC-scheduler-delivery.md`
- `spec/SPEC-privacy-data.md`

## Catatan boundary & interface yang akan ditulis di spec modul

- Semua modul data menerima `account_id` dari sesi `identity`; akses lintas akun → 404; test isolasi wajib.
- Data sensitif/CV lewat `vault`; secret provider (OpenCode Go, SMTP/webhook) tidak pernah di DB/export/git/log.
- Semua aksi state-changing wajib CSRF; tidak ada endpoint submit/apply; sumber hanya allowlist HTTPS read-only.
- `llm-agent` hanya model `deepseek-v4.1-flash`; output harus tervalidasi schema; deterministic pipeline tetap otoritatif.
- `review-tracker`/`scheduler-delivery`/`privacy-data` memakai primitives `foundation` untuk i18n, pagination, error/loading/empty state, dan `web-design-guidelines` gate.

## Existing baseline vs gap

**Sudah ada:** V0 core + CLI dry-run (`spec/SPEC-v0.md`, T2–T7 selesai), riset + keputusan user, plan desain/engineering (`docs/plans/web-app-design-engineering-plan-2026-12-19.md`).

**Belum ada (gate SDD berikutnya):**
1. Persetujuan human atas capability map ini.
2. Spec per modul (`spec/SPEC-foundation.md`, `SPEC-identity.md`, ... dst.) dengan objective, commands, structure, code style, testing strategy, boundaries, success criteria, out-of-scope, open questions, interface contract.
3. Task breakdown per modul (`tasks/web-app-plan.md` atau task list terpisah) dengan acceptance/verify/files dan urutan implementasi.
4. Implementasi + test per slice (TDD/incremental) setelah spec & tasks disetujui.

**Tidak ada kode yang ditulis sebelum map + spec modul disetujui.**
