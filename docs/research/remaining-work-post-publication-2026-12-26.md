# Remaining work after public release — 2026-12-26

> **Historical snapshot (2026-12-26).** This file records an independent
> post-publication audit at HEAD `31acd9c`, not a current contract. Current guides:
> `docs/README.md`, `docs/CONTEXT.md`, `README.md`.

**Question:** After V1.5 hardening and the public MIT release, is anything left to do
besides manual testing/UAT?

**Snapshot:** Repository `momokii/remote-jobs-agent`, branch `main`, HEAD
`31acd9cb7c3f8eb2025f295eba3ae13eea1ab9ff` (2026-12-26), working tree clean;
`origin/main` matches and `git ls-remote origin` shows no tags (`git status --short
--branch`, `git ls-remote origin`). No code, config, or GitHub state was changed in
this audit; only this note was written. Host-private paths/IPs, credentials, and user
data are omitted, and all `file:line` references are against HEAD `31acd9c`.

**Method / primary sources inspected:** `README.md`, `docs/CONTEXT.md`,
`docs/README.md`, `docs/live-smoke.md`, `docs/operations.md`, `docs/audits/*.md`,
`tasks/plan.md`, `spec/*.md`, source and test tree (including route list),
`scripts/*.py`, `tools/browser-audit/*`, `.github/workflows/ci.yml`,
`.github/dependabot.yml`, `pyproject.toml`, `uv.lock`, `LICENSE`, `AGENTS.md`;
read-only live GitHub state via `gh` / REST (`repo`, PRs, Actions runs/logs,
branch protection, rulesets, Actions permissions, tags, releases, community profile,
security settings), and local verification commands listed below. GitHub queries
were read-only; no live job-source, LLM, SMTP, webhook, or real-data backup call was
made. This is an audit, not a penetration test or zero-risk claim.

---

## 1. Verdict

**No functional code or offline-verification blocker was found at HEAD, but the
repository is not "all done" beyond manual UAT: category (c) has concrete automatable
release/engineering tasks still open.** The V1.5 code baseline is green and the
public release itself (MIT `LICENSE`, sanitized history, CI) is in place. What
remains besides manual UAT is mostly publication/governance and CI/test-harness
hygiene:

- **Category (c) — automatable and unfinished (yes):** four open Dependabot PRs;
  public-repo security features and merge protections disabled/unset; packaging
  metadata incomplete and package build not checked in CI; `npm audit` not in CI;
  committed browser/axe harness covers fewer routes/states than README's coverage
  claim; optional release/community metadata missing.
- **Category (b) — intentionally deferred/blocked (yes):** V2/T8 real submission,
  paid freehire links, extra ATS adapters, hosted multi-tenant, SMTP invite/password
  reset, async scan progress, SMS/push, multi-worker scheduler.
- **Category (a) — genuinely manual/external-only (yes):** human usability,
  screen-reader/keyboard, native Indonesian review, Firefox/Safari/device matrix,
  live OpenCode review, real external SMTP/webhook/TLS, real-data host
  backup/key-loss/rotation drill, opt-in live source smoke.
- **Category (d) — none:** not applicable because category (c) is non-empty.

**Practical bottom line:** controlled UAT can proceed now; do not claim "public
release hygiene is complete" until at least the P1/P2 items in §3 are closed.

---

## 2. Verified baseline (local + CI + remote state)

All commands below were run from the repo root at HEAD `31acd9c` on 2026-12-26 UTC.

