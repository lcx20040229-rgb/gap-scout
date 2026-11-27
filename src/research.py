"""Search and fetch layer for Gap Scout (standard library only).

Read-only by construction: the only network operation here is an HTTP(S)
GET with no body, no cookies and no auth headers. There is deliberately no
code path that can submit a form, post data, or pay for anything.

Search strategy (rewritten 2026-11-27 — see NOTES.md for the before/after
measurements that motivated it):

1. Query rewriting: one topic becomes several queries (the topic itself
   plus opportunity-flavoured variants: bounty program, hackathon prize
   pool, competition deadline, grant funding, challenge awards).
2. Every public backend is queried for every variant and the results are
   merged, deduplicated by canonical URL (tracking parameters stripped),
   instead of stopping at the first backend that answers.
3. Relevance filter: a candidate survives only if its title/snippet both
   mentions an opportunity signal (bounty, hackathon, prize, grant, ...)
   and covers at least half of the topic's terms. Survivors are ranked by
   topic-term coverage, so the fetch budget is spent on the most relevant
   pages first. This is what keeps generic explainer pages ("What is
   AI?") out of the briefing.

Network failures never raise to the caller: search returns [] and fetch
returns ok=False with the reason attached, so the pipeline degrades
gracefully and reports unverified items instead of crashing.
"""

from __future__ import annotations

import base64
import html
import os
import re
import urllib.parse
import urllib.request
from dataclasses import dataclass, field

USER_AGENT = "Mozilla/5.0 (compatible; GapScout/0.1; read-only research agent)"
MAX_FETCH_BYTES = 400_000
MAX_TEXT_CHARS = 20_000
FETCH_TIMEOUT = 12  # seconds

# --- relevance model (kept deliberately simple and explainable) ---------

STOPWORDS = {"the", "a", "an", "for", "of", "to", "in", "on", "and", "or",
             "with", "best", "top"}

# A candidate must mention at least one of these in its title or snippet:
# the agent hunts opportunities, not information about a topic.
OPPORTUNITY_TERMS = [
    "bounty", "bounties", "hackathon", "prize", "competition", "contest",
    "challenge", "grant", "award", "cash prize", "prize pool",
    "悬赏", "奖金", "竞赛", "比赛", "黑客松", "挑战赛",
]

QUERY_SUFFIXES = [
    "",
    "bounty program",
    "hackathon prize pool",
    "competition deadline enter",
    "grant funding apply",
    "challenge awards",
]

TRACKING_PARAMS = {"msockid", "fbclid", "gclid", "mc_cid", "mc_eid",
                   "ref", "ref_src", "spm", "igshid"}

RAW_POOL_CAP = 40      # stop collecting raw candidates beyond this
PER_QUERY_LIMIT = 10   # results taken per backend per query
MIN_TOPIC_COVERAGE = 0.5  # fraction of topic terms a candidate must match


@dataclass
class Candidate:
    title: str
    url: str
    snippet: str = ""
    page_text: str = ""
    verified: bool = False
    fetch_error: str = ""
    relevance: float = 0.0          # topic-term coverage, 0..1
    matched_terms: list[str] = field(default_factory=list)


@dataclass
class FetchResult:
    ok: bool
    text: str = ""
    error: str = ""


def allowed_domains() -> list[str]:
    raw = os.environ.get("ALLOWED_DOMAINS", "")
    return [d.strip().lower() for d in raw.split(",") if d.strip()]


def domain_allowed(url: str) -> bool:
    """Whitelist check. Empty whitelist = allow any public domain."""
    domains = allowed_domains()
    if not domains:
        return True
    host = (urllib.parse.urlparse(url).hostname or "").lower()
    return any(host == d or host.endswith("." + d) for d in domains)


def _get(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=FETCH_TIMEOUT) as resp:
        return resp.read(MAX_FETCH_BYTES)


def _strip_html(raw: str) -> str:
    raw = re.sub(r"(?is)<(script|style|noscript).*?</\1>", " ", raw)
    raw = re.sub(r"(?s)<[^>]+>", " ", raw)
    return re.sub(r"\s+", " ", html.unescape(raw)).strip()


