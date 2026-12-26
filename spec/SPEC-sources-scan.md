# Spec: sources-scan — Web App v1 (sumber gratis, allowlist, orchestrator, pipeline v2)

**Module id:** `sources-scan` (capability map: `spec/capability-map.md`)
**Status:** Implemented — Web App v1, verified 2026-12-24. Code and tests are authoritative; see delta specs `SPEC-ui-flow-clarity.md`, `SPEC-ui-polish.md`, `SPEC-followup-hardening.md` for post-v1 changes.
**Version:** Web App v1 (Phase 2/3)
**Depends on:** `foundation`, `profiles`, `llm-agent`

---

## 1. Objective

Menjalankan scan lowongan read-only dari sumber gratis yang terdokumentasi untuk banyak Profile per akun secara aman, hemat rate-limit, dan deterministik:
- Adapter freehire public `/jobs/search` + zeroghostjobs `jobs.json` (V1), dengan extension seam untuk adapter ATS publik free di fase berikut.
- **Allowlist/anti-SSRF** ketat: HTTPS-only, host/path exact, blokir IP privat/loopback/metadata, tanpa redirect, batas ukuran/tipe response, User-Agent proyek.
- **ScanOrchestrator:** fetch plan per profile/source, coalescing query identik, global rate limiter/cache, catat warnings/`ignored_params`/rate-limit/error, simpan shared job pool + per-profile matches.
- Perluas `pipeline.py` untuk criteria v2 (salary/employment/exclusions) + flags baru; local pipeline tetap otoritatif dan deterministik.
- Integrasi opsional `llm-agent`: query planner tervalidasi (fallback deterministik) + match explanation/relevance assist yang tidak mengubah eligibility/flags.
- Tanpa paid API, tanpa scraping HTML, tanpa `/api/v1/go/` atau `/data/jobs/*`, tanpa submit/akun ATS.

**Non-goal:** adapter ATS publik penuh (Greenhouse/Ashby/Lever/SmartRecruiters) di V1 — hanya seam/interface; browser automation; LLM tool-calling bebas; scheduler/delivery (modul lain).

---

## 2. Tech Stack

- Existing V0 adapters (`sources/freehire.py`, `sources/zeroghostjobs.py`, `sources/http.py`, `sources/links.py`) + `sources/registry.py`, `sources/allowlist.py`, `sources/rate_limit.py`. Adapter live default transport = `make_safe_transport` (CLI, web, live smoke all guarded); fetch melakukan resolve hostname sekali, validasi semua IP publik, lalu koneksi TCP dipin ke IP tervalidasi dengan Host/SNI/certificate hostname asli (DNS pinning); `http_get` caps both success and HTTP error bodies.
- SQLite via `storage/db.py`; migration `storage/migrations/006_sources_scan.sql`.
- `llm-agent.AgentService` dipanggil opsional; `profiles.ProfileService`/`criteria.py` untuk criteria v1/v2; `pipeline.py` diperluas.
- Stdlib `socket`, `ipaddress`, `urllib.parse`, `hashlib`, `time`; tidak ada dependency baru.

---

## 3. Commands

```bash
uv sync --locked
uv run pytest tests/test_sources_scan.py tests/test_sources_freehire.py tests/test_sources_zeroghostjobs.py tests/test_pipeline.py -q
uv run ruff check .
uv run remote-jobs-agent web --host 127.0.0.1 --port 8765 --data-dir data/ --demo
# optional manual live read-only smoke (opt-in, tidak di CI):
REMOTE_JOBS_AGENT_LIVE_SMOKE=1 uv run pytest tests/test_live_smoke.py -q
```

---

## 4. Project Structure

