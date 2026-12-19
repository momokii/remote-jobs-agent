# Architecture — remote-jobs-agent (V0)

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
| `sources/freehire.py` | Freehire public API requests, pagination/rate-limit header awareness, fixture parsing | Call `/api/v1/go/`, scrape HTML, pretend original link exists |
| `sources/zeroghostjobs.py` | Fetch/parse `jobs.json` (or local file fixture), preserve provenance/ats | Trust remote flag/age blindly |
| `pipeline.py` | Deterministic filter, ranking, dedupe, validation flags | Submit or mutate source |
| `tracker.py` | Append-only local JSONL tracker (gitignored data dir) | Commit personal data |
| `report.py` | Markdown/JSON shortlist and application draft packet | Hide caveats/sample limits |
| `cli.py` | Commands: search/dry-run/report (exact flags per spec) | Network in default tests |

## Data ownership and boundaries

- **Config:** `profiles/` example only committed; real `criteria.json`/`candidate_profile.json`
  are user-local and gitignored.
- **Source truth:** every job keeps `source`, `source_id`, `apply_url`, `posted_at`,
  `first_seen_at`, `raw` provenance. Normalized records never overwrite provenance.
- **Application boundary:** V0 outputs a draft packet and `ready_for_review`/`needs_verification`
  states. Actual submission is a separate future module requiring explicit user approval.
- **Freehire link boundary:** public API returns a redirect URL (`freehire.me/api/v1/go/...`);
  record it as `link_kind="aggregator_redirect"`, mark direct ATS unknown unless resolved by an
  allowed future mechanism, and never crawl the redirect endpoint. Zeroghostjobs links are
  direct ATS (`link_kind="direct_ats"`).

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
