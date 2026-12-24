# Docs & repo verification — 2026-12-24

> **Historical snapshot (2026-12-24).** This file records docs/repository verification
> as of that date/commit, not a current contract. Current guides: [docs index](../README.md),
> [architecture](../architecture.md), [user-flow](../user-flow.md); counts/labels may have
> changed since this snapshot.

Scope: documentation sync requested for the whole repo (README rewritten as a full
E2E/operations guide, current docs and specs aligned to implemented code, historical
research/plans/audits clearly marked) plus repository-publication readiness.

## Fresh verification

- `uv run ruff check .` → All checks passed!
- `uv run pytest -q -o addopts=""` → **210 passed, 2 skipped** (offline default;
  2 opt-in live smoke tests skipped). Includes `tests/test_docs_consistency.py`:
  every config env var and all 28 flags documented in README; migration count
  matches the repository (10); local file links resolve across current docs,
  specs, tasks, and historical snapshots; module specs are not marked Proposed;
  dated research/plans/audits carry historical-snapshot banners.
- `uv run python scripts/live_transport_smoke.py` → SMTP STARTTLS + HTTPS webhook
  HMAC checks pass; final line `live_transport_smoke: PASS`.
- Offline CLI documented walkthrough verified: `validate-criteria`,
  `search --fixture ... --as-of ...`, `preview-draft --profile examples/...`,
  `maintenance --once` all execute without network.
- Working-tree scan for private host path/IP patterns → none in tracked docs
  (`docs/operations.md` uses placeholders; deployment env files remain outside
  git, mode `600`). Old history still has one pre-sanitization commit; repository
  is private unless history is rewritten. `.gitignore` still excludes `.env*`, `*.env`,
  `opencode-go.env`, `service.env`, `data/`, `profiles/`, `out/`, CV/data dirs,
  criteria/profile files.
- Browser/axe audit evidence retained from the final UI verification:
  `docs/audits/browser-ui-audit-2026-12-23.md` and
  `docs/audits/ui-polish-audit-2026-12-24.md` (0 axe violations, no unexpected
  console errors; final counts in the follow-up section).
- Service health after final code deploy: `systemctl --user is-active
  remote-jobs-agent.service` → `active`; `/healthz` →
  `{"status":"ok","version":"0.1.0","db":"ok"}` (deployment host details kept out
  of git; use placeholders in `docs/operations.md`).

## Documentation changes verified

- `README.md`: overview, safety contract, quick start (web + CLI), complete
  end-to-end flow (first-run/login/locale, preferences, scan, inbox/evidence,
  drafts, tracker, delivery/digests, privacy/export/delete, errors), CLI
  reference, criteria v1/v2 + strict ISO membership, sources/caveats + all 28
  flags, optional AI, scheduler/delivery, security/privacy/data, full config env
  table, testing/CI/smoke, operations link, layout, scope/deferred, troubleshooting,
  docs index, license note.
- `docs/README.md`: current guides vs dated historical snapshots index.
- `docs/CONTEXT.md`, `docs/architecture.md`, `docs/operations.md` (generic
  placeholders instead of host-private values), `docs/brand.md`,
  `docs/live-smoke.md`, `docs/user-flow.md`: aligned to implemented V1.3 code,
  labels, limits, routes, retention, and tests.
- `spec/SPEC-*.md` + `spec/capability-map.md`: statuses implemented; actual test
  commands/files; no HTMX claims; 6 MiB body ceiling, 60s/300s outbox backoff,
  typed `DELETE` confirmation; V1.1/V1.2/V1.3 delta notes.
- `tasks/plan.md`, `AGENTS.md`: updated current phase, reading order, safety/docs
  rules, completed UI polish/hardening/docs slices.
- `.github/workflows/ci.yml`: least-privilege `contents: read`, 10-minute job
  timeout; Python 3.12, `uv sync --locked`, ruff, pytest.
- Dated `docs/research/*`, `docs/plans/*`, `docs/audits/*`: each carries a
  Historical snapshot banner linking to current docs; original evidence preserved.

## GitHub publication

- Repository: `github.com/momokii/remote-jobs-agent` (**private**; kept private
  because earlier git history includes the pre-sanitization host path/IP in
  `docs/operations.md`, while the current tree is clean. History was not
  rewritten. Change visibility only after deciding whether to rewrite history).
- Branch pushed: `main` with full commit history; remote `origin` configured;
  verified HEAD matches `git ls-remote origin main` / GitHub repo metadata.
- Secrets/PII: none in tracked/current files; env/key files stay outside git at
  mode `600`. Full-history pattern scan found no API keys, tokens, or private
  keys (only synthetic test passwords). History still contains the old
  host-private path/Tailscale IP removed from `docs/operations.md`; therefore the
  repository is intentionally private unless history is rewritten.