| Check | Result | Evidence |
|---|---|---|
| Working tree / remote HEAD | Clean `## main...origin/main`; local and remote `main` = `31acd9cb7c3f8eb2025f295eba3ae13eea1ab9ff` | `git status --short --branch`, `git ls-remote origin`; 87 local commits (`git rev-list --count HEAD`) |
| Remote history surface | `origin` has `main`, four `dependabot/*` branches, four `refs/pull/{1..4}/{head,merge}`; no tags/old refs | `git ls-remote origin`; `gh api repos/momokii/remote-jobs-agent/tags` → `[]`; old SHA check `gh api .../commits/cd141ce` → HTTP 422 "No commit found" |
| Lint | `All checks passed!` | `uv run ruff check .` |
| Offline tests | **261 passed, 2 skipped** in 26.91s | `uv run pytest -o addopts="" -q`; the 2 skips are opt-in live smoke tests (`tests/test_live_smoke.py:16-21`) |
| Secret scan (tree/history) | PASS (213 tracked files) / PASS | `uv run python scripts/secret_scan.py`, `uv run python scripts/secret_scan.py --history` |
| Local TLS transport smoke | PASS (`EMAIL_SMTP_TLS_OK`, `WEBHOOK_HTTPS_HMAC_OK`) | `uv run python scripts/live_transport_smoke.py` |
| Dependency audits | `pip-audit`: no known vulnerabilities (own package not on PyPI, so audited/skipped); `npm audit`: 0 vulnerabilities | `uv run pip-audit --progress-spinner off`; `npm audit --prefix tools/browser-audit` |
| Package build (local, not CI) | `uv build --out-dir /tmp/rja-dist` succeeded: wheel + sdist; wheel has 120 entries including templates, static, 10 migrations, and `LICENSE` | local command; `pyproject.toml:1-32`; wheel `METADATA` |
| Docs consistency | Passed as part of the 261-test suite; current guides do not claim repo is private/unlicensed; old SHAs appear only in dated historical snapshots | `tests/test_docs_consistency.py:52-88`; `docs/audits/history-and-host-hardening-2026-12-26.md:30-37` |
| Backup/restore drill | `tests/test_ops_scripts.py` round-trip/tamper/cleanup tests passed in suite. Direct invocation against an empty temp dir fails closed with `missing database`, matching documented precondition (existing DB + `.master.key` + encrypted record) | `scripts/backup_restore_drill.py:78-83`; `docs/operations.md:197-208`; real-data host drill not run |
| GitHub repo state | Public, MIT, default branch `main`, issues enabled, wiki/pages/discussions off, homepage null, 0 stars/forks, 0 issues (open PRs counted separately) | `gh repo view momokii/remote-jobs-agent --json ...`; `gh api repos/momokii/remote-jobs-agent` |
| Latest CI run on HEAD | **Success**, both jobs (`checks`, `browser-audit`) | GitHub Actions run https://github.com/momokii/remote-jobs-agent/actions/runs/51965384418 (`gh run view ...`). Browser log: 8 `AXE ... violations: 0`, `console_errors []`, `axe_violations []`; checks log: TLS smoke PASS, secret scans PASS, pip-audit clean. |
| Open PRs / issues | 4 open Dependabot PRs (#1–#4), no other PRs, no issues | `gh pr list -R momokii/remote-jobs-agent --state all`; `gh issue list ... --state all` → `[]` |

**Not verified here / caveats:** The two opt-in live source tests were skipped and
were not re-run; `pip-audit` cannot audit the unpublished local package itself. A
fresh remote clone was not re-created; history was verified by local
`secret_scan.py --history`, local `git ls-remote`, and GitHub's 422 on old SHA
`cd141ce`. `uv build` was run locally only (not installed into an isolated env);
wheel contents/metadata were inspected. Dependabot/secret-scanning alert contents
cannot be listed because those features are disabled (§3.2). GitHub PR
`mergeable` returned `UNKNOWN` at query time; no merge was attempted.

---

## 3. Category (c) — automatable engineering/release tasks still open

### P1 — Community/release hygiene visible on GitHub today

1. **Merge/update the four open Dependabot PRs (all green CI on PR heads).**
   - PR #1 https://github.com/momokii/remote-jobs-agent/pull/1 —
     `actions/checkout` 5.1.0 → 7.0.1 (`.github/workflows/ci.yml`, 2 lines).
   - PR #2 https://github.com/momokii/remote-jobs-agent/pull/2 —
     `actions/setup-node` 5.0.0 → 7.2.0 (`.github/workflows/ci.yml`, 1 line).
   - PR #3 https://github.com/momokii/remote-jobs-agent/pull/3 —
     Playwright 1.66.0 → 1.66.1 in `tools/browser-audit` (`package.json` +
     `package-lock.json`).
   - PR #4 https://github.com/momokii/remote-jobs-agent/pull/4 —
     FastAPI 0.168.3 → 0.168.4 (`uv.lock`).
   - Evidence: `gh pr list --state all` (created 2026-12-26 14:57–14:58 UTC, all
     `OPEN`, non-draft); `gh pr view <n> --json files,...` shows only the intended
     dependency/workflow files; all four PR runs completed `success` in both `checks`
     and `browser-audit` (`gh run view 51964593067 / 51964599138 / 51964643924 /
     51964662275 --json jobs`). Local remote-tracking branches share merge-base
     `5589a5776cc859d2d2eeb2dcc708e61f8895214f` (behind current `main`); use a normal
     merge/squash to retain later main commits, and re-check the major-version action
     jumps (CI green is evidence, not proof of zero behavior change). Current pins
     are at `.github/workflows/ci.yml:16,34,38`; Dependabot watches uv/Actions/npm
     at `.github/dependabot.yml:1-14`.

2. **Enable public-repository security features and merge gates (currently off).**
   Verified via GitHub API on 2026-12-26:
   - `security_and_analysis` reports `dependabot_security_updates: disabled`,
     `secret_scanning: disabled`, `secret_scanning_push_protection: disabled`,
     `secret_scanning_non_provider_patterns: disabled`,
     `secret_scanning_validity_checks: disabled`
     (`gh api repos/momokii/remote-jobs-agent`). `dependabot/alerts` returns HTTP 403
     "Dependabot alerts are disabled"; `secret-scanning/alerts` returns HTTP 404
     "Secret scanning is disabled"; vulnerability-alerts returns 404.
   - `branches/main/protection` returns 404 "Branch not protected";
     `branches/main` reports `"protected": false`; `rulesets` returns `[]`.
     So `main` can receive direct pushes/merges without required CI checks.
   - `delete_branch_on_merge` is `false` (open PR branches will linger after merge);
     Actions `sha_pinning_required` is `false` and `allowed_actions: all` even though
     the workflow pins action SHAs; `default_workflow_permissions: read` and
     `can_approve_pull_request_reviews: false` are already good, and
     `.github/workflows/ci.yml:3-4` sets read-only `contents`.
   - Action: enable Dependabot alerts/security updates, secret scanning + push
     protection, and a `main` ruleset/branch protection requiring the `checks` and
     `browser-audit` jobs (and optionally SHA-pinned actions); turn on
     `delete_branch_on_merge`. These are admin/API toggles, not manual UAT, and their
     current disabled state means absence of alerts is **not** evidence of zero
     alerts.

### P2 — CI, packaging, and test-harness gaps

3. **Packaging metadata is incomplete and the package build is not gate-tested.**
   - `pyproject.toml:1-17` has name/version/description/readme/requires-python/deps
     and script entry point, but no `license` expression/`license-files`, authors,
     classifiers, or `[project.urls]`. Local `uv build --out-dir /tmp/rja-dist`
     succeeded; the wheel includes `LICENSE` and templates/static/migrations, and its
     `METADATA` has `License-File: LICENSE` but no `License:` field. (Hatchling is the
     build backend, `pyproject.toml:27-32`.)
   - `.github/workflows/ci.yml:12-28,30-56` runs sync/ruff/pytest/TLS smoke/secret
     scans/pip-audit and browser audit, but never `uv build`, wheel install, or a CLI
     smoke from the built artifact. `uv.lock` is locked and tested, yet broken wheel
     metadata/package data would ship unnoticed.
   - Action: add license/authors/URL metadata (e.g. PEP 639 `license = "MIT"`,
     `license-files = ["LICENSE"]`, repository URL), and add a CI step/job that runs
     `uv build`, installs the wheel into a throwaway env, and smoke-tests
     `remote-jobs-agent --help` (optionally `/healthz` via the fixture server).
     Version is currently duplicated in `pyproject.toml:3` and
     `src/remote_jobs_agent/__init__.py:3`; add a consistency test or single-source
     it.

4. **`npm audit` is documented as an automated check but is not run by CI.**
   - README lists `npm audit --prefix tools/browser-audit` under automated ops checks
     (`README.md:534-536`); local run reports 0 vulnerabilities. CI's browser job
     runs `npm ci --prefix tools/browser-audit` (`ci.yml:42`) and Playwright install
     + audit (`ci.yml:43-56`) but no `npm audit`. (The checks job runs `pip-audit` at
     `ci.yml:28`.) Add the npm audit step to `browser-audit`.

5. **Committed browser/axe harness coverage is narrower than README's coverage claim.**
   - README says Chromium/axe runs covered "dashboard, inbox, evidence, dossier,
     privacy, delivery, digest, field-error, delete-confirmation, error-page, and
     Indonesian states" and advertises the committed harness under
     `tools/browser-audit/` (`README.md:520-527`).
   - The committed `tools/browser-audit/audit.mjs` only navigates/audits dashboard,
     inbox, inbox+evidence, dossier, privacy, delivery at 1440×960 and
     dashboard/inbox at 390×844 (`audit.mjs:53-147`; verified in CI log run
     51965384418: exactly 8 `AXE` labels, all 0). It does not visit digest detail,
     delete confirmation, 404/error page, Indonesian locale, auth/setup/accounts,
     run detail, drafts, or tracker.
   - The additional states were checked earlier with throwaway `/tmp` scripts, not
     the committed harness: `docs/audits/ui-polish-audit-2026-12-24.md:29-32` names
     `/tmp/rja_browser_audit.mjs` and `/tmp/rja_polish_browser_check.mjs`, with
     results at lines 34-69. `docs/live-smoke.md:103-106` honestly distinguishes
     "previous audit runs" from the committed harness, but README does not.
   - The fixture server already seeds a digest and draft
     (`scripts/browser_fixture_server.py:94-98`), so expanding `audit.mjs` is
     automatable: add digest/draft/tracker/run-detail/404/field-error/delete-
     confirmation/ID-locale pages, and either keep README scoped to committed
     coverage or extend the harness to match it. CI already runs it on every push/PR
     (`ci.yml:30-56`).

### P3 — Optional release/community polish (not required by existing specs)

6. **No semantic tag/GitHub Release exists** (`gh api .../tags` → `[]`,
   `gh release list` empty). If 0.1.0 is intended as a versioned public release
   artifact rather than just a public repo snapshot, create a `v0.1.0` tag/Release
   (and optionally publish the built wheel only after item 3).
7. **GitHub community metadata is sparse:** community profile health is 42%;
   `code_of_conduct`, `contributing`, `issue_template`, `pull_request_template` are
   all null; repository topics are `[]` (API `community/profile`, `topics`). Optional
   for a personal public project, but worth adding `SECURITY.md`/`CONTRIBUTING.md`,
   issue/PR templates, and topics if outside contributions are welcome.
8. **Docs index:** this new note is not listed in `docs/README.md` because this task
   restricted edits to this file; add it to the research index in a follow-up doc
   change (`docs/README.md:73-90`). Existing docs consistency tests only enforce the
   banner and link validity (`tests/test_docs_consistency.py:52-88`).

---

## 4. Category (b) — intentionally deferred / blocked product scope

These are documented non-goals or blocked future work, not unfinished V1/V1.5 tasks:

- Real application submission (V2/T8), browser form automation, ATS account
  creation, CAPTCHA/OTP bypass, emailing employers/auto-submit — blocked on explicit
  user approval, real criteria/profile/consent, legal/ToS review, and a separate
  human-in-the-loop design (`tasks/plan.md:66-72`; `README.md:625-636`).
- Paid freehire plans/original employer links, additional public ATS adapters beyond
  freehire + zeroghostjobs, hosted multi-tenant deployment, SMTP invite/password
  reset, async scan progress/streaming, SMS/push, multi-worker scheduler
  (`docs/CONTEXT.md:98-103`; `README.md:631-634`; `docs/README.md:48-50`).
- Route review at HEAD found no apply/submit route; the safety contract remains
  review-only (`README.md:8-12`, `src/remote_jobs_agent/web/*_routes.py`).

---

## 5. Category (a) — genuinely manual/external-only checks

Not automatable in this repo/CI (some are already in docs as recommended manual
checks; none were executed in this audit):

- Opt-in live read-only source smoke (freehire + zeroghostjobs), skipped by default
  and absent from CI; command documented at `docs/live-smoke.md:8-16` and
  `tests/test_live_smoke.py:1-10`. **Not re-run here.**
- Human usability sessions with non-technical job seekers; screen-reader/keyboard
  WCAG pass (NVDA/VoiceOver); native Indonesian copy review; Firefox/Safari/real-
  device matrix; PWA/icon light/dark visual check (`README.md:537-540`;
  `docs/operations.md:309-315`; `docs/audits/readiness-completion-v1.5-2026-12-26.md:57-60`).
- Live OpenCode Go draft review; real external SMTP STARTTLS/SSL, HTTPS webhook,
  and reverse-proxy/TLS delivery (`docs/audits/readiness-completion-v1.5-2026-12-26.md:57-58`;
  `docs/CONTEXT.md:104-107`).
- Real-data host backup/restore/key-loss/master-key rotation drill and host-specific
  systemd sandboxing beyond what the host user manager accepts
  (`docs/operations.md:197-208,309-315`; `docs/audits/history-and-host-hardening-2026-12-26.md:39-56`).
- Future V2/T8 legal/ToS/approval decisions remain owner decisions, not engineering
  backlog (`tasks/plan.md:66-72`).

---

## 6. Bottom line / suggested order

1. Merge or rebase the four green Dependabot PRs (#1–#4); delete their branches.
2. Turn on Dependabot alerts/security updates, secret scanning + push protection,
   `delete_branch_on_merge`, and protect `main` requiring both CI jobs.
3. Add packaging metadata (MIT license field, authors, URLs) plus a CI build +
   wheel-install smoke; add `npm audit` to CI.
4. Extend the committed browser/axe harness (or correct README) so CI reproduces
   the digest/error/delete-confirmation/404/Indonesian coverage claim.
5. Optionally add tag/Release and community files/topics; then run the manual/UAT
   checklist in `docs/live-smoke.md` and `docs/operations.md`.