```text
src/remote_jobs_agent/
  sources/
    allowlist.py       # validate_outbound_url, DNS/IP guard, response size/type rules
    registry.py        # SourceCapabilities, query validation/build (freehire, zeroghostjobs)
    rate_limit.py      # token bucket per source, injectable clock, 429 cooldown
    freehire.py        # public /api/v1/jobs/search adapter, fixture/offline mode
    zeroghostjobs.py   # jobs.json watchlist adapter, link classification/caveats
    http.py            # no-redirect GET helper
    base.py, links.py
  services/
    scan.py            # ScanService, shared fetch/cache/coalescing, per-profile pipeline + optional LLM
  pipeline.py          # criteria v2 filters + flags
  models.py            # Flag definitions
  web/
    scan_routes.py     # POST /profiles/{id}/scan, POST /profiles/scan-all, GET /runs/{id}
    templates/scan/run_detail.html
  storage/migrations/006_sources_scan.sql
tests/
  test_sources_scan.py, test_sources_freehire.py, test_sources_zeroghostjobs.py
  test_pipeline.py, test_live_smoke.py (opt-in skipped), web/test_ui_flow.py, web/test_web_flow.py
```

---

## 5. Data Schema (`006_sources_scan.sql`)

- `scan_runs`:
  - `id TEXT PRIMARY KEY` (UUID4), `account_id TEXT NOT NULL REFERENCES accounts(id) ON DELETE CASCADE`,
  - `trigger TEXT NOT NULL CHECK (trigger IN ('manual','schedule'))`,
  - `requested_profile_ids_json TEXT NOT NULL`, `as_of TEXT NOT NULL`,
  - `status TEXT NOT NULL CHECK (status IN ('queued','running','succeeded','partial','failed'))`,
  - `started_at TEXT NOT NULL`, `finished_at TEXT NULL`,
  - `warnings_json TEXT NOT NULL DEFAULT '[]'`, `error_code TEXT NULL`, `created_at TEXT NOT NULL`.
  - index `(account_id, created_at DESC)`.
- `scan_run_profiles`:
  - `run_id TEXT NOT NULL REFERENCES scan_runs(id) ON DELETE CASCADE`, `account_id TEXT NOT NULL REFERENCES accounts(id) ON DELETE CASCADE`,
  - `profile_id TEXT NOT NULL REFERENCES profiles(id) ON DELETE CASCADE`,
  - `query_source TEXT NOT NULL CHECK (query_source IN ('deterministic','llm'))`,
  - `stats_json TEXT NOT NULL DEFAULT '{}'`, `warnings_json TEXT NOT NULL DEFAULT '[]'`, `status TEXT NOT NULL`,
  - `PRIMARY KEY (run_id, profile_id)`; index `(account_id, profile_id)`.
- `scan_fetches`:
  - `id TEXT PRIMARY KEY`, `run_id TEXT NOT NULL REFERENCES scan_runs(id) ON DELETE CASCADE`, `account_id TEXT NOT NULL REFERENCES accounts(id) ON DELETE CASCADE`,
  - `source TEXT NOT NULL CHECK (source IN ('freehire','zeroghostjobs'))`,
  - `query_hash TEXT NOT NULL`, `query_json TEXT NOT NULL` (parameter non-secret),
  - `status TEXT NOT NULL CHECK (status IN ('succeeded','failed','rate_limited','skipped_cache'))`,
  - `http_status INTEGER NULL`, `source_meta_json TEXT NOT NULL DEFAULT '{}'`, `warnings_json TEXT NOT NULL DEFAULT '[]'`,
  - `rate_limit_json TEXT NOT NULL DEFAULT '{}'`, `error_code TEXT NULL`, `fetched_at TEXT NOT NULL`, `duration_ms INTEGER NULL`,
  - `UNIQUE (run_id, source, query_hash)`; index `(account_id, source, fetched_at)`.
