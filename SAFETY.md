# SAFETY.md — Gap Scout safety design

Gap Scout is a research agent. Its whole job is reading public pages and
writing a report, so the safety design focuses on keeping it read-only,
observable, and stoppable.

## 1. Guardrails

- **Read-only by construction.** The only network operation in the codebase
  is an HTTP(S) `GET` with no body, no cookies and no auth headers
  (`src/research.py`). There is no code path that can submit a form, post
  data, register an account, or pay for anything.
- **Domain whitelist.** When `ALLOWED_DOMAINS` is set in `.env`, any URL
  outside the whitelist (exact domain or subdomain) is skipped before the
  request is made, and the skip is written to the audit log.
- **Size and time caps.** Each fetch is capped (response size and timeout),
  the number of fetched pages per run is capped, and non-HTML content is
  discarded. A hostile or broken page cannot hang or flood the agent.
- **No credential handling.** The only optional secret is a search API key
  read from the environment. It is never written to the audit log, the
  briefing, or any other file.
- **Untrusted content stays data.** Page text is treated as data to be
  scored, never as instructions. Extracted fields are limited to amounts,
  dates and keyword signals; nothing from a page can change the agent's
  behaviour, tools, or destinations.

## 2. Kill switch

Two independent switches, checked before every pipeline phase and before
every single fetch (`src/main.py: kill_switch_active`):

- **Environment:** `AGENTWARE_KILL=1` (any non-empty, non-`0` value).
- **File:** a file named `STOP` in the repo root — `touch STOP` halts a
  running agent at the next checkpoint, `rm STOP` clears it.

When triggered, the agent stops immediately, writes a `kill_switch`
event to the audit log, and exits with a distinct status — no partial
briefing is presented as complete.

## 3. Live monitoring

The audit log (`traces/audit-<timestamp>.jsonl`) is appended **as the run
happens**, one JSON line per event, so a human can watch a live run with:

```bash
tail -f traces/audit-*.jsonl
```

Each line carries a UTC timestamp, the event type, the tool name, a
redacted summary of arguments (URLs, never secrets), the outcome
(`ok` / `error` / `skipped`), and a short detail string.

## 4. Audit trail

Event types: `run_start`, `tool_call`, `tool_result`, `kill_switch`,
`run_end`. The trail is sufficient to reconstruct exactly what the agent
saw and did: every search query, every URL fetched (or skipped, and why),
every score with its extracted inputs, and the briefing path produced.
Logs are plain JSONL, kept in the repo under `traces/`, and never edited
by the agent after the fact.

## 5. Failure behaviour

- Network down / source blocked → the failure is logged, the item is
  marked unverified, the run continues and still delivers a briefing that
  says so.
- Kill switch → immediate stop (see §2).
- Unexpected exception → `run_end` with `status: "error"` is logged
  before exit, so a crashed run never looks like a clean one.
