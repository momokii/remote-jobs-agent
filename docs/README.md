# Documentation index — remote-jobs-agent

**Last verified against code:** 2026-12-26 (`main`, 264 passed + 2 skipped;
`ruff` clean; browser/axe audit + fresh first-run browser E2E PASS; secret scan/
pip-audit clean; backup/restore drill PASS). This file is the map: use it to
separate **current contracts/guides** from **dated historical snapshots**.

The code and tests are the final source of truth. If a current guide disagrees with
code, fix the guide (and add/adjust a test) in the same change. Dated research,
plans, and audit records are kept as evidence of what was true at that date/commit;
they are not current instructions.

## Current guides (keep in sync with code)

| Document | What it is | Update when |
|---|---|---|
| [`../README.md`](../README.md) | Project overview, setup, full end-to-end flow, CLI, configuration, testing, troubleshooting | Any user-visible capability, command, env var, or workflow changes |
| [`CONTEXT.md`](CONTEXT.md) | Current project context/state for new contributors and agents | Architecture/scope/status/test baseline changes |
| [`architecture.md`](architecture.md) | Current module seams, data ownership, flows, security/privacy boundaries | Modules, routes, storage, or boundaries change |
| [`user-flow.md`](user-flow.md) | Complete user journey, statuses, and dictionary for all 28 pipeline flags | UI copy/flows, statuses, flags, or safety behavior change |
| [`operations.md`](operations.md) | Generic deployment (systemd user + private network/TLS), backup/restore, logs, delivery, updates | Runtime/env/ops behavior changes |
| [`brand.md`](brand.md) | Waypoint mark, icon/PWA inventory, wiring, usage rules | Brand/icon/manifest changes |
| [`live-smoke.md`](live-smoke.md) | Manual/opt-in live source smoke + offline/CI TLS and browser audit/E2E procedures | Source/LLM/transport/browser smoke behavior changes |
| [`../tasks/plan.md`](../tasks/plan.md) | Completed task slices and blocked future work | Completing a slice/phase |
| [`../AGENTS.md`](../AGENTS.md) | Non-negotiable safety rules and engineering conventions for agents | Safety/conventions change |
| [`../CONTRIBUTING.md`](../CONTRIBUTING.md) | Public contribution workflow, local test commands, safety/privacy rules | Workflow or rules change |
| [`../SECURITY.md`](../SECURITY.md) | Private vulnerability reporting, supported scope, known security limitations | Security process/scope change |

## Specifications (`spec/`)

| Document | Status | Scope |
|---|---|---|
| [`SPEC-v0.md`](../spec/SPEC-v0.md) | Implemented | V0 dry-run CLI/library contract |
| [`capability-map.md`](../spec/capability-map.md) | Implemented | Web app module boundaries/build order and dependency direction |
| [`SPEC-foundation.md`](../spec/SPEC-foundation.md) | Implemented | FastAPI/Jinja2/SQLite foundation, config, headers, i18n, tokens, pagination, CLI |
| [`SPEC-identity.md`](../spec/SPEC-identity.md) | Implemented | Accounts, invite/role, Argon2id, sessions, CSRF/Origin/Host, throttling, isolation |
| [`SPEC-vault.md`](../spec/SPEC-vault.md) | Implemented | AES-256-GCM at rest, wrapped per-account keys, secret store, rotation |
| [`SPEC-profiles.md`](../spec/SPEC-profiles.md) | Implemented | Account → many profiles, encrypted data/CV, criteria v1/v2, LLM/schedule/delivery prefs |
| [`SPEC-llm-agent.md`](../spec/SPEC-llm-agent.md) | Implemented | OpenCode Go pinned `deepseek-v4.1-flash`, planner/explanations/drafts, budgets/cache/fallback |
| [`SPEC-sources-scan.md`](../spec/SPEC-sources-scan.md) | Implemented | Allowlist/SSRF/rate limit/cache, freehire + zeroghostjobs, shared scan + per-profile pipeline |
| [`SPEC-review-tracker.md`](../spec/SPEC-review-tracker.md) | Implemented | Home dashboard, inbox, evidence, review-only drafts, append-only tracker |
| [`SPEC-scheduler-delivery.md`](../spec/SPEC-scheduler-delivery.md) | Implemented | Per-profile schedules, worker lock, in-app digests, SMTP/webhook outbox |
| [`SPEC-privacy-data.md`](../spec/SPEC-privacy-data.md) | Implemented | Data inventory, consent, export ZIP, cascading delete, retention, log redaction |
| [`SPEC-ui-flow-clarity.md`](../spec/SPEC-ui-flow-clarity.md) | Implemented delta (V1.1) | Ordered flow rail, flag dictionary, legends, next actions |
| [`SPEC-ui-polish.md`](../spec/SPEC-ui-polish.md) | Implemented delta (V1.2) | Server validation/no native bubbles, field errors, inputs, mobile back link, structured digests, ID copy |
| [`SPEC-followup-hardening.md`](../spec/SPEC-followup-hardening.md) | Implemented delta (V1.3) | Strict ISO membership, option groups, preference summary, typed delete, safe error pages |
| [`SPEC-readiness-hardening-v1.4.md`](../spec/SPEC-readiness-hardening-v1.4.md) | Implemented delta (V1.4) | Compact auth UX, bounded body ceiling, re-auth throttles, delete/scan/LLM hardening, CI/ops |
| [`SPEC-readiness-hardening-v1.5.md`](../spec/SPEC-readiness-hardening-v1.5.md) | Implemented delta (V1.5) | DNS pinning, CSRF trusted-proxy/session hardening, migration/upload validation, orphan sweep, backup drill, audit/browser CI |