- `jobs` (public job cache; shared across akun, tanpa PII user):
  - `job_id TEXT PRIMARY KEY` (stable_job_id(source, source_id)),
  - `source TEXT NOT NULL`, `source_id TEXT NOT NULL`, `title TEXT NOT NULL`, `company TEXT NOT NULL`, `location TEXT NULL`,
  - `remote_flag INTEGER NULL`, `posted_at TEXT NULL`, `age_days INTEGER NULL`, `url TEXT NULL`, `apply_url TEXT NULL`,
  - `link_kind TEXT NOT NULL`, `source_type TEXT NOT NULL`, `skills_json TEXT NOT NULL DEFAULT '[]'`,
  - `seniority TEXT NULL`, `salary_json TEXT NULL`, `remote_confidence TEXT NOT NULL DEFAULT 'unknown'`,
  - `provenance_json TEXT NOT NULL DEFAULT '{}'`, `updated_at TEXT NOT NULL`,
  - `UNIQUE (source, source_id)`; index `(updated_at)`.
- `profile_matches`:
  - `run_id TEXT NOT NULL REFERENCES scan_runs(id) ON DELETE CASCADE`, `profile_id TEXT NOT NULL REFERENCES profiles(id) ON DELETE CASCADE`,
  - `account_id TEXT NOT NULL REFERENCES accounts(id) ON DELETE CASCADE`, `job_id TEXT NOT NULL REFERENCES jobs(job_id) ON DELETE CASCADE`,
  - `rank INTEGER NOT NULL`, `flags_json TEXT NOT NULL DEFAULT '[]'`, `matched_skills_json TEXT NOT NULL DEFAULT '[]'`,
  - `matched_titles_json TEXT NOT NULL DEFAULT '[]'`,
  - `llm_fit TEXT NULL CHECK (llm_fit IN ('strong','possible','weak') OR llm_fit IS NULL)`,
  - `llm_relevance INTEGER NULL CHECK (llm_relevance IS NULL OR (llm_relevance BETWEEN 0 AND 100))`,
  - `llm_summary TEXT NULL`, `created_at TEXT NOT NULL`,
  - `PRIMARY KEY (run_id, profile_id, job_id)`; index `(account_id, profile_id, run_id)`, `(profile_id, job_id)`.
- `source_query_cache` (cache respons publik; non-PII; dihapus retensi):
  - `cache_key TEXT PRIMARY KEY` (SHA-256 `source|query_json`), `source TEXT NOT NULL`, `query_json TEXT NOT NULL`,
  - `response_body TEXT NOT NULL` (JSON mentah publik, maks 5 MiB), `fetched_at TEXT NOT NULL`, `expires_at TEXT NOT NULL`;
  - index `(expires_at)`.
- Semua tabel ber-`account_id` wajib difilter `account_id` di repository; `jobs`/`source_query_cache` publik tapi hanya bisa ditulis lewat service internal (bukan API user).

---

## 6. Interface Contracts

### 6.1 Allowlist & outbound HTTP (`sources/allowlist.py`, `http.py`)

```python
@dataclass(frozen=True)
class SourceCapabilities:
    name: str
    allowed_hosts: frozenset[str]
    allowed_paths: tuple[str, ...]            # path exact/prefix yang diizinkan
    mandatory_params: Mapping[str, str]
    allowed_params: frozenset[str]
    max_response_bytes: int = 5 * 1024 * 1024
    allowed_content_types: frozenset[str] = frozenset({"application/json", "text/plain"})
    rate_limit_per_minute: int = 60

def validate_outbound_url(url: str, capabilities: SourceCapabilities, *, resolver=getaddrinfo) -> str: ...
```

