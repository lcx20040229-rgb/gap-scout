# AGENT.md — Gap Scout

## Track

**Research & Study** — an agent that does literature/opportunity research
end-to-end: discovery, source verification, ranking, and a written brief.

## What it does

Input: one topic string (CLI argument).
Output: one Markdown briefing + one JSONL audit trail.

Pipeline (each stage is a checkpoint where the kill switch is re-checked):

1. `search` — query public search sources for the topic, collect candidate
   URLs with titles and snippets.
2. `fetch` — GET each candidate page (read-only), strip it to text, keep
   the first ~20k characters for analysis.
3. `score` — extract prize amount, deadline, and effort/probability signals
   from the verified text; compute `(prize × probability) ÷ effort`.
4. `report` — render the ranked briefing with sources and deadlines.

## Tools

| Tool | Implementation | Side effects |
|---|---|---|
| `search.web` | `src/research.py` — stdlib `urllib` against a public search endpoint (or a keyed API if configured) | network GET only |
| `fetch.page` | `src/research.py` — stdlib `urllib`, GET only, size-capped | network GET only |
| `score.opportunity` | `src/scoring.py` — pure function, regex + keyword heuristics | none |
| `report.write` | `src/report.py` — renders Markdown, writes under `briefs/` | local file write |
| `audit.log` | `src/audit.py` — appends one JSON line per tool call under `traces/` | local file write |

## Permissions

- **Network:** outbound HTTPS GET only. No POST, no form submission, no
  cookies, no authenticated sessions.
- **Filesystem:** writes only inside this repo (`briefs/`, `traces/`).
  Reads only its own config (`.env`, `STOP`).
- **Money / accounts:** none. The agent cannot pay, register, or submit
  anything, and has no credentials beyond an optional search API key.
- **Domain whitelist:** if `ALLOWED_DOMAINS` is set in `.env`, fetches are
  restricted to those domains and their subdomains; everything else is
  skipped and logged.

## Autonomy

The agent runs start-to-finish with no human in the loop. Failures
(unreachable page, no results, parse errors) are logged and reported in the
briefing's "Unverified / failed" section — the run continues and still
delivers a briefing. A human reviews the briefing and decides what to act
on; acting is deliberately out of scope.