Implementation specs describe the V1 web app; the delta specs describe changes
folded into the current system. V2/T8 real submission is **not** implemented and is
blocked on explicit user approval/design/consent.

## Verification records (`docs/audits/`)

These are dated evidence snapshots (tests, browser/axe runs, guideline reviews) — they
record results at that date/commit and may have lower test counts than today.

- [`audits/browser-ui-audit-2026-12-23.md`](audits/browser-ui-audit-2026-12-23.md)
- [`audits/ui-polish-audit-2026-12-24.md`](audits/ui-polish-audit-2026-12-24.md) — includes post-review fixes and follow-up hardening
- [`audits/web-design-guidelines-2026-12-24.md`](audits/web-design-guidelines-2026-12-24.md)
- [`audits/docs-and-repo-verification-2026-12-24.md`](audits/docs-and-repo-verification-2026-12-24.md) — docs link/env/migration/flag consistency and repository publication checks
- [`audits/readiness-verification-2026-12-26.md`](audits/readiness-verification-2026-12-26.md) — pre-UAT readiness blockers closed, fresh verification and residual manual checks
- [`audits/readiness-hardening-v1.4-2026-12-26.md`](audits/readiness-hardening-v1.4-2026-12-26.md) — V1.4 auth UX, body ceiling, re-auth throttles, lifecycle/scan/LLM budget hardening
- [`audits/readiness-completion-v1.5-2026-12-26.md`](audits/readiness-completion-v1.5-2026-12-26.md) — V1.5 DNS pinning, CSRF/proxy/session, migrations/uploads/orphans, backup drill, audit/browser CI and remaining manual/owner decisions
- [`audits/history-and-host-hardening-2026-12-26.md`](audits/history-and-host-hardening-2026-12-26.md) — git history sanitization/rewrite, history-scan CI guard, MIT license/public repo, and host systemd hardening
- [`audits/public-docs-and-e2e-audit-2026-12-26.md`](audits/public-docs-and-e2e-audit-2026-12-26.md) — public README/docs clarity pass, Mermaid diagrams, browser E2E harness/CI, fresh verification

## Historical research and plans (dated snapshots — not current contracts)

Original research/design notes are preserved with their snapshot dates/HEADs and
external sources. Some early notes necessarily describe pre-web V0 or earlier UI
labels (for example the initial five-step labels before the 2026-12-24 plain-language
pass); use the current guides above for present behavior.

### Research (`docs/research/`)

- `remote-jobs-github-repos-2026-12-18.md` — repository popularity/freshness survey
- `remote-jobs-app-concept-2026-12-19.md` — original local-first workbench concept
- `remote-jobs-application-source-2026-12-19.md` — source comparison, freehire/zeroghostjobs API/robots/terms constraints
- `remote-jobs-freshness-recommendation-2026-12-19.md` — freshness/liveness methodology and caveats
- `remote-jobs-pipeline-readiness-2026-12-19.md` — readiness gaps before V0/web
- `remote-jobs-web-app-e2e-2026-12-19.md` — multi-profile web app E2E concept + Jobbie evaluation
- `ui-flow-clarity-2026-12-20.md` — flow-clarity research
- `remaining-gaps-2026-12-21.md` — gap inventory after first web slices
- `e2e-ui-ux-gap-audit-2026-12-21.md` — E2E UX audit findings
- `logo-identity-2026-12-21.md` — Waypoint/icon identity research
- `nontechnical-flow-ux-2026-12-23.md` — plain-language/non-technical UX research
- `ui-polish-validation-i18n-2026-12-24.md` — validation, ISO inputs, mobile, digest, Indonesian copy research
- `readiness-review-2026-12-24.md` — pre-UAT blockers (retention, source guards, scheduler, backup/rotation) and manual checklist
- `remaining-work-review-2026-12-26.md` — independent non-manual remaining-work audit: residual status, newly observed gaps (optional systemd EnvironmentFile, body ceiling, re-auth throttles), deferred scope, manual checklist
- `login-error-and-hardening-2026-12-26.md` — login error UX + hardening research
- `readme-e2e-docs-review-2026-12-26.md` — public README/E2E documentation review and applied fixes
- `remaining-work-post-publication-2026-12-26.md` — independent post-publication audit: non-manual release/CI/packaging follow-ups, deferred scope, manual checklist

### Plans (`docs/plans/`)

- `web-app-design-engineering-plan-2026-12-19.md` — web app v1 design/engineering plan (implemented)
- `ui-flow-clarity-design-2026-12-20.md` — flow clarity design plan (implemented)

## Documentation checks

- `python`/`pytest` tests enforce: all flag labels/help keys exist in both catalogs,
  flow steps have bilingual copy, `docs/user-flow.md` covers every flag and step
  heading/keywords, and static error/dynamic validation messages have bilingual
  catalog entries.
- `scripts/secret_scan.py` (working tree + `--history`), `pip-audit`, and the
  committed browser/axe + browser E2E harness (`tools/browser-audit/` +
  `scripts/browser_fixture_server.py`) are release-gate checks; CI runs them along
  with the offline suite/local TLS smoke. See `docs/live-smoke.md`.
- `tests/test_docs_consistency.py` checks: README documents every config env var
  and flag, migration count matches the repository, local Markdown file links in
  current docs/specs/tasks/historical snapshots resolve, module specs are not
  left in "Proposed" state, and dated research/plans/audits carry a historical
  snapshot banner. (Anchor-only `#fragment` targets are not machine-checked.)
- Documentation changes should be verified against actual commands/routes/tests before
  committing; deployment-specific paths/IPs and secrets must never be committed —
  use placeholders from `docs/operations.md`.