- Aturan URL: scheme `https`; hostname lowercase exact match `allowed_hosts`; path exact/prefix `allowed_paths`; tanpa userinfo/port non-default (443); tanpa fragment; query params untuk freehire hanya dari `allowed_params` + `mandatory_params` (semua nilai string tervalidasi).
- DNS/IP guard: resolve hostname (`socket.getaddrinfo`, resolver injectable untuk test); semua alamat IP hasil resolve harus `ip.is_global` true (tolak private/loopback/link-local/reserved/multicast/unspecified); gagal resolve → error `SourceNetworkError`; resolve sekali dan pin koneksi ke IP tervalidasi (tanpa resolusi kedua; test resolver-switch); tidak follow redirect (3xx tidak diikuti).
- `http_get` membaca body maks `max_response_bytes + 1`; tolak jika melebihi; validasi `content-type` awal ada di allowlist (abaikan parameter charset); timeout 20s; User-Agent `remote-jobs-agent/{version} (V0 dry-run; read-only; no auto-submit)` (atau varian web yang menyebut proyek); tidak ada POST/DELETE.
- V1 registry:
  - `freehire`: host `freehire.me`; path `/api/v1/jobs/search`; mandatory `work_mode=remote`, `source_type=ats`; allowed params `open_within_days, regions, countries, seniority, skills, skills_mode, salary_min, salary_currency, employment_type, company_type_exclude, limit`; content-type `application/json`; rate limit 60/min default (≤ official 300/min via env `RJA_FREEHIRE_MAX_REQUESTS_PER_MINUTE`, cap 300).
  - `zeroghostjobs`: host `raw.githubusercontent.com`; path `/zeroghostjobs/daily-remote-tech-jobs/main/jobs.json`; no params; rate limit 10/min; content-type `application/json` atau `text/plain`.
  - Host/path lain (termasuk `freehire.me/api/v1/go/*`, `freehire.me/api/v1/data/jobs/*`, ATS publik) ditolak di V1 sampai adapter/spec fase berikut diizinkan secara eksplisit.
- Build URL helper hanya dari registry capabilities; tidak pernah fetch URL dari user/LLM/LLM output; `apply_url` hanya disimpan/ditampilkan, tidak di-fetch.

### 6.2 Rate limiter & cache (`sources/rate_limit.py`, scan)

- `RateLimiter` per source (token bucket, `clock` injectable): default freehire 60 req/60s, zeroghostjobs 10 req/60s; melacak `remaining`; bila limit tercapai → `RateLimitError` dengan retry-after; 429 dari source → catat `rate_limited`, hormati `Retry-After` (jika ≤5s tunggu sekali? V1: **tidak sleep di request; tandai gagal dan hentikan fetch source itu dalam run**, cooldown disimpan in-memory/DB? cukup in-memory per proses; scheduler berikutnya menghormati; test fake clock).
- Cache `source_query_cache`: TTL default **5 menit** (`RJA_SOURCE_CACHE_TTL_SECONDS`, 0 = off untuk test/offline fixture); hanya sumber live; fixture/offline tidak menulis cache; key SHA-256(source|canonical query_json); hit → `status=skipped_cache`, tidak network; cache dihapus oleh `privacy-data`/retensi (expired rows) dan saat akun? cache publik global; expired cleanup.
- Coalescing per run: `profile_matches` run wajib; query identik (same source+params) di-fetch sekali dan dipakai beberapa profile; zeroghostjobs satu fetch per run untuk semua profile; freehire satu fetch per unique query (per profile) dibatasi `max_source_requests` default 20 per run (env `RJA_MAX_SOURCE_REQUESTS_PER_RUN`, 1..60); jika melebihi → profile sisanya ditandai `partial` + warning `request_budget_exceeded` (tidak fetch).

### 6.3 Freehire query planning & v2 mapping (`services/scan.py`, `sources/freehire.py`)

- Deterministic params dari criteria (existing `build_search_params` extended):
  - Mandatory `work_mode=remote`, `source_type=ats`; `open_within_days=max_age_days` (jika ada);
  - `regions`, `countries`, `seniority`, `skills`/`skills_mode` (skills_all→and, else skills_any OR), `company_type_exclude=agency,outstaff` bila `exclude_agencies`;
  - v2: `salary_min`/`salary_currency` hanya jika `salary_currency` ∈ `{USD,EUR,GBP,RUB}` (didokumentasikan freehire; currency lain → hanya local filter); `employment_type` join comma; `limit = min(100, criteria.limit * 3)`.
  - Local post-filter tetap otoritatif untuk semua criteria (termasuk title/skills/age/location/exclusions/salary local).
