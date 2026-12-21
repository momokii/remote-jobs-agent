# Architecture — remote-jobs-agent (V0 dry-run)

**Implementation status:** V0 dry-run CLI (T2–T7) and Web App v1 (multi-account local-first
web workbench, specs `spec/SPEC-*.md`) implemented; no submission path exists. Tests are offline
with fixtures/fakes; live read-only smoke is manual/opt-in only (`docs/live-smoke.md`).

```text
criteria.json ──► criteria.py (validate/normalize)
                         │
                         ▼
 freehire API ──► sources/freehire.py ─┐
 zeroghostjobs jobs.json ──► sources/zeroghostjobs.py ─┤
                                                       ▼
                                            normalize/models.py
                                                       │
                                                       ▼
                                  filter/dedupe/score (pipeline.py)
                                                       │
                                                       ▼
                              validation flags (age, remote evidence, source)
                                                       │
                            ┌──────────────────────────┴───────────────────────┐
                            ▼                                                  ▼
                 dry-run report (Markdown/JSON)                    tracker.jsonl (local)
                            │
                            ▼
                application draft packet (user review only)
```

## Seams and modules

| Module | Responsibility | Must not |
|---|---|---|
| `models.py` | Typed `Job`, `Criteria`, `FetchResult`, `Flag`; stable IDs and serialization | Know HTTP details |
| `criteria.py` | Load/validate criteria JSON, expose normalized criteria | Fetch or apply |
| `sources/base.py` | `Source` protocol: `fetch(criteria, limit) -> FetchResult` | Interpret user criteria beyond query hints |
| `sources/http.py` | Stdlib GET helper (no redirects; HTTP errors returned as responses) | Follow redirects or POST |
| `sources/links.py` | Link-kind classifier (freehire redirect / allowed ATS / unknown) | Fetch links |
| `sources/freehire.py` | Freehire public API requests, fixture/offline mode, rate-limit header awareness | Call `/api/v1/go/`, scrape HTML, call `/data/jobs/*`, pretend original link exists |
| `sources/zeroghostjobs.py` | Fetch/parse `jobs.json` (or local file fixture), preserve provenance/ats/caveats | Trust remote flag/age blindly |
| `pipeline.py` | Deterministic filter, ranking, dedupe, validation flags, age/geography checks | Submit or mutate source/input jobs |
| `tracker.py` | Append-only local JSONL tracker (gitignored data dir) | Commit personal data or rewrite history |
| `report.py` | Markdown/JSON shortlist and application review packet; `MISSING — user input required` placeholders | Hide caveats/sample limits, invent answers, submit |
| `cli.py` | Commands: `validate-criteria`, `search`, `preview-draft`; fixture/offline options | Network in default tests; submit; create accounts |
| `web/presentation.py` | User-facing flag dictionary (`FLAG_PRESENTATION`), ordered review route (`FLOW_STEPS`), page flag collection, dashboard next-action selection | Change pipeline/source semantics; hide raw flag codes/caveats |
| `web/static/img/*` | Self-hosted Waypoint logo mark, SVG/ICO/PNG favicons, Apple touch icon; wired in `base.html` header lockup | Use CDN/external assets; inline styles/scripts; hardcode a second palette |
| `web/templates/partials/flow_rail.html`, `flag_legend.html` | Render the ordered review route and page-level badge explanations | Require JS for basic flow clarity; add apply/submit controls |

## Data ownership and boundaries

- **Config:** synthetic examples live in `examples/`; real `criteria.json`,
  `candidate_profile.json`, and `profiles/` are user-local and gitignored.
- **Source truth:** every job keeps `source`, `source_id`, `apply_url`, `posted_at`,
  `first_seen_at`, `raw` provenance. Normalized records never overwrite provenance.
- **Application boundary:** V0 outputs a draft packet and `ready_for_review`/`needs_verification`
  states. Actual submission is a separate future module requiring explicit user approval.
- **Freehire link boundary:** public API returns a redirect URL (`freehire.me/api/v1/go/...`);
  record it as `link_kind="aggregator_redirect"`, mark direct ATS unknown unless resolved by an
  allowed future mechanism, and never crawl the redirect endpoint. Zeroghostjobs links are
  direct ATS (`link_kind="direct_ats"`).

## Web app UI flow (v1.1 clarity delta)

The local web app renders an ordered five-step route — **Set profile → Scan
sources → Triage matches → Verify & draft → Track action** — from
`web/presentation.py` via `partials/flow_rail.html` on the dashboard, profile
dossier, new-profile page, inbox, evidence/job detail, draft preview, scan run
detail, and tracker. The current step uses `aria-current="step"`; dashboard
lanes expose one contextual primary action (first scan / review matches /
adjust criteria).

Pipeline flags remain authoritative in `models.py`/`pipeline.py`/source
adapters; `FLAG_PRESENTATION` maps every `Flag` to friendly bilingual
labels/help copy without changing eligibility. The inbox renders a
`<details open>` legend for the flags present on the page; the evidence sheet
shows each flag's friendly label, raw code, and explanation. See
`spec/SPEC-ui-flow-clarity.md`, `docs/plans/ui-flow-clarity-design-2026-12-20.md`,
`docs/research/ui-flow-clarity-2026-12-20.md`, and `docs/user-flow.md`.

## V0 implementation notes

- Freehire requests always send `work_mode=remote`, `source_type=ats`, and one bounded page
  (`limit = min(100, criteria.limit * 3)`); `max_age_days` maps to `open_within_days` rather
  than restateable `posted_within_days`. `meta.ignored_params` and rate-limit headers are
  surfaced in output. `apply_url` is classified `aggregator_redirect` and never fetched.
- Zeroghostjobs `jobs.json` rows are normalized with direct ATS classification for known ATS
  hosts; unknown hosts get `link_unknown`. Greenhouse ages get `age_weak`; Ashby jobs preserve
  the Hybrid caveat; missing ages get `age_unknown`.
- Pipeline flags are deterministic and local; `remote_weak` is kept with a caveat, explicit
  `non_remote`/age-limit/title/skill/seniority/source/agency mismatches are excluded, unknown
  geography/age is flagged rather than silently dropped, and duplicates prefer direct ATS
  links (`duplicate_of` records the winner).
- Outputs: `out/shortlist.json`, `out/shortlist.md`, `out/draft-<id>.md`, and append-only
  `out/tracker.jsonl`. All are gitignored; examples/fixtures are synthetic.

## Validation flags (V0)

- `age`: `age_days` from source date; calculate when possible; mark unknown if missing.
- `remote_confidence`: `explicit` (location/title says remote/anywhere/worldwide), `weak`
  (source flag only, e.g. Ashby `isRemote`), `unknown`/`non_remote`.
- `source_type`: `ats` vs `aggregator`/`company` etc. (freehire field).
- `duplicate_of`: normalized by canonically lowercased company + title + location/url key.
- `link_kind`: `direct_ats`, `aggregator_redirect`, `unknown`.

## Future phases (not V0)

- Browser-assisted application preparation on Greenhouse/Ashby/Lever etc. with user approval,
  no CAPTCHA bypass; human submits.
- Paid freehire data plan for original links if needed.
- Optional UI/notification layer; only after V0 dry-run is verified.
