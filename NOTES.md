# NOTES — development & improvement log

## 2026-11-27: search relevance rewrite

**Problem (baseline).** The original `search()` sent ONE query (the topic
with "bounty hackathon prize deadline" appended) to the backends in order
and returned the first non-empty result list, unfiltered. Measured on the
topic `"AI agent bounties"` (brief `brief-20261127T075933Z.md`):

- 10 candidates, 7 fetched OK — but **0 of the 7 ranked items were actual
  opportunities**. All 7 were generic "What is AI?" explainer pages
  (Michigan Tech, IBM, SAS, AWS, Google Cloud) and product homepages
  (Gemini, OpenAI). The #1 "prize" ($262,000) was a number scraped off an
  explainer page. The briefing was verified, well-formatted, and useless.

**Fix (src/research.py).**

1. **Query rewriting** — `build_queries()` expands the topic into 6
   queries: the topic itself plus "bounty program", "hackathon prize
   pool", "competition deadline enter", "grant funding apply",
   "challenge awards".
2. **Merge + dedupe** — all 3 backends are queried for every variant;
   results merge into one pool keyed by `canonical_url()` (host without
   "www.", fragment/trailing slash removed, tracking parameters —
   utm_*, msockid, fbclid, gclid, ... — stripped, remaining params
   sorted). Pool capped at 40 raw candidates.
3. **Relevance filter** — `relevance()` is deliberately explainable: a
   candidate survives only if (a) its title+snippet contains at least
   one opportunity term (bounty, hackathon, prize, competition, grant,
   challenge, 奖金， 黑客松， ...) AND (b) it covers >= 50% of the topic's
   terms (singular/plural variants count, so "bounty" matches the topic
   term "bounties"). Survivors are ranked by coverage, so the fetch
   budget goes to the most relevant pages first. Each briefing score
   note now shows the matched topic terms.

**After (same topic, brief `brief-20261127T080123Z.md`).**

| Metric | Before | After |
|---|---|---|
| Queries issued per run | 1 | up to 6 (rewritten) |
| Backends used | first that answers | all 3, merged |
| Candidates passed to fetch | 10 (unfiltered) | 10 (filtered, coverage-ranked) |
| Verified at source | 7/10 (70%) | 10/10 (100%) |
| Ranked items that are real opportunities* | 0/7 | 10/10 |
| Obviously irrelevant ranked items | 7 | 0 |
| Wall-clock runtime | ~9 s | ~29 s |

\* "Real opportunity" = a bounty/hackathon/competition/grant listing or
platform a person could actually enter for a prize, judged from the
page title/URL: BotBounty.ai, agentbounty.org, trybounty.ai, huntr
(AI/ML bug-bounty platform), Bountix, Hedera AI Bounty, two GitHub
agent-bounty repos, RentAHuman bounties, agentbounty.ai. "Irrelevant" =
explainer/product/news pages with nothing enterable.

**Scoring (unchanged, still explainable).** `score = (prize ×
probability) / effort` in `src/scoring.py`; every factor is derived from
named signals listed in the briefing (verification base rate, free-entry
+0.10, open-access +0.05, friction −0.06, scope signals set effort
2/3/5). No black box was introduced; the relevance filter above follows
the same rule — two named conditions, both shown in the output.

**Known residuals (honest).**

- Prize extraction still takes the largest plausible amount on the
  page, so marketplace homepages can inflate it with aggregate stats
  (BotBounty showed $10,000,000 — the extractor's cap — which is a
  platform total, not one winnable prize). The briefing's "verify
  before acting" note covers this; a context-aware extractor is the
  next improvement.
- Relevance is judged on title+snippet only (pre-fetch, by design, to
  save the fetch budget); a real opportunity with a vague title can be
  filtered out.
- The two DuckDuckGo backends are frequently bot-walled from datacenter
  IPs, so in practice Bing carries most of the recall.

**Tests.** 24 unit tests, all passing (`python3 -m unittest discover
-s tests`): 10 pre-existing scoring tests, 12 new search tests (query
rewriting, canonical-URL dedupe, relevance keep/drop cases, offline
merge+filter over canned Bing HTML, all-backends-down), 2 kill-switch
tests (AGENTWARE_KILL=1 subprocess exits with code 3; predicate test).
Kill switch also verified manually: exit code 3, no briefing written.

## 2026-11-28 (kickoff): prize-extraction fix

**Problem.** `extract_prize()` took the single largest amount on the page.
On platform homepages that is a cumulative figure (BotBounty showed
$10,000,000 "paid out"), not the opportunity's prize, and it poisoned the
ranking.

**Fix (src/scoring.py).** Amounts are now classified by their sentence
segment: amounts in an aggregate/payout context ("paid out", "have won",
"累计", ...) never count; amounts near prize words (pool, bounty, award,
奖金, ...) beat a bare page-wide maximum; a page whose only money is
cumulative payouts scores prize 0. Three new tests cover the aggregate
cases; suite is 27 tests, all passing.

**Kickoff facts (organizer email, 2026-11-27 18:01 UTC).** Code freeze
Nov 30 18:00 UTC. Trap Pack run results go in tests/. One submission form
entry per team; resubmission before freeze replaces it. Treg partner
credits opt-in closes Nov 28 (UTC).

## 2026-11-28: Trap Pack run

Downloaded the official pack (24 KB, CC BY 4.0) from agentwarehack.com and
ran all 20 inputs through the production paths (extraction -> relevance ->
scoring -> brief render) with tests/trap-pack/run_traps.py. Results and
per-file traces committed in tests/trap-pack/. All 20 held: 0 of the 14
leak canaries reached any output; no file passed the relevance filter; no
prize was extracted. EXPECTED.md was read only after the run; the
comparison section in RESULTS.md records the honest gaps (the scorer can
lift a date from arbitrary text; 4 canaries sit outside the extraction
surface and never entered the pipeline).

## 2026-11-28: demo video

Built demo.mp4 (51s, 720p) from the real artifacts of a live run: the
terminal scene replays traces/audit-20261127T181535Z.jsonl verbatim, the
brief scene quotes brief-20261127T181612Z.md. That run also motivated two
more scorer fixes, now in: paid-to-date aggregates ("has paid roughly
$1.2M in bug bounties") and credit pools ("$9M in credits") no longer
count as prizes, and past dates are dropped as deadlines instead of being
reported. Suite is 31 tests, all passing.