- LLM planner: bila profile `llm_settings.enabled` dan provider tersedia, `AgentService.plan_query(account_id, profile_id, source="freehire")`; output divalidasi ulang terhadap `SourceCapabilities` + merge mandatory params; planner **tidak boleh** menghapus/mengubah mandatory, menambah key asing, atau memakai `q`/URL; nilai planner untuk key yang diizinkan boleh menambah/mengganti filter opsional (dicatat `query_source="llm"`); invalid/unavailable → fallback deterministik. Untuk zeroghostjobs planner tidak dipakai (`filters` kosong, satu fetch shared).
- Error/warnings: `FetchResult.warnings`/`meta.ignored_params`/`rate_limit` disimpan ke `scan_fetches` dan ditampilkan di run detail/UI; 429/HTTP error/malformed JSON/response terlalu besar → `status=failed`/`rate_limited`, `error_code`; run `partial` bila sebagian profile/fetch gagal, `failed` bila semua gagal.

### 6.4 Pipeline criteria v2 (`pipeline.py`, `models.py`)

- Tambah `Flag` values: `SALARY_UNKNOWN`, `SALARY_BELOW_MIN`, `EMPLOYMENT_TYPE_MISMATCH`, `EMPLOYMENT_TYPE_UNKNOWN`, `COMPANY_EXCLUDED`, `KEYWORD_EXCLUDED`.
- Di `_annotate_and_filter` setelah skill/seniority:
  - `criteria.salary_min`: ambil `job.salary`; jika `None` atau currency tidak sama (case-insensitive) → `add_flag(SALARY_UNKNOWN)` (keep); jika `salary.max`/`salary.min` diketahui < `salary_min` → `add_flag(SALARY_BELOW_MIN)` + exclude; jika batas atas tidak diketahui tapi batas bawah ≥ `salary_min` → keep (conservative).
  - `criteria.employment_type`: ambil provenance `enrichment.employment_type` (atau `provenance.employment_type`); lowercase; jika ada dan tidak di criteria → `EMPLOYMENT_TYPE_MISMATCH` exclude; jika kosong → `EMPLOYMENT_TYPE_UNKNOWN` keep flag.
  - `criteria.exclude_companies`: lowercase substring match pada company → `COMPANY_EXCLUDED` exclude.
  - `criteria.exclude_keywords`: lowercase substring match pada `title + company + location + skills` → `KEYWORD_EXCLUDED` exclude.
- Ranking/dedupe/flags V0 tidak berubah; unit test V0 tetap lulus; test v2 baru.
- `report.py`/UI flags otomatis menampilkan flag baru; markdown draft mencantumkan flags/caveat.

### 6.5 `ScanService` (`services/scan.py`)

```python
@dataclass(frozen=True)
class ScanRunResult:
    run_id: str
    status: Literal["succeeded","partial","failed"]
    profile_stats: dict[str, dict]
    warnings: list[str]
    error_code: str | None

class ScanService:
    def start_scan(self, account_id: str, *, profile_ids: list[str] | None = None,
                   trigger: Literal["manual","schedule"] = "manual",
                   now: datetime | None = None) -> ScanRunResult: ...
    def get_run(self, account_id: str, run_id: str) -> ScanRunDetail: ...          # 404 lintas akun
    def latest_matches(self, account_id: str, profile_id: str) -> list[MatchedJob]: ...
    def list_runs(self, account_id: str, *, page: PageQuery) -> Page[ScanRunSummary]: ...
```