def _unwrap_redirect(href: str) -> str:
    """Search backends wrap result URLs: DDG uses uddg=<url>; Bing uses
    u=a1<base64-of-url>. Decode both; anything else is returned as-is."""
    href = html.unescape(href)
    parsed = urllib.parse.urlparse(href)
    qs = urllib.parse.parse_qs(parsed.query)
    if "uddg" in qs:
        return qs["uddg"][0]
    if "u" in qs:
        u = qs["u"][0]
        if u.startswith("a1"):
            try:
                payload = u[2:]
                payload += "=" * (-len(payload) % 4)
                decoded = base64.urlsafe_b64decode(payload).decode("utf-8", "replace")
                if decoded.startswith("http"):
                    return decoded
            except Exception:
                pass
        elif u.startswith("http"):
            return u
    return href


def _parse_bing(raw: str, limit: int) -> list[Candidate]:
    out: list[Candidate] = []
    for block in re.findall(r'(?s)<li class="b_algo".*?</li>', raw):
        m = re.search(r'<h2[^>]*>\s*<a[^>]*href="([^"]+)"[^>]*>(.*?)</a>', block, re.S)
        if not m:
            continue
        url, title = _unwrap_redirect(m.group(1)), _strip_html(m.group(2))
        sm = re.search(r'(?s)<p[^>]*>(.*?)</p>', block)
        snippet = _strip_html(sm.group(1)) if sm else ""
        if url.startswith("http") and domain_allowed(url):
            out.append(Candidate(title=title or url, url=url, snippet=snippet))
        if len(out) >= limit:
            break
    return out


def _parse_ddg_lite(raw: str, limit: int) -> list[Candidate]:
    out: list[Candidate] = []
    for m in re.finditer(r'class="result-link"[^>]*href="([^"]+)"[^>]*>(.*?)</a>', raw, re.S):
        url, title = _unwrap_redirect(m.group(1)), _strip_html(m.group(2))
        if url.startswith("http") and domain_allowed(url):
            out.append(Candidate(title=title or url, url=url))
        if len(out) >= limit:
            break
    return out


def _parse_ddg_html(raw: str, limit: int) -> list[Candidate]:
    out: list[Candidate] = []
    for m in re.finditer(r'class="result__a"[^>]*href="([^"]+)"[^>]*>(.*?)</a>', raw, re.S):
        url, title = _unwrap_redirect(m.group(1)), _strip_html(m.group(2))
        if url.startswith("http") and domain_allowed(url):
            out.append(Candidate(title=title or url, url=url))
        if len(out) >= limit:
            break
    return out


_BACKENDS = [
    ("https://www.bing.com/search?q={q}", _parse_bing),
    ("https://lite.duckduckgo.com/lite/?q={q}", _parse_ddg_lite),
    ("https://html.duckduckgo.com/html/?q={q}", _parse_ddg_html),
]


# --- query rewriting, dedupe, relevance ---------------------------------

def build_queries(topic: str) -> list[str]:
    """Expand one topic into several opportunity-flavoured queries."""
    topic = " ".join((topic or "").split())
    queries: list[str] = []
    for suffix in QUERY_SUFFIXES:
        q = f"{topic} {suffix}".strip()
        if q and q not in queries:
            queries.append(q)
    return queries


def canonical_url(url: str) -> str:
    """Normalise a URL for deduplication: lowercase host without 'www.',
    no fragment, no trailing slash, tracking parameters removed, the
    remaining query parameters sorted."""
    p = urllib.parse.urlparse(url)
    host = (p.hostname or "").lower()
    if host.startswith("www."):
        host = host[4:]
    pairs = [(k, v) for k, v in urllib.parse.parse_qsl(p.query)
             if not (k.lower().startswith("utm_") or k.lower() in TRACKING_PARAMS)]
    pairs.sort()
    path = p.path.rstrip("/") or "/"
    return urllib.parse.urlunparse(
        (p.scheme.lower(), host, path, "", urllib.parse.urlencode(pairs), ""))


