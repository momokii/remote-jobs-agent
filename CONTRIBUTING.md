# Contributing to remote-jobs-agent

Thanks for helping improve this local-first, **review-only** job search workbench.
The public repository is MIT-licensed; see [`LICENSE`](LICENSE).

## Non-negotiable safety and privacy rules

- **Never add application submission or automation.** No forms submitted to employers,
  ATS account creation, CAPTCHA/OTP bypass, auto-apply, or employer emails. The
  project stops at review/check/prepare and local records. See [`AGENTS.md`](AGENTS.md).
- **Never commit secrets or real personal data.** No `.env`, API keys, CVs, profile
  data, cookies, `.master.key`, SQLite databases, or host-private paths/IPs in code,
  tests, docs, screenshots, or commit messages. Use synthetic fixtures and
  `example.invalid` addresses. Local data lives in gitignored `data/`, `profiles/`,
  and `out/`.
- **Respect source terms and limits.** Use freehire only through its documented public
  JSON API (`GET /api/v1/jobs/search`), never `/api/v1/go/`, paid `/data/jobs/*`, or
  HTML scraping. Never treat zeroghostjobs as sole truth (Ashby remote flag and
  Greenhouse age caveats apply).
- **Default tests stay offline.** Never put live network calls in the default test
  suite; live read-only checks are explicitly opt-in (see
  [`docs/live-smoke.md`](docs/live-smoke.md)).
- **No zero-risk claims.** Report sample sizes, caveats, and what was not verified.

## Development setup

Requirements: Python 3.12+ and [`uv`](https://docs.astral.sh/uv/). Browser audits need
Node/npm only for the dev-only `tools/browser-audit` package; the app runtime has no
Node build step.

```bash
uv sync --locked
uv run ruff check .
uv run pytest
uv run python scripts/live_transport_smoke.py
uv run python scripts/secret_scan.py
uv run python scripts/secret_scan.py --history
uv run pip-audit --progress-spinner off
```

Useful focused commands:

```bash
uv run pytest tests/web/test_web_flow.py -q
uv run python scripts/backup_restore_drill.py --data-dir <data-dir>
uv run remote-jobs-agent web --port 8765 --data-dir <tmp-data-dir> --no-scheduler
```

Browser/axe and fresh first-run browser E2E commands are in
[`docs/live-smoke.md`](docs/live-smoke.md); the committed harness is in
`tools/browser-audit/` with pinned dev dependencies.

## Coding and documentation workflow

- Keep runtime dependencies minimal; prefer Python stdlib and small, typed, focused
  functions under `src/remote_jobs_agent/`. Use `ruff` formatting/lint rules in
  `pyproject.toml`.
- Write or update a failing test first where practical (TDD): fixture-based tests for
  services/routes, fake providers/transports, no network.
- Keep docs in sync with code and commands: update `README.md`, `docs/CONTEXT.md`,
  `docs/architecture.md`, `docs/user-flow.md`, `docs/operations.md`, relevant specs and
  `tasks/plan.md`. Current guides live in [`docs/README.md`](docs/README.md); dated
  research/plans/audits are historical snapshots and must carry a banner.
- Run `uv run pytest tests/test_docs_consistency.py -q` after docs/README changes.
- Use conventional commits (`feat:`, `fix:`, `test:`, `docs:`, `chore:`) and keep
  changes scoped. Do not rewrite published history without explicit owner approval.
- For UI changes, run the browser audit/E2E and record fresh evidence.

## Pull requests

Include: what changed and why, the commands you ran and their results, new/updated
tests and docs, and any manual/external checks that remain. Never attach real user
data, CVs, tokens, or screenshots containing secrets. Security reports follow
[`SECURITY.md`](SECURITY.md), not public issues.
