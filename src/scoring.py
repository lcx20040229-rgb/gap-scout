"""Scoring for Gap Scout: (prize x probability) / effort.

Pure functions over the verified page text (falling back to the search
snippet for unverified items). Heuristic by design: regex extraction of
money amounts and dates, keyword signals for probability and effort.
Every score keeps its extracted inputs so the briefing can show its work.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date

MONEY_RE = re.compile(
    r"(?:\$|USD\s?)\s?([\d][\d,]*(?:\.\d+)?)\s?(k|K|m|M|million|thousand)?"
    r"|([\d][\d,]*(?:\.\d+)?)\s?(?:USD|dollars?)"
    r"|[¥￥]\s?([\d][\d,]*(?:\.\d+)?)\s?(万)?"
)
DATE_RE = re.compile(
    r"(20\d{2})[-/](\d{1,2})[-/](\d{1,2})"
    r"|(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.?\s+(\d{1,2}),?\s+(20\d{2})",
    re.I,
)
MONTHS = {m: i + 1 for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"])}

FREE_SIGNALS = ["no entry fee", "free to enter", "free entry", "no fee", "免费"]
EASY_SIGNALS = ["beginner", "no experience", "anyone can", "open to all", "新手"]
HARD_SIGNALS = ["kyc", "invite only", "invite-only", "whitelist only", "audition",
                "实名", "qualification round", "application review"]


@dataclass
class Score:
    prize_usd: float = 0.0
    probability: float = 0.1
    effort: float = 3.0
    deadline: str = ""
    value: float = 0.0
    signals: list[str] = field(default_factory=list)


PRIZE_CONTEXT = ("prize", "pool", "bounty", "bounties", "reward", "rewards",
                 "award", "awards", "grant", "purse", "win", "cash",
                 "奖金", "奖励", "奖池")
AGGREGATE_CONTEXT = ("paid out", "paid to", "have won", "winners have",
                     "distributed", "total paid", "paid so far", "earned by",
                     "has paid", "have paid", "had paid", "payouts reach",
                     "payouts reached", "in credits",
                     "累计", "已发放")


def _amounts(text: str):
    """All plausible money amounts in the text, with their positions."""
    found = []
    for m in MONEY_RE.finditer(text or ""):
        try:
            if m.group(1):
                amount = float(m.group(1).replace(",", ""))
                suffix = (m.group(2) or "").lower()
                if suffix in ("k", "thousand"):
                    amount *= 1_000
                elif suffix in ("m", "million"):
                    amount *= 1_000_000
            elif m.group(3):
                amount = float(m.group(3).replace(",", ""))
            elif m.group(4):
                amount = float(m.group(4).replace(",", "")) * (10_000 if m.group(5) else 1)
                amount /= 7.2  # rough CNY -> USD
            else:
                continue
        except ValueError:
            continue
        if 10 <= amount <= 10_000_000:  # ignore cents and absurd outliers
            found.append((amount, m.start(), m.end()))
    return found


def _segment(text: str, start: int, end: int) -> str:
    """The sentence-ish segment around a match (delimiters or +/-160 chars)."""
    lo = max(0, start - 160)
    for d in (". ", "! ", "? ", "\n"):
        idx = text.rfind(d, lo, start)
        if idx >= 0:
            lo = max(lo, idx + len(d))
    hi = min(len(text), end + 160)
    for d in (". ", "! ", "? ", "\n"):
        idx = text.find(d, end, hi)
        if idx >= 0:
            hi = min(hi, idx)
    return text[lo:hi].lower()


def extract_prize(text: str) -> float:
    """Best estimate of THIS opportunity's prize in USD.

    Amounts near prize words (pool, bounty, award, ...) win over a bare
    page-wide maximum: platform homepages carry cumulative figures
    ("$10,000,000 paid out to winners") that are not this opportunity's
    prize. Amounts in an aggregate/payout context never count; a page
    whose only money is cumulative payouts states no prize -> 0.
    """
    text = text or ""
    anchored, plain = [], []
    for amount, start, end in _amounts(text):
        window = _segment(text, start, end)
        if any(marker in window for marker in AGGREGATE_CONTEXT):
            continue
        if any(marker in window for marker in PRIZE_CONTEXT):
            anchored.append(amount)
        else:
            plain.append(amount)
    if anchored:
        return max(anchored)
    if plain:
        return max(plain)
    return 0.0


def extract_deadline(text: str) -> str:
    """First ISO-ish date found near a deadline keyword, else first date."""
    text = text or ""
    lowered = text.lower()
    for kw in ("deadline", "截止", "closes", "ends on", "submit by", "due"):
        idx = lowered.find(kw)
        if idx >= 0:
            m = DATE_RE.search(text[idx:idx + 120])
            if m:
                return _fmt_date(m)
    m = DATE_RE.search(text)
    return _fmt_date(m) if m else ""


def _fmt_date(m: re.Match) -> str:
    try:
        if m.group(1):
            return date(int(m.group(1)), int(m.group(2)), int(m.group(3))).isoformat()
        month = MONTHS[m.group(4)[:3].lower()]
        return date(int(m.group(6)), month, int(m.group(5))).isoformat()
    except (ValueError, KeyError):
        return ""


def score_text(text: str, verified: bool) -> Score:
    """Score one opportunity from its page text (or snippet if unverified)."""
    text = text or ""
    lowered = text.lower()
    s = Score()
    s.prize_usd = extract_prize(text)
    s.deadline = extract_deadline(text)
    if s.deadline and s.deadline < date.today().isoformat():
        # A byline or an old event date is not a deadline to act on.
        s.signals.append(f"dropped past date {s.deadline} (not a live deadline)")
        s.deadline = ""

    # Probability: base rate adjusted by access signals and verification.
    p = 0.30 if verified else 0.12
    for sig in FREE_SIGNALS:
        if sig in lowered:
            p += 0.10
            s.signals.append(f"free entry signal: '{sig}'")
    for sig in EASY_SIGNALS:
        if sig in lowered:
            p += 0.05
            s.signals.append(f"open-access signal: '{sig}'")
    for sig in HARD_SIGNALS:
        if sig in lowered:
            p -= 0.06
            s.signals.append(f"friction signal: '{sig}'")
    s.probability = round(min(0.85, max(0.03, p)), 2)

    # Effort: 1 (trivial) .. 5 (major project), from scope signals.
    e = 3.0
    if any(w in lowered for w in ("simple", "single file", "one file", "小工具", "short story")):
        e = 2.0
        s.signals.append("low-scope signal")
    if any(w in lowered for w in ("build a full", "multi-week", "team required", "120 minutes")):
        e = 5.0
        s.signals.append("high-scope signal")
    s.effort = e

    s.value = round((s.prize_usd * s.probability) / s.effort, 2) if s.prize_usd else 0.0
    return s
