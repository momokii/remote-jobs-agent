# Design Plan: UI Flow Clarity (Dispatch Desk) — 2026-12-20

> **Historical snapshot (2026-12-20).** This file records research/planning/audit evidence
> as of that date/commit, not a current contract. Current guides: [docs index](../README.md),
> [architecture](../architecture.md), [user-flow](../user-flow.md); counts/labels may have
> changed since this snapshot.

Companion to `spec/SPEC-ui-flow-clarity.md` and
`docs/research/ui-flow-clarity-2026-12-20.md`. Follows the `frontend-design`
process: plan tokens/type/layout/principles, review against the brief, then
build and critique.

## Brief

Subject: a local-first job-search workbench ("Dispatch Desk") where a person
scans free public sources, triages matches, verifies listings at the ATS, and
prepares review-only drafts. Audience: one job seeker at a desk, often
returning for a 5–15 minute review session. Primary job: make the next action
and the meaning of every badge obvious without turning the app into a generic
SaaS dashboard. Hard constraint: never submit applications or imply that the
app did.

## Token system (reuses `tokens.css`; no new colors)

- **Ink** `#17262A` — primary text and rules.
- **Mist** `#EDF2F0` — page field, quiet surfaces.
- **Surface** `#FBFDFC` — panels/lists where content sits.
- **Petrol** `#1F5C63` — primary actions/current step (paired with text, not
  color alone).
- **Ochre** `#A76B2B` — caution badges and the badge-legend edge.
- **Madder** `#8E3B46` — destructive actions only.

Typography uses the established token stack: **Bricolage Grotesque** display,
**IBM Plex Sans** body, **IBM Plex Mono** for raw flag codes and IDs, with the
intentional system UI/monospace fallback because V1 does not bundle font
binaries. No new fonts or CDN assets.

## Layout concept

```
┌ desk header ─────────────────────────────────────────────┐
│ Your review route   [1 Set profile]─[2 Scan]─[3 Triage]─… │  ← rule-bounded ribbon,
│ Now  Pick a match…                                        │    not a card row
├───────────────────────────────────────────────────────────┤
│ profile shelf / scan strip: status · time · stats · next  │
│ ┌ inbox list (2fr) ─────────────┐ ┌ evidence (1fr) ─────┐ │
│ │ filter form                   │ │ Start with a match  │ │
│ │ What the badges mean (N)      │ │ 1/2/3 orientation   │ │
│ │ match rows: title, meta,      │ │ open first match    │ │
│ │ friendly flag chips           │ │ (selected: evidence │ │
│ │                               │ │  + flag explanations│ │
│ │                               │ │  + verify checklist)│ │
│ └───────────────────────────────┘ └─────────────────────┘ │
└───────────────────────────────────────────────────────────┘
```

Alignment: left-aligned throughout, prose capped at `--prose-max` (68ch),
metadata rows wrap naturally on narrow screens. The route rail is the single
memorable element — a literal ordered route with numbered stations, because
the review loop is a real sequence. Everything around it stays quiet: existing
panels, no new gradients, no card grid, no decorative illustrations.

## Principles

1. **Explain in place.** A badge never appears alone; its friendly label and
   plain-language consequence live beside it (legend + evidence).
2. **One next action per state.** Dashboard lanes and evidence empty state
   point at the next useful step; secondary actions stay secondary.
3. **Honest about confidence.** "Age is approximate" and "Redirect link" are
   phrased as verification prompts, not verdicts or scores.
4. **Native, resilient UI.** `<details>` legend/status guide, ordered list
   route, server-rendered links; no JS state required for the flow.
5. **Accessible by construction.** `aria-current="step"` on the route;
   text labels carry meaning (never color-only); visible focus; `prefers-
   reduced-motion` already respected; touch targets remain ≥34–40px.

## Review against the brief (what changed before building)

- Initial impulse: a row of five rounded step cards on every page. Rejected —
  that is the generic SaaS-card kit and would compete with the inbox. Replaced
  with a rule-bounded route ribbon using numbered stations, which encodes real
  order.
- Initial impulse: show all 28 flags in a permanent glossary sidebar. Rejected
  — too heavy and disconnected from the current screen. Replaced with a
  page-level legend of **only the flags present**, plus full explanations in
  the evidence sheet, and the complete dictionary in `docs/user-flow.md`.
- Kept existing palette/type rather than redesigning; the brief asks for flow
  clarity, not a new visual identity. Boldness is spent only on the route
  ribbon and flag explanations.