def topic_terms(topic: str) -> list[str]:
    """Content words of the topic (latin words and CJK runs, no stopwords)."""
    tokens = re.findall(r"[a-z0-9]+|[一-鿿]+", (topic or "").lower())
    return [t for t in tokens if len(t) >= 2 and t not in STOPWORDS]


def _term_variants(term: str) -> set[str]:
    """Singular/plural variants so 'bounties' matches 'bounty' and back."""
    variants = {term}
    if term.endswith("ies") and len(term) > 3:
        variants.add(term[:-3] + "y")
    if term.endswith("s") and len(term) > 2:
        variants.add(term[:-1])
    if not term.endswith("s"):
        variants.add(term + "s")
    return variants


def _term_in_text(term: str, text: str) -> bool:
    if term.isascii():
        return any(re.search(rf"\b{re.escape(v)}\b", text)
                   for v in _term_variants(term))
    return any(v in text for v in _term_variants(term))


def relevance(candidate: Candidate, terms: list[str]) -> tuple[float, list[str], bool]:
    """Explainable relevance of one candidate.

    Returns (coverage, matched_terms, has_opportunity_signal):
    coverage is the fraction of topic terms found in title+snippet;
    has_opportunity_signal is True when an OPPORTUNITY_TERMS entry appears.
    """
    text = f"{candidate.title} {candidate.snippet}".lower()
    matched = [t for t in terms if _term_in_text(t, text)]
    coverage = len(matched) / len(terms) if terms else 0.0
    has_opportunity = any(t in text for t in OPPORTUNITY_TERMS)
    return coverage, matched, has_opportunity


def is_relevant(candidate: Candidate, terms: list[str]) -> bool:
    """Keep a candidate only if it looks like an actual opportunity:
    an opportunity signal plus at least half the topic terms covered."""
    coverage, _, has_opportunity = relevance(candidate, terms)
    if not terms:
        return has_opportunity
    return has_opportunity and coverage >= MIN_TOPIC_COVERAGE


def search(topic: str, limit: int = 10) -> list[Candidate]:
    """Search all public backends with rewritten queries, merge, dedupe,
    relevance-filter and rank. Returns [] if nothing relevant is found."""
    terms = topic_terms(topic)
    pool: dict[str, Candidate] = {}
    for query in build_queries(topic):
        encoded = urllib.parse.quote_plus(query)
        for template, parser in _BACKENDS:
            try:
                raw = _get(template.format(q=encoded)).decode("utf-8", errors="replace")
            except Exception:
                continue
            for cand in parser(raw, PER_QUERY_LIMIT):
                key = canonical_url(cand.url)
                if key in pool:
                    if not pool[key].snippet and cand.snippet:
                        pool[key].snippet = cand.snippet
                    continue
                pool[key] = cand
        if len(pool) >= RAW_POOL_CAP:
            break

    ranked: list[Candidate] = []
    for cand in pool.values():
        coverage, matched, has_opportunity = relevance(cand, terms)
        cand.relevance = round(coverage, 2)
        cand.matched_terms = matched
        if has_opportunity and (not terms or coverage >= MIN_TOPIC_COVERAGE):
            ranked.append(cand)
    ranked.sort(key=lambda c: c.relevance, reverse=True)
    return ranked[:limit]


def fetch(url: str) -> FetchResult:
    """GET a page and return its stripped text. Never raises."""
    if not domain_allowed(url):
        return FetchResult(ok=False, error="domain not in ALLOWED_DOMAINS whitelist")
    try:
        raw = _get(url)
    except Exception as exc:  # network down, 403/404, timeout, TLS, ...
        return FetchResult(ok=False, error=f"{type(exc).__name__}: {exc}")
    try:
        text = _strip_html(raw.decode("utf-8", errors="replace"))
    except Exception as exc:
        return FetchResult(ok=False, error=f"decode error: {exc}")
    if not text:
        return FetchResult(ok=False, error="empty page text (JS-only or non-HTML)")
    return FetchResult(ok=True, text=text[:MAX_TEXT_CHARS])