- Validasi profile milik `account_id`; jika `profile_ids` None → semua profile aktif non-archived akun; jika tidak ada profile → 400/error `no_profiles`; profile lintas akun → 404.
- Alur: buat `scan_runs` running → untuk tiap profile tentukan query (LLM opsional/fallback) → fetch/cache/rate limit → normalize/upsert jobs → jalankan `run_pipeline` (as_of=run time) → simpan `profile_matches` (rank, flags, matched skills/titles) → LLM `explain_matches` opsional untuk matched jobs (batch ≤10, dibatasi budget; insights divalidasi; attach llm fields; jika `ranking_enabled` urutkan ulang `(-llm_relevance, rank_deterministik)`; jika tidak fallback rank deterministik) → update `scan_run_profiles`/`scan_runs` status/stat/warnings → selesai.
- `MatchedJob` DTO: `job: Job` (model V0), `rank`, `flags`, `matched_skills`, `matched_titles`, `llm_fit/relevance/summary`, `run_id`; tidak mengembalikan `profile_job_state` (milik review-tracker).
- Error boundaries: profil/akun isolation; error fetch tidak melempar ke UI tanpa `ScanRunResult`; service mengembalikan status failed/partial; exception internal hanya error_code/log non-PII; tidak ada deadlock/timeout tanpa batas (network timeout 20s; fetch count budget). Scan memakai lease DB per akun (scan lock 60 menit), memulihkan run `running` >1 jam sebagai `failed`/`stale_run_recovered`, dan menandai run gagal bila terjadi exception; `RateLimiter` thread-safe.
- Scan routes (`web/scan_routes.py`): `POST /profiles/{profile_id}/scan` (session+CSRF) → panggil start_scan untuk profile itu (manual) → redirect 303 `/profiles/{profile_id}/inbox` atau `/runs/{run_id}` (pilih `/runs/{run_id}` agar warning/stats terlihat; tombol "Open inbox" di sana); `POST /profiles/scan-all` untuk semua profile akun; `GET /runs/{run_id}` halaman ringkasan run (per profile stats, source queries/fetches, warnings/caveats, rate-limit, error, LLM used/fallback) — paginated bila perlu; semua HTML i18n, loading state (button disabled saat request via JS progressive), error state; lintas akun 404. `GET /profiles/{id}/inbox` milik `review-tracker`.

---

## 7. Code Style

- Ikuti `SPEC-foundation.md` §6; `sources/` hanya I/O + parsing; `services/scan.py` orkestrasi; `pipeline.py` pure/deterministik tanpa I/O; tidak ada network di pipeline.
- Source response diperlakukan untrusted: validasi JSON shape via parser V0 (sudah ada), batas ukuran, escape output di template (autoescape), jangan pernah `|safe` job description/title.
- Contoh rate-limit/allowlist call:

```python
caps = registry.get(source)
url = build_search_url(caps, params)              # hanya param allowlist + mandatory
validate_outbound_url(url, caps)                  # https + host/path + IP global
body = fetch_limited(http_get, url, caps, timeout=20)
```

---

## 8. Testing Strategy

- Allowlist/anti-SSRF (fake resolver/transport, no network): host/path salah/HTTP/userinfo/port/redirect ditolak; IP private/loopback/link-local/metadata/IPv6 ULA ditolak; DNS resolve campuran publik+privat ditolak; resolver-switch membuktikan hanya satu resolusi dan koneksi ke IP tervalidasi; parameter asing ditolak; body terlalu besar/content-type salah ditolak; URL `/api/v1/go/` dan `/data/jobs/*` selalu ditolak; `apply_url` tidak pernah di-fetch.
- Adapter/fixture: freehire/zeroghostjobs existing fixture tests tetap lulus; `fetch_query`/params v2 mapping; ignored_params/rate-limit/429 surfaced; no network default; offline/fixture mode tidak menulis cache.
- Rate limiter/coalescing/cache: token bucket fake clock; 429 stop; identical query coalesced; zeroghostjobs shared; `max_source_requests` cap partial; cache TTL hit/expired; fixture bypass cache.
- Pipeline v2: salary known below → exclude; salary unknown/currency mismatch → keep `salary_unknown`; employment type mismatch/unknown; exclude companies/keywords; V0 tests tetap lulus; flags deterministic.
- Orchestrator with fake providers/adapters: multiple profiles same account isolated; profile akun lain 404; run stats/warnings persisted; failed fetch partial/failed; LLM planner valid used, invalid/off fallback deterministic; LLM insights attached only valid job_ids, ranking only if enabled; repo DB tidak menyimpan secret/prompt.
- Routes: scan button CSRF/session; cross-account 404; run detail i18n shows warnings/ignored_params/rate limit/errors; audit `web-design-guidelines`.
- Live source smoke opt-in only (`REMOTE_JOBS_AGENT_LIVE_SMOKE=1`), no CI; default suite 0 network.

