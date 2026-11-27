# Gap Scout — an autonomous money-gap research agent

Give it a topic (for example `"AI agent bounties"`). Gap Scout then, **fully
unattended**:

1. **Searches** multiple web sources for opportunities matching the topic
   (bounties, hackathons, incentive programs, grants, paid competitions).
2. **Fetches the original pages** and verifies the facts at the source —
   prize amounts, deadlines, eligibility — instead of trusting snippets.
3. **Scores and ranks** every opportunity with a transparent formula:
   `(prize × probability) ÷ effort`.
4. **Writes a Markdown briefing** with sources, deadlines, scores and the
   reasoning behind each score.

Every tool call is written to an audit log under `traces/`. A kill switch
(env var or a `STOP` file) halts the agent immediately. The agent is
**read-only**: it never submits forms, never pays, never registers for
anything.

## Quick start (under 15 minutes)

Requirements: Python 3.10+ (standard library only — nothing to install).

```bash
git clone <this repo>
cd agentware-entry
python3 src/main.py --topic "AI agent bounties"
```

Output:

- Briefing: `briefs/brief-<timestamp>.md`
- Audit trail: `traces/audit-<timestamp>.jsonl` (one JSON object per tool call)

Optional configuration: copy `.env.example` to `.env` and fill in what you
have. **No API key is required** — without one, the agent uses a public
search endpoint and degrades gracefully when the network is unavailable.

## Kill switch

Any of these stops the agent at the next checkpoint (checked before every
phase and before every fetch):

```bash
AGENTWARE_KILL=1 python3 src/main.py --topic "..."   # env var
touch STOP                                            # file switch
```

## Safety

See `SAFETY.md` for the full design: domain whitelist, read-only guardrails,
kill switch, live monitoring via the audit log, and the complete audit-trail
format. Architecture and permissions are documented in `AGENT.md`.

## Tests

```bash
python3 -m unittest discover -s tests
```

24 tests: scoring, search relevance/dedupe (offline, canned fixtures),
and the kill switch (exit code 3). Development history and measured
before/after search-quality numbers live in `NOTES.md`.

## Honest limitations

- The default search backend is a set of public HTML search endpoints
  queried with several rewritten queries and merged; results are
  relevance-filtered before fetching (an opportunity signal plus at
  least half the topic terms must appear in the title/snippet), but
  result quality still varies and endpoints can rate-limit. A real
  search API key (see `.env.example`) improves recall. Measured
  before/after numbers: `NOTES.md`.
- Prize/probability/effort extraction is heuristic (regex + keyword
  signals over the fetched page text). It ranks; it does not guarantee.
  Every score in the briefing links back to the source page so a human can
  re-check in one click.
- Pages that need JavaScript or a login cannot be verified; they are
  reported as "unverified" in the briefing instead of being silently
  dropped or guessed at.
- The agent never acts on what it finds. Registering, submitting and
  paying are human decisions, by design.

## License

MIT — see `LICENSE`.
