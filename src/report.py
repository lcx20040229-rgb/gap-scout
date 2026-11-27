"""Briefing generation for Gap Scout.

Renders the ranked Markdown briefing: one row per opportunity with its
score breakdown, source link and deadline, plus an honest section for
items that could not be verified at the source.
"""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

from research import Candidate
from scoring import Score


def render(topic: str, ranked: list[tuple[Candidate, Score]],
           failed: list[tuple[Candidate, Score]]) -> str:
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    lines = [
        f"# Money-gap briefing: {topic}",
        "",
        f"_Generated {now} by Gap Scout (autonomous, read-only). "
        "Score = (prize x probability) / effort. Verify before acting._",
        "",
        "## Ranked opportunities",
        "",
        "| # | Opportunity | Prize (USD) | Deadline | P | Effort | Score | Source |",
        "|---|---|---|---|---|---|---|---|",
    ]
    if ranked:
        for i, (cand, s) in enumerate(ranked, 1):
            title = (cand.title or cand.url).replace("|", "/")[:80]
            lines.append(
                f"| {i} | {title} | {s.prize_usd:,.0f} | {s.deadline or '—'} "
                f"| {s.probability:.2f} | {s.effort:.0f} | {s.value:,.2f} | {cand.url} |"
            )
        lines += ["", "### Score notes", ""]
        for i, (cand, s) in enumerate(ranked, 1):
            notes = "; ".join(s.signals) if s.signals else "no special signals"
            if cand.matched_terms:
                notes += f" | topic match: {', '.join(cand.matched_terms)}"
            lines.append(f"{i}. **{(cand.title or cand.url)[:80]}** — {notes}.")
    else:
        lines.append("| — | No verifiable opportunities found this run | — | — | — | — | — | — |")

    if failed:
        lines += ["", "## Unverified / failed (listed, not ranked)", ""]
        for cand, _ in failed:
            reason = cand.fetch_error or "not fetched"
            lines.append(f"- {cand.title or cand.url} — {cand.url} ({reason})")

    lines += [
        "",
        "## Method & limits",
        "",
        "- Facts were checked against the original pages where reachable; "
        "unreachable or login-walled pages are listed as unverified, never guessed.",
        "- Prize/probability/effort are heuristics extracted from page text; "
        "the ranking is a triage aid, not a promise of income.",
        "- This agent never registers, submits, or pays. Acting on a lead is a human decision.",
        "",
    ]
    return "\n".join(lines)


def write_brief(briefs_dir: Path, topic: str, ranked, failed) -> Path:
    briefs_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    path = briefs_dir / f"brief-{stamp}.md"
    path.write_text(render(topic, ranked, failed), encoding="utf-8")
    return path
