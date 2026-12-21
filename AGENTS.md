# AGENTS.md — remote-jobs-agent

Read these first, in order, before editing:

1. `README.md`
2. `docs/CONTEXT.md`
3. `spec/SPEC-v0.md`
4. `docs/architecture.md`
5. `docs/user-flow.md` (end-to-end flow, statuses, flag dictionary)
6. `tasks/plan.md`
7. `docs/research/remote-jobs-application-source-2026-12-19.md` (source constraints)
8. `docs/research/remote-jobs-pipeline-readiness-2026-12-19.md` (readiness gaps)

## Non-negotiable rules

- **No application submission in V0.** Never submit forms, create ATS accounts, bypass CAPTCHA,
  or send emails to employers. The pipeline may only search, normalize, filter, validate, and
  produce drafts for user review.
- **User approval is mandatory** before any future submit action. Never invent answers, work
  authorization, salary expectations, or legal attestations.
- **No PII or secrets in git.** Never commit `.env`, CV/resume, contact details, application
  data, API keys, or cookies. Keep local user data in gitignored `profiles/` or `data/`.
- **Respect source terms/robots.** Use freehire only through its documented public JSON API.
  Never crawl `freehire.me/api/v1/go/` (disallowed in robots.txt) or scrape HTML. Keep requests
  within documented limits (300 req/60s guest) and identify the project in User-Agent.
- **Freehire public API limitations:** `apply_url` is a `freehire.me` redirect; original employer
  `url`/`source_url` requires a paid plan. Do not pretend public responses contain direct links.
  Filter `source_type=ats`, `work_mode=remote`; never claim every listing is remote/valid.
- **Zeroghostjobs is a pilot watchlist:** validate remote status (`isRemote` can be true for
  Hybrid on Ashby) and freshness (`updated_at` issue on Greenhouse); never treat it as sole truth.
- **No zero-risk claims.** Always report sample sizes, caveats, and what was not verified.

## Engineering conventions

- Python 3.12, `uv`, package under `src/remote_jobs_agent/`; keep runtime dependencies minimal
  (stdlib first; add a dependency only with a concrete reason).
- Use TDD where practical: failing fixture-based test → implementation → green → refactor.
- Default tests must not call the network. Mark live read-only smoke tests with an explicit
  opt-in env var and keep them out of default CI.
- Format/lint with `ruff`; run `uv run pytest` and `uv run ruff check .` before claiming done.
- Keep functions/modules focused; typed public functions; deterministic filtering; source
  adapters must be replaceable behind small interfaces.
- Use conventional commits (`feat:`, `fix:`, `test:`, `docs:`, `chore:`); do not commit secrets
  or generated PII data; update `tasks/plan.md` statuses as you complete tasks.

## Commands

```bash
uv sync
uv run pytest
uv run ruff check .
```

## Current phase

- V0 dry-run CLI + **local web app v1** (multi-account → many profiles, encrypted profiles/CV,
  free-source scan, optional OpenCode Go `deepseek-v4.1-flash` agent, inbox/evidence/draft,
  scheduler/delivery, Data & Privacy inventory/export/delete, bilingual UI) are implemented.
  Real application submission (V2/T8) remains blocked until user criteria/profile/consent are
  supplied and a human-in-the-loop workflow is approved. See `tasks/plan.md`, `spec/SPEC-*.md`,
  `README.md`, and `docs/live-smoke.md`.
- Explicitly deferred until user supplies criteria/profile and approves design: browser form
  automation, actual application submission, paid freehire/native ATS integration, hosted
  public deployment (V1 is local-first loopback).
