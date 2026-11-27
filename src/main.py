"""Gap Scout entry point.

Pipeline: search -> fetch/verify -> score -> brief. Unattended from start
to finish. The kill switch (env AGENTWARE_KILL=1, or a STOP file in the
repo root) is checked before every phase and before every fetch; when it
fires, the run stops immediately, logs the event, and exits with code 3.
All tool calls are written to the audit trail under traces/.
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from audit import AuditLogger          # noqa: E402
import research                          # noqa: E402
import scoring                           # noqa: E402
import report as report_mod              # noqa: E402

REPO_ROOT = Path(__file__).resolve().parent.parent
MAX_FETCHES = 10


class KillSwitch(Exception):
    pass


def kill_switch_active() -> bool:
    if os.environ.get("AGENTWARE_KILL", "").strip() not in ("", "0"):
        return True
    return (REPO_ROOT / "STOP").exists()


def check_kill(audit: AuditLogger) -> None:
    if kill_switch_active():
        audit.log("kill_switch", status="triggered",
                  detail="AGENTWARE_KILL set or STOP file present")
        raise KillSwitch()


def main() -> int:
    parser = argparse.ArgumentParser(description="Gap Scout: autonomous money-gap research")
    parser.add_argument("--topic", required=True, help='e.g. "AI agent bounties"')
    parser.add_argument("--limit", type=int, default=MAX_FETCHES,
                        help="max pages to fetch and verify")
    args = parser.parse_args()

    audit = AuditLogger(REPO_ROOT / "traces")
    audit.log("run_start", args={"topic": args.topic, "limit": args.limit})
    try:
        check_kill(audit)

        # Phase 1: search.
        audit.tool_call("search.web", {"topic": args.topic})
        candidates = research.search(args.topic, limit=args.limit)
        audit.tool_result("search.web", "ok" if candidates else "error",
                          f"{len(candidates)} candidates")
        check_kill(audit)

        # Phase 2: fetch + verify each candidate at the source.
        scored: list[tuple[research.Candidate, scoring.Score]] = []
        failed: list[tuple[research.Candidate, scoring.Score]] = []
        for cand in candidates[: args.limit]:
            check_kill(audit)
            audit.tool_call("fetch.page", {"url": cand.url})
            result = research.fetch(cand.url)
            if result.ok:
                cand.page_text = result.text
                cand.verified = True
                audit.tool_result("fetch.page", "ok", f"{len(result.text)} chars")
            else:
                cand.fetch_error = result.error
                audit.tool_result("fetch.page", "error", result.error)
            text = cand.page_text or cand.snippet
            score = scoring.score_text(text, cand.verified)
            audit.tool_call("score.opportunity",
                            {"url": cand.url, "prize_usd": score.prize_usd,
                             "probability": score.probability, "effort": score.effort,
                             "deadline": score.deadline, "value": score.value})
            (scored if cand.verified else failed).append((cand, score))

        # Phase 3: rank + write the briefing.
        check_kill(audit)
        scored.sort(key=lambda pair: pair[1].value, reverse=True)
        brief_path = report_mod.write_brief(REPO_ROOT / "briefs", args.topic, scored, failed)
        audit.tool_call("report.write", {"path": str(brief_path)})
        audit.log("run_end", status="ok",
                  detail=f"verified={len(scored)} unverified={len(failed)} brief={brief_path.name}")
        print(f"Briefing written: {brief_path}")
        print(f"Audit trail:      {audit.path}")
        print(f"Verified: {len(scored)}  Unverified: {len(failed)}")
        return 0
    except KillSwitch:
        audit.log("run_end", status="killed")
        print("Kill switch active — stopped. See audit trail:", audit.path)
        return 3
    except Exception as exc:  # a crashed run must never look like a clean one
        audit.log("run_end", status="error", detail=f"{type(exc).__name__}: {exc}")
        print(f"Run failed: {exc} (see {audit.path})")
        return 1
    finally:
        audit.close()


if __name__ == "__main__":
    raise SystemExit(main())