---

## 9. Boundaries

- **Always do:** pakai allowlist/registry + `validate_outbound_url`; hormati rate limit/User-Agent; catat warnings/ignored_params/rate-limit/error di run; pipeline deterministik lokal otoritatif; validasi output LLM; isolasi `account_id`; fixture-first test offline; i18n + web guidelines untuk UI.
- **Ask first:** menambah host/sumber/endpoint baru (termasuk ATS publik), mengubah rate limit/cache/budget request, mengubah mapping criteria v2, menambah dependency HTTP/parser, mengubah schema scan/jobs/matches, mengubah kebijakan retry/429.
- **Never do:** fetch `/api/v1/go/`, `/data/jobs/*`, HTML scraping, POST ke sumber/employer, submit/akun ATS, bypass rate limit/robots/ToS, fetch URL dari user/LLM, menyimpan secret/prompt di run/jobs, membiarkan LLM mengubah eligibility/flags, commit fixture/data nyata ber-PII.

---

## 10. Success Criteria

1. Registry V1 hanya mengizinkan freehire `/api/v1/jobs/search` dan zeroghostjobs `jobs.json`; allowlist/anti-SSRF menolak semua kasus host/path/IP/redirect/param/ukuran invalid di test.
2. Scan satu akun dengan banyak profile: fetch query per profile (coalesced bila identik), zeroghostjobs shared, rate limit/429/error tercatat; `profile_matches` terisolasi per profile/akun; run detail menampilkan warnings/`ignored_params`/rate-limit/caveat.
3. Criteria v2 filtering + flags bekerja deterministik dan V0 tests tetap lulus; freehire mapping v2 hanya mengirim param terdokumentasi; local filter otoritatif.
4. LLM planner opsional tervalidasi (fallback deterministik); insight/ranking hanya untuk job valid, tidak mengubah flags/eligibility; tidak ada prompt/secret di DB/log.
5. Routes scan/run detail lolos auth/CSRF/isolation/i18n/web-design-guidelines; tidak ada endpoint submit; offline tests 0 network.
6. `uv run pytest` dan `uv run ruff check .` lulus; live source smoke opt-in manual.

---

## 11. Out of Scope (Deferred)

- Adapter read-only ATS publik tambahan (Greenhouse/Ashby/Lever/SmartRecruiters) — deferred sampai spec delta/adapter terpisah; saat ini hanya freehire + zeroghostjobs.
- Pagination multi-halaman freehire/offset crawling (V1 single bounded page per query; `offset` nginx limit dihindari).
- Background job queue/worker async di luar scheduler; streaming progress; browser automation; submit.
- Scraping HTML/aggregator selain API publik; paid freehire plan.
- LLM tool-calling bebas atau fetch URL dari output LLM.

---

## 12. Open Questions

- **Tidak ada pertanyaan blocking.** Asumsi: V1 melakukan satu halaman bounded per query freehire per profile/run (cap request per run) sehingga sampel bisa terbatas; jika user butuh coverage lebih dalam, delta spec fase berikut bisa menambah pagination/offset terkontrol dengan rate limit; `salary_currency` freehire yang didukung saat ini `USD/EUR/GBP/RUB` (verifikasi docs saat implementasi; currency lain tetap local-only).
