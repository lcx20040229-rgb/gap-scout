"""Unit tests for Gap Scout search: query rewriting, URL dedupe and the
relevance filter (stdlib unittest, no dependencies, no network — the
search backend transport is stubbed with canned result HTML).

Run: python3 -m unittest discover -s tests
"""

import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import research  # noqa: E402
from research import Candidate, build_queries, canonical_url, is_relevant, relevance, topic_terms  # noqa: E402


class TestBuildQueries(unittest.TestCase):
    def test_topic_comes_first_and_variants_follow(self):
        qs = build_queries("AI agent bounties")
        self.assertEqual(qs[0], "AI agent bounties")
        self.assertGreaterEqual(len(qs), 5)
        self.assertTrue(any("hackathon" in q for q in qs))
        self.assertTrue(any("grant" in q for q in qs))

    def test_no_duplicates_and_whitespace_normalised(self):
        qs = build_queries("  AI   agent  bounties ")
        self.assertEqual(len(qs), len(set(qs)))
        self.assertEqual(qs[0], "AI agent bounties")


class TestCanonicalUrl(unittest.TestCase):
    def test_tracking_params_and_www_stripped(self):
        a = canonical_url("https://www.example.com/page/?utm_source=x&msockid=09ae&id=7#frag")
        b = canonical_url("https://example.com/page?id=7")
        self.assertEqual(a, b)

    def test_real_params_kept_and_sorted(self):
        self.assertEqual(canonical_url("https://example.com/p?b=2&a=1"),
                         "https://example.com/p?a=1&b=2")

    def test_trailing_slash_normalised(self):
        self.assertEqual(canonical_url("https://example.com/a/"),
                         canonical_url("https://example.com/a"))


class TestTopicTerms(unittest.TestCase):
    def test_stopwords_removed(self):
        self.assertEqual(topic_terms("the best AI agent bounties"),
                         ["ai", "agent", "bounties"])


class TestRelevance(unittest.TestCase):
    def test_explainer_page_is_not_relevant(self):
        cand = Candidate(title="What is Artificial Intelligence (AI)? - IBM",
                         url="https://www.ibm.com/think/topics/artificial-intelligence",
                         snippet="Artificial intelligence is technology that enables computers to learn.")
        terms = topic_terms("AI agent bounties")
        coverage, matched, opp = relevance(cand, terms)
        self.assertFalse(opp)
        self.assertFalse(is_relevant(cand, terms))

    def test_hackathon_page_is_relevant(self):
        cand = Candidate(title="AI Agents Hackathon - $50,000 in prizes",
                         url="https://example.devpost.com/",
                         snippet="Build an AI agent and win bounties. Submissions close soon.")
        terms = topic_terms("AI agent bounties")
        coverage, matched, opp = relevance(cand, terms)
        self.assertTrue(opp)
        self.assertEqual(coverage, 1.0)
        self.assertTrue(is_relevant(cand, terms))

    def test_plural_variants_match(self):
        cand = Candidate(title="Bounty program for agents",
                         url="https://example.com/", snippet="An AI bounty board.")
        terms = topic_terms("AI agent bounties")
        _, matched, _ = relevance(cand, terms)
        self.assertIn("bounties", matched)  # 'bounty' in text matches term 'bounties'

    def test_opportunity_without_topic_coverage_is_dropped(self):
        cand = Candidate(title="Cooking competition - win a prize",
                         url="https://example.com/", snippet="Best cake wins $500.")
        terms = topic_terms("AI agent bounties")
        self.assertFalse(is_relevant(cand, terms))


BING_HTML = """
<html><body><ol>
<li class="b_algo"><h2><a href="https://devpost.com/hackathons/ai-agents">AI Agents Hackathon on Devpost</a></h2>
<p>Build AI agents, $50,000 prize pool for bounty hunters. Free to enter.</p></li>
<li class="b_algo"><h2><a href="https://www.devpost.com/hackathons/ai-agents/?utm_source=bing&msockid=zz">AI Agents Hackathon on Devpost</a></h2>
<p>Duplicate listing of the same hackathon.</p></li>
<li class="b_algo"><h2><a href="https://www.ibm.com/think/topics/artificial-intelligence">What is AI? - IBM</a></h2>
<p>Artificial intelligence explained for beginners.</p></li>
<li class="b_algo"><h2><a href="https://example.com/ai-bounty-board">AI Agent Bounty Board</a></h2>
<p>Open bounties for AI agent builders, new grants weekly.</p></li>
</ol></body></html>
"""


class TestSearchMergeFilter(unittest.TestCase):
    def test_search_dedupes_and_filters(self):
        with mock.patch.object(research, "_get", return_value=BING_HTML.encode()):
            results = research.search("AI agent bounties", limit=10)
        urls = [c.url for c in results]
        self.assertEqual(len(urls), 2)                      # 4 raw -> 1 dupe + 1 explainer removed
        self.assertTrue(any("devpost.com" in u for u in urls))
        self.assertTrue(any("ai-bounty-board" in u for u in urls))
        self.assertFalse(any("ibm.com" in u for u in urls))
        self.assertTrue(all(c.relevance >= 0.5 for c in results))

    def test_search_all_backends_down_returns_empty(self):
        with mock.patch.object(research, "_get", side_effect=OSError("no network")):
            self.assertEqual(research.search("AI agent bounties"), [])


if __name__ == "__main__":
    unittest.main()
