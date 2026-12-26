# Public docs, diagrams, and browser E2E audit — 2026-12-26

> **Historical snapshot (2026-12-26).** This file records documentation/E2E
> verification at this date/commit, not a current contract. Current guides:
> [`docs/README.md`](../README.md), [`README.md`](../../README.md),
> [`docs/live-smoke.md`](../live-smoke.md).

**Scope:** make the public repository understandable end-to-end for humans and other
agents, update README/current docs for the public/MIT release, add visual diagrams,
and close the real-browser E2E gap identified in
`docs/research/readme-e2e-docs-review-2026-12-26.md`.

## Changes

- README: CI/MIT badges, repo/docs/contributing/security links, Mermaid architecture
  and E2E flow diagrams, expanded E2E narrative, consolidated E2E test matrix,
  accurate browser-audit vs historical audit scope, updated repo layout and
  verification/release-gate commands, contributing/security section, MIT/public
  status cleanup.
- Added `CONTRIBUTING.md`, `SECURITY.md`; linked from README/docs index.
- Added `tools/browser-audit/e2e.mjs` and `--empty` mode in
  `scripts/browser_fixture_server.py`; CI `browser-audit` job now runs both axe audit
  and fresh first-run browser E2E. Browser E2E covers `/setup` owner creation →
  profile/criteria/identity/encrypted PDF upload → fixture scan → inbox → evidence +
  save → review-only draft + Markdown download → tracker → digest → password-
  reauthenticated ZIP export → EN/ID locale switch → logout → wrong-password alert →
  correct login.
- Updated `docs/live-smoke.md`, `docs/README.md`, `docs/CONTEXT.md`,
  `docs/architecture.md`, `docs/operations.md`, `AGENTS.md`, `tasks/plan.md`,
  `spec/capability-map.md`; docs consistency test checks README diagrams/E2E/public
  files.

## Verification evidence

Local evidence at this change set (2026-12-26):
- `uv run ruff check .` → All checks passed.
- `uv run pytest -q -o addopts=""` → **264 passed, 2 skipped**; docs consistency
  (`tests/test_docs_consistency.py`) → 7 passed.
- `tools/browser-audit/audit.mjs` against seeded synthetic fixture server → 8 axe
  page probes, **0 violations**, console errors `[]`.
- `tools/browser-audit/e2e.mjs` against `scripts/browser_fixture_server.py --empty`
  → setup → profile/criteria/identity/resume → scan → inbox/evidence/save → draft +
  Markdown download → tracker → digest → ZIP export → EN/ID locale → logout →
  wrong-password alert → login; **browser_e2e: PASS**, console errors `[]`.
- `uv build --out-dir /tmp/rja-dist-final` + `scripts/verify_wheel.py` → PASS (wheel +
  sdist, 10 migrations, templates/static, LICENSE, `License-Expression: MIT`);
  `uv run remote-jobs-agent --help` → OK.
- Opt-in live read-only source smoke → 2 passed; local TLS transport smoke → PASS;
  `scripts/secret_scan.py` working tree + `--history` → PASS; `pip-audit` → no known
  vulnerabilities; `npm audit --prefix tools/browser-audit` → 0 vulnerabilities.
- CI `checks` (+ npm audit/wheel build) and `browser-audit` (+ axe audit/fresh
  first-run E2E) status verified on GitHub Actions for the final push; existing
  systemd service remained active with `/healthz` OK (docs/tooling change only).

## Code-review follow-ups (same day)

- **Standards:** added `CONTRIBUTING.md`/`SECURITY.md` to docs consistency link checks;
  `scripts/verify_wheel.py` derives expected migration count, verifies sdist contents,
  narrows exceptions, and has a synthetic failure test; CI installs the built wheel
  into a throwaway venv for CLI `--help` smoke; E2E focus wait uses a condition; E2E
  runs with real CSP enforcement (no bypass).
- **Spec:** corrected scan semantics (freehire once per unique profile query + shared
  zeroghostjobs fetch; `RJA_MAX_SOURCE_REQUESTS_PER_RUN` caps freehire only), marked
  `RJA_ENV` reserved/validation-only and removed it from the service env example,
  documented offline fixture server/credentials and that CLI `--fixture` is CLI-only,
  added route-by-route/status-action tables + known limitations + expanded
  troubleshooting, documented account-delete typed `DELETE`/export plaintext/cooldown/
  channel metadata/consent effects, retitled/split `docs/live-smoke.md` into manual
  live vs offline/CI checks, fixed CLI `validate-criteria` help text to v1/v2, and
  labeled `docs/user-flow.md` as Indonesian narrative + bilingual flag labels.

## Residual manual/external scope

Real SMTP/webhook/TLS, live OpenCode Go review, human usability/native Indonesian,
screen-reader/keyboard, Firefox/Safari/real devices, real-data host backup/key-loss
drill, and deferred product scope (V2/T8 submission, paid freehire links, extra ATS
adapters, hosted multi-user, SMTP invite/password reset, async scans, multi-worker
scheduler, push/SMS) remain out of scope for this change. No zero-risk claim.
