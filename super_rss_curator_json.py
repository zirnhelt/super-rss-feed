#!/usr/bin/env python3
"""
Super RSS Feed Curator - JSON Feed Edition
Aggregates feeds, deduplicates, scores with Claude, generates categorized JSON feeds
"""

import os
import sys
import json
import glob
import hashlib
import hmac
import re
import concurrent.futures
import threading
from html import escape as html_escape
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime
from zoneinfo import ZoneInfo
from collections import defaultdict, Counter
from typing import List, Dict, Optional, Set, Tuple
from pathlib import Path

import feedparser
import requests
from bs4 import BeautifulSoup
from difflib import SequenceMatcher
from functools import lru_cache
from urllib.parse import urlparse, parse_qs, urlencode, urlunparse, quote, urljoin
import anthropic
from fetch_images import batch_fetch_images, is_favicon_fallback
import cohere_integration
import api_usage
import config_loader
from cache import Cache, FeedHTTPCache, atomic_write_json, atomic_write_text
from sanitize import get_public, safe_url, sanitize_feed, sanitize_html

# Configuration paths (kept for direct file access e.g. scoring_mode.json)
CONFIG_DIR = Path(__file__).parent / 'config'

CATEGORIES = config_loader.load_categories_config()
CATEGORY_RULES = config_loader.load_category_rules_config()
FILTERS = config_loader.load_filters_config()
LIMITS = config_loader.load_limits_config()
SYSTEM = config_loader.load_system_config()
FEEDS_CONFIG = config_loader.load_feeds_config()
SOURCE_PREFS = config_loader.load_source_preferences()
SUBSCRIBER_ACCESS = SOURCE_PREFS.get('subscriber_access', {}).get('sources', {})
APPLE_NEWS_CHANNELS = SOURCE_PREFS.get('apple_news_channels', {}).get('sources', {})
APPLE_NEWS_PRIMARY_CHANNEL_LINK = SOURCE_PREFS.get('apple_news_channels', {}).get(
    'use_as_primary_link', False
)
# Sources exempt from the two subjective content gates — filter_by_content_type()
# and scrub_feed_with_haiku(). Those gates triage 1200 articles nobody chose, by
# judging whether a headline is newsworthy consumer content. A feed added to
# feeds.opml deliberately has already answered that question, and a machine-written
# operational report is a category error for the rubric: the Cariboo Signals episode
# review scored 'analysis'/84 one day and 'fluff'/56 the next, and was dropped on the
# second. Exempt sources still pass through scoring, URL dedup, the quality floor
# and slot allocation like anything else; story-overlap dedup skips them (below).
EDITORIAL_EXEMPT_SOURCES = frozenset(SOURCE_PREFS.get('editorial_exempt_sources', []))
# An editorial source ships in one feed only. Without a home, a review the categorizer
# filed under news made news a feed that "carries" reviews, so the same-morning refresh
# spliced every later review into both and the retention merge kept the copies.
EDITORIAL_HOME = dict(SOURCE_PREFS.get('editorial_home_category', {}))


def _misfiled_editorial(item: Dict, cat_key: str) -> bool:
    """Whether a retained feed item is from an editorial source homed in another category."""
    home = EDITORIAL_HOME.get(((item.get('authors') or [{}])[0]).get('name'))
    return bool(home) and home != cat_key


# Headline series whose every instalment is a different story under the same kicker.
SERIES_TITLE_RE = re.compile(
    '|'.join(SOURCE_PREFS.get('series_title_patterns', [])) or r'(?!)', re.I)


def _story_dedup_exempt(source: str, title: str = '') -> bool:
    """Editorial-exempt sources and series headlines skip story-overlap dedup;
    URL-hash dedup still applies.

    Their titles are templated ("Episode Review — Cariboo Signals, September 29,
    2026"), so every issue shares its term set with the last one: the cross-run
    check suppressed every review after the first for a fortnight. The Tribune's
    "MEET THE CANDIDATES: City councillor candidate <name>" series lost all seven
    council profiles of 2026-10-07..09 the same way, to the mayoral one the day before.
    """
    return source in EDITORIAL_EXEMPT_SOURCES or bool(SERIES_TITLE_RE.search(title or ''))


# Sources that must never enter the podcast pool. A source reporting *on* the
# podcast would otherwise be routed into an episode, and the show would discuss
# its own review of itself. Enforced in save_podcast_cache() and both cache
# loaders rather than at one call site: the pool has two writers (the candidate
# branch and the post-categorisation save of every published article), and only
# the loaders can evict entries an earlier build already banked.
try:
    PODCAST_EXCLUDED_SOURCES = frozenset(
        config_loader.load_podcast_schedule_config().get('excluded_sources', []))
except Exception:
    PODCAST_EXCLUDED_SOURCES = frozenset()


def is_blocked_source(source: Optional[str]) -> bool:
    """Whether `source` matches a `filters.json` blocked_sources entry (substring, any case).

    The one definition, so intake and every path that reuses stored articles agree.
    Intake alone left Mother Jones in the feeds (retention), the podcast pool and the
    holdover bank for a week after the block.
    """
    source_lower = (source or '').lower()
    return any(blocked in source_lower for blocked in FILTERS['blocked_sources'])


def _pool_source_excluded(source: Optional[str]) -> bool:
    """A source the podcast pool refuses: the show's own, or one the reader blocked."""
    return source in PODCAST_EXCLUDED_SOURCES or is_blocked_source(source)


# Titles dropped as gate_reject that this run has already printed (see
# generate_podcast_feed): seven theme feeds see the same pool.
_GATE_REJECT_LOGGED: set = set()
GATE_REJECT_LOG_CAP = 40
_GATE_REJECT_CAPPED = False


def _log_gate_reject(article) -> None:
    """Name a story the verdict removed, once per run, up to GATE_REJECT_LOG_CAP.

    A rejected civic or election story is the one loss worth seeing by name. The
    count of everything removed is always printed (the "Podcast content filter"
    line), so the cap needs saying once rather than hiding half the list.
    """
    global _GATE_REJECT_CAPPED
    if article.link in _GATE_REJECT_LOGGED:
        return
    if len(_GATE_REJECT_LOGGED) < GATE_REJECT_LOG_CAP:
        _GATE_REJECT_LOGGED.add(article.link)
        print(f"  \U0001f6ab gate_reject: [{article.source}] {article.title[:80]}")
    elif not _GATE_REJECT_CAPPED:
        _GATE_REJECT_CAPPED = True
        print(f"  \U0001f6ab gate_reject: more than {GATE_REJECT_LOG_CAP} titles; "
              f"the rest are counted, not listed (PODCAST_POOL_DEBUG=1 lists every one)")
# --- Podcast-only content exclusions -----------------------------------------
# Two subjects the show does not do: an opinion column and a crime incident.
# Deliberately scoped to the podcast pool and nowhere else — the reader still
# wants a local RCMP story in feed-local.json, and the two questions are not the
# same one. "Is this worth reading?" is what q_gate and the charters answer.
# "Is this 22 minutes of two hosts talking?" is this one, and a crime incident
# fails it however well reported: there is nothing for Riley and Casey to weigh
# that is not either speculation about a person or a recital of the police
# release. The pool loses ~1-3 stories a day, which the roundup's airtime
# budget (NEWS_ROUNDUP_COUNT, sibling repo) was already cutting anyway.
#
# Applied at ONE choke point in generate_podcast_feed(), after the fresh,
# rescued and holdover pools are merged — so a change to these lists takes
# effect on the next run rather than only on newly-cached articles, and an
# article banked before the rule existed is caught on its way out of the bank.
#
# The quality gate's reject verdict is honoured here too. The pool is captured
# before the scrub applies that verdict (see the candidate branch in main()),
# so until 2026-10-13 nothing the reader had rejected — the built-in subjects
# or a line in config/standing_preferences.txt — ever reached the show: Mother
# Jones aired as a deep-dive source the day after it was blocked. The pool and
# the feed are now deliberately NOT independent for a gate reject.
try:
    PODCAST_EXCLUDED_CONTENT = (
        config_loader.load_podcast_schedule_config().get('excluded_content', {}))
except Exception:
    PODCAST_EXCLUDED_CONTENT = {}


def _crime_hit_count(text: str, keywords) -> int:
    """Word-boundary hits, never substrings.

    Plain `in` matching files "Charleston" as a charge and "assaulted the
    record" as an assault. The sibling repo learned the same lesson filing a
    Highway 1 story under astrophysics because 'star' is inside 'starting'.
    """
    if not text:
        return 0
    return sum(1 for kw in keywords
               if re.search(r'\b' + re.escape(kw) + r'\b', text))


def _is_general_crime_story(title: str, description: str, category: str = None) -> bool:
    """True when the article's PRIMARY subject is a crime incident.

    Three narrowing rules, each of which removes a false positive measured
    against the live 1,545-article pool on 2026-09-18 rather than a
    hypothetical one. The unfiltered version cut 20 articles and 11 of them
    were wrong.

    1. **The category gates it.** A crime word inside an ai-tech story is
       describing the subject of the technology, not the story: "Lawyer fined
       $5K over AI-hallucinated witnesses in a murder case" is an AI-in-the-
       courts story the show covers on purpose, and so are Flock licence-plate
       cameras and a gaming monitor built for shooters. Only the categories in
       `categories` are judged at all.

    2. **The title anchors it.** Primary subject is a question about placement,
       not volume — a headline states what a story is about. A description-only
       hit is a passing mention: the CPJ and Amnesty pieces that cite an arrest
       in their body are press-freedom and human-rights reporting, and an
       article whose headline never says crime is not primarily about crime.

    3. **Ambiguous terms need justice context.** 'shooting' is a sport in
       "Lone Butte woman sees success in competitive shooting" and a verdict in
       "B.C. shooting-murder trial closes"; 'on trial' is a Windows driver
       deprecation. The unambiguous list (stabbing, homicide, manslaughter,
       drug bust) stands on a title hit alone; everything else needs a police,
       court or Crown term somewhere in the article.

    Any exemption hit clears the article outright, ahead of all three. The
    exemptions are the show's actual beats: cybercrime is ai-tech material,
    MMIWG and residential schools are Indigenous Lands material whose subject
    is the system rather than the incident, and a Wildlife Act sentencing is a
    Wild Spaces story. Missing one blotter item costs a thin roundup entry;
    a false positive deletes the day's strongest story with nothing in the log
    naming it.
    """
    crime_cfg = PODCAST_EXCLUDED_CONTENT.get('crime', {})
    if not crime_cfg.get('enabled', False):
        return False

    categories = {c.lower() for c in crime_cfg.get('categories', [])}
    if categories and (category or 'news').lower() not in categories:
        return False

    unambiguous = [k.lower() for k in crime_cfg.get('incident_keywords', [])]
    ambiguous = [k.lower() for k in crime_cfg.get('ambiguous_keywords', [])]
    justice = [k.lower() for k in crime_cfg.get('justice_context_keywords', [])]
    exempt = [k.lower() for k in crime_cfg.get('exempt_keywords', [])]

    title_l = (title or '').lower()
    full_l = f"{title_l} {(description or '').lower()}"

    # "Local Journalism Initiative" is a reporter-funding byline, not a press-freedom
    # story. Left in, it matched the `journalism` exemption and cleared a Quesnel jail
    # story that led the 2026-09-22 roundup.
    if _crime_hit_count(full_l.replace('local journalism initiative', ' '), exempt):
        return False
    if _crime_hit_count(title_l, unambiguous):
        return True
    if _crime_hit_count(title_l, ambiguous):
        return bool(_crime_hit_count(full_l, justice))
    return False


# Categories whose feed ignores the reader's `[show]` standing preferences
# (system.json -> standing_preferences.show_only_open_categories). The news head is
# where the reader catches up on the world; the show is where those lines bite.
SHOW_ONLY_OPEN_CATEGORIES = frozenset(
    (SYSTEM.get('standing_preferences') or {}).get('show_only_open_categories', ['news']))


def _feed_rejects(article) -> bool:
    """Whether the gate's verdict keeps this article out of its category feed.

    An "x" verdict drops it everywhere; an "s" verdict (a `[show]` line) only from
    the categories outside SHOW_ONLY_OPEN_CATEGORIES. None means unjudged: kept.
    """
    if getattr(article, 'gate_reject', None):
        return True
    return (bool(getattr(article, 'gate_show_reject', None))
            and (getattr(article, 'category', None) or 'news') not in SHOW_ONLY_OPEN_CATEGORIES)


def _show_verdict(article) -> Optional[bool]:
    """The gate's verdict for the show: rejected on either flag, None when unjudged.

    This is what a pool or bank row stores as `gate_reject`, so every podcast-side
    reader keeps meaning "not for the show" without knowing about the scope tag.
    """
    verdict = getattr(article, 'gate_reject', None)
    if verdict is None:
        return None
    return bool(verdict or getattr(article, 'gate_show_reject', None))


def _gate_reject_honoured() -> bool:
    """Whether the gate's reject verdict removes an article from the show.

    One answer for the choke point, the bank and the review page's pool label, so
    `enabled: false` (which turns every exclusion off) cannot leave one of them still
    treating a reject as gone.
    """
    return bool(PODCAST_EXCLUDED_CONTENT.get('enabled', False)
                and PODCAST_EXCLUDED_CONTENT.get('gate_reject', False))


def podcast_content_exclusion(article) -> Optional[str]:
    """Reason this article must not enter a podcast episode, or None.

    Returns the reason string rather than a bool so the run can report what it
    cut and why — a filter that silently removes articles is indistinguishable
    from a thin news day, which is the failure mode the sibling repo's
    ROUNDUP_THEME_FLOOR degradation exists to catch from the other end.
    """
    if not PODCAST_EXCLUDED_CONTENT.get('enabled', False):
        return None

    # The gate's verdict. None means it never ruled (an API failure, or an entry
    # cached before the verdict was stored) and is kept: fail open, as the gate does.
    if _gate_reject_honoured() and _show_verdict(article):
        return 'gate_reject'

    source = getattr(article, 'source', '') or ''
    title = getattr(article, 'title', '') or ''
    description = getattr(article, 'description', '') or ''

    # Opinion. The charters deliberately protect grounded trade-press
    # commentary (news_interests.txt: a Western Producer column on equipment
    # subscriptions is working-lands journalism, not a hot take), so the
    # exemption list is the seam between "the show avoids op-eds" and that
    # standing judgment. Widen or empty the list rather than the rule.
    excluded_types = {t.lower() for t in PODCAST_EXCLUDED_CONTENT.get('content_types', [])}
    exempt_sources = set(PODCAST_EXCLUDED_CONTENT.get('content_type_exempt_sources', []))
    content_type = (getattr(article, 'content_type', None) or '').lower()
    if content_type and content_type in excluded_types and source not in exempt_sources:
        return f'content_type:{content_type}'

    if _is_general_crime_story(title, description,
                               getattr(article, 'category', None)):
        return 'crime_incident'

    if _is_offshow_music_story(article):
        return 'music_outlet'

    return None


def _is_offshow_music_story(article) -> bool:
    """A music blog's story with nothing local or community about it.

    The music outlets are niche sources for the reader's Miscellany feed; on the
    show they air only when the story is anchored in the Cariboo or is about a
    community making music (`excluded_content.music_outlets`). Scoped by outlet:
    a music story from a local paper never reaches this test.
    """
    rule = PODCAST_EXCLUDED_CONTENT.get('music_outlets') or {}
    if not rule.get('enabled', False):
        return False
    if (getattr(article, 'source', '') or '') not in set(rule.get('sources', [])):
        return False
    if (getattr(article, 'local', 0) or 0) >= CARIBOO_FOCUS_MIN_LOCAL:
        return False
    text = f"{getattr(article, 'title', '') or ''} {getattr(article, 'description', '') or ''}".lower()
    if any(signal in text for signal in FILTERS.get('local_signals', [])):
        return False
    return not any(_keyword_pattern(phrase).search(text)
                   for phrase in rule.get('community_phrases', []))


SCORING_WEIGHTS = config_loader.load_scoring_weights() or {
    'general': {'w_quality': 0.25, 'w_relevance': 0.55, 'w_local': 0.20},
    'podcast': {'w_quality': 0.25, 'w_relevance': 0.0, 'w_local': 0.10, 'w_theme': 0.65}
}
SCORING_MODIFIERS = config_loader.load_scoring_modifiers() or {
    'local_keyword_bonus': 25,
    'wire_quality_penalty': -10,
    'source_type_quality_adjustments': {}
}
FEED_SLOTS = config_loader.load_feed_slots_config()

# ════════════════════════════════════════════════════════════════════════════════

def _build_prescore_keywords() -> frozenset:
    """Union of all category include-keywords plus local signals.

    Reused as a free relevance gate for high-volume aggregator sources
    (e.g. Kagi Small Web) so off-topic articles never reach paid scoring.
    """
    keywords = set()
    for rules in CATEGORY_RULES.values():
        for kw in rules.get('include', []):
            keywords.add(kw.lower())
    for signal in FILTERS.get('local_signals', []):
        keywords.add(signal.lower())
    return frozenset(keywords)

PRESCORE_KEYWORDS = _build_prescore_keywords()

def _build_all_podcast_keywords(schedule_config: Dict) -> frozenset:
    """Collect all keyword strings across all podcast themes (lowercased)."""
    keywords = set()
    for cfg in schedule_config.get('schedule', {}).values():
        for kw in cfg.get('keywords', []):
            keywords.add(kw.lower())
    return frozenset(keywords)

def _article_matches_podcast_keywords(article: 'Article', keywords: frozenset) -> bool:
    text = f"{article.title} {article.description or ''}".lower()
    return any(_keyword_pattern(kw).search(text) for kw in keywords)

def _podcast_quality(article) -> Optional[int]:
    """Best interest-independent quality signal for podcast gating.

    Prefers the absolute quality gate score, then the Claude quality dimension.
    Returns None when neither exists (legacy cache entries, Cohere-only
    articles) so callers can decide their own fallback — never silently
    substitute the interest composite here.
    """
    q = getattr(article, 'q_gate', None)
    if q is not None:
        return int(q)
    q = getattr(article, 'quality', 0)
    if q and q > 0 and not getattr(article, 'cohere_scored', False):
        return int(q)
    return None

def podcast_reserved_sources(schedule_config: Optional[Dict]) -> Set[str]:
    """Lower-cased union of every day's `rescore_sources` in the podcast schedule."""
    if not schedule_config:
        return set()
    return {
        s.lower()
        for day_cfg in (schedule_config.get('schedule') or {}).values()
        for s in (day_cfg.get('rescore_sources') or [])
    }


def cap_podcast_intake(candidates: List, reserved_sources: Set[str], cap: int,
                       reserve_cap: int) -> Tuple[List, int]:
    """Bound a run's podcast-pool intake, with a lane for each theme's own outlets.

    Every new pool entry costs seven theme scores, so intake is capped and the
    general cap ranks on interest-independent quality. That ranking is theme-blind:
    on 2026-12-01 it admitted 250 of 1,472 articles and CBC Arts, Atlas Obscura and
    The Narwhal got one each, leaving Monday's targeted rescore three candidates.
    Outlets a day lists in `rescore_sources` are on-theme by construction, so they
    get up to `reserve_cap` places of their own on top of `cap`. Returns the
    admitted articles and how many came through the reserve.
    """
    def _rank(a) -> Tuple[int, int]:
        return (_podcast_quality(a) or 0, getattr(a, 'local', 0))

    reserved = sorted((a for a in candidates
                       if (getattr(a, 'source', '') or '').lower() in reserved_sources),
                      key=_rank, reverse=True)[:reserve_cap]
    taken = {id(a) for a in reserved}
    # Everything else, reserve overflow included, competes for the general places.
    # Sorting in input order keeps ties where the old cap put them (stable sort),
    # so a reserve of 0 is exactly the old behaviour.
    general = sorted((a for a in candidates if id(a) not in taken), key=_rank, reverse=True)[:cap]
    return reserved + general, len(reserved)


def _build_us_policy_keywords() -> frozenset:
    """US-federal policy/program/agency signal terms (lowercased)."""
    return frozenset(s.lower() for s in FILTERS.get('us_policy_signals', []))

US_POLICY_KEYWORDS = _build_us_policy_keywords()

def _build_canadian_context_keywords() -> frozenset:
    """Terms signalling a Canadian angle; reuses local place-names."""
    kws = {s.lower() for s in FILTERS.get('canadian_context_signals', [])}
    kws |= {s.lower() for s in FILTERS.get('local_signals', [])}
    return frozenset(kws)

CANADIAN_CONTEXT_KEYWORDS = _build_canadian_context_keywords()

def us_policy_scope(title: str, description: str) -> Optional[str]:
    """Classify jurisdiction for US-policy stories.

    Deterministic keyword match — no API cost. Returns None for stories that
    aren't about US policy/programs, 'cross-border-impact' when a US-policy
    story also carries a Canadian angle (direct/inspirational relevance), and
    'out-of-jurisdiction' for pure US-jurisdiction stories.
    """
    text = f"{title} {description or ''}".lower()
    if not any(kw in text for kw in US_POLICY_KEYWORDS):
        return None
    if any(kw in text for kw in CANADIAN_CONTEXT_KEYWORDS):
        return 'cross-border-impact'
    return 'out-of-jurisdiction'

# Shared guidance appended to every theme-scoring system prompt so US-federal
# policy stories are judged on their Cariboo/BC relevance and impact rather than
# penalized for jurisdiction — the podcast host contextualizes that separately.
US_POLICY_SCORING_GUIDANCE = (
    "\n\nJURISDICTION NOTE: US federal policy/program stories are IN SCOPE. Score them on their "
    "relevance and impact to the Cariboo/BC audience (trade effects, precedent, or inspiration) — "
    "do NOT penalize a story merely for being US-jurisdiction. The host contextualizes jurisdiction "
    "separately on-air."
)

def min_score_for_category(category: str) -> int:
    """Per-category quality floor, falling back to the global min_claude_score."""
    return LIMITS.get('min_score_by_category', {}).get(category or 'news', LIMITS['min_claude_score'])

_brave_call_count = 0
_brave_quota_exceeded = False
_brave_lock = threading.Lock()
# The Brave Search key is shared with curated-podcast-generator, whose research
# budget is the same monthly cap; a night of mass 403s must not spend it.
BRAVE_MAX_CALLS_PER_RUN: int = int(SYSTEM.get('brave', {}).get('max_calls_per_run', 25))


def _take_brave_call() -> bool:
    """Reserve one Brave call against this run's budget; False means don't call.

    Every Brave request in the curator goes through here, so the run count, the
    cost tracker and the cap can't disagree.
    """
    global _brave_call_count
    with _brave_lock:
        if _brave_quota_exceeded or _brave_call_count >= BRAVE_MAX_CALLS_PER_RUN:
            return False
        _brave_call_count += 1
    api_usage.record_call('brave')
    if _brave_call_count == BRAVE_MAX_CALLS_PER_RUN:
        print(f"  ⚠️  Brave: reached max_calls_per_run ({BRAVE_MAX_CALLS_PER_RUN}); no more Brave calls this run")
    return True

# Cache files
SCORED_CACHE_FILE = SYSTEM['cache_files']['scored_articles']
WLT_CACHE_FILE = SYSTEM['cache_files']['wlt']
SHOWN_CACHE_FILE = SYSTEM['cache_files']['shown_articles']
EXTRACT_CACHE_FILE = SYSTEM['cache_files']['extract_cache']
PODCAST_CACHE_FILE = 'podcast_articles_cache.json'  # Weekly cache for podcast feeds
PODCAST_SHOWN_FILE = 'podcast_shown_cache.json'      # Tracks URLs used in each day's podcast episode
PODCAST_SHOWN_TTL_DAYS = 7                           # Exclude articles shown in the last 7 days
THEME_SCORE_CACHE_FILE = 'theme_scores_cache.json'  # Cache for per-article theme scores
THEME_SCORE_CACHE_TTL_DAYS = 7
THEME_SCORE_CACHE_VERSION = 'v6'  # v6: Haiku 5.5 rescores (v5: charters recalibrated, percentile selection)
PENDING_THEME_BATCH_FILE = 'pending_theme_batch.json'  # Tracks in-flight async theme batch
SHOWN_TERMS_CACHE_FILE = 'shown_terms_cache.json'   # Term sets for cross-run story dedup
THEME_HOLDOVER_FILE = 'theme_holdover_cache.json'   # Cross-week pool of theme-relevant articles
THEME_HOLDOVER_TTL_DAYS = 28                         # 4 weeks — covers monthly themed episode cycles
# Upper bound on each day's *available* (non-USED) holdover bank. Banking is
# unconditional and percentile-based, so it admits far more per run than one
# episode can drain; left unbounded the bank grew ~70-100 entries/day/theme and
# eventually consumed the whole candidate pool. See save_theme_holdover_cache().
THEME_HOLDOVER_MAX_AVAILABLE_PER_DAY = 400
CALIBRATION_STATS_CACHE_FILE = 'calibration_stats_cache.json'  # Rolling per-run audit stats
CALIBRATION_STATS_TTL_DAYS = 14                      # Window consumed by the weekly calibration agent
FEED_HTTP_CACHE_FILE = 'feed_http_cache.json'        # Per-feed ETag/Last-Modified/skip_until state
APPLE_NEWS_CACHE_FILE = 'apple_news_cache.json'      # Harvested apple.news article + channel IDs
APPLE_NEWS_ARTICLE_TTL_DAYS = 14                     # Matches the longest category-feed retention

# Local papers whose homepages are scraped alongside their RSS (system.json → local_scrapes).
LOCAL_SCRAPES: List[Dict[str, str]] = SYSTEM.get('local_scrapes', [])

# Cache instances (simple dict caches with TTL)
_scored_cache = Cache(SCORED_CACHE_FILE, ttl_hours=SYSTEM['cache_expiry']['scored_hours'])
_extract_cache = Cache(EXTRACT_CACHE_FILE, ttl_hours=SYSTEM['cache_expiry']['scored_hours'])
_wlt_cache = Cache(WLT_CACHE_FILE, ttl_hours=SYSTEM['cache_expiry']['scored_hours'])
_shown_cache = Cache(SHOWN_CACHE_FILE, ttl_hours=SYSTEM['cache_expiry']['shown_days'] * 24)
_shown_terms_cache = Cache(SHOWN_TERMS_CACHE_FILE, ttl_hours=SYSTEM['cache_expiry']['shown_days'] * 24, ts_field='ts')
_feed_http_cache = FeedHTTPCache(FEED_HTTP_CACHE_FILE)
# Harvested apple.news IDs. Read deep in the item-building call tree (like
# SUBSCRIBER_ACCESS), so it is module-level rather than threaded through four
# feed generators. Populated by load_apple_news_cache() in main()/bootstrap.
_apple_news_cache: Dict = {'articles': {}, 'channels': {}}

# ---------------------------------------------------------------------------
# URL canonicalization
# ---------------------------------------------------------------------------
_TRACKING_PARAMS = frozenset({
    'utm_source', 'utm_medium', 'utm_campaign', 'utm_term', 'utm_content',
    'utm_id', 'utm_reader', 'utm_name', 'utm_place',
    'traffic_source', 'traffic_type',
    'ref', 'referrer', 'ref_src', 'ref_url',
    'fbclid', 'gclid', 'msclkid', 'twclid',
    'mc_cid', 'mc_eid',
    '_ga', '_gl',
    'source', 'via',
})

def canonicalize_url(url: str) -> str:
    """Strip known tracking parameters from a URL before hashing.

    Two URLs that differ only in UTM tags or similar tracking parameters
    should be treated as the same article.
    """
    try:
        parsed = urlparse(url)
        if not parsed.query:
            return url
        params = parse_qs(parsed.query, keep_blank_values=True)
        clean = {k: v for k, v in params.items() if k.lower() not in _TRACKING_PARAMS}
        return urlunparse(parsed._replace(query=urlencode(clean, doseq=True)))
    except Exception:
        return url


_AGGREGATOR_DOMAINS = frozenset({'news.google.com'})

def _is_aggregator_url(url: str) -> bool:
    """Return True if the URL routes through a search-engine aggregator.

    Google News RSS entries use opaque encoded proxy URLs
    (news.google.com/rss/articles/CBMi…) rather than the publisher's
    canonical link, which makes cross-episode deduplication unreliable.
    """
    try:
        return urlparse(url).netloc in _AGGREGATOR_DOMAINS
    except Exception:
        return False


def _load_topic_queries() -> list:
    """Load topic search queries from config/topic_queries.json."""
    try:
        with open(CONFIG_DIR / 'topic_queries.json') as f:
            return json.load(f)
    except FileNotFoundError:
        return []


def fetch_topic_news(cutoff_date: datetime) -> List['Article']:
    """Fetch recent articles for all configured topic queries.

    Primary: Brave News API (/v1/news) — news-specific endpoint with freshness
    filtering. Falls back to Kagi Search API per query when Brave returns no
    results or errors. Returns empty list if neither key is set.
    """
    if os.environ.get('USE_SEARCH_APIS', 'true').lower() != 'true':
        return []

    # Printed, not silent: a source channel that is switched off reads exactly
    # like a quiet week (see USE_SEARCH_APIS in docs/decisions/scheduling-and-ci.md).
    if not SYSTEM.get('topic_queries', {}).get('enabled', True):
        print("  🔍 Topic queries: disabled (config/system.json topic_queries.enabled)")
        return []

    queries = _load_topic_queries()
    if not queries:
        return []

    brave_key = os.environ.get('BRAVE_API_KEY', '')
    kagi_key = os.environ.get('KAGI_API_KEY', '')

    if not brave_key and not kagi_key:
        return []

    now = datetime.now(timezone.utc)
    freshness_range = f"{cutoff_date.strftime('%Y-%m-%d')}to{now.strftime('%Y-%m-%d')}"

    class _SyntheticEntry:
        def get(self, key, default=''):
            return default

    def _make_article(url: str, title: str, snippet: str, pub_str: str, label: str):
        parsed_url = urlparse(url)
        if not (parsed_url.scheme and parsed_url.netloc):
            return None
        source_url = f"{parsed_url.scheme}://{parsed_url.netloc}"
        domain = parsed_url.netloc.lower()
        if domain.startswith('www.'):
            domain = domain[4:]
        article = Article(_SyntheticEntry(), domain, source_url, feed_url='')
        article.title = title.strip()
        if not article.title:
            return None
        article.link = url
        article.url_hash = hashlib.md5(canonicalize_url(url).encode()).hexdigest()
        article.description = '' if _is_tagline_boilerplate(snippet) else snippet
        article.summary = _clean_text(article.description, max_chars=300)
        article.excerpt = _clean_text(article.description, max_chars=600)
        if pub_str:
            try:
                article.pub_date = datetime.fromisoformat(pub_str.replace('Z', '+00:00'))
            except Exception:
                article.pub_date = now
        else:
            article.pub_date = now
        if article.pub_date < cutoff_date:
            return None
        return article

    def _fetch_brave(query_config: dict) -> List['Article']:
        global _brave_quota_exceeded
        label = query_config.get('label', 'Brave News')
        query = query_config.get('query', '')
        if not query or not _take_brave_call():
            return []
        try:
            resp = requests.get(
                'https://api.search.brave.com/res/v1/news/search',
                headers={'X-Subscription-Token': brave_key, 'Accept': 'application/json'},
                params={'q': query, 'count': 20, 'freshness': freshness_range},
                timeout=15,
            )
            resp.raise_for_status()
            if not resp.text.strip():
                return []
            results = []
            for r in resp.json().get('results') or []:
                article = _make_article(
                    url=r.get('url', ''),
                    title=r.get('title', ''),
                    snippet=r.get('description', '') or '',
                    pub_str=r.get('page_fetched', ''),
                    label=label,
                )
                if article:
                    results.append(article)
            return results
        except requests.exceptions.HTTPError as e:
            status = e.response.status_code if e.response is not None else '?'
            if status == 402:
                _brave_quota_exceeded = True
                print(f"  ✗ {label} (Brave): HTTP 402 — quota exceeded, disabling Brave for this run")
            else:
                print(f"  ✗ {label} (Brave): HTTP {status}")
        except ValueError as e:
            print(f"  ✗ {label} (Brave): invalid JSON response - {e}")
        except Exception as e:
            print(f"  ✗ {label} (Brave): {e}")
        return []

    def _fetch_kagi(query_config: dict) -> List['Article']:
        label = query_config.get('label', 'Kagi Search')
        query = query_config.get('query', '')
        if not query:
            return []
        try:
            api_usage.record_call('kagi')
            default_limit = SOURCE_PREFS.get('kagi_search_result_limit', 10)
            limit = query_config.get('max_results', default_limit)
            resp = requests.post(
                'https://kagi.com/api/v1/search',
                headers={'Authorization': f'Bearer {kagi_key}'},
                json={'query': query, 'limit': limit},
                timeout=15,
            )
            resp.raise_for_status()
            results = []
            for r in (resp.json().get('data') or {}).get('search') or []:
                if not isinstance(r, dict):
                    continue
                article = _make_article(
                    url=r.get('url', ''),
                    title=r.get('title', ''),
                    snippet=r.get('snippet', '') or '',
                    pub_str=r.get('published', ''),
                    label=label,
                )
                if article:
                    results.append(article)
            return results
        except requests.exceptions.HTTPError as e:
            status = e.response.status_code if e.response is not None else '?'
            body = e.response.text.strip()[:1000] if e.response is not None else ''
            print(f"  ✗ {label} (Kagi): HTTP {status} - {body}")
        except Exception as e:
            print(f"  ✗ {label} (Kagi): {e}")
        return []

    def _fetch_one(query_config: dict) -> List['Article']:
        label = query_config.get('label', '')
        brave_results = _fetch_brave(query_config) if brave_key else []
        if brave_results:
            print(f"  ✓ {label}: {len(brave_results)} articles (Brave)")
            return brave_results

        # Fall back to Kagi only when Brave returned nothing (empty or failed).
        kagi_results = _fetch_kagi(query_config) if kagi_key else []
        if kagi_results:
            print(f"  ✓ {label}: {len(kagi_results)} articles (Kagi)")
            return kagi_results
        return []

    all_articles: List['Article'] = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=5) as pool:
        for batch in pool.map(_fetch_one, queries):
            all_articles.extend(batch)

    print(f"  🔍 Topic queries: {len(all_articles)} articles from {len(queries)} "
          f"queries (Brave={'on' if brave_key else 'off'}, Kagi={'on' if kagi_key else 'off'})")
    _enrich_thin_local_articles(all_articles)
    return all_articles


# Kagi News cites each claim inline as "[domain#n]": the n-th article from that
# domain in the cluster's `articles` list. Runs of them ("[a#1][b#2]") are one group.
_KITE_CITATION_RE = re.compile(r'\s*((?:\[[\w.-]+#\d+\])+)')
_KITE_CITE_RE = re.compile(r'\[([\w.-]+)#(\d+)\]')


def _kite_text(text: str, attribute: bool) -> str:
    """Kite prose with its citation markers stripped, or turned into "(domain, ...)".

    The feeds show stripped prose; the podcast's body keeps the outlets so the
    hosts can attribute each claim to who reported it.
    """
    def _group(match: re.Match) -> str:
        if not attribute:
            return ''
        domains = list(dict.fromkeys(d for d, _ in _KITE_CITE_RE.findall(match.group(1))))
        return f" ({', '.join(domains)})"
    return _KITE_CITATION_RE.sub(_group, text or '').strip()


# Kite translates headline and summary to English but links the original outlet,
# and its article dicts carry no language field. The domain's country code and the
# article's own (original-language) title are the only signals, so judge by those.
# The reader takes English and French; anything else is a last resort.
_KITE_FOREIGN_TLDS = frozenset({
    'de', 'at', 'es', 'it', 'pt', 'nl', 'pl', 'ru', 'ua', 'cz', 'sk', 'hu', 'ro', 'bg',
    'gr', 'tr', 'se', 'no', 'dk', 'fi', 'is', 'ee', 'lv', 'lt', 'si', 'hr', 'rs',
    'jp', 'cn', 'kr', 'tw', 'th', 'vn', 'id', 'br', 'mx', 'ar', 'cl', 'co', 'pe', 've',
    'ir', 'il', 'sa', 'eg'})
_KITE_FOREIGN_WORDS = frozenset(
    # German, Spanish, Italian, Portuguese, Dutch
    'der die das und ist nicht ein eine nach vor zum zur über für mit von auf dem den '
    'el los las una por con para sobre del como pero más '
    'il gli della degli nel sulla sono che per non più '
    'os uma não são sobre com para '
    'het een van voor niet naar bij'.split())
_KITE_ENGLISH_WORDS = frozenset(
    'the and of to in for on with is are after over as by at from has have its his her'.split())


def _kite_is_readable(article: dict) -> bool:
    """True unless the article looks to be in a language the reader skips.

    English and French pass. A country TLD from `_KITE_FOREIGN_TLDS` fails; on
    a generic one (.com, .org) the article's own title decides, by stopwords.
    """
    domain = (article.get('domain') or '').lower()
    if domain.rsplit('.', 1)[-1] in _KITE_FOREIGN_TLDS:
        return False
    title = (article.get('title') or '').lower()
    letters = [ch for ch in title if ch.isalpha()]
    if letters and sum(ord(ch) > 0x24F for ch in letters) / len(letters) > 0.3:
        return False  # CJK, Cyrillic, Arabic... on a generic TLD
    words = re.findall(r"[^\W\d_]+", title)
    foreign = sum(w in _KITE_FOREIGN_WORDS for w in words)
    english = sum(w in _KITE_ENGLISH_WORDS for w in words)
    return not (foreign >= 2 and foreign > english)


def _kite_primary_article(story: dict) -> dict:
    """The cluster article to link: the first cited one the reader can read.

    Kite orders `articles` by fetch, not by relevance: the first is regularly a
    foreign-language page on a neighbouring story. The summary's first citation
    names the article the headline was written from, but Kite writes that in
    English whatever the outlet's language, so a German outlet's page (swr.de,
    2026-11-21) can sit behind an English headline. Order of preference: a cited
    English or French article, any such article in the cluster, then the first
    cited article whatever its language. A cited article Kite only has as a
    Google News redirect is passed over: the podcast pool refuses those.
    """
    articles = [a for a in (story.get('articles') or [])
                if isinstance(a, dict) and not _is_aggregator_url(a.get('link') or '')]
    cited: List[dict] = []
    for domain, n in _KITE_CITE_RE.findall(story.get('short_summary') or ''):
        from_domain = [a for a in articles if (a.get('domain') or '').lower() == domain.lower()]
        if from_domain:
            pick = from_domain[min(int(n), len(from_domain)) - 1]
            if pick not in cited:
                cited.append(pick)
    for pool in (cited, articles):
        for article in pool:
            if _kite_is_readable(article):
                return article
    return (cited or articles or [{}])[0]


def _kite_excerpt(story: dict) -> str:
    """The podcast's story body: summary, then talking points, outlets kept inline."""
    parts = [_kite_text(story.get('short_summary', ''), attribute=True)]
    parts += [_kite_text(p, attribute=True) for p in (story.get('talking_points') or [])
              if isinstance(p, str)]
    return _clean_text(' '.join(p for p in parts if p), max_chars=KAGI_EXCERPT_CHARS)


# Summary + talking points already fill KAGI_EXCERPT_CHARS (median 1923 chars on
# 2026-10-23), so the cluster's research rides beside `_excerpt`, not inside it.
KITE_CONTEXT_CHARS = 1500
KITE_CONTEXT_MAX_PERSPECTIVES = 3
KITE_CONTEXT_MAX_TIMELINE = 4
KITE_CONTEXT_ITEM_CHARS = 260


def _kite_context(story: dict) -> str:
    """The cluster's research the summary leaves out, as labelled lines for the show.

    Where it happened, who says what (with the outlet), the best quote, the latest
    timeline steps, and background, in that priority. Each line is kept whole: one
    that would overrun KITE_CONTEXT_CHARS is skipped for a shorter one after it.
    """
    def _clip(text: str) -> str:
        return _clean_text(_kite_text(text, attribute=True), max_chars=KITE_CONTEXT_ITEM_CHARS)

    lines: List[str] = []
    location = story.get('location')
    if isinstance(location, str) and location.strip():
        lines.append(f"Where: {_clean_text(location, max_chars=80)}")
    for view in (story.get('perspectives') or [])[:KITE_CONTEXT_MAX_PERSPECTIVES]:
        if not isinstance(view, dict) or not isinstance(view.get('text'), str):
            continue
        outlets = list(dict.fromkeys(
            s.get('name') for s in view.get('sources') or [] if isinstance(s, dict) and s.get('name')))
        cited = f" ({', '.join(outlets)})" if outlets else ''
        lines.append(f"Perspective: {_clip(view['text'])}{cited}")
    quote = story.get('quote')
    if isinstance(quote, str) and quote.strip():
        who = ', '.join(p for p in (story.get('quote_author'), story.get('quote_attribution'))
                        if isinstance(p, str) and p.strip())
        lines.append(f"Quote: \"{_clip(quote)}\"" + (f" ({_clean_text(who, max_chars=120)})" if who else ''))
    timeline = [t for t in story.get('timeline') or []
                if isinstance(t, dict) and isinstance(t.get('content'), str)]
    for step in timeline[-KITE_CONTEXT_MAX_TIMELINE:]:
        lines.append(f"Timeline: {_clean_text(str(step.get('date') or ''), max_chars=40)}: "
                     f"{_clip(step['content'])}")
    for label, key in (('Background', 'historical_background'), ('Did you know', 'did_you_know')):
        value = story.get(key)
        if isinstance(value, str) and value.strip():
            lines.append(f"{label}: {_clip(value)}")

    kept: List[str] = []
    used = 0
    for line in lines:
        if used + len(line) + 1 > KITE_CONTEXT_CHARS:
            continue
        kept.append(line)
        used += len(line) + 1
    return '\n'.join(kept)


def _make_kite_article(story: dict, category: Optional[str], cutoff_date: datetime,
                       batch_at: Optional[datetime] = None) -> Optional['Article']:
    """One Kite cluster as an Article, linked to the outlet its summary cites first."""
    primary = _kite_primary_article(story)
    url = (primary.get('link') or '').strip()
    title = (story.get('title') or '').strip()
    parsed_url = urlparse(url)
    if not title or parsed_url.scheme not in ('http', 'https') or not parsed_url.netloc:
        return None
    domain = parsed_url.netloc.lower().removeprefix('www.')
    article = Article(
        _AttrDict({
            'title': title,
            'link': url,
            'description': _kite_text(story.get('short_summary', ''), attribute=False),
        }),
        domain, f"{parsed_url.scheme}://{parsed_url.netloc}",
    )
    article.excerpt = _kite_excerpt(story)
    article.kite_context = _kite_context(story)
    article.kite_sources = int(story.get('unique_domains') or 0) or len(
        {a.get('domain') for a in story.get('articles') or [] if isinstance(a, dict)})
    article.kite_links = frozenset(
        canonicalize_url(a['link']) for a in story.get('articles') or []
        if isinstance(a, dict) and a.get('link'))
    # A provisional category from Kite's own label; deep scoring may still move it.
    article.category = category
    article.kite_batch_at = batch_at
    image = (story.get('primary_image') or {}).get('url')
    if image:
        article.image = image
    pub_str = primary.get('date', '')
    now = datetime.now(timezone.utc)
    try:
        article.pub_date = datetime.fromisoformat(pub_str.replace('Z', '+00:00')) if pub_str else now
    except ValueError:
        article.pub_date = now
    # Kite passes through publishers' dates, future ones included (a story dated
    # the next morning on 2026-10-22); one would slip under every age cutoff.
    article.pub_date = min(article.pub_date, now)
    if article.pub_date < cutoff_date:
        return None
    return article


def fetch_kite_news(cutoff_date: datetime,
                    max_batch_age_hours: Optional[float] = None) -> List['Article']:
    """Fetch pre-clustered, summarised stories from Kagi News (Kite).

    Unlike the curated OPML feeds (each chosen for personal relevance), this
    pulls Kite's own category batches. Each story is already a multi-outlet
    cluster with a written summary, so it enters the pipeline as the finished
    version of its story: it wins same-story dedup over any single outlet but a
    local one (`_source_priority`), never needs Kagi Extract (its description
    is already past the thin cutoff), and hands the podcast a researched body
    (`excerpt`, `kite_sources`). Its relevance is still scored like any article.

    Kite cuts one batch a day at 12:00 UTC (18 h before the nightly reads it), so
    a cluster yields to any outlet article published after its batch
    (`_dedup_wins`). With `max_batch_age_hours` the fetch returns nothing unless
    the batch is that fresh: the hot refresh reads each batch once, the run after
    it lands.

    Keyless per the published spec, but sends KAGI_API_KEY when set in case it
    raises anonymous rate limits. Fails open: any error just yields no articles.
    Kite's content is CC BY-NC with credit to Kagi News; the podcast credits it
    when a Kite body reaches the script.
    """
    news_cfg = SYSTEM.get('kagi_news', {})
    if not news_cfg.get('enabled', False):
        return []

    base_url = news_cfg.get('base_url', 'https://news.kagi.com')
    category_map = {k.lower(): v for k, v in (news_cfg.get('category_map') or {}).items()}
    wanted_categories = {c.lower() for c in news_cfg.get('categories', [])}
    max_per_category = news_cfg.get('max_stories_per_category', 8)

    kagi_key = os.environ.get('KAGI_API_KEY', '')
    headers = {'Authorization': f'Bearer {kagi_key}'} if kagi_key else {}

    try:
        api_usage.record_call('kite')
        resp = requests.get(f"{base_url}/api/batches/latest/categories",
                            headers=headers, params={'lang': 'en'}, timeout=15)
        resp.raise_for_status()
        batch = resp.json()
        categories = batch.get('categories') or []
    except Exception as e:
        print(f"  ✗ Kite News categories: {e}")
        return []
    try:
        batch_at: Optional[datetime] = datetime.fromisoformat(
            (batch.get('createdAt') or '').replace('Z', '+00:00'))
    except ValueError:
        batch_at = None
    if max_batch_age_hours is not None:
        age_h = ((datetime.now(timezone.utc) - batch_at).total_seconds() / 3600
                 if batch_at else None)
        if age_h is None or age_h > max_batch_age_hours:
            print(f"  📰 Kite News: batch is {f'{age_h:.1f} h' if age_h is not None else 'undated'} "
                  f"old (max {max_batch_age_hours} h) — skipped")
            return []

    matched = [c for c in categories
               if c.get('categoryId', '').lower() in wanted_categories
               or c.get('categoryName', '').lower() in wanted_categories]
    found = {c.get('categoryName', '').lower() for c in matched} | {
        c.get('categoryId', '').lower() for c in matched}
    missing = sorted(wanted_categories - found)
    if missing:
        # Kite only lists a category in a batch that has stories for it.
        print(f"  ⚠️  Kite News: not in this batch: {', '.join(missing)}")

    all_articles: List['Article'] = []
    for cat in matched:
        category_id = cat.get('id', '')
        label = cat.get('categoryName', category_id)
        if not category_id:
            continue
        our_category = category_map.get(label.lower())
        try:
            api_usage.record_call('kite')
            resp = requests.get(
                f"{base_url}/api/batches/latest/categories/{category_id}/stories",
                headers=headers,
                params={'limit': max_per_category, 'lang': 'en'},
                timeout=15,
            )
            resp.raise_for_status()
            stories = resp.json().get('stories') or []
            count = 0
            for story in stories[:max_per_category]:
                article = _make_kite_article(story, our_category, cutoff_date, batch_at)
                if article:
                    article.kite_label = label
                    article.kite_feed = our_category
                    all_articles.append(article)
                    count += 1
            print(f"  ✓ Kite News/{label}: {count} stories")
        except Exception as e:
            print(f"  ✗ Kite News/{label}: {e}")

    fetched = len(all_articles)
    all_articles = _collapse_kite_events(all_articles)
    collapsed = f" ({fetched - len(all_articles)} filed under two categories, kept once)" \
        if len(all_articles) < fetched else ''
    print(f"  📰 Kite News: {len(all_articles)} clustered stories from {len(matched)} categories{collapsed}")
    return all_articles


def _collapse_kite_events(articles: List['Article']) -> List['Article']:
    """One cluster per event: Kite files a story under World and a region with
    different headlines, which title dedup cannot see. The most widely covered
    telling is kept, with its own category mapping."""
    kept: List['Article'] = []
    for a in sorted(articles, key=lambda x: x.kite_sources, reverse=True):
        if not any(_same_kite_event(a, k) for k in kept):
            kept.append(a)
    return kept


# ---------------------------------------------------------------------------
# Term-set utilities for story-level deduplication
# ---------------------------------------------------------------------------
_STOPWORDS = frozenset({
    # Articles / conjunctions / prepositions
    'a', 'an', 'the', 'and', 'or', 'but', 'nor', 'so', 'yet',
    'in', 'on', 'at', 'to', 'for', 'of', 'with', 'by', 'from',
    'up', 'about', 'into', 'through', 'during', 'before', 'after',
    'above', 'below', 'between', 'out', 'off', 'over', 'under',
    'again', 'further', 'then', 'once', 'per',
    # Verbs / auxiliaries
    'is', 'are', 'was', 'were', 'be', 'been', 'being',
    'have', 'has', 'had', 'do', 'does', 'did',
    'will', 'would', 'could', 'should', 'may', 'might', 'must', 'shall',
    'get', 'gets', 'got', 'make', 'made', 'says', 'said',
    # Pronouns / determiners
    'it', 'its', 'this', 'that', 'these', 'those',
    'i', 'you', 'he', 'she', 'we', 'they', 'them', 'their', 'our', 'your',
    'what', 'which', 'who', 'whom', 'whose',
    'all', 'any', 'both', 'each', 'few', 'more', 'most', 'other',
    'some', 'such', 'no', 'not', 'only', 'own', 'same', 'than',
    'too', 'very', 'just', 'as', 'if', 'can',
    # Common news-headline filler (too generic to identify a story)
    'new', 'now', 'how', 'why', 'when', 'where', 'here', 'there',
    'latest', 'update', 'report', 'reports', 'week', 'day', 'year', 'month',
    'vs', 'via', 'amid', 'amid', 'inside', 'following',
})

def _term_set(text: str) -> frozenset:
    """Return the set of meaningful words from a headline."""
    words = re.findall(r'[a-z0-9]+', text.lower())
    return frozenset(w for w in words if len(w) > 2 and w not in _STOPWORDS)


def _story_overlap(a: frozenset, b: frozenset) -> float:
    """Containment similarity: |A∩B| / min(|A|,|B|).

    Returns a value in [0, 1].  Unlike Jaccard this is invariant to one
    set being a subset of the other, which handles cases where one
    headline is a sub-phrase of another.
    """
    if not a or not b:
        return 0.0
    return len(a & b) / min(len(a), len(b))


def _clean_text(html_or_text: str, max_chars: int = 0) -> str:
    """Strip HTML tags and normalize whitespace. Truncate at a word boundary if max_chars > 0."""
    if not html_or_text:
        return ''
    text = BeautifulSoup(html_or_text, 'html.parser').get_text(' ', strip=True)
    text = ' '.join(text.split())
    if max_chars and len(text) > max_chars:
        truncated = text[:max_chars]
        # Break at the last space so we don't cut mid-word
        space_idx = truncated.rfind(' ')
        text = truncated[:space_idx] if space_idx > 0 else truncated
    return text


def _boilerplate_key(html_or_text: str) -> str:
    """Reduce text to a markup/whitespace/punctuation-insensitive key.

    Used to detect boilerplate descriptions: feeds that repeat their channel
    tagline as every item's <description> often vary only in markup (e.g.
    <strong> wrappers) or spacing, which defeats exact string comparison.
    """
    return re.sub(r'[^a-z0-9]+', '', _clean_text(html_or_text).lower())


def _find_boilerplate_keys(descriptions: List[str], channel_key: str = '',
                           min_repeats: int = 3) -> set:
    """Return keys of descriptions that are channel boilerplate, not article text.

    A description is boilerplate if it matches the channel-level description or
    appears verbatim on min_repeats+ items — real article summaries are unique.
    """
    counts = Counter(_boilerplate_key(d) for d in descriptions)
    return {
        key for key, count in counts.items()
        if key and (key == channel_key or count >= min_repeats)
    }


# The "Now" network of Cariboo/Kootenay local news sites (My Cariboo Now, My East
# Kootenay Now, etc.) republishes this site-wide tagline as every article's RSS/meta
# description. Their feeds also reliably 403 on direct fetch (see FEED_ERRORS.md), so
# these articles always come in through the Brave/Kagi/Google News search fallbacks,
# which have no parsed channel description and often only 1-2 items per run — too few
# to trip _find_boilerplate_keys's count/channel heuristic. Match the tagline directly
# so it's stripped regardless of fetch path or batch size.
_TAGLINE_BOILERPLATE_RE = re.compile(
    r'stay connected with .{0,60}now\b.{0,20}delivering local news', re.IGNORECASE
)


def _is_tagline_boilerplate(text: str) -> bool:
    """True if text is the 'Stay connected with My Cariboo Now...' site tagline."""
    return bool(text) and bool(_TAGLINE_BOILERPLATE_RE.search(text))


def _strip_markdown_links(text: str) -> str:
    """Convert markdown link syntax to plain text: [text](url) → text, ![alt](url) → alt.

    Kagi Extract returns markdown; without this the link syntax appears literally
    in content_html because feed readers treat the field as HTML, not markdown.
    Safe to apply to HTML content — the pattern doesn't appear in normal HTML.
    """
    if not text:
        return text
    text = re.sub(r'!\[([^\]]*)\]\([^)]*\)', r'\1', text)  # images first
    text = re.sub(r'\[([^\]]*)\]\([^)]*\)', r'\1', text)   # then links
    return text


# Markdown lines that are page chrome, not article prose: list items (nav menus),
# headings, quotes, table rows, images (site logos), horizontal rules.
_MD_CHROME_LINE_RE = re.compile(r'^(?:[-*+]\s|\d+[.)]\s|#{1,6}\s|>|\||!\[|[-*_]{3,}$)')
_SENTENCE_END_RE = re.compile(r'[.!?][\"”’)]?(?:\s|$)')


def _markdown_body_text(markdown: str, min_line_chars: int = 60) -> str:
    """Return the prose paragraphs of a Kagi Extract page, dropping site chrome.

    Extract returns the whole page, so a Black Press site comes back as two logo
    images and a nav menu ahead of the story — which flattened into
    "Site Logo Site Logo - News - Regional News - ..." as the article summary.
    Prose is a long line of plain text that ends a sentence; chrome is not.
    """
    if not markdown:
        return ''
    kept = []
    for raw_line in markdown.splitlines():
        line = raw_line.strip()
        if not line or _MD_CHROME_LINE_RE.match(line):
            continue
        line = _strip_markdown_links(line).strip()
        if len(line) >= min_line_chars and _SENTENCE_END_RE.search(line):
            kept.append(line)
    return ' '.join(kept)


# Read-time badges ("1 MIN READ") that Black Press listing cards put where a dek goes.
_READ_TIME_RE = re.compile(r'^\s*\d+\s*min(?:ute)?s?\s+read\s*$', re.IGNORECASE)


# Local BC news domains whose RSS descriptions are often empty/stub due to paywalls.
# When an article from one of these domains has a very short description (<100 chars),
# the feed will attempt a lightweight body fetch to capture text before the paywall closes.
_LOCAL_BC_DOMAINS = frozenset({
    'wltribune.com', 'quesnelobserver.com', '100milefreepress.net',
    'mycariboonow.com', 'myeastkootenaynow.com', 'cfjctoday.com',
    'bclocalnews.com',
})


# Listings, not publishers: every entry's link points at some other site. Their
# articles are attributed to that site (see _origin_of), while `listing_source`
# keeps the feed title for the prescore gate and cap, which are keyed on it.
AGGREGATOR_SOURCES = frozenset(SOURCE_PREFS.get('aggregator_sources', []))


def _origin_of(entry, link: str) -> Optional[Tuple[str, str]]:
    """Return (name, site URL) of the site an aggregator entry really comes from.

    Name preference: the entry's own <source> title, then its author, then the
    link's bare hostname. None when the link has no usable host.
    """
    parsed = urlparse(link)
    host = (parsed.hostname or '').removeprefix('www.')
    if not host or parsed.scheme not in ('http', 'https'):
        return None
    origin_source = entry.get('source') or {}
    name = (origin_source.get('title') or entry.get('author') or host).strip()
    return name, f"{parsed.scheme}://{parsed.netloc}"


class Article:
    """Represents a single article"""
    def __init__(self, entry, source_title: str, source_url: str, feed_url: str = ''):
        is_google_news = 'news.google.com' in feed_url

        # Clean title - remove source suffix if present
        raw_title = entry.get('title', '').strip()
        # Remove " - SourceName" pattern common in Google News
        extracted_outlet = None
        if is_google_news and ' - ' in raw_title:
            parts = raw_title.rsplit(' - ', 1)
            # Only remove if the suffix looks like a source name (not too long)
            if len(parts) == 2 and len(parts[1]) < 50:
                self.title = parts[0].strip()
                extracted_outlet = parts[1].strip()
            else:
                self.title = raw_title
        else:
            self.title = raw_title
        self.link = entry.get('link', '').strip()
        self.description = entry.get('description', '') or entry.get('summary', '')
        if _is_tagline_boilerplate(self.description):
            self.description = ''
        self.pub_date = self._parse_date(entry)
        # For Google News feeds, use the outlet name embedded in the title suffix
        # (e.g. "TechCrunch") rather than the generic feed title ("GN AI ML Infrastructure")
        self.source = extracted_outlet if (is_google_news and extracted_outlet) else source_title
        self.source_url = source_url
        self.listing_source = source_title
        if source_title in AGGREGATOR_SOURCES:
            origin = _origin_of(entry, self.link)
            if origin:
                self.source, self.source_url = origin
        self.feed_url = feed_url
        self.score = 0
        self.quality = 0       # Q: journalistic depth, sourcing, originality (0-100)
        self.relevance = 0     # R: match to interest profile (0-100)
        self.local = 0         # L: Cariboo/BC/rural specificity (0-100)
        self.content_type = None  # analysis|breaking|opinion|feature|recap|fluff|sponsored|wire
        self.cohere_scored = False  # True when scored via Cohere (Q/R/L are synthesized, not real)
        self.gate_scored = False   # True when only the quality gate scored this article (score == q_gate)
        self.q_gate: Optional[int] = None  # Absolute newsworthiness score, interest-independent (0-100)
        # Topical reject flag from the same gate call: True when the article's
        # PRIMARY subject is unwanted (sports, celebrity, deals, advice, AI hype).
        # None means never judged — treated as "keep" downstream (fail-open).
        self.gate_reject: Optional[bool] = None
        # Same call: True when the subject matches one of the reader's `[show]`
        # standing preferences, which keep it off the podcast but not out of the
        # feeds in SHOW_ONLY_OPEN_CATEGORIES (see _feed_rejects / _show_verdict).
        self.gate_show_reject: Optional[bool] = None
        # Same call again: True when the article reports a major event outside
        # Canada (GATE_WORLD_RUBRIC). Feeds the news world lane; None = unjudged.
        self.gate_world: Optional[bool] = None
        self.world_lane = False  # True when selected by the world lane, not by score
        self.wildcard = False  # True when picked as the day's serendipity slot
        self.hot_refresh = False  # True when placed by refresh_hot_feeds(), not a nightly
        # Outlets in the Kagi News cluster this article stands for (0 = one outlet),
        # and when Kagi cut the batch that summarised it (None = not a cluster).
        self.kite_sources = 0
        self.kite_context = ''
        self.kite_batch_at: Optional[datetime] = None
        # Kite's own category label and the feed it maps to (system.json ->
        # kagi_news.category_map), kept apart from `category`, which scoring may move.
        self.kite_label = ''
        self.kite_feed: Optional[str] = None
        self.kite_links: frozenset = frozenset()  # the cluster's outlet URLs (this run only)
        self.also_in_news = False  # True when placed by select_also_in_the_news(), not a slot
        self.category = None
        self.image = self._extract_image(entry)

        self.url_hash = hashlib.md5(canonicalize_url(self.link).encode()).hexdigest()
        self.title_normalized = self.title.lower().strip()
        self.title_terms = _term_set(self.title_normalized)
        self.story_group: Optional[str] = None  # Claude-assigned event label for dedup

        # Plain-text extracts used by the downstream podcast generator as verified
        # source material.  Derived from description at construction time; may be
        # updated later via _fetch_article_excerpt when the description is too short.
        self.summary = _clean_text(self.description, max_chars=300)
        self.excerpt = _clean_text(self.description, max_chars=600)
    
    def _parse_date(self, entry) -> datetime:
        """Parse publication date from entry"""
        if hasattr(entry, 'published_parsed') and entry.published_parsed:
            return datetime(*entry.published_parsed[:6], tzinfo=timezone.utc)
        elif hasattr(entry, 'updated_parsed') and entry.updated_parsed:
            return datetime(*entry.updated_parsed[:6], tzinfo=timezone.utc)
        return datetime.now(timezone.utc)

    def _extract_image(self, entry) -> str:
        """Extract image URL from feed entry metadata"""
        # media:thumbnail (common in Media RSS)
        thumbs = getattr(entry, 'media_thumbnail', None)
        if thumbs and isinstance(thumbs, list) and thumbs[0].get('url'):
            return thumbs[0]['url']

        # media:content with medium="image"
        media = getattr(entry, 'media_content', None)
        if media and isinstance(media, list):
            for m in media:
                if m.get('medium') == 'image' and m.get('url'):
                    return m['url']
                if m.get('type', '').startswith('image/') and m.get('url'):
                    return m['url']

        # RSS enclosures with image type
        enclosures = getattr(entry, 'enclosures', None)
        if enclosures and isinstance(enclosures, list):
            for enc in enclosures:
                if enc.get('type', '').startswith('image/'):
                    return enc.get('href') or enc.get('url', '')

        return None

    def should_filter(self) -> bool:
        """Check if article should be filtered out"""
        text = f"{self.title} {self.description}".lower()

        source_lower = self.source.lower()
        if is_blocked_source(self.source):
            return True

        # blocked_keywords always applies — sports leagues, sports terms, advice columns,
        # and stock jargon are universally unwanted regardless of local signals.
        # Whole words (_keyword_pattern), never substrings: "mma" was dropping every
        # "summary" and "command", "nfl" every "inflation" and "conflict".
        if any(_keyword_pattern(keyword).search(text) for keyword in FILTERS['blocked_keywords']):
            return True

        # Title-pattern blocklist: first-person anecdote listicles ("I ditched...",
        # "My home server...") plus deal/shopping-listicle commerce titles ("43% off",
        # "15 best ice cream makers..."). Patterns match anywhere in the title.
        title_lower = self.title.lower()
        if any(re.search(pattern, title_lower) for pattern in FILTERS.get('blocked_title_patterns', [])):
            return True

        # A homepage or section front is not an article ("Macleans.ca - Canada's magazine"),
        # and a story filed under a sports section is sports whatever its headline says.
        # Both are free to catch here and were reaching the paid gate. A bare path with a
        # query string is kept: WordPress serves real posts at /?p=123.
        parsed_link = urlparse(self.link or '')
        if parsed_link.path in ('', '/') and not parsed_link.query:
            return True
        link_path = parsed_link.path.lower()
        if any(re.search(pattern, link_path) for pattern in FILTERS.get('blocked_url_path_patterns', [])):
            return True

        # Arts/entertainment keywords are skipped when article mentions local places
        # (e.g. an arena hosts a concert, or a local tournament isn't sports).
        # A Cariboo outlet's own name counts: a "Meet the Candidates" profile from the
        # Tribune need not repeat "Williams Lake" in its headline or dek.
        is_local = any(signal in f"{text} {source_lower}" for signal in FILTERS.get('local_signals', []))
        nonlocal_keywords = FILTERS.get('blocked_keywords_unless_local', [])
        if nonlocal_keywords and not is_local:
            if any(_keyword_pattern(keyword).search(text) for keyword in nonlocal_keywords):
                return True

        return False


def load_apple_news_cache() -> Dict:
    """Load harvested apple.news IDs, pruning stale article entries.

    Channel IDs are never pruned — a publication's channel does not change, and
    it is the tier that gives near-total coverage once learned.
    """
    empty = {'articles': {}, 'channels': {}}
    if not os.path.exists(APPLE_NEWS_CACHE_FILE):
        return empty

    try:
        with open(APPLE_NEWS_CACHE_FILE, 'r', encoding='utf-8') as f:
            cache = json.load(f)
        if not isinstance(cache, dict):
            return empty
    except Exception:
        return empty

    cutoff = datetime.now(timezone.utc).timestamp() - (APPLE_NEWS_ARTICLE_TTL_DAYS * 86400)
    articles = {
        url: entry for url, entry in (cache.get('articles') or {}).items()
        if isinstance(entry, dict) and entry.get('ts', 0) > cutoff
    }
    channels = {
        source: entry for source, entry in (cache.get('channels') or {}).items()
        if isinstance(entry, dict) and entry.get('id')
    }
    return {'articles': articles, 'channels': channels}


def save_apple_news_cache(cache: Dict) -> None:
    """Persist harvested apple.news IDs."""
    try:
        atomic_write_json(APPLE_NEWS_CACHE_FILE, cache, indent=2, ensure_ascii=False)
    except Exception as e:
        print(f"⚠️ Failed to save Apple News cache: {e}")


def resolve_apple_news_url(article: 'Article', apple_news_cache: Dict) -> Tuple[Optional[str], str]:
    """Best available `https://apple.news/…` link for a subscriber-access article.

    Returns ``(url, tier)`` where tier is ``'article'``, ``'channel'`` or
    ``''``. Most precise first:

    1. the article's own harvested `A…` ID — lands on the article itself;
    2. the publication's `T…` channel ID — lands on the channel, where a
       <48 h-old article is normally near the top;
    3. nothing, and the caller keeps the publisher URL.

    Tier 2 falls back to the hand-maintained `apple_news_channels` map in
    `config/source_preferences.json` for publications whose pages never expose a
    channel link. Both tiers yield an https universal link, so Apple devices
    hand off into the News app and everything else redirects to Apple's web
    fallback — which is the whole reason the `applenews://` scheme was dropped.
    """
    entry = (apple_news_cache.get('articles') or {}).get(article.link)
    if entry and entry.get('id'):
        return f"https://apple.news/{entry['id']}", 'article'

    channel = (apple_news_cache.get('channels') or {}).get(article.source)
    channel_id = channel.get('id') if channel else APPLE_NEWS_CHANNELS.get(article.source)
    if channel_id:
        return f"https://apple.news/{channel_id}", 'channel'

    return None, ''


def apply_subscriber_links(item: Dict, article: 'Article', subscriber_label: str) -> None:
    """Tag a subscriber-access item and route it into Apple News when possible.

    For an `Apple News` label with a resolvable link, `url` becomes the
    apple.news link and the publisher URL moves to `external_url`. `id` stays
    the publisher URL — it is the identity key behind cross-run dedup, the
    shown/scored caches and the feedback ledger — so every read-back of a
    written feed must go through `item_source_link()`.

    Only an *article*-tier link is promoted to `url` by default: it is strictly
    better than the publisher URL everywhere, opening the article in News on
    Apple devices and redirecting elsewhere. A *channel*-tier link is not — in a
    desktop browser it lands on the publication's channel rather than the piece
    you clicked — so it stays a secondary `_apple_news_url` badge unless
    `apple_news_channels.use_as_primary_link` is set. Turn that on if you read
    the feed almost entirely from Apple devices.

    With nothing resolvable, `url` stays the publisher URL. The reader always
    gets a link that works; the Apple News tiers only ever upgrade it.
    """
    item['_subscriber_access'] = subscriber_label
    if not subscriber_label.startswith('Apple News'):
        return

    apple_url, tier = resolve_apple_news_url(article, _apple_news_cache)
    if not apple_url:
        return

    item['_apple_news_url'] = apple_url
    if tier == 'article' or APPLE_NEWS_PRIMARY_CHANNEL_LINK:
        item['external_url'] = item['url']
        item['url'] = apple_url


def item_source_link(item: Dict) -> str:
    """Return the publisher URL for a feed item written by this pipeline.

    ``url`` is the link the reader follows and is not guaranteed to be the
    publisher URL; whenever it is not, ``external_url`` holds the publisher URL.
    Every read-back that treats a URL as article identity — retention dedup,
    bootstrap dedup, reporting — must go through here instead of touching
    ``url`` directly, or those articles fail to match themselves across runs
    and accumulate a duplicate every night.

    Feeds already deployed to gh-pages still carry ``applenews://`` in ``url``
    from the reverted deep-link experiment, so this is also the migration path:
    retained items are rebuilt from the value returned here.
    """
    return item.get('external_url') or item.get('url', '')


def _article_from_feed_item(item: Dict, keep_hot_mark: bool = False):
    """Rebuild an article-like object from an item of a feed this pipeline wrote.

    Retained items go back through generate_json_feed() beside the run's new
    articles, which needs only these attributes; the lead image and badge are
    stripped so they are not stacked twice.

    ``keep_hot_mark`` carries an item's ``_hot_refresh`` mark through a rewrite.
    Only the hot refresh keeps it: once a nightly has run, the item is its call.
    """
    return type('Article', (), {
        'hot_refresh': keep_hot_mark and bool(item.get('_hot_refresh')),
        'link': item_source_link(item),
        'title': re.sub(r'^(?:🔓\s*)+', '', item['title']),
        'description': _strip_generated_prefix(item['content_html']),
        'pub_date': datetime.fromisoformat(item['date_published'].replace('Z', '+00:00')),
        'source': item['authors'][0]['name'],
        'source_url': item['authors'][0]['url'],
        'score': item.get('_score', 0),
        'quality': item.get('_quality', 0),
        'relevance': item.get('_relevance', 0),
        'local': item.get('_local_score', 0),
        'content_type': item.get('_content_type'),
        'image': None if is_favicon_fallback(item.get('image')) else item.get('image'),
        'also_in_news': bool(item.get('_also_in_news')),
        'kite_label': item.get('_kite_label', ''),
    })()


def load_podcast_cache():
    """Load weekly podcast articles cache (7 days retention)"""
    if not os.path.exists(PODCAST_CACHE_FILE):
        return []

    try:
        with open(PODCAST_CACHE_FILE, 'r', encoding='utf-8') as f:
            cache_data = json.load(f)

        # Keep articles from last 7 days
        cache_expiry = timedelta(days=7)
        cutoff = datetime.now(timezone.utc) - cache_expiry

        valid_articles = []
        for item in cache_data:
            pub_date = datetime.fromisoformat(item['pub_date'])
            if (pub_date > cutoff
                    and not _is_aggregator_url(item.get('link', ''))
                    and not _pool_source_excluded(item.get('source'))):
                valid_articles.append(item)

        if len(valid_articles) != len(cache_data):
            print(f"🧹 Cleaned podcast cache: {len(cache_data)} → {len(valid_articles)} articles")

        # Strip boilerplate descriptions that entered the cache before fetch-time
        # detection (or via fallback ingest paths that bypass it): a description
        # shared verbatim by 3+ cached articles is channel boilerplate, not
        # article content.
        boilerplate_keys = _find_boilerplate_keys(
            [item.get('description', '') for item in valid_articles]
        )
        if boilerplate_keys:
            scrubbed = 0
            for item in valid_articles:
                if _boilerplate_key(item.get('description', '')) in boilerplate_keys:
                    item['description'] = ''
                    item['summary'] = ''
                    item['excerpt'] = ''
                    scrubbed += 1
            if scrubbed:
                print(f"🧹 Stripped boilerplate descriptions from {scrubbed} cached podcast articles")

        return valid_articles

    except (json.JSONDecodeError, FileNotFoundError, KeyError) as e:
        print(f"⚠️ Error loading podcast cache: {e}")
        return []


def save_podcast_cache(articles, main_feed_quality: bool = True):
    """Save articles to weekly podcast cache.

    Args:
        articles: List of Article objects to cache.
        main_feed_quality: True if articles passed all main-feed filters (safe for
            bootstrap). False for podcast-only candidates captured before haiku scrub
            or quality floor. Existing False entries are upgraded to True when the
            same article later passes main-feed quality.
    """
    try:
        existing = load_podcast_cache()

        # Index by link for O(1) lookup and in-place upgrade
        existing_by_link: Dict[str, Dict] = {item['link']: item for item in existing}

        for article in articles:
            if _is_aggregator_url(article.link):
                continue
            if _pool_source_excluded(article.source):
                continue
            if article.link not in existing_by_link:
                entry = {
                    'link': article.link,
                    'title': article.title,
                    'description': article.description,
                    'summary': getattr(article, 'summary', ''),
                    'excerpt': getattr(article, 'excerpt', ''),
                    'pub_date': article.pub_date.isoformat(),
                    'source': article.source,
                    'source_url': article.source_url,
                    'score': article.score,
                    'composite': article.score,
                    'quality': getattr(article, 'quality', 0),
                    'relevance': getattr(article, 'relevance', 0),
                    'local': getattr(article, 'local', 0),
                    'q_gate': getattr(article, 'q_gate', None),
                    'content_type': getattr(article, 'content_type', None),
                    # The gate's verdict for the show (None = it never ruled; a
                    # `[show]` match counts), read by podcast_content_exclusion().
                    'gate_reject': _show_verdict(article),
                    'category': article.category,
                    'image': getattr(article, 'image', None),
                    'kite_sources': getattr(article, 'kite_sources', 0),
                    'kite_context': getattr(article, 'kite_context', ''),
                    'main_feed_quality': main_feed_quality,
                }
                existing.append(entry)
                existing_by_link[article.link] = entry
            else:
                entry = existing_by_link[article.link]
                if main_feed_quality and not entry.get('main_feed_quality', False):
                    entry['main_feed_quality'] = True
                if article.category and not entry.get('category'):
                    entry['category'] = article.category
                if getattr(article, 'kite_context', '') and not entry.get('kite_context'):
                    entry['kite_context'] = article.kite_context
                # A re-judged article (a changed rubric) updates its verdict.
                verdict = _show_verdict(article)
                if verdict is not None:
                    entry['gate_reject'] = verdict

        existing.sort(key=lambda x: x['pub_date'], reverse=True)

        atomic_write_json(PODCAST_CACHE_FILE, existing, indent=2, ensure_ascii=False)

        label = 'main-feed' if main_feed_quality else 'podcast-candidate'
        print(f"💾 Podcast cache updated: {len(existing)} articles ({label}, 7-day window)")

    except Exception as e:
        print(f"⚠️ Failed to save podcast cache: {e}")


def load_theme_holdover_cache() -> Dict:
    """Load cross-week theme holdover cache (28-day retention).

    Format: {day_name: [{article_data..., "theme_score": int, "banked_at": ISO}]}
    Articles here bypassed the base-score filter because they scored well on the
    day's theme; they stay available for up to 4 weekly episodes.
    """
    if not os.path.exists(THEME_HOLDOVER_FILE):
        return {}
    try:
        with open(THEME_HOLDOVER_FILE, 'r', encoding='utf-8') as f:
            data = json.load(f)
        cutoff = datetime.now(timezone.utc) - timedelta(days=THEME_HOLDOVER_TTL_DAYS)
        pruned = {}
        for day, articles in data.items():
            valid = [a for a in articles
                     if datetime.fromisoformat(a['banked_at']) > cutoff
                     and not _pool_source_excluded(a.get('source'))]
            if valid:
                pruned[day] = valid
        return pruned
    except (json.JSONDecodeError, FileNotFoundError, KeyError) as e:
        print(f"⚠️ Error loading theme holdover cache: {e}")
        return {}


def save_theme_holdover_cache(holdover: Dict):
    """Persist the cross-week holdover bank, bounding each day's available pool.

    ``bank_articles_for_all_themes`` admits every article above a *percentile*
    threshold (e.g. 12 == "top 88% of this theme's candidates"), on every run,
    for every day — far more than a single episode's ~100 selections can drain.
    Unbounded, each day's available bank grew monotonically until it exceeded the
    candidate-pool cap in ``generate_podcast_feed``, at which point no fresh
    article could enter the pool at all and the feed regenerated from week-old
    material only.

    Keeping the best-fitting ``THEME_HOLDOVER_MAX_AVAILABLE_PER_DAY`` entries
    preserves the bank's purpose (a deep reserve for thin themes) without letting
    it become the pool. USED entries are retained — they suppress re-banking and
    re-airing — and age out on the normal 28-day TTL.
    """
    bounded: Dict = {}
    for day, articles in holdover.items():
        used = [a for a in articles if a.get('status') == 'USED']
        available = [a for a in articles if a.get('status') != 'USED']
        if len(available) > THEME_HOLDOVER_MAX_AVAILABLE_PER_DAY:
            available.sort(
                key=lambda a: (a.get('theme_score') or 0, a.get('banked_at') or ''),
                reverse=True,
            )
            available = available[:THEME_HOLDOVER_MAX_AVAILABLE_PER_DAY]
        bounded[day] = used + available
    try:
        atomic_write_json(THEME_HOLDOVER_FILE, bounded, indent=2, ensure_ascii=False)
    except Exception as e:
        print(f"⚠️ Failed to save theme holdover cache: {e}")


def update_theme_holdover(theme_name: str, theme_label: str,
                          scored_articles: List[tuple], threshold: int) -> int:
    """Bank articles scoring >= threshold on a theme for future episodes.

    Args:
        theme_name: Day key e.g. 'tuesday'
        theme_label: Human label e.g. 'Working Lands & Industry'
        scored_articles: List of (article, theme_score) from score_articles_for_theme
        threshold: Minimum theme score to bank an article

    Returns:
        Number of articles newly banked.
    """
    holdover = load_theme_holdover_cache()
    existing_urls = {a['link'] for a in holdover.get(theme_name, [])}
    now_iso = datetime.now(timezone.utc).isoformat()
    banked = 0
    for article, theme_score in scored_articles:
        if theme_score >= threshold and article.link not in existing_urls:
            holdover.setdefault(theme_name, []).append({
                'link': article.link,
                'title': article.title,
                'description': article.description,
                'summary': getattr(article, 'summary', ''),
                'excerpt': getattr(article, 'excerpt', ''),
                'pub_date': article.pub_date.isoformat(),
                'source': article.source,
                'source_url': article.source_url,
                'score': article.score,
                'quality': getattr(article, 'quality', 0),
                'local': getattr(article, 'local', 0),
                'q_gate': getattr(article, 'q_gate', None),
                # Same fields as bank_articles_for_all_themes: a row without them can
                # never be judged at the exclusion choke point.
                'content_type': getattr(article, 'content_type', None),
                'gate_reject': _show_verdict(article),
                'category': article.category,
                'image': getattr(article, 'image', None),
                'kite_sources': getattr(article, 'kite_sources', 0),
                'kite_context': getattr(article, 'kite_context', ''),
                'theme_score': theme_score,
                'banked_at': now_iso,
            })
            existing_urls.add(article.link)
            banked += 1
    if banked:
        save_theme_holdover_cache(holdover)
        print(f"  📦 Banked {banked} articles for future {theme_label} episodes")
    return banked


def load_podcast_shown_cache() -> Dict:
    """Load cache tracking which article URLs have appeared in recent podcast episodes.

    Format: {"{url}:::{day}": {"day": "monday", "shown_at": "<ISO8601>"}}
    The compound key allows the same article to appear in multiple themed episodes
    (once per theme) within the 7-day TTL window, enabling cross-theme reuse.

    Migrates legacy entries keyed by plain URL on first load.
    Entries older than PODCAST_SHOWN_TTL_DAYS are discarded, and so are entries
    not stamped on their own day's UTC weekday: only the episode's own feed is
    marked (`episode_day` in main), so any other entry is a mark from before
    2026-10-24, when every run marked all seven feeds and locked each day's best
    articles out of its episode for a week.
    """
    if not os.path.exists(PODCAST_SHOWN_FILE):
        return {}
    try:
        with open(PODCAST_SHOWN_FILE, 'r', encoding='utf-8') as f:
            raw = json.load(f)
        cutoff = datetime.now(timezone.utc) - timedelta(days=PODCAST_SHOWN_TTL_DAYS)
        migrated: Dict = {}
        for key, entry in raw.items():
            # Migrate legacy plain-URL keys to compound "{url}:::{day}" format
            if ':::' not in key:
                day = entry.get('day', 'unknown')
                new_key = f"{key}:::{day}"
            else:
                new_key = key
            shown_at = datetime.fromisoformat(entry['shown_at'])
            marked_day = shown_at.astimezone(timezone.utc).strftime('%A').lower()
            if shown_at > cutoff and new_key.rsplit(':::', 1)[1] == marked_day:
                migrated[new_key] = entry
        if len(migrated) != len(raw):
            print(f"🧹 Podcast shown cache: {len(raw)} → {len(migrated)} entries (cleaned/migrated)")
        return migrated
    except Exception:
        return {}


def save_podcast_shown_cache(cache: Dict):
    """Persist the podcast shown cache to disk."""
    try:
        atomic_write_json(PODCAST_SHOWN_FILE, cache, indent=2, ensure_ascii=False)
    except Exception as e:
        print(f"⚠️ Failed to save podcast shown cache: {e}")


def load_theme_score_cache() -> Dict:
    """Load cached per-article theme scores.

    Returns an empty dict when the cache file is missing, unreadable, or was
    written by an older scoring formula (identified by __version__ mismatch).
    This forces a clean re-score with the current normalization logic.
    """
    if not os.path.exists(THEME_SCORE_CACHE_FILE):
        return {}
    try:
        with open(THEME_SCORE_CACHE_FILE, 'r', encoding='utf-8') as f:
            data = json.load(f)
        if data.get('__version__') != THEME_SCORE_CACHE_VERSION:
            print(f"  ♻️  Theme score cache version mismatch — clearing for re-score")
            return {}
        return {k: v for k, v in data.items() if k != '__version__'}
    except Exception:
        return {}


def save_theme_score_cache(cache: Dict):
    """Persist theme score cache, pruning entries older than TTL."""
    cutoff = (datetime.now(timezone.utc) - timedelta(days=THEME_SCORE_CACHE_TTL_DAYS)).isoformat()
    pruned = {k: v for k, v in cache.items()
              if isinstance(v, dict) and v.get('cached_at', '') >= cutoff}
    pruned['__version__'] = THEME_SCORE_CACHE_VERSION
    try:
        atomic_write_json(THEME_SCORE_CACHE_FILE, pruned)
    except Exception as e:
        print(f"⚠️ Failed to save theme score cache: {e}")


def theme_raw_by_day(link: str, schedule: Dict, theme_cache: Dict) -> Dict[str, int]:
    """Raw charter fit (0-100) for every day the story has been scored against.

    Keyed by day name, like the schedule; a day with no cached score is left out
    rather than reported as 0, so the show can tell unscored from off-charter.
    """
    out: Dict[str, int] = {}
    for day, cfg in schedule.items():
        entry = theme_cache.get(f"{link}:::{cfg.get('label', day)}")
        if isinstance(entry, dict) and isinstance(entry.get('score'), int):
            out[day] = entry['score']
    return out


def percentile_ranks(scores: List[int]) -> List[int]:
    """Convert raw scores to 0-100 percentile ranks, preserving order.

    Ties share the lower rank, so a large block of identical scores (common at
    the bottom of a narrow theme) does not fan out into spurious separation.
    A single value, or an all-identical set, maps to 50.
    """
    total = len(scores)
    if total == 0:
        return []
    if total == 1:
        return [50]

    rank_of_score: Dict[int, int] = {}
    for idx, raw in enumerate(sorted(scores)):
        if raw not in rank_of_score:
            rank_of_score[raw] = idx

    return [max(0, min(100, round(rank_of_score[s] / (total - 1) * 100))) for s in scores]


def normalize_theme_scores(theme_cache: Dict, schedule: Dict,
                           pool_links: Optional[Set[str]] = None) -> Dict[str, int]:
    """Map raw theme scores to within-theme percentile ranks (0-100).

    Raw scores are not comparable across themes: each theme's charter judges a
    different slice of the corpus, so a narrow theme (Working Lands) sits at a
    mean of ~3 while a broad one (Science) sits near ~49 on the *same* pool.
    Any absolute threshold shared across themes — the theme-fit floor,
    ``holdover_threshold``, ``theme_routing_min_score`` — is therefore wrong by
    construction, and ``argmax`` over raw scores tracks charter generosity
    rather than fit.

    Ranking within each theme removes the scale entirely. This mirrors the news
    head, where Cohere Rerank orders candidates and never becomes a pass/fail
    score; absolute "is this worth airing" stays with ``q_gate``.

    Args:
        theme_cache: ``{f"{url}:::{label}": {"score": int, ...}}``
        schedule: The ``schedule`` block of ``podcast_schedule.json``.
        pool_links: Restrict ranking to these URLs. Percentiles are relative to
            the ranked set, so passing the live podcast pool keeps stale cache
            entries from skewing the distribution. ``None`` ranks everything.

    Returns:
        ``{f"{url}:::{day}": percentile}`` keyed by *day name* (not label), so
        callers can look up by the same day key the schedule uses. Ties share
        the lower rank, and a theme whose scores are all identical maps to 50.
    """
    normalized: Dict[str, int] = {}

    for day, cfg in schedule.items():
        suffix = f":::{cfg['label']}"
        scored: List[Tuple[str, int]] = []
        for key, entry in theme_cache.items():
            if not key.endswith(suffix) or not isinstance(entry, dict):
                continue
            url = key[:-len(suffix)]
            if pool_links is not None and url not in pool_links:
                continue
            scored.append((url, entry.get('score', 0)))

        if not scored:
            continue

        for (url, _), pct in zip(scored, percentile_ranks([s for _, s in scored])):
            normalized[f"{url}:::{day}"] = pct

    return normalized


def load_calibration_stats_cache() -> List[Dict]:
    """Load the rolling-window run-stats log consumed by the weekly calibration agent."""
    if not os.path.exists(CALIBRATION_STATS_CACHE_FILE):
        return []
    try:
        with open(CALIBRATION_STATS_CACHE_FILE, 'r', encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return []


def save_calibration_stats_cache(records: List[Dict]):
    try:
        atomic_write_json(CALIBRATION_STATS_CACHE_FILE, records, indent=2, ensure_ascii=False)
    except Exception as e:
        print(f"⚠️ Failed to save calibration stats cache: {e}")


def record_run_stats(run_stats: Dict):
    """Append this run's summary stats to the rolling calibration stats cache,
    pruning entries older than CALIBRATION_STATS_TTL_DAYS.

    The cache holds aggregate counts/histograms only (no article text or URLs)
    so the weekly calibration agent can review selection/filtering trends
    without re-reading article content.
    """
    records = load_calibration_stats_cache()
    records.append(run_stats)
    cutoff = datetime.now(timezone.utc) - timedelta(days=CALIBRATION_STATS_TTL_DAYS)
    pruned = []
    for r in records:
        try:
            if datetime.fromisoformat(r['timestamp']) > cutoff:
                pruned.append(r)
        except (KeyError, ValueError):
            continue
    save_calibration_stats_cache(pruned)
    print(f"📊 Calibration stats recorded ({len(pruned)} runs in {CALIBRATION_STATS_TTL_DAYS}-day window)")


def _score_histogram(articles: List[Article]) -> Dict[str, Dict[str, int]]:
    """Bucket article scores (0-100) into 20-point ranges per category."""
    buckets = ["0-19", "20-39", "40-59", "60-79", "80-100"]

    def _bucket(score: int) -> str:
        score = max(0, min(100, score))
        idx = min(score // 20, 4)
        return buckets[idx]

    histogram: Dict[str, Dict[str, int]] = defaultdict(lambda: {b: 0 for b in buckets})
    for a in articles:
        histogram[a.category or 'news'][_bucket(a.score)] += 1
    return {cat: counts for cat, counts in histogram.items()}


def _dimensional_histograms(articles: List[Article]) -> Dict[str, Dict[str, Dict[str, int]]]:
    """Bucket Q/R/L dimension scores into 20-point ranges per category."""
    buckets = ["0-19", "20-39", "40-59", "60-79", "80-100"]
    dims = ('quality', 'relevance', 'local')
    result: Dict[str, Dict[str, Dict[str, int]]] = {
        dim: defaultdict(lambda: {b: 0 for b in buckets}) for dim in dims
    }
    for a in articles:
        cat = a.category or 'news'
        for dim in dims:
            val = getattr(a, dim, None)
            if val is None:
                continue
            val = max(0, min(100, int(val)))
            bucket = buckets[min(val // 20, 4)]
            result[dim][cat][bucket] += 1
    return {dim: {cat: dict(h) for cat, h in hists.items()} for dim, hists in result.items()}


def _content_type_breakdown(articles: List[Article]) -> Dict[str, Dict[str, int]]:
    """Count articles by content_type per category."""
    result: Dict[str, Dict[str, int]] = defaultdict(lambda: defaultdict(int))
    for a in articles:
        ct = getattr(a, 'content_type', None) or 'unknown'
        result[a.category or 'news'][ct] += 1
    return {cat: dict(cts) for cat, cts in result.items()}


def load_pending_theme_batch() -> Optional[Dict]:
    if not os.path.exists(PENDING_THEME_BATCH_FILE):
        return None
    try:
        with open(PENDING_THEME_BATCH_FILE, 'r') as f:
            return json.load(f)
    except Exception:
        return None


def save_pending_theme_batch(data: Dict):
    try:
        atomic_write_json(PENDING_THEME_BATCH_FILE, data)
    except Exception as e:
        print(f"⚠️ Failed to save pending theme batch metadata: {e}")


def clear_pending_theme_batch():
    try:
        if os.path.exists(PENDING_THEME_BATCH_FILE):
            os.remove(PENDING_THEME_BATCH_FILE)
    except Exception:
        pass


def process_pending_theme_batch(api_key: str):
    """Check if a previously submitted theme batch has completed and cache its results."""
    pending = load_pending_theme_batch()
    if not pending:
        return

    batch_id = pending['batch_id']
    print(f"🔄 Checking pending theme batch {batch_id}...")

    client = anthropic.Anthropic(api_key=api_key)
    try:
        batch_job = client.beta.messages.batches.retrieve(batch_id)
    except Exception as e:
        print(f"  ⚠️ Failed to retrieve batch: {e}")
        return

    if batch_job.processing_status != "ended":
        print(f"  ⏳ Batch still processing ({batch_job.processing_status}), will retry next run")
        return

    print(f"  ✅ Batch complete, writing theme scores to cache...")

    theme_cache = load_theme_score_cache()
    now_iso = datetime.now(timezone.utc).isoformat()

    article_batches = {b['custom_id']: b['articles'] for b in pending['article_batches']}
    schedule_labels = pending['schedule_labels']

    results_processed = 0
    for result in client.beta.messages.batches.results(batch_id):
        custom_id = result.custom_id
        batch_articles = article_batches.get(custom_id, [])

        if result.result.type != "succeeded":
            for art in batch_articles:
                for label in schedule_labels.values():
                    key = f"{art['link']}:::{label}"
                    if key not in theme_cache:
                        theme_cache[key] = {'score': 50, 'cached_at': now_iso}
            continue

        api_usage.record_claude_usage(result.result.message.usage, batch=True, stage='theme_batch')
        response_text = api_usage.response_text(result.result.message).strip()
        if response_text.startswith('```'):
            lines = response_text.splitlines()
            inner = lines[1:]
            if inner and inner[-1].strip() == '```':
                inner = inner[:-1]
            response_text = '\n'.join(inner).strip()
        _start, _end = response_text.find('['), response_text.rfind(']') + 1
        if _start != -1 and _end > _start:
            response_text = response_text[_start:_end]

        try:
            scores = json.loads(response_text)
            scored_in_batch = set()
            for score_data in scores:
                idx = score_data.get('article', 0) - 1
                if 0 <= idx < len(batch_articles):
                    art = batch_articles[idx]
                    scored_in_batch.add(idx)
                    for day, label in schedule_labels.items():
                        theme_score = int(score_data.get(day, 50))
                        theme_cache[f"{art['link']}:::{label}"] = {
                            'score': theme_score,
                            'cached_at': now_iso
                        }
            for idx, art in enumerate(batch_articles):
                if idx not in scored_in_batch:
                    for label in schedule_labels.values():
                        key = f"{art['link']}:::{label}"
                        if key not in theme_cache:
                            theme_cache[key] = {'score': 50, 'cached_at': now_iso}
            results_processed += len(batch_articles)
        except (json.JSONDecodeError, Exception) as e:
            print(f"  ⚠️ Error parsing results for {custom_id}: {e}")

    save_theme_score_cache(theme_cache)
    clear_pending_theme_batch()
    print(f"  📊 Cached theme scores for {results_processed} articles from completed batch")


def parse_opml(opml_path: str) -> List[Dict[str, str]]:
    """Extract RSS feed URLs from OPML file"""
    import xml.etree.ElementTree as ET
    
    feeds = []
    tree = ET.parse(opml_path)
    root = tree.getroot()
    
    for outline in root.findall(".//outline[@type='rss']"):
        feed_url = outline.get('xmlUrl')
        feed_title = outline.get('title') or outline.get('text')
        html_url = outline.get('htmlUrl', '')
        
        if feed_url:
            feeds.append({
                'url': feed_url,
                'title': feed_title,
                'html_url': html_url
            })
    
    print(f"📚 Found {len(feeds)} feeds in OPML")
    return feeds




def _fetch_article_excerpt(url: str, max_chars: int = 600) -> str:
    """Fetch an article page and return a plain-text excerpt of the body.

    Used as a fallback when the RSS description is missing or too short — most
    commonly for local BC news sources that omit descriptions from their feeds.
    Returns '' on any failure so callers can treat it as optional.
    The URL comes from a third-party feed and the excerpt is published, so a
    private address is never fetched, by name, by address or through a redirect.
    """
    try:
        headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36',
            'Accept': 'text/html,application/xhtml+xml,*/*',
        }
        resp = get_public(url, headers=headers, timeout=8)
        if resp is None:
            return ''
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, 'html.parser')

        # Try common article-body selectors in order of specificity
        for sel in ('article', 'div.article-body', 'div.entry-content',
                    'div.post-content', 'div.story-content', 'main'):
            elem = soup.select_one(sel)
            if not elem:
                continue
            for noise in elem.find_all(['nav', 'script', 'style', 'figure',
                                        'aside', 'footer', 'form']):
                noise.decompose()
            text = ' '.join(elem.get_text(' ', strip=True).split())
            if len(text) >= 80:
                return _clean_text(text, max_chars=max_chars)

        # Fallback: meta description / og:description
        for attr, key in (({'name': 'description'}, 'content'),
                          ({'property': 'og:description'}, 'content')):
            meta = soup.find('meta', attrs=attr)
            if meta and meta.get(key, ''):
                text = meta[key].strip()
                if len(text) >= 80:
                    return _clean_text(text, max_chars=max_chars)

        return ''
    except Exception:
        return ''


def _enrich_thin_local_articles(articles: List['Article']) -> int:
    """Fetch a body excerpt for thin/empty descriptions from known local BC domains.

    Recovers real article text once a boilerplate tagline has been stripped to ''
    (see _is_tagline_boilerplate), and covers feed/search results that never had a
    usable description to begin with. Used by every fetch path — direct RSS and the
    Brave/Kagi/Google News fallbacks — so local articles get consistent treatment
    regardless of which path sourced them.
    """
    fetched = 0
    for article in articles:
        if (len(article.summary) < 100
                and any(d in article.link for d in _LOCAL_BC_DOMAINS)):
            body = _fetch_article_excerpt(article.link, max_chars=600)
            if body and not _is_tagline_boilerplate(body):
                article.description = body
                article.summary = _clean_text(body, max_chars=300)
                article.excerpt = _clean_text(body, max_chars=600)
                fetched += 1
    return fetched


# Kagi Extract takes up to 10 pages a request and only https:// URLs.
KAGI_EXTRACT_BATCH = 10
# The extracted page is the whole story; the podcast reads `_excerpt` as its body,
# so an extracted article carries this much instead of the usual 600 chars.
KAGI_EXCERPT_CHARS = 2000


def _apply_extracted_text(article: 'Article', text: str) -> bool:
    """Put Extract prose on the article; never trade a real description for a shorter one."""
    if len(text) < 80 or len(text) <= len(_clean_text(article.description)):
        return False
    article.description = _clean_text(text, max_chars=600)
    article.summary = _clean_text(text, max_chars=300)
    article.excerpt = _clean_text(text, max_chars=KAGI_EXCERPT_CHARS)
    return True


def _kagi_enrich_articles(
    articles: List['Article'],
    kagi_key: str,
    max_calls: int = 40,
    prescore_keywords: frozenset | None = None,
) -> None:
    """Enrich thin-description articles using Kagi's Extract API before Claude scoring.

    Candidates are articles whose description is < 150 chars: local ones
    (_LOCAL_BC_DOMAINS) first, then others whose title matches a prescore_keyword
    (off-topic thin stubs would fail scoring anyway). A local article with a real
    description is not sent: the scraper already gave it one.

    Up to max_calls pages go out in requests of KAGI_EXTRACT_BATCH. Results are
    cached 48 h by url_hash (extract_cache.json, persisted via gh-pages), and a
    cached text is re-applied, so an article seen on two runs is paid for once.
    A per-page error is not cached, so it is tried again next run.
    """
    cache = _extract_cache.load()
    local, other = [], []
    skipped_gate = reused = 0
    for a in articles:
        if len(a.description.strip()) >= 150:
            continue
        if a.url_hash in cache:
            reused += _apply_extracted_text(a, cache[a.url_hash].get('text', ''))
            continue
        if any(d in a.link for d in _LOCAL_BC_DOMAINS):
            local.append(a)
        elif prescore_keywords is None or any(_keyword_pattern(kw).search(a.title.lower()) for kw in prescore_keywords):
            other.append(a)
        else:
            skipped_gate += 1
    if reused:
        print(f"  🔁 Kagi Extract: {reused} thin articles filled from cache")
    if skipped_gate:
        print(f"  🔎 Kagi gate: skipped {skipped_gate} thin articles (title mismatch)")
    to_fetch = (local + other)[:max_calls]
    if not to_fetch:
        return

    enriched = page_errors = 0
    error_statuses: dict = {}
    error_bodies: dict = {}
    now_ts = datetime.now(timezone.utc).timestamp()

    for i in range(0, len(to_fetch), KAGI_EXTRACT_BATCH):
        batch = to_fetch[i:i + KAGI_EXTRACT_BATCH]
        urls = [re.sub(r'^http://', 'https://', a.link) for a in batch]
        try:
            api_usage.record_call('kagi', len(batch))
            resp = requests.post(
                'https://kagi.com/api/v1/extract',
                headers={'Authorization': f'Bearer {kagi_key}', 'Content-Type': 'application/json'},
                json={'pages': [{'url': u} for u in urls]},
                timeout=30,
            )
            resp.raise_for_status()
            data = resp.json().get('data') or []
        except requests.exceptions.HTTPError as e:
            status = e.response.status_code if e.response is not None else '?'
            error_statuses[status] = error_statuses.get(status, 0) + 1
            if status not in error_bodies and e.response is not None:
                error_bodies[status] = e.response.text.strip()[:1000]
            continue
        except Exception:
            continue

        # Each page comes back as {url, markdown} or {url, error}; match on url,
        # falling back to request order when the reply omits it.
        by_url = {p.get('url'): p for p in data if isinstance(p, dict) and p.get('url')}
        for j, (article, url) in enumerate(zip(batch, urls)):
            page = by_url.get(url) or (data[j] if not by_url and j < len(data) else None)
            if not isinstance(page, dict) or page.get('error') or 'markdown' not in page:
                page_errors += 1
                continue
            text = _markdown_body_text(page.get('markdown') or '')
            if _apply_extracted_text(article, text):
                enriched += 1
                cache[article.url_hash] = {'text': article.excerpt, 'timestamp': now_ts}
            else:
                cache[article.url_hash] = {'text': '', 'timestamp': now_ts}

    _extract_cache.save(cache)
    print(f"  🔍 Kagi Extract: enriched {enriched}/{len(to_fetch)} thin articles"
          + (f" ({page_errors} page errors)" if page_errors else ""))
    if error_statuses:
        summary = ', '.join(f"HTTP {status} x{count}" for status, count in error_statuses.items())
        print(f"  ✗ Kagi Extract: {summary}")
        for status, body in error_bodies.items():
            print(f"     HTTP {status} body: {body}")


# Every card in a homepage's top block is read; past it, only cards that name a Cariboo
# place. The 100 Mile Free Press homepage opens with ten "latest" cards, four of them
# South Cariboo stories and six syndicated (Vernon, Victoria, the Okanagan), and runs
# its local section in cards 11-25: on 2026-11-18 five South Cariboo stories sat there,
# unread, while the audit flagged 100 Mile House as a place the pool never carries.
SCRAPE_TOP_CARDS = 10
SCRAPE_MAX_CARDS = 40


def _names_cariboo_place(text: str) -> bool:
    """Whether a card's own text names a `local_signals` place."""
    text = text.lower()
    return any(signal.lower() in text for signal in FILTERS.get('local_signals', []))


def _try_wlt_selector(soup, container_sel, link_sel, title_sel, desc_sel, img_sel, cache,
                      base_url: str = 'https://wltribune.com'):
    """Attempt to extract one paper's articles using a specific set of CSS selectors.

    Returns a list of article dicts and the updated cache, or an empty list if
    no containers matched.
    """
    domain = urlparse(base_url).netloc.removeprefix('www.')
    containers = soup.select(container_sel)
    if not containers:
        return []

    articles = []
    seen_urls: set = set()
    for position, article_div in enumerate(containers[:SCRAPE_MAX_CARDS]):
        below_top = position >= SCRAPE_TOP_CARDS
        try:
            link_elem = article_div.select_one(link_sel) if link_sel else article_div.find('a')
            if not link_elem:
                continue

            href = link_elem.get('href', '').strip()
            if not href:
                continue
            # Build absolute URL
            if href.startswith('http'):
                full_url = href
            else:
                full_url = f"{base_url}{href}"

            # Skip links off the paper's own site (ads, external), and a story the page
            # lists twice (its "latest" block and its local section)
            if domain not in full_url or full_url in seen_urls:
                continue
            seen_urls.add(full_url)

            url_hash = hashlib.md5(full_url.encode()).hexdigest()
            cached = cache.get(url_hash)
            if isinstance(cached, dict):
                if below_top and not _names_cariboo_place(
                        f"{cached.get('title', '')} {cached.get('description', '')}"):
                    continue
                if _READ_TIME_RE.match(cached.get('description', '')):
                    cached.update(description='', summary='', excerpt='')
                articles.append(cached)
                continue

            title_elem = article_div.select_one(title_sel) if title_sel else None
            title = title_elem.get_text(strip=True) if title_elem else link_elem.get_text(strip=True)

            desc_elem = article_div.select_one(desc_sel) if desc_sel else None
            description = desc_elem.get_text(strip=True) if desc_elem else ''
            if _READ_TIME_RE.match(description):
                description = ''
            # Checked before the body fetch, so a syndicated card below the top block
            # costs nothing.
            if below_top and not _names_cariboo_place(f"{title} {description}"):
                continue

            img_elem = article_div.select_one(img_sel) if img_sel else None
            image_url = None
            if img_elem:
                image_url = img_elem.get('src') or img_elem.get('data-src', '')
                if image_url and image_url.startswith('/'):
                    image_url = f"{base_url}{image_url}"

            if title and full_url:
                # Black Press listing pages often have stub descriptions.  Fetch the
                # article body so the podcast generator has real source text.
                if len(description) < 100:
                    body = _fetch_article_excerpt(full_url, max_chars=600)
                    if body:
                        description = body

                article_data = {
                    'title': title,
                    'link': full_url,
                    'description': description,
                    'summary': _clean_text(description, max_chars=300),
                    'excerpt': _clean_text(description, max_chars=600),
                    'image': image_url,
                    'timestamp': datetime.now(timezone.utc).timestamp()
                }
                articles.append(article_data)
                cache[url_hash] = article_data

        except Exception as e:
            print(f"  ⚠️ Error parsing {domain} article: {e}")
            continue

    return articles


# Black Press permalinks are /YYYY/MM/DD/slug/. A local story is first scraped
# within 2 days of that date; a card older than this is the homepage's evergreen
# network slot (an Okanagan bear cub ran on the Tribune's homepage for 18 days).
_SCRAPE_STALE_DAYS = 4
_PERMALINK_RE = re.compile(r'^/(\d{4})/(\d{2})/(\d{2})/([^/]+)/?$')


def _drop_network_cards(scraped: List[Dict],
                        now: Optional[datetime] = None) -> List[Dict]:
    """Drop chain-syndicated cards from the homepage scrape.

    Black Press runs a network story at the same slug on every paper's site, and
    each homepage carries a shared module of them. Scraped cards are forced to
    local priority, so a card that names no `local_signals` place is dropped when
    its slug is on two or more scraped homepages, or its permalink date is older
    than _SCRAPE_STALE_DAYS. A card that names a place is always kept. The paper's
    RSS copy, if any, still goes through ordinary gate scoring.
    """
    now = now or datetime.now(timezone.utc)
    local_signals = [s.lower() for s in FILTERS.get('local_signals', [])]
    permalink = {c['link']: _PERMALINK_RE.match(urlparse(c['link']).path) for c in scraped}
    papers_by_slug: Dict[str, Set[str]] = defaultdict(set)
    for card in scraped:
        if permalink[card['link']]:
            papers_by_slug[permalink[card['link']].group(4)].add(card['source'])

    kept: List[Dict] = []
    dropped: List[str] = []
    for card in scraped:
        text = f"{card.get('title', '')} {card.get('description', '')}".lower()
        match = permalink[card['link']]
        if match is None or any(signal in text for signal in local_signals):
            kept.append(card)
            continue
        year, month, day, slug = match.groups()
        try:
            age_days = (now - datetime(int(year), int(month), int(day), tzinfo=timezone.utc)).days
        except ValueError:
            age_days = 0
        if len(papers_by_slug[slug]) >= 2 or age_days > _SCRAPE_STALE_DAYS:
            dropped.append(f"{card['source']}: {card.get('title', '')[:60]}")
        else:
            kept.append(card)

    if dropped:
        print(f"🔁 Local scrape: dropped {len(dropped)} network card(s) (shared or stale, no local place)")
        for line in dropped:
            print(f"   - {line}")
    return kept


def scrape_local_news() -> List[Dict]:
    """Scrape each local paper's homepage (system.json → local_scrapes).

    The Black Press papers' RSS carries the chain's provincial syndication next to
    the local stories, so only about one local Quesnel or 100 Mile story a day made
    it through, against five for the scraped Tribune. All three run on the same CMS,
    so one selector list serves them. Tries the patterns in order so the scraper
    degrades gracefully when the layout changes; when all fail it logs a snippet of
    visible text. Each returned dict carries its paper's `source` and `base_url`.
    """
    # One cache for every scraped paper, keyed by URL hash; the file keeps its
    # historical name (wlt_cache.json) so CI's cache round-trip is unchanged.
    cache = _wlt_cache.load()

    # Ordered list of (container, link, title, desc, img) selector tuples.
    # Add new patterns at the top when the site redesigns; keep old ones as
    # fallbacks so a partial match still surfaces articles.
    SELECTOR_PATTERNS = [
        # Black Press Media 2024+ pattern
        ('div.article-card', 'a.article-card__link', 'h3.article-card__headline',
         'div.article-card__details', 'img.article-card__image'),
        # Black Press Media alternate card style
        ('div.article-card--horizontal', 'a', 'h3', 'p.article-card__description', 'img'),
        # Generic article list items (many BP sites)
        ('li.article-list__item', 'a', 'h3', 'p', 'img'),
        # Story/post grid
        ('div.story', 'a.story__link', 'h2.story__headline', 'p.story__excerpt', 'img'),
        # WordPress-style post entries
        ('article', 'a[rel="bookmark"]', 'h2.entry-title', 'div.entry-summary', 'img'),
        # Very generic fallback: any <article> tag with a headline link
        ('article', 'a', 'h2', 'p', 'img'),
    ]
    headers = {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36',
        'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
        'Accept-Language': 'en-CA,en;q=0.9',
    }

    scraped: List[Dict] = []
    for paper in LOCAL_SCRAPES:
        source, base_url = paper['source'], paper['base_url']
        try:
            response = requests.get(paper['news_url'], headers=headers, timeout=10)
            response.raise_for_status()
            soup = BeautifulSoup(response.text, 'html.parser')

            articles: List[Dict] = []
            for container_sel, link_sel, title_sel, desc_sel, img_sel in SELECTOR_PATTERNS:
                articles = _try_wlt_selector(soup, container_sel, link_sel, title_sel, desc_sel,
                                             img_sel, cache, base_url)
                if articles:
                    print(f"📰 {source}: {len(articles)} articles (selector: {container_sel!r})")
                    break

            if not articles:
                # Log a snippet of the page to aid selector debugging
                body_text = ' '.join(soup.get_text(' ', strip=True).split())[:300]
                print(f"⚠️ {source}: 0 articles scraped — all selector patterns failed")
                print(f"   Page text preview: {body_text!r}")
            scraped.extend({**a, 'source': source, 'base_url': base_url} for a in articles)
        except Exception as e:
            print(f"⚠️ Failed to scrape {source}: {e}")

    _wlt_cache.save(cache)
    return _drop_network_cards(scraped)


class _AttrDict:
    """Minimal dict-like entry object that supports both .get() and attribute access.

    Used to construct Article objects from non-feedparser sources (e.g. Brave Search).
    Attribute access returns None for missing keys so Article's hasattr() guards work.
    """
    def __init__(self, data: dict):
        object.__setattr__(self, '_data', data)

    def get(self, key, default=None):
        return self._data.get(key, default)

    def __getattr__(self, name):
        return self._data.get(name)


# The browser identity we lead with. Most feeds are served by CDNs that
# reject the python-requests default outright.
_BROWSER_UA = (
    'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
    '(KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36'
)

# ...and the identity we fall back to on a 403. WAFs that block a browser UA
# coming from a datacenter IP (Cloudflare bot-fight, Wordfence) routinely
# allowlist self-identifying feed readers, because publishers want to be
# syndicated even when they don't want to be scraped. Declaring what we
# actually are is both more honest and, empirically, more likely to be let
# through — and it costs nothing, unlike the search-API fallbacks below.
_FEED_READER_UA = (
    'SuperRSSCurator/1.0 (+https://zirnhelt.github.io/super-rss-feed/) '
    'RSS/Atom feed reader'
)

_FEED_ACCEPT = 'application/rss+xml, application/atom+xml, application/xml, text/xml, */*'

# Conventional feed locations, probed only when a feed 404s and the site
# advertises no <link rel="alternate">. Ordered by how common they are.
_COMMON_FEED_PATHS = (
    '/feed/', '/rss/', '/rss.xml', '/feed.xml', '/atom.xml', '/index.xml',
    '/blog/feed/', '/news/feed/', '/feeds/posts/default',
)

# Cap on HTTP requests spent looking for one moved feed, so rediscovery stays
# cheap and polite even when every guess misses.
_MAX_DISCOVERY_PROBES = 6


def _fetch_via_brave_fallback(feed: Dict, cutoff_date: datetime) -> List[Article]:
    """Query Brave Search for recent articles from a domain that blocked direct RSS access.

    Used when the RSS feed returns 403. Returns Article objects populated with
    title, url, and description from Brave's index. BRAVE_API_KEY must be set.
    """
    if os.environ.get('USE_SEARCH_APIS', 'true').lower() != 'true':
        return []

    brave_key = os.environ.get('BRAVE_API_KEY', '')
    if not brave_key:
        return []

    domain = urlparse(feed.get('url', '')).netloc.replace('www.', '')
    if not domain:
        return []

    params = {'q': f'site:{domain}', 'count': 10, 'freshness': 'pw'}
    headers = {'X-Subscription-Token': brave_key, 'Accept': 'application/json'}

    global _brave_quota_exceeded
    if not _take_brave_call():
        return []
    try:
        resp = requests.get(
            'https://api.search.brave.com/res/v1/web/search',
            headers=headers, params=params, timeout=15
        )
        resp.raise_for_status()
        results = resp.json().get('web', {}).get('results', [])
    except requests.exceptions.HTTPError as e:
        if e.response is not None and e.response.status_code == 402:
            _brave_quota_exceeded = True
            print(f"    ⚠️  Brave fallback failed for {domain}: 402 — quota exceeded, disabling Brave for this run")
        else:
            print(f"    ⚠️  Brave fallback failed for {domain}: {e}")
        return []
    except Exception as e:
        print(f"    ⚠️  Brave fallback failed for {domain}: {e}")
        return []

    articles = []
    for r in results:
        pub_date = None
        pub_str = r.get('published_time') or ''
        if pub_str:
            try:
                pub_date = datetime.fromisoformat(pub_str.replace('Z', '+00:00'))
            except Exception:
                pass
        if pub_date and pub_date < cutoff_date:
            continue

        desc = (r.get('description') or '')[:500]
        entry = _AttrDict({
            'title': r.get('title', '').strip(),
            'link': r.get('url', ''),
            'description': desc,
            'summary': desc,
            'published': pub_str,
            'published_parsed': None,
            'updated_parsed': None,
            'media_thumbnail': [],
            'media_content': [],
            'enclosures': [],
            'tags': [],
        })

        if not entry.get('title') or not entry.get('link'):
            continue

        try:
            article = Article(entry, feed['title'], feed.get('html_url', ''), feed['url'])
            if pub_date:
                article.pub_date = pub_date
            articles.append(article)
        except Exception:
            continue

    # Search snippets for local BC domains are often the site-wide tagline (already
    # stripped in Article.__init__) rather than real article text — recover it now.
    _enrich_thin_local_articles(articles)
    return articles


def _fetch_via_kagi_fallback(feed: Dict, cutoff_date: datetime) -> List[Article]:
    """Query Kagi Search for recent articles from a domain that blocked direct RSS access.

    Secondary fallback used after Brave returns 0 results. Uses site:domain query.
    KAGI_API_KEY must be set.
    """
    if os.environ.get('USE_SEARCH_APIS', 'true').lower() != 'true':
        return []

    kagi_key = os.environ.get('KAGI_API_KEY', '')
    if not kagi_key:
        return []

    domain = urlparse(feed.get('url', '')).netloc.replace('www.', '')
    if not domain:
        return []

    api_usage.record_call('kagi')
    try:
        resp = requests.post(
            'https://kagi.com/api/v1/search',
            headers={'Authorization': f'Bearer {kagi_key}'},
            json={'query': f'site:{domain}', 'limit': 10},
            timeout=15,
        )
        resp.raise_for_status()
        results = (resp.json().get('data') or {}).get('search') or []
    except Exception as e:
        print(f"    ⚠️  Kagi fallback failed for {domain}: {e}")
        return []

    articles = []
    for r in results:
        pub_date = None
        pub_str = r.get('published') or ''
        if pub_str:
            try:
                pub_date = datetime.fromisoformat(pub_str.replace('Z', '+00:00'))
            except Exception:
                pass
        if pub_date and pub_date < cutoff_date:
            continue

        desc = (r.get('snippet') or '')[:500]
        entry = _AttrDict({
            'title': (r.get('title') or '').strip(),
            'link': r.get('url', ''),
            'description': desc,
            'summary': desc,
            'published': pub_str,
            'published_parsed': None,
            'updated_parsed': None,
            'media_thumbnail': [],
            'media_content': [],
            'enclosures': [],
            'tags': [],
        })

        if not entry.get('title') or not entry.get('link'):
            continue

        try:
            article = Article(entry, feed['title'], feed.get('html_url', ''), feed['url'])
            if pub_date:
                article.pub_date = pub_date
            articles.append(article)
        except Exception:
            continue

    # Search snippets for local BC domains are often the site-wide tagline (already
    # stripped in Article.__init__) rather than real article text — recover it now.
    _enrich_thin_local_articles(articles)
    return articles


def _fetch_via_google_news_fallback(feed: Dict, cutoff_date: datetime) -> List[Article]:
    """Fetch recent articles for a blocked domain via Google News RSS search.

    Keyless last resort after Brave/Kagi, so it also covers manual runs where
    USE_SEARCH_APIS is off. Links are opaque news.google.com proxy URLs, which
    downstream stages already exclude from podcast pools and cross-run
    retention — the articles still reach the category feeds.
    """
    domain = urlparse(feed.get('url', '')).netloc.replace('www.', '')
    if not domain:
        return []

    lookback_days = max(1, (datetime.now(timezone.utc) - cutoff_date).days + 1)
    query = quote(f'site:{domain} when:{lookback_days}d')
    gn_url = f'https://news.google.com/rss/search?q={query}&hl=en-CA&gl=CA&ceid=CA:en'

    headers = {'User-Agent': _BROWSER_UA, 'Accept': _FEED_ACCEPT}
    try:
        response = requests.get(gn_url, headers=headers, timeout=10)
        response.raise_for_status()
        parsed = feedparser.parse(response.content)
    except Exception as e:
        print(f"    ⚠️  Google News fallback failed for {domain}: {e}")
        return []

    articles = []
    for entry in parsed.entries[:10]:
        try:
            article = Article(entry, feed['title'], feed.get('html_url', ''), gn_url)
        except Exception:
            continue
        if article.pub_date < cutoff_date:
            continue
        if article.should_filter():
            continue
        articles.append(article)

    _enrich_thin_local_articles(articles)
    return articles


def _looks_like_feed(content: bytes) -> bool:
    """True only if the bytes parse as a feed that actually carries entries.

    Guards against soft 404s: many CMSs answer an unknown /feed path with a
    200 HTML error page, which feedparser will happily parse into an empty
    feed. Requiring entries means we can never adopt one as a replacement.
    """
    try:
        parsed = feedparser.parse(content)
    except Exception:
        return False
    return bool(parsed.entries) and bool(parsed.get('version'))


def _fetch_url_bytes(url: str, user_agent: str = _BROWSER_UA) -> Optional[bytes]:
    """GET a URL, returning its body or None on any failure. Never raises.

    Feed rediscovery passes it hrefs read off third-party pages, so it only
    fetches public http(s) addresses.
    """
    try:
        response = get_public(
            url,
            headers={'User-Agent': user_agent, 'Accept': _FEED_ACCEPT},
            timeout=10,
        )
        if response is None:
            return None
        response.raise_for_status()
        return response.content
    except Exception:
        return None


def _autodiscovery_links(page_url: str) -> List[str]:
    """Read a page's <link rel="alternate"> feed advertisements."""
    html = _fetch_url_bytes(page_url)
    if not html:
        return []
    try:
        soup = BeautifulSoup(html, 'html.parser')
    except Exception:
        return []

    links = []
    for tag in soup.find_all('link', rel=lambda v: v and 'alternate' in v):
        mime = (tag.get('type') or '').lower()
        href = tag.get('href')
        if href and ('rss' in mime or 'atom' in mime):
            links.append(urljoin(page_url, href))
    return links


def _discover_feed_url(feed: Dict) -> Optional[str]:
    """Find where a 404ing feed moved to, without spending an API call.

    A 404 means the feed URL is stale, not that the outlet is gone — the usual
    cause is a CMS migration that moved /feed to somewhere else on the same
    site. Search-API fallbacks paper over that at a per-run cost and return
    thin search-index summaries instead of real feed entries; rediscovery
    fixes the cause once, for free, and restores full-fidelity articles.
    """
    old_url = feed.get('url', '')
    parsed = urlparse(old_url)
    if not parsed.netloc:
        return None
    origin = f'{parsed.scheme}://{parsed.netloc}'

    candidates: List[str] = []
    for page in dict.fromkeys(p for p in (feed.get('html_url'), origin) if p):
        candidates.extend(_autodiscovery_links(page))
    candidates.extend(urljoin(origin, path) for path in _COMMON_FEED_PATHS)

    seen = {old_url}
    probes = 0
    for candidate in candidates:
        if candidate in seen:
            continue
        seen.add(candidate)
        if probes >= _MAX_DISCOVERY_PROBES:
            break
        probes += 1
        content = _fetch_url_bytes(candidate)
        if content and _looks_like_feed(content):
            return candidate
    return None


def _articles_from_feed_bytes(
    content: bytes, feed: Dict, cutoff_date: datetime, source_url: str
) -> List[Article]:
    """Turn a fetched feed body into filtered, enriched Article objects."""
    parsed = feedparser.parse(content)

    # Some feeds (e.g. My Cariboo Now) repeat the channel-level description
    # as every item's <description> — sometimes with extra markup like
    # <strong> wrappers — producing identical boilerplate "summaries" that
    # hide the real article content and game keyword-based scoring. Detect
    # and strip that case so the article is treated as having no description
    # (the body-excerpt fetch below then recovers real article text).
    channel_key = _boilerplate_key(
        parsed.feed.get('description', '') or parsed.feed.get('subtitle', '')
    )
    boilerplate_keys = _find_boilerplate_keys(
        [e.get('description', '') or e.get('summary', '') for e in parsed.entries],
        channel_key,
    )

    articles = []
    stripped_boilerplate = 0
    for entry in parsed.entries:
        article = Article(entry, feed['title'], feed['html_url'], source_url)

        if boilerplate_keys and _boilerplate_key(article.description) in boilerplate_keys:
            article.description = ''
            article.summary = ''
            article.excerpt = ''
            stripped_boilerplate += 1

        if article.pub_date < cutoff_date:
            continue

        if article.should_filter():
            continue

        articles.append(article)

    # For known local BC sources with a stub (or just-stripped) description,
    # attempt a body fetch while the article is still within the paywall-free window.
    fetched_excerpts = _enrich_thin_local_articles(articles)

    if articles:
        extra = f", {fetched_excerpts} body excerpts fetched" if fetched_excerpts else ""
        if stripped_boilerplate:
            extra += f", {stripped_boilerplate} boilerplate descriptions stripped"
        print(f"  ✓ {feed['title']}: {len(articles)} articles{extra}")

    return articles


def fetch_feed_articles(feed: Dict, cutoff_date: datetime) -> List[Article]:
    """Fetch and parse articles from a feed.

    Failures escalate through free recovery before paid recovery: a 403 gets
    one retry under a feed-reader identity, a 404 gets free rediscovery of the
    feed's new URL, and only then do the search-API fallbacks run — and those
    are cut off entirely for feeds that have been failing for several runs
    (see FeedHTTPCache.should_skip_paid_fallback), so a permanently dead
    source stops competing for Brave/Kagi quota with recoverable ones.
    """
    # Cache state is always keyed on the OPML URL — that is the feed's stable
    # identity — while the request may go to a rediscovered URL.
    cache_key = feed['url']
    request_url = _feed_http_cache.resolved_url(cache_key) or cache_key

    try:
        if _feed_http_cache.should_skip(cache_key):
            # Two very different reasons to skip. A healthy feed inside its
            # Cache-Control window simply isn't due yet — leave it alone. A
            # feed serving out its failure backoff, though, is producing
            # nothing at all, so still give it the keyless Google News
            # fallback: the backoff exists to stop wasting direct fetches and
            # paid search on a dead source, not to drop its coverage.
            if _feed_http_cache.failure_count(cache_key):
                fallback = _fetch_via_google_news_fallback(feed, cutoff_date)
                if fallback:
                    print(f"  ↩ {feed['title']}: in backoff, Google News fallback → {len(fallback)} articles")
                    return fallback
                print(f"  ⏭ {feed['title']}: skipped (backing off after repeated failures)")
            else:
                print(f"  ⏭ {feed['title']}: skipped (Cache-Control/Retry-After not yet expired)")
            return []

        headers = {'User-Agent': _BROWSER_UA, 'Accept': _FEED_ACCEPT}
        headers.update(_feed_http_cache.request_headers(cache_key))

        response = requests.get(request_url, headers=headers, timeout=10)

        if response.status_code == 304:
            print(f"  ✓ {feed['title']}: 304 Not Modified (no new articles)")
            _feed_http_cache.record_success(cache_key)
            return []

        if response.status_code in (429, 503):
            retry_after = response.headers.get('Retry-After', '3600')
            _feed_http_cache.set_retry_after(cache_key, retry_after)
            response.raise_for_status()

        response.raise_for_status()
        _feed_http_cache.update_from_response(cache_key, response)
        _feed_http_cache.record_success(cache_key)

        return _articles_from_feed_bytes(response.content, feed, cutoff_date, request_url)

    except Exception as e:
        status = (
            e.response.status_code
            if isinstance(e, requests.exceptions.HTTPError) and e.response is not None
            else None
        )
        is_timeout = isinstance(e, (requests.exceptions.ReadTimeout, requests.exceptions.Timeout))
        # ConnectionError covers DNS failures (NameResolutionError) and refused/reset
        # connections — the direct fetch can never work, but the outlet may still be
        # searchable (e.g. a CDN/DNS hiccup, or content mirrored elsewhere).
        is_connection_error = isinstance(e, requests.exceptions.ConnectionError)
        is_dns_failure = is_connection_error and 'NameResolution' in str(e)

        # A rediscovered URL that has itself started failing is stale — forget
        # it so the next run rediscovers from the OPML URL rather than
        # compounding one bad guess into a permanent one.
        if request_url != cache_key:
            _feed_http_cache.clear_resolved_url(cache_key)

        # --- Free recovery, tried before anything that costs money ---------

        # 403: bot-blocked. Retry once as a self-identified feed reader.
        if status == 403:
            content = _fetch_url_bytes(request_url, user_agent=_FEED_READER_UA)
            if content and _looks_like_feed(content):
                print(f"  ↩ {feed['title']}: 403 as browser, allowed as feed reader")
                _feed_http_cache.record_success(cache_key)
                return _articles_from_feed_bytes(content, feed, cutoff_date, request_url)

        # 404/410: the feed moved. Find its new home instead of buying summaries.
        if status in (404, 410):
            discovered = _discover_feed_url(feed)
            if discovered:
                content = _fetch_url_bytes(discovered)
                if content and _looks_like_feed(content):
                    _feed_http_cache.set_resolved_url(cache_key, discovered)
                    _feed_http_cache.record_success(cache_key)
                    print(f"  ↩ {feed['title']}: feed moved → {discovered} (update feeds.opml)")
                    return _articles_from_feed_bytes(content, feed, cutoff_date, discovered)

        # --- Paid recovery, rationed by failure history --------------------

        failures = _feed_http_cache.record_failure(
            cache_key,
            'dns' if is_dns_failure else ('http_%s' % status if status else 'network'),
        )

        # 403: bot-blocked (common from Actions runner IPs). 404: feed URL moved.
        # 421 Misdirected Request: persistent CDN/TLS misconfig (e.g. IndigiNews).
        # 500: origin server error on the feed route specifically — the outlet
        # itself is usually still up and searchable even when its feed 500s.
        # (503 is deliberately excluded: it already gets a Retry-After skip_until
        # circuit breaker above, so hitting the paid API fallback for it too would
        # just burn quota on a source we're already backing off from.)
        should_try_fallback = status in (403, 404, 421, 500) or is_timeout or is_connection_error

        # A feed that has failed this many runs in a row is not having a bad
        # day. Brave is already hitting its 402 quota ceiling mid-run, so every
        # call spent re-confirming a dead source is one denied to a live one.
        skip_paid = _feed_http_cache.should_skip_paid_fallback(cache_key)
        if should_try_fallback and skip_paid:
            print(f"  ⚠ {feed['title']}: {failures} consecutive failures — free fallback only")

        if should_try_fallback and not skip_paid and os.environ.get('BRAVE_API_KEY'):
            fallback = _fetch_via_brave_fallback(feed, cutoff_date)
            if fallback:
                print(f"  ↩ {feed['title']}: Brave fallback → {len(fallback)} articles")
                return fallback
            print(f"  ⚠ {feed['title']}: Brave fallback returned 0 articles")

        if should_try_fallback and not skip_paid and os.environ.get('KAGI_API_KEY'):
            fallback = _fetch_via_kagi_fallback(feed, cutoff_date)
            if fallback:
                print(f"  ↩ {feed['title']}: Kagi fallback → {len(fallback)} articles")
                return fallback

        if should_try_fallback:
            fallback = _fetch_via_google_news_fallback(feed, cutoff_date)
            if fallback:
                print(f"  ↩ {feed['title']}: Google News fallback → {len(fallback)} articles")
                return fallback

        # Nothing worked. A dead domain or a feed that no longer exists cannot
        # fix itself, so stop polling it every run — the ladder still retries
        # periodically in case the outlet comes back.
        if is_dns_failure or status in (404, 410):
            backoff = _feed_http_cache.set_failure_backoff(cache_key)
            if backoff:
                print(f"  ⏸ {feed['title']}: backing off {backoff // 3600}h ({failures} consecutive failures)")

        print(f"  ✗ {feed['title']}: {e}")
        return []



# Dedup rank per source type. Lower = wins ties. Every type declared in
# config/source_preferences.json must appear here, otherwise it silently lands
# in the unclassified bucket and can outrank types it should lose to.
_SOURCE_TYPE_DEDUP_RANK = {
    'preferred_local': 1,
    'print': 3,
    'maker_gadget': 4,       # specialty gadget/repair outlets: below newspapers
    'broadcast': 6,
    'personal_listicle': 7,  # thin first-person listicles: never the best version
}
_UNCLASSIFIED_DEDUP_RANK = 5

# Subscriber tier, used only to break ties between sources of equal type rank.
# Lower = wins. Paid subscriptions beat free Apple News channels, which beat
# sources we have no access to at all.
_SUBSCRIBER_DEDUP_RANK = {
    'Williams Lake Tribune': 0,
    'New York Times': 1,
    'Apple News+': 2,
    'Apple News': 3,
}
_UNRANKED_SUBSCRIBER_RANK = 4   # subscribed, but the label is not listed above
_NO_SUBSCRIBER_RANK = 9         # no paywall-free access


def _subscriber_priority(article: Article) -> int:
    """Return the subscriber tiebreak rank for an article's source."""
    label = SUBSCRIBER_ACCESS.get(article.source)
    if not label:
        return _NO_SUBSCRIBER_RANK
    if label in _SUBSCRIBER_DEDUP_RANK:
        return _SUBSCRIBER_DEDUP_RANK[label]
    if label.startswith('Apple News'):
        return _SUBSCRIBER_DEDUP_RANK['Apple News']
    return _UNRANKED_SUBSCRIBER_RANK


def _source_priority(article: Article) -> Tuple[int, int]:
    """Return sort key for dedup ordering. Lower = processed first = wins ties.

    The first element is the source-type rank; the second breaks ties between
    equally ranked sources in favour of outlets we can actually read (direct
    subscription > Apple News+ > free Apple News channel > no access).
    """
    source_map = SOURCE_PREFS.get('source_map', {})
    source_type = source_map.get(article.source)
    sub_rank = _subscriber_priority(article)
    # WLT scraper articles are pre-scored at local_priority_score before dedup runs.
    # RSS feeds for the same paper (e.g. www.wltribune.com/feed/) share the same
    # source name and therefore the same preferred_local type, so without this
    # check the RSS version (fetched first) would win and the richer scraper
    # version would be silently dropped as a duplicate.
    if source_type == 'preferred_local' and article.score == LIMITS.get('local_priority_score', 100):
        return (0, sub_rank)
    # Subscribed / preferred local paper via RSS
    if source_type == 'preferred_local':
        return (1, sub_rank)
    # Other explicitly local-priority articles, whatever their source type
    if article.category == 'local' or article.score == LIMITS.get('local_priority_score', 100):
        return (2, sub_rank)
    # A Kagi News cluster is already the deduped, summarised version of its story:
    # it beats any single outlet, but loses to every local article above.
    if getattr(article, 'kite_sources', 0):
        return (2, _NO_SUBSCRIBER_RANK + 1)
    return (_SOURCE_TYPE_DEDUP_RANK.get(source_type, _UNCLASSIFIED_DEDUP_RANK), sub_rank)


def _fuzz_ratio(a: str, b: str) -> int:
    return int(SequenceMatcher(None, a, b).ratio() * 100)


def _token_sort_ratio(a: str, b: str) -> int:
    return _fuzz_ratio(' '.join(sorted(a.split())), ' '.join(sorted(b.split())))


def _is_cross_run_story_dupe(article: Article, stored_term_sets: List[frozenset]) -> bool:
    """True if ≥3 significant terms overlap a recently-shown article at ≥50% containment.

    Both sides must carry ≥3 terms and share ≥3 of them, matching the guards
    deduplicate_articles() applies in-run. Containment is |A∩B| / min(|A|,|B|),
    so without a shared-term floor a two-term stored headline suppresses anything
    sharing a single common word: {'eggzellant', 'review'} scores 0.50 against
    any headline containing "review".
    """
    terms = article.title_terms
    if _story_dedup_exempt(article.source, article.title) or len(terms) < 3:
        return False
    return any(
        len(stored) >= 3
        and len(terms & stored) >= 3
        and _story_overlap(terms, stored) >= 0.50
        for stored in stored_term_sets
    )


def _dedup_wins(article: Article, incumbent: Article) -> bool:
    """True when `article` should replace `incumbent` as its story's one version.

    Source priority decides, except that a Kagi News cluster yields to an outlet
    article published after Kite cut its batch: Kite publishes once a day at
    12:00 UTC, and a story that moved since then is better told by the newer page.
    """
    for newer, cluster in ((article, incumbent), (incumbent, article)):
        batch_at = getattr(cluster, 'kite_batch_at', None)
        if batch_at and not getattr(newer, 'kite_sources', 0) and newer.pub_date > batch_at:
            return newer is article
    return _source_priority(article) < _source_priority(incumbent)


def deduplicate_articles(articles: List[Article]) -> List[Article]:
    """Remove duplicate articles based on URL and title similarity.

    Uses three complementary signals, checked in order:
      1. Exact URL hash match (canonical URL, tracking params stripped).
      2. Fuzzy string similarity on the full title (_fuzz_ratio /
         token_sort_ratio > 78%).  Catches wire-service reprints with
         near-identical wording.
      3. Term-set containment similarity ≥ 45% with at least 3 shared
         significant words.  Catches same-story coverage across outlets
         that write completely different headlines (e.g. five tech blogs
         all covering the same product launch with unique titles).

    Sorts by source preference first so that local / print sources win
    when two outlets cover the same story, with subscriber access breaking
    ties between sources of equal rank.
    """
    # Preferred sources get processed first so they survive dedup
    sorted_articles = sorted(articles, key=_source_priority)

    seen_urls = set()
    seen_entries = []   # list of (title_normalized, title_terms, Article)
    unique = []

    for article in sorted_articles:
        if article.url_hash in seen_urls:
            continue
        if _story_dedup_exempt(article.source, article.title):
            seen_urls.add(article.url_hash)
            unique.append(article)
            continue

        is_duplicate = False
        swap_idx = None

        for idx, (seen_title, seen_terms, seen_article) in enumerate(seen_entries):
            # Signal 1 & 2: fuzzy string similarity on full title
            string_sim = max(
                _fuzz_ratio(article.title_normalized, seen_title),
                _token_sort_ratio(article.title_normalized, seen_title),
            )
            # Signal 3: term-set containment (handles completely different headlines)
            overlap = (
                _story_overlap(article.title_terms, seen_terms)
                if len(article.title_terms) >= 3 and len(seen_terms) >= 3
                else 0.0
            )
            shared_terms = len(article.title_terms & seen_terms) if seen_terms else 0

            is_story_match = (
                string_sim > LIMITS.get('dedup_fuzzy_threshold', 78)
                or (overlap >= LIMITS.get('dedup_overlap_high', 0.55) and shared_terms >= LIMITS.get('dedup_min_terms_high', 2))
                or (overlap >= LIMITS.get('dedup_overlap_low', 0.40) and shared_terms >= LIMITS.get('dedup_min_terms_low', 3))
            )

            if is_story_match:
                # Keep the higher-priority source; swap if current article wins.
                if _dedup_wins(article, seen_article):
                    swap_idx = idx
                else:
                    is_duplicate = True
                break

        if swap_idx is not None:
            # Replace the weaker duplicate in-place
            replaced = seen_entries[swap_idx][2]
            unique.remove(replaced)
            seen_entries.pop(swap_idx)
            # Fall through to add the current article below

        if not is_duplicate:
            seen_urls.add(article.url_hash)
            seen_entries.append((article.title_normalized, article.title_terms, article))
            unique.append(article)

    print(f"🔄 Deduplication: {len(articles)} → {len(unique)} articles")
    return unique


def dedup_across_categories(categorized: dict) -> dict:
    """Drop news articles that are covered by a more specific category.

    After categorization, the same story can appear in both 'news' (via a
    Google News proxy URL or generic outlet) and a specific category (via the
    original source).  Specific categories always win: any news article whose
    title is a story-match for an article in ai-tech, climate, homelab, etc.
    is silently dropped from news.
    """
    overlap_thresh = LIMITS.get('cross_category_overlap_threshold', 0.45)
    min_terms = LIMITS.get('cross_category_min_terms', 2)
    fuzzy_thresh = LIMITS.get('dedup_fuzzy_threshold', 78)

    specific_cats = [c for c in CATEGORIES if c not in ('news', 'local')]
    specific_articles = [a for cat in specific_cats for a in categorized.get(cat, [])]

    if not specific_articles:
        return categorized

    filtered_news = []
    dropped = 0
    for news_art in categorized.get('news', []):
        dominated = False
        for spec_art in specific_articles:
            sim = max(
                _fuzz_ratio(news_art.title_normalized, spec_art.title_normalized),
                _token_sort_ratio(news_art.title_normalized, spec_art.title_normalized),
            )
            ov = (
                _story_overlap(news_art.title_terms, spec_art.title_terms)
                if len(news_art.title_terms) >= min_terms and len(spec_art.title_terms) >= min_terms
                else 0.0
            )
            shared = len(news_art.title_terms & spec_art.title_terms)
            if sim > fuzzy_thresh or (ov >= overlap_thresh and shared >= min_terms):
                dominated = True
                break
        if dominated:
            dropped += 1
        else:
            filtered_news.append(news_art)

    if dropped:
        print(f"🔀 Cross-category dedup: removed {dropped} news articles covered by specific categories")
    categorized['news'] = filtered_news
    return categorized


# Content type preference order for dedup: original > aggregated > summary
_CONTENT_TYPE_RANK = {
    'analysis': 6, 'feature': 5, 'opinion': 4, 'breaking': 3, 'wire': 2, 'recap': 1
}


def _dedup_story_key(article: Article) -> Tuple[int, float, int]:
    """Sort key for story-group dedup (max wins): content_type, Q score, access."""
    ct = getattr(article, 'content_type', None) or ''
    q = getattr(article, 'quality', 0) or getattr(article, 'score', 0)
    # Negated so that a lower (better) subscriber rank sorts higher under max().
    return (_CONTENT_TYPE_RANK.get(ct, 0), q, -_subscriber_priority(article))


def dedup_by_story_group(articles: List[Article]) -> List[Article]:
    """Collapse articles that Claude labelled with the same story_group.

    Within a story group, prefer original reporting over wire reprints using
    content_type hierarchy (analysis > feature > opinion > breaking > wire > recap).
    Tiebreak within same type by quality score, then by subscriber access so a
    readable version wins over one behind a paywall.
    """
    groups: dict = defaultdict(list)
    ungrouped = []
    for a in articles:
        sg = getattr(a, 'story_group', None)
        if sg:
            groups[sg.lower().strip()].append(a)
        else:
            ungrouped.append(a)

    result = ungrouped[:]
    collapsed = 0
    for group_articles in groups.values():
        best = max(group_articles, key=_dedup_story_key)
        result.append(best)
        collapsed += len(group_articles) - 1

    if collapsed:
        print(f"📰 Story-group dedup: collapsed {collapsed} duplicate event articles")
    return result


def dedup_by_term_cluster(
    articles: List[Article],
    overlap_threshold: float,
    max_per_cluster: int,
) -> List[Article]:
    """Greedy term-cluster dedup: cap articles that share high term overlap.

    Catches breaking-news floods where many sources cover the same event with
    different enough headlines to survive fuzzy dedup and story_group collapse
    (e.g. inconsistent Claude labeling or null story_group).

    Sorted by score descending. Each candidate is skipped if it matches
    >= max_per_cluster already-selected articles at >= overlap_threshold
    containment similarity.
    """
    sorted_arts = sorted(articles, key=lambda a: a.score, reverse=True)
    selected: List[Article] = []
    dropped = 0

    for candidate in sorted_arts:
        if (not candidate.title_terms or len(candidate.title_terms) < 3
                or _story_dedup_exempt(candidate.source, candidate.title)):
            selected.append(candidate)
            continue
        cluster_matches = sum(
            1 for s in selected
            if s.title_terms
            and _story_overlap(candidate.title_terms, s.title_terms) >= overlap_threshold
        )
        if cluster_matches >= max_per_cluster:
            dropped += 1
        else:
            selected.append(candidate)

    if dropped:
        print(f"🗞️  Term-cluster dedup: dropped {dropped} near-duplicate event articles")
    return selected


def categorize_article(title: str, description: str) -> Optional[str]:
    """Determine article category using keyword rules"""
    text = f"{title} {description}".lower()
    
    for category, rules in CATEGORY_RULES.items():
        if category not in CATEGORIES:
            continue
        
        include_keywords = [kw.lower() for kw in rules.get('include', [])]
        exclude_keywords = [kw.lower() for kw in rules.get('exclude', [])]

        # Whole words (_keyword_pattern): "cern" was filing every "concerns" under
        # science and "aging" every "imaging" and "packaging" under wellness.
        has_include = any(_keyword_pattern(keyword).search(text) for keyword in include_keywords)
        has_exclude = any(_keyword_pattern(keyword).search(text) for keyword in exclude_keywords)
        
        if has_include and not has_exclude:
            return category
    
    return None


def semantic_dedup_articles(articles: List[Article]) -> List[Article]:
    """Passthrough — embedding-based dedup removed.

    URL-hash + fuzzy-title + term-set dedup already handles near-duplicates.
    The 0.92 cosine threshold caught almost nothing on the already-reduced
    candidate set and cost ~6 Cohere Embed calls per run.
    """
    return articles


# ════════════════════════════════════════════════════════════════════════════════
# Scoring entry point
# ════════════════════════════════════════════════════════════════════════════════

def score_articles_with_claude(articles: List[Article], api_key: str) -> List[Article]:
    """Score articles: absolute quality gate, then interest-ranked deep scoring.

    The hybrid, cohere-only and claude-only modes selectable through
    config/scoring_mode.json were kept for rollback from 2026-07-26 and removed
    on 2026-09-23; git history has them.
    """
    return score_articles_gated(articles, api_key)


# The topical-reject rubric the gate applies alongside its 0-100 score. This used
# to be a second Haiku pass (scrub_feed_with_haiku) running after dimensional
# scoring — two calls answering the same "is this the kind of thing we cover?"
# question, on two different floors, free to disagree. Asking once is cheaper and
# cannot contradict itself.
_GATE_REJECT_RUBRIC_TEMPLATE = """

--- UNWANTED SUBJECTS ---
Alongside the score, flag any article whose PRIMARY subject is one of:
- Sports: game scores/recaps, drafts, trades, player stats, sports leagues
  (NFL, NBA, NHL, MLB, CFL, MLS, UFC, MMA, FIFA, PGA, NASCAR, Premier League,
  Champions League, World Cup, Olympics, Super Bowl), tournaments, championships,
  playoff coverage, season previews, team rosters and schedules, athlete profiles
  focused on sport performance
- Celebrity gossip: tabloid content, paparazzi, red carpet, award show results,
  celebrity relationships/feuds
- Retail deals/promotions: promo codes, coupons, flash sales, best-deals
  roundups (a company buying or selling a business is not a deal in this sense)
{standing_preferences}- Advice columns: Dear Abby, Ask Amy, Miss Manners, relationship/dating advice
- Fluffy AI/tech (ONLY for articles tagged ai-tech or homelab): pure
  funding/valuation announcements ('raises $X million', 'valued at $Y billion',
  'goes public'), product launch press releases with no hands-on content, AI
  benchmark releases with no practical application, conference keynote summaries
  that are pure announcement without substance, 'X is transforming Y' hype takes
  without specific findings or implementation detail. Never apply this rule to
  any other tag: funding, valuation, merger or market news tagged [news] or
  anything else is left to the score, not flagged.

Apply the fluff rule leniently to anything you are scoring 40 or above — at that
score only clear fluff should be flagged.

KEEP (do not flag) articles that use sports/entertainment as context for a deeper
story: technology in sports, the economics of a league, health research on athletes.
KEEP local community news that is not primarily about sport — local politics,
infrastructure, business, community events.
KEEP Canadian politics at every level: federal, provincial (a B.C. election, its
parties, leaders and candidates), First Nations and municipal. No subject line
above removes it; a line about US politics never covers Canada.
FLAG local articles whose primary subject is a sports game, score, result, draft,
trade, player stat or team recap; the [LOCAL] tag does not exempt sports coverage.
KEEP ai-tech articles with hands-on content, research findings or practical guides.
{show_only_section}"""

# The reader's `[show]` lines: subjects kept off the podcast but not out of the
# reader's news feed (docs/decisions/scoring.md, "Standing preferences get a
# scope"). Asked as a separate flag, "s", in the same call, so the feed can tell
# "never show me this" from "not for the show".
_GATE_SHOW_ONLY_SECTION = """
--- SHOW-ONLY SUBJECTS ---
Separately, mark "s" 1 when the article's PRIMARY subject is one of the subjects
below. They keep an article off the podcast only: the reader still wants them in the
news feed, so a subject below never sets "x" by itself. Each line's own KEEP clause
applies, and so does the Canadian-politics KEEP above.
{show_only}"""


def build_gate_reject_rubric(standing: Optional[List[str]] = None,
                             show_only: Optional[List[str]] = None) -> str:
    """The reject rubric with the reader's standing preferences in it.

    The pipeline owns the structural subjects above; the reader owns the lines in
    config/standing_preferences.txt. Untagged lines sit in the subject list, so the
    gate weighs them exactly like the built-in ones ("x"); `[show]` lines get their
    own section and flag ("s"). Both ride in the cached system block, so a
    preference costs no extra call. With neither argument the live file is read; a
    `standing` list alone is treated as all-everywhere.
    """
    if standing is None and show_only is None:
        standing = config_loader.load_standing_preferences('everywhere')
        show_only = config_loader.load_standing_preferences('show')
    bullets = ''.join(f"- {line}\n" for line in standing or [])
    show_bullets = ''.join(f"- {line}\n" for line in show_only or []) or \
        '- (none: always mark "s" 0)\n'
    return (_GATE_REJECT_RUBRIC_TEMPLATE
            .replace('{standing_preferences}', bullets)
            .replace('{show_only_section}',
                     _GATE_SHOW_ONLY_SECTION.replace('{show_only}', show_bullets)))


GATE_REJECT_RUBRIC = build_gate_reject_rubric()

# The world-event flag the gate returns as "w", read only by the news world lane
# (apply_feed_slot_allocation). It is a separate question from the score: the
# biggest international stories are often thin breaking reports, and the news
# composite ranks them on a personal interest profile that has no line for them.
GATE_WORLD_RUBRIC = """

--- WORLD EVENTS ---
Separately, mark "w" 1 when the article reports a major event outside Canada that a
well-informed Canadian would expect to know about today: a war's major turn
(offensive, ceasefire, mass-casualty strike, peace deal), a summit, treaty, sanctions
or trade move between governments, an election, coup or change of government, a UN
or other international-body decision, or a disaster or crisis of national scale.
Reported explainers of such an event count. Mark "w" 0 for incremental battle logs,
weapons and military-tech features, opinion columns, human-interest side stories,
routine domestic politics, and anything set in Canada.
"""

# Stamped on every cached verdict. A verdict made under a different rubric is
# asked again, so a rubric fix reaches articles already in the cache instead of
# waiting out the 48 h TTL (a wrongly rejected story would otherwise stay rejected).
GATE_RUBRIC_ID = hashlib.sha256(
    (GATE_REJECT_RUBRIC + GATE_WORLD_RUBRIC).encode('utf-8')).hexdigest()[:12]


def score_quality_gate(articles: List[Article], api_key: str) -> None:
    """Assign an absolute newsworthiness score (article.q_gate) and a topical
    reject flag (article.gate_reject) in one Haiku pass.

    q_gate is the shared eligibility signal for both the news head and the
    podcast pool: unlike the Cohere percentile scores it does not depend on how
    the rest of the batch looks, and unlike the interest composite it does not
    depend on the personal interest profile.

    gate_reject is the judgment that used to be a separate post-scoring pass.
    Merging them removes a second call over the same articles and makes the two
    answers self-consistent — an article can no longer score 70 here and be
    thrown out as sports three stages later.

    Local articles still bypass the *score* (q_gate stays None — local priority
    rules own their eligibility) but are still judged for rejection, because
    "local" never exempted sports coverage and merging must not smuggle that in.

    Fail-open: on API failure articles keep q_gate=None / gate_reject=None and
    downstream gates treat missing values as passing, so an outage degrades to
    the legacy behavior instead of emptying every feed.
    """
    if not articles or not api_key:
        return

    gate_cfg = LIMITS.get('quality_gate', {})
    batch_size = int(gate_cfg.get('batch_size', 30))
    charter = config_loader.load_quality_charter().strip()
    cache = _scored_cache.load()
    local_signals = [s.lower() for s in FILTERS.get('local_signals', [])]

    to_score: List[Article] = []
    score_exempt: set = set()   # url_hashes that get a reject verdict but no q_gate
    cached_hits = 0
    for article in articles:
        entry = cache.get(article.url_hash)
        if isinstance(entry, dict):
            if entry.get('q_gate') is not None:
                article.q_gate = int(entry['q_gate'])
            if (entry.get('gate_reject') is not None
                    and entry.get('gate_rubric') == GATE_RUBRIC_ID):
                article.gate_reject = bool(entry['gate_reject'])
                article.gate_show_reject = bool(entry.get('gate_show_reject', False))
                article.gate_world = bool(entry.get('gate_world', False))

        title_l = article.title.lower()
        is_local = article.category == 'local' or any(s in title_l for s in local_signals)
        # Editorial-exempt sources are never rejected on subject, so they need no
        # verdict — only a score, and only if they are not local.
        is_editorial_exempt = article.source in EDITORIAL_EXEMPT_SOURCES
        needs_score = (not is_local) and article.q_gate is None
        needs_verdict = (not is_editorial_exempt) and article.gate_reject is None
        if not needs_score and not needs_verdict:
            cached_hits += 1
            continue
        if not needs_score:
            score_exempt.add(article.url_hash)
        to_score.append(article)

    print(f"\n🚪 Quality gate: {len(to_score)} to score "
          f"({cached_hits} cached, {len(score_exempt)} verdict-only)")
    if not to_score:
        return

    client = anthropic.Anthropic(api_key=api_key)
    system_blocks = [{
        "type": "text",
        "text": charter + GATE_REJECT_RUBRIC + GATE_WORLD_RUBRIC,
        "cache_control": {"type": "ephemeral", "ttl": "1h"}
    }]

    timestamp = datetime.now(timezone.utc).timestamp()
    scored = 0
    rejected = 0
    show_only = 0
    world = 0
    for i in range(0, len(to_score), batch_size):
        batch = to_score[i:i + batch_size]
        lines = []
        for j, a in enumerate(batch):
            cat = a.category or categorize_article(a.title, a.description) or 'news'
            local_tag = '[LOCAL] ' if (
                a.category == 'local'
                or any(sig in a.title.lower() for sig in local_signals)
            ) else ''
            lines.append(
                f"Article {j+1}: {local_tag}[{cat}]\nTitle: {a.title}\nSource: {a.source}\n"
                f"Description: {(a.description or '')[:200]}"
            )
        articles_text = "\n\n".join(lines)
        prompt = (
            "For each article return its absolute newsworthiness/quality per the charter "
            '(0-100) as "q", "x": 1 if its primary subject is unwanted per the '
            'UNWANTED SUBJECTS rubric, else 0, "s": 1 if it is in SHOW-ONLY SUBJECTS, '
            'else 0, and "w": 1 if it is a major world event per WORLD EVENTS, else 0. '
            "Respond with ONLY a JSON array, no other text:\n"
            '[{"a": 1, "q": 55, "x": 0, "s": 0, "w": 0}, {"a": 2, "q": 12, "x": 1, "s": 0, "w": 0}]\n\n'
            f"Articles:\n{articles_text}"
        )
        try:
            response = client.messages.create(
                model=api_usage.HAIKU_MODEL,
                extra_body=api_usage.HAIKU_EXTRA_BODY,
                max_tokens=1600,
                system=system_blocks,
                messages=[{"role": "user", "content": prompt}]
            )
            api_usage.record_claude_usage(response.usage, stage='gate')
            response_text = api_usage.response_text(response).strip()
            _start, _end = response_text.find('['), response_text.rfind(']') + 1
            if _start != -1 and _end > _start:
                response_text = response_text[_start:_end]
            for item in json.loads(response_text):
                idx = int(item['a']) - 1
                if not (0 <= idx < len(batch)):
                    continue
                article = batch[idx]
                entry = cache.get(article.url_hash)
                if not isinstance(entry, dict):
                    entry = {}
                    cache[article.url_hash] = entry
                if article.url_hash not in score_exempt:
                    article.q_gate = min(100, max(0, int(item['q'])))
                    entry['q_gate'] = article.q_gate
                    scored += 1
                if article.source not in EDITORIAL_EXEMPT_SOURCES:
                    article.gate_reject = bool(int(item.get('x', 0)))
                    entry['gate_reject'] = article.gate_reject
                    entry['gate_rubric'] = GATE_RUBRIC_ID
                    rejected += int(article.gate_reject)
                    article.gate_show_reject = bool(int(item.get('s', 0)))
                    entry['gate_show_reject'] = article.gate_show_reject
                    show_only += int(article.gate_show_reject and not article.gate_reject)
                    article.gate_world = bool(int(item.get('w', 0)))
                    entry['gate_world'] = article.gate_world
                    world += int(article.gate_world)
                entry.setdefault('timestamp', timestamp)
        except Exception as e:
            print(f"  ⚠️ Quality gate batch failed (fail-open): {e}")

    _scored_cache.save(cache)
    if scored:
        gated_scores = sorted(a.q_gate for a in to_score if a.q_gate is not None)
        _n = len(gated_scores)
        print(f"   Gate scored {scored} articles: "
              f"p25={gated_scores[_n // 4]} p50={gated_scores[_n // 2]} p75={gated_scores[3 * _n // 4]}")
    print(f"   Gate flagged {rejected} article(s) as unwanted subjects, "
          f"{show_only} more as show-only, {world} as major world events")


# Share of the news deep-scoring queue reserved for interest rank rather than
# newsworthiness. Mirrors THEME_RESERVE_SHARE in generate_podcast_feed(), and
# exists for the same reason: one ranked list cannot answer two questions.
NEWS_INTEREST_RESERVE_SHARE = 0.4

# The day's wildcard (docs/MANIFESTO.md, "leave room to be surprised"): one article
# on top of the slots, the most newsworthy one the interest profile would not pick.
# 55 was p90 of q_gate in the scored cache on 2026-10-27; under 40 relevance is an
# interest miss in the deep-score prompt's own bands.
WILDCARD_MIN_Q_GATE = 55
WILDCARD_MAX_RELEVANCE = 40
# The reader kept the slot but not its misses (2026-11-19): 12 of 18 November
# wildcards were rated bad, 4 for US politics and 3 for bad news. Outlets come from
# config/filters.json; a title term is a whole word or phrase.
WILDCARD_EXCLUDED_SOURCES = frozenset(s.lower() for s in FILTERS.get('wildcard_excluded_sources', []))
_WILDCARD_BAD_NEWS = [t.lower() for t in FILTERS.get('wildcard_bad_news_terms', [])]
WILDCARD_BAD_NEWS_RE = (re.compile(r'\b(?:' + '|'.join(map(re.escape, _WILDCARD_BAD_NEWS)) + r')\b', re.I)
                        if _WILDCARD_BAD_NEWS else None)


def _wildcard_screened(article) -> Optional[str]:
    """Why an article can't be the day's wildcard, or None when it can.

    A surprise the reader would want, so: nothing the gate flagged under any of the
    reader's lines, `[show]` ones included (US politics and elections, warfare,
    non-local bad news), which the news feed otherwise lets through; nothing from an
    outlet the reader mostly rates as US politics; no title on a death or atrocity.
    """
    if _show_verdict(article):
        return 'reader line'
    if (getattr(article, 'source', '') or '').lower() in WILDCARD_EXCLUDED_SOURCES:
        return 'excluded outlet'
    if WILDCARD_BAD_NEWS_RE and WILDCARD_BAD_NEWS_RE.search(getattr(article, 'title', '') or ''):
        return 'bad news'
    return None


def _interleave_reserved(primary: List[Article], reserved: List[Article],
                         reserve_share: float) -> List[Article]:
    """Merge two orderings of the same articles, giving `reserved` a share of slots.

    The share holds at every prefix length, not just overall, because the consumer
    truncates this list — a reserve honoured only in the tail would be a reserve of
    nothing. An article near the top of both lists is simply reached sooner.
    """
    if not reserved or reserve_share <= 0:
        return list(primary)

    out: List[Article] = []
    seen: set = set()
    pi = ri = 0
    taken_reserved = 0
    total = len(primary)

    def _advance(lst: List[Article], i: int) -> int:
        while i < len(lst) and lst[i].url_hash in seen:
            i += 1
        return i

    while len(out) < total:
        pick = None
        if taken_reserved < reserve_share * (len(out) + 1):
            ri = _advance(reserved, ri)
            if ri < len(reserved):
                pick = ('reserved', reserved[ri])
        if pick is None:
            pi = _advance(primary, pi)
            if pi < len(primary):
                pick = ('primary', primary[pi])
            else:
                ri = _advance(reserved, ri)
                if ri >= len(reserved):
                    break
                pick = ('reserved', reserved[ri])
        kind, article = pick
        out.append(article)
        seen.add(article.url_hash)
        if kind == 'reserved':
            taken_reserved += 1
    return out


def score_articles_gated(articles: List[Article], api_key: str) -> List[Article]:
    """Gated scoring: absolute quality gate → interest ranking → targeted deep scoring.

    Replaces the hybrid mode's rank-percentile eligibility (bottom 70% of every
    batch hard-capped below the quality floor regardless of content) with an
    absolute gate, then spends Claude Q/R/L scoring only on the display-bound
    slice chosen by interest rank. Articles that fail the gate keep q_gate as
    their score — low enough to miss news floors, but visible to the podcast
    pool, which applies its own (lower) quality floor.
    """
    if not articles:
        return []

    gate_cfg = LIMITS.get('quality_gate', {})
    gate_floor = gate_cfg.get('gate_floor', 25)

    print(f"\n🔀 Gated scoring: {len(articles)} articles (gate_floor={gate_floor})")
    score_quality_gate(articles, api_key)

    survivors: List[Article] = []
    failures: List[Article] = []
    for a in articles:
        q = a.q_gate
        if q is None or q >= gate_floor or a.category == 'local':
            survivors.append(a)
        else:
            failures.append(a)

    for a in failures:
        a.score = int(a.q_gate or 0)
        a.gate_scored = True

    # Resolve each survivor's provisional category once, up front, so both the
    # ordering pass below and the slice-cap pass can share it.
    provisional_cat = {
        a.url_hash: (a.category or categorize_article(a.title, a.description) or 'news')
        for a in survivors
    }

    # Interest ranking orders survivors for deep scoring; it never gates. `news`
    # is a broad, non-personalized survey category, so its deep-scoring priority
    # is q_gate (interest-independent newsworthiness) instead — otherwise the
    # limited deep-scoring budget for `news` would keep going to whichever
    # articles happen to match personal interests rather than the biggest
    # stories. Every other category keeps interest-rank ordering.
    if cohere_integration.is_enabled():
        order = cohere_integration.rank_with_rerank(
            survivors, config_loader.load_news_interests())
        rank_of = {h: i for i, h in enumerate(order)} if order else {}
    else:
        rank_of = {}

    news_survivors = [a for a in survivors if provisional_cat[a.url_hash] == 'news']
    other_survivors = [a for a in survivors if provisional_cat[a.url_hash] != 'news']

    # This queue decides which articles ever get a real relevance score — anything
    # below the slice cap keeps q_gate as its score for good. News gets 2x25 slots
    # against ~600 survivors, so ordering it purely by q_gate meant ~550 news
    # articles a night never had relevance computed at all. Measured against the
    # review corpus that is the wrong signal to ration on: within news, q_gate
    # separates kept-from-discarded at AUC 0.42 (worse than chance) while relevance
    # manages 0.76.
    #
    # Ordering purely by interest rank is the opposite failure and the reason the
    # q_gate sort was written: news is a broad survey category, and a personalized
    # queue would drop the biggest stories of the day out of deep scoring entirely.
    # So the slots are split rather than reassigned — most of the queue stays
    # newsworthiness-first, a reserved share goes to interest rank.
    news_by_gate = sorted(news_survivors, key=lambda a: a.q_gate or 0, reverse=True)
    if rank_of:
        news_by_interest = sorted(
            news_survivors, key=lambda a: rank_of.get(a.url_hash, len(news_survivors)))
        news_survivors = _interleave_reserved(
            news_by_gate, news_by_interest, NEWS_INTEREST_RESERVE_SHARE)
    else:
        news_survivors = news_by_gate

    if rank_of:
        other_survivors.sort(key=lambda a: rank_of.get(a.url_hash, len(other_survivors)))
    else:
        other_survivors.sort(key=lambda a: a.q_gate or 0, reverse=True)
    survivors = other_survivors + news_survivors

    # Display-bound slice: per provisional category, up to `deep_slice_multiplier`
    # x the category's max feed slots get full Q/R/L dimensional scoring.
    # Everything else keeps its absolute gate score. The multiplier was 2 while
    # deep scoring ran on Haiku 4.5; Haiku 5.5 costs a tenth as much, so it went
    # to 6 (2026-10-08). Cohere and Haiku split the work: Cohere's rank still
    # decides who is in the slice when a category has more survivors than slots,
    # and Haiku judges everything that gets in.
    default_cfg = FEED_SLOTS.get('default', {'min_slots': 1, 'max_slots': 5})
    multiplier = gate_cfg.get('deep_slice_multiplier', 2)
    deep: List[Article] = []
    slice_counts: Dict[str, int] = defaultdict(int)
    for a in survivors:
        cat = provisional_cat[a.url_hash]
        cap = multiplier * FEED_SLOTS.get(cat, default_cfg).get('max_slots', default_cfg.get('max_slots', 5))
        if slice_counts[cat] < cap:
            deep.append(a)
            slice_counts[cat] += 1

    print(f"  🎯 Deep scoring {len(deep)}/{len(survivors)} gate survivors "
          f"({len(failures)} below gate floor)")
    if deep:
        try:
            score_articles_with_claude_pure(deep, api_key)
        except Exception as e:
            print(f"  ⚠️ Deep scoring failed, keeping gate scores: {e}")

    # A failed deep-scoring batch leaves synthetic 50/50 dims — prefer the
    # real absolute gate score over that placeholder.
    for a in deep:
        if getattr(a, 'score_fallback', False) and a.q_gate is not None:
            a.quality = 0
            a.relevance = 0

    # Anything without real dimensions carries its absolute gate score.
    for a in survivors:
        if a.quality <= 0 and a.relevance <= 0:
            a.score = int(a.q_gate if a.q_gate is not None else a.score or 0)
            a.gate_scored = True

    # Keyword-only category fallback for articles Claude never saw (no API cost).
    for a in articles:
        if not a.category:
            a.category = categorize_article(a.title, a.description) or 'news'

    print(f"  ✅ Gated scoring complete")
    return articles


# ════════════════════════════════════════════════════════════════════════════════

def score_articles_with_claude_pure(articles: List[Article], api_key: str) -> List[Article]:
    """Pure Claude scoring with dimensional analysis (Quality/Relevance/Local).
    
    This is the original dimensional scoring logic, now used as the deep-scoring
    step for top articles in hybrid mode.
    """
    if not articles:
        return []

    cache = _scored_cache.load()

    # The relevance dimension is defined by the personal news interest profile;
    # quality and local have their own interest-independent rubrics below.
    try:
        interests = config_loader.load_news_interests().strip()
    except Exception:
        print("⚠️ news interest profile not found, using basic scoring")
        interests = "Technology, science, climate, local news"

    client = anthropic.Anthropic(api_key=api_key)

    # Load user feedback examples when available (written weekly by feedback_trainer.py).
    feedback_section = ''
    feedback_examples_file = config_loader.private_path('config/feedback_examples.txt')
    if feedback_examples_file.exists():
        try:
            feedback_text = feedback_examples_file.read_text(encoding='utf-8').strip()
            if feedback_text:
                feedback_section = (
                    f"\n\n--- USER FEEDBACK SIGNAL (recent explicit ratings) ---\n"
                    f"The user has reviewed articles and given explicit Good/Bad ratings. "
                    f"Use these signals to calibrate your relevance scores:\n{feedback_text}"
                )
        except Exception:
            pass

    # Build the cached system prompt once — includes the large interests text and
    # full category guide so they are only billed on cache miss, not on every batch.
    #
    # The category guide (with include/exclude signals from CATEGORY_RULES) replaces
    # the bare category-keys list. It adds ~570 tokens of genuinely useful context.
    # (It also once pushed the prefix past Haiku 4.5's 4096-token caching minimum;
    # Haiku 5.5's minimum is 512, so caching no longer depends on it.)
    category_lines = []
    for key, cat_data in CATEGORIES.items():
        if cat_data.get('source_routed'):
            continue  # filled by source type, never chosen by the model
        rules = CATEGORY_RULES.get(key, {})
        desc = rules.get('description', cat_data.get('description', ''))
        line = f"  {key}: {desc}"
        includes = rules.get('include', [])
        excludes = rules.get('exclude', [])
        if includes:
            line += f"\n    Signals that suggest this category: {', '.join(k.rstrip('*') for k in includes)}"
        if excludes:
            line += f"\n    Do NOT use this category for: {', '.join(excludes)}"
        if cat_data.get('always_priority'):
            line += "\n    Note: Local content always scores 80+ regardless of topic."
        category_lines.append(line)
    category_guide = '\n'.join(category_lines)

    cached_system_prompt = (
        f"You are a news curator. Respond only with valid JSON arrays.\n\n"
        f"Rate each article on THREE dimensions (0-100 each):\n"
        f"- quality: Journalistic depth, sourcing, original reporting. High (70+): investigation, expert sourcing, original data. Low (0-30): wire reprint, press release, pure hype, advice column.\n"
        f"- relevance: Match to these interest priorities:\n{interests}\n"
        f"- local: Cariboo/BC Interior specificity. 80-100: Williams Lake/Cariboo focus. 40-79: BC regional. 0-39: no local angle.\n\n"
        f"Also assign content_type (pick one):\n"
        f"- analysis: Substantive explanation, deep dive, investigation\n"
        f"- breaking: Immediate event coverage, developing story\n"
        f"- opinion: Op-ed, commentary, editorial\n"
        f"- feature: Long-form profile, narrative journalism\n"
        f"- recap: Game/event summary, roundup, 'what happened' piece\n"
        f"- fluff: Celebrity gossip, tabloid, advice column, deals/promotions, pure sports score coverage, 'AI is transforming X' hype with no substance\n"
        f"- sponsored: Press release, sponsored content, promotional\n"
        f"- wire: Wire-service reprint (AP, Reuters, CP) with no local addition\n\n"
        f"CATEGORY DEFINITIONS AND ASSIGNMENT RULES:\n"
        f"Assign each article to exactly ONE category using the descriptions, signals, and exclusions below:\n\n"
        f"{category_guide}\n\n"
        f"CATEGORY PRIORITY (when an article qualifies for multiple categories, use this order):\n"
        f"1. local     — ANY Williams Lake, Cariboo, Quesnel, CRD, or Cariboo-Chilcotin community content (other BC towns are news)\n"
        f"2. homelab   — self-hosting, 3D printing, home automation, home servers, woodworking and shop craft, hands-on home repair\n"
        f"3. homestead — small/hobby farming, market gardens, small livestock, food preservation, woodlots, rural self-sufficiency (NOT commodity agriculture, NOT homelab electronics)\n"
        f"4. climate   — renewable energy, EVs, climate science, carbon, wildfire ecology\n"
        f"5. wellness  — personal health, nutrition, mental health, fitness, medicine, healthy aging, dementia, eldercare, caregiving\n"
        f"6. science   — peer-reviewed research, discoveries, academic findings\n"
        f"7. scifi     — science fiction, speculative fiction, worldbuilding\n"
        f"8. design    — architecture, building science, mass timber, small dwellings, heritage reuse, period-home restoration, placemaking, industrial design (NOT software/system architecture, NOT housing markets)\n"
        f"9. outdoors  — hiking, backcountry, camping, paddling, cycling, fishing and hunting, park and trip reporting (NOT wildfire emergencies or conservation policy — those are climate/local — and NOT racing or gear roundups)\n"
        f"10. ai-tech  — AI/ML systems, platform engineering, infrastructure\n"
        f"11. news     — default catch-all for anything not clearly matching 1–10\n\n"
        f"Also provide a 'story_group': a 3-5 word label for the SPECIFIC event or product covered "
        f"(e.g. 'Apple AirTag 2 launch', 'Williams Lake council vote', 'OpenAI GPT-5 release'). "
        f"Use null for standalone analysis, opinion, or evergreen pieces with no discrete news event. "
        f"Articles covering the SAME event MUST use IDENTICAL story_group strings."
        f"{feedback_section}"
    )

    scored_articles = []
    uncached = []

    for article in articles:
        if article.url_hash in cache:
            entry = cache[article.url_hash]
            if 'quality' in entry:
                # New dimensional format
                article.quality = entry['quality']
                article.relevance = entry['relevance']
                article.local = entry.get('local', 0)
                article.content_type = entry.get('content_type')
                # Extract score: could be tuple (int, str), get first element
                score_tuple = entry['score']
                score_val = score_tuple[0] if isinstance(score_tuple, tuple) else score_tuple
                article.score = int(score_val) if score_val else 0
                article.category = entry['category']
                article.story_group = entry.get('story_group')
                if entry.get('q_gate') is not None:
                    article.q_gate = int(entry['q_gate'])
                scored_articles.append(article)
            else:
                # Old single-score format — force re-score to get dimensions
                uncached.append(article)
        else:
            uncached.append(article)

    if uncached:
        print(f"\n🤖 Scoring {len(uncached)} new articles with Claude...")
        print(f"   (using cache for {len(scored_articles)} articles)")

        batch_size = LIMITS.get('claude_scoring_batch_size', 15)
        for i in range(0, len(uncached), batch_size):
            batch = uncached[i:i + batch_size]

            articles_text = "\n\n".join([
                f"Article {j+1}:\nTitle: {article.title}\nSource: {article.source}\nDescription: {article.description[:300]}"
                for j, article in enumerate(batch)
            ])

            prompt = f"""Rate each article on quality, relevance, and local dimensions; assign content_type, category, and story_group.

Respond with ONLY a JSON array (no other text):
[
  {{"article": 1, "quality": 72, "relevance": 85, "local": 40, "content_type": "analysis", "category": "ai-tech", "story_group": "Apple AirTag 2 launch"}},
  {{"article": 2, "quality": 45, "relevance": 30, "local": 0, "content_type": "wire", "category": "news", "story_group": null}}
]

Articles to evaluate:
{articles_text}"""

            try:
                response = client.messages.create(
                    model=api_usage.HAIKU_MODEL,
                    extra_body=api_usage.HAIKU_EXTRA_BODY,
                    max_tokens=2000,
                    system=[
                        {
                            "type": "text",
                            "text": cached_system_prompt,
                            "cache_control": {"type": "ephemeral", "ttl": "1h"}
                        }
                    ],
                    messages=[{"role": "user", "content": prompt}]
                )

                api_usage.record_claude_usage(response.usage, stage='deep_score')

                # Log cache token usage to verify prompt caching is working
                usage = response.usage
                cache_write = getattr(usage, 'cache_creation_input_tokens', 0) or 0
                cache_read = getattr(usage, 'cache_read_input_tokens', 0) or 0
                if cache_write or cache_read:
                    print(f"   💾 Cache: {cache_write} written, {cache_read} read, {usage.input_tokens} uncached")

                response_text = api_usage.response_text(response).strip()
                # Strip markdown code fences if model wraps the JSON
                if response_text.startswith('```'):
                    lines = response_text.splitlines()
                    inner = lines[1:]
                    if inner and inner[-1].strip() == '```':
                        inner = inner[:-1]
                    response_text = '\n'.join(inner).strip()
                # Extract just the JSON array to ignore any trailing text
                _start, _end = response_text.find('['), response_text.rfind(']') + 1
                if _start != -1 and _end > _start:
                    response_text = response_text[_start:_end]

                scores = json.loads(response_text)

                timestamp = datetime.now(timezone.utc).timestamp()
                _gen_weights = SCORING_WEIGHTS.get('general', {})
                _w_q = _gen_weights.get('w_quality', 0.25)
                _w_r = _gen_weights.get('w_relevance', 0.55)
                _w_l = _gen_weights.get('w_local', 0.20)

                for score_data in scores:
                    idx = score_data['article'] - 1
                    if 0 <= idx < len(batch):
                        article = batch[idx]
                        article.quality = int(score_data.get('quality', 50))
                        article.relevance = int(score_data.get('relevance', 50))
                        article.local = int(score_data.get('local', 0))
                        article.content_type = score_data.get('content_type') or None
                        article.category = score_data.get('category', 'news')
                        if article.category not in CATEGORIES:
                            article.category = categorize_article(article.title, article.description) or 'news'
                        article.story_group = score_data.get('story_group') or None
                        # Composite score from dimensional weights
                        article.score = min(100, max(0, round(
                            _w_q * article.quality + _w_r * article.relevance + _w_l * article.local
                        )))

                        # Merge, never replace: the gate wrote gate_reject, gate_rubric and
                        # gate_world into this entry, and replacing it made the next run
                        # re-ask the gate for a second verdict on ~200 articles a night.
                        cache.setdefault(article.url_hash, {}).update({
                            'score': article.score,
                            'quality': article.quality,
                            'relevance': article.relevance,
                            'local': article.local,
                            'content_type': article.content_type,
                            'category': article.category,
                            'story_group': article.story_group,
                            'q_gate': getattr(article, 'q_gate', None),
                            'timestamp': timestamp
                        })

                        scored_articles.append(article)
                
            except json.JSONDecodeError as e:
                print(f"  ⚠️ JSON parsing error: {e}")
                print(f"     Response was: {response_text[:300]!r}")
                for article in batch:
                    article.quality = 50
                    article.relevance = 50
                    article.local = 0
                    article.score = 50
                    article.score_fallback = True  # synthetic neutral dims, not a real judgement
                    article.category = categorize_article(article.title, article.description) or 'news'
                    scored_articles.append(article)

            except Exception as e:
                print(f"  ⚠️ API error: {e}")
                for article in batch:
                    article.quality = 50
                    article.relevance = 50
                    article.local = 0
                    article.score = 50
                    article.score_fallback = True  # synthetic neutral dims, not a real judgement
                    article.category = categorize_article(article.title, article.description) or 'news'
                    scored_articles.append(article)
    
    _scored_cache.save(cache)
    return scored_articles


def scrub_feed_with_haiku(articles: List[Article], api_key: str) -> Tuple[List[Article], Dict]:
    """Apply the topical reject verdicts the quality gate already produced, plus
    the Cohere interest pre-filter.

    This used to make its own Haiku pass over every article above
    `haiku_scrub_floor` — a second call asking the same question the gate had
    already been asked, after dimensional scoring had been paid for. Of the
    scrub rejects in the review corpus, 35% had been fully deep-scored first.
    `score_quality_gate` now returns the verdict alongside the score, so this
    stage is a partition rather than a call. The name and the
    `(kept, scrub_stats)` contract are unchanged because the calibration agent
    reads `scrub_stats` and the review feed reads the rejects.

    `api_key` is retained for signature compatibility and is unused.
    """
    if not articles:
        return [], {'cohere_removed_by_category': {}, 'haiku_removed_by_category': {}}

    local_signals = [s.lower() for s in FILTERS.get('local_signals', [])]

    # Editorial-exempt sources skip both passes below (see EDITORIAL_EXEMPT_SOURCES).
    exempt: List[Article] = []
    if EDITORIAL_EXEMPT_SOURCES:
        reviewable: List[Article] = []
        for article in articles:
            (exempt if article.source in EDITORIAL_EXEMPT_SOURCES
             else reviewable).append(article)
        if exempt:
            articles = reviewable
            print(f"🛡️  Scrub exempt: {len(exempt)} article(s) from "
                  f"{sorted({a.source for a in exempt})}")

    # Cohere pre-filter: auto-remove high-confidence junk.
    # Very conservative threshold avoids false positives.
    # Local articles are never auto-removed regardless of score.
    auto_removed_count = 0
    cohere_removed_by_category: Dict[str, int] = defaultdict(int)
    if cohere_integration.is_enabled():
        try:
            interests_text = config_loader.load_news_interests().strip()
        except Exception:
            interests_text = ''

        # Reuse scored_articles_cache (keyed by url_hash, same TTL as scoring)
        # so an article that keeps reappearing across runs without being
        # "shown" doesn't get re-sent to Cohere Rerank every time.
        scored_cache = _scored_cache.load()
        interest_scores: Dict[str, float] = {}
        uncached: List[Article] = []
        for article in articles:
            entry = scored_cache.get(article.url_hash)
            if entry and 'scrub_interest_score' in entry:
                interest_scores[article.url_hash] = entry['scrub_interest_score']
            else:
                uncached.append(article)

        if uncached:
            new_scores = cohere_integration.score_scrub_interest(uncached, interests_text)
            if new_scores:
                for article in uncached:
                    score = new_scores.get(article.url_hash)
                    if score is None:
                        continue
                    interest_scores[article.url_hash] = score
                    scored_cache.setdefault(article.url_hash, {})['scrub_interest_score'] = score
                _scored_cache.save(scored_cache)

        articles, auto_removed = cohere_integration.apply_scrub_threshold(
            articles, interest_scores, local_signals=local_signals,
            threshold=LIMITS.get('cohere_prefilter_threshold', 2.5)
        )
        auto_removed_count = len(auto_removed)
        for a in auto_removed:
            cohere_removed_by_category[a.category or 'news'] += 1

    # Apply the gate's verdicts. gate_reject is None for anything the gate never
    # judged (API failure, editorial exemption, or a pre-merge cache entry that
    # carries q_gate but no verdict) — those are kept, matching the old
    # "scrub batch failed, keeping all" behavior.
    kept: List[Article] = []
    total_removed = auto_removed_count
    haiku_removed_by_category: Dict[str, int] = defaultdict(int)
    unjudged = 0
    show_only_kept = 0
    for article in articles:
        if article.gate_reject is None:
            unjudged += 1
        if _feed_rejects(article):
            print(f"  ✂️  Scrubbed{'' if article.gate_reject else ' (show-only)'}: {article.title[:90]}")
            total_removed += 1
            haiku_removed_by_category[article.category or 'news'] += 1
        else:
            show_only_kept += bool(getattr(article, 'gate_show_reject', None))
            kept.append(article)

    kept.extend(exempt)

    if unjudged:
        print(f"  ℹ️  {unjudged} article(s) carried no gate verdict (kept)")
    if show_only_kept:
        print(f"  📰 {show_only_kept} show-only article(s) kept for "
              f"{', '.join(sorted(SHOW_ONLY_OPEN_CATEGORIES))} (still off the podcast)")
    if total_removed:
        print(f"✂️  Final scrub removed {total_removed} article(s) from {len(articles)} quality articles")
    else:
        print(f"✂️  Final scrub: feed is clean ({len(articles)} articles passed)")

    scrub_stats = {
        'cohere_removed_by_category': dict(cohere_removed_by_category),
        'haiku_removed_by_category': dict(haiku_removed_by_category),
        'unjudged': unjudged,
        'show_only_kept': show_only_kept,
    }
    return kept, scrub_stats


def apply_prescore_filter(articles: List[Article]) -> List[Article]:
    """Cheap keyword + per-source cap gate for high-volume aggregator sources
    before they reach Claude/Cohere scoring.

    Configured via source_preferences.json: prescore_keyword_filter.sources
    lists source names subject to the gate. Articles from those sources are
    dropped unless they contain at least one CATEGORY_RULES interest keyword,
    and survivors are capped at max_candidates_per_source (most keyword hits
    win ties).
    """
    config = SOURCE_PREFS.get('prescore_keyword_filter', {})
    gated_sources = set(config.get('sources', []))
    if not gated_sources:
        return articles

    max_candidates = config.get('max_candidates_per_source', 15)

    local_signals_lower = [s.lower() for s in FILTERS.get('local_signals', [])]

    kept = []
    candidates_by_source = defaultdict(list)
    dropped = 0
    for article in articles:
        listing = getattr(article, 'listing_source', article.source)
        if listing not in gated_sources:
            kept.append(article)
            continue
        text = f"{article.title} {article.description}".lower()
        is_local = any(sig in text for sig in local_signals_lower)
        hits = sum(1 for kw in PRESCORE_KEYWORDS if _keyword_pattern(kw).search(text))
        # Local articles pass through even with zero keyword hits — the pipeline's
        # local-preservation rules must have a chance to run. Non-local zero-hit
        # articles are dropped as off-topic for this feed's interests.
        if hits == 0 and not is_local:
            dropped += 1
            continue
        article._prescore_hits = hits
        article._prescore_is_local = is_local
        candidates_by_source[listing].append(article)

    for source, candidates in candidates_by_source.items():
        # Sort local articles first, then by keyword-hit density, so local content
        # is never bumped off the per-source cap by higher-hit non-local articles.
        candidates.sort(key=lambda a: (a._prescore_is_local, a._prescore_hits), reverse=True)
        kept.extend(candidates[:max_candidates])
        dropped += max(0, len(candidates) - max_candidates)

    if dropped:
        print(f"🔎 Prescore keyword filter ({', '.join(sorted(gated_sources))}): dropped {dropped} articles")

    return kept




def apply_feed_slot_allocation(articles: List[Article]) -> List[Article]:
    """Phase 8: fill each category's slots by rank, using the score floor as a
    ceiling-guard rather than as the gate.

    The floor used to run first and decide the feed: everything at/above
    `min_score_for_category` shipped, everything below was cut, and a rescue pass
    patched the categories that came out empty. That makes feed size a function of
    where the day's scores happened to land — the funnel swung between 50 and 101
    articles a run on a scale whose top band (>=80) held 4% of the pool. It also
    meant a floor could not be tightened without starving a niche category, and
    could not be loosened without flooding `news`.

    Ranking inverts that. Every category is filled best-first:

    - **Pass 1 fills `min_slots` regardless of the floor.** A category that had a
      thin day still ships its best available articles, which is what the old
      `min_per_category` rescue did — folded in here so there is one mechanism
      rather than a filter and its apology.
    - **Pass 2 fills up to `max_slots`, floor-respecting.** Past the guaranteed
      minimum the floor is a real quality bar again, so a heavy news day cannot
      spend a category's capacity on articles nobody would want.

    The floor therefore still bounds *quality*; it no longer determines *volume*.

    A category with `world_slots` first reserves that many places, on top of
    `max_slots`, for articles the gate flagged as major world events (`gate_world`),
    ranked by `q_gate`. The composite cannot pick these: its relevance dimension is
    the personal interest profile, which scores a war's turning point 8-30.
    """
    if not FEED_SLOTS:
        return articles

    default_cfg = FEED_SLOTS.get('default', {'min_slots': 1, 'max_slots': 5})
    gate_floor = LIMITS.get('quality_gate', {}).get('gate_floor', 25)

    # Editorial-exempt sources (the episode review) ride on top of the slots: the
    # composite measures news value, and the review hovered either side of the
    # local floor, so a busy local day ranked it out and that day's never shipped.
    result: List[Article] = [a for a in articles if a.source in EDITORIAL_EXEMPT_SOURCES]
    editorial_ids = {id(a) for a in result}

    # Pass 0: the world lane, filled before the composite gets a say.
    world_counts: Dict[str, int] = defaultdict(int)
    for a in sorted(articles, key=lambda x: getattr(x, 'q_gate', None) or 0, reverse=True):
        if id(a) in editorial_ids:
            continue
        cat = reader_category(a)
        world_slots = FEED_SLOTS.get(cat, default_cfg).get('world_slots', 0)
        if (not getattr(a, 'gate_world', None)
                or (getattr(a, 'q_gate', None) or 0) < gate_floor
                or world_counts[cat] >= world_slots):
            continue
        a.world_lane = True
        result.append(a)
        world_counts[cat] += 1
    lane_ids = {id(a) for a in result}

    # Group by category, best composite score first within each group
    by_cat: Dict[str, List[Article]] = defaultdict(list)
    for a in sorted(articles, key=lambda x: x.score, reverse=True):
        if id(a) not in lane_ids:
            by_cat[reader_category(a)].append(a)

    cat_counts: Dict[str, int] = defaultdict(int)
    below_floor_admitted = 0

    # Pass 1: guarantee min_slots for every category that has articles, floor or not.
    for cat, arts in by_cat.items():
        cfg = FEED_SLOTS.get(cat, default_cfg)
        min_s = cfg.get('min_slots', default_cfg.get('min_slots', 1))
        floor = min_score_for_category(cat)
        for a in arts[:min_s]:
            result.append(a)
            cat_counts[cat] += 1
            if a.score < floor:
                below_floor_admitted += 1

    included_ids = {id(a) for a in result}

    # Pass 2: fill remaining capacity by composite score up to max_slots. Only
    # articles clearing their category floor are eligible here — the guarantee is
    # spent, so quality governs the rest.
    remaining = [a for a in sorted(articles, key=lambda x: x.score, reverse=True)
                 if id(a) not in included_ids]
    for a in remaining:
        cat = reader_category(a)
        cfg = FEED_SLOTS.get(cat, default_cfg)
        max_s = cfg.get('max_slots', default_cfg.get('max_slots', 5))
        if cat_counts[cat] >= max_s:
            continue
        if a.score < min_score_for_category(cat):
            continue
        result.append(a)
        cat_counts[cat] += 1

    # Pass 3: the wildcard. A gate-only article has no relevance score: Cohere ranked
    # it out of the interest reserve, which is the miss this slot is for.
    included_ids = {id(a) for a in result}
    wildcard = next((a for a in sorted(articles, key=lambda x: getattr(x, 'q_gate', None) or 0,
                                       reverse=True)
                     if id(a) not in included_ids
                     and not _feed_rejects(a)
                     and not _wildcard_screened(a)
                     and (getattr(a, 'q_gate', None) or 0) >= WILDCARD_MIN_Q_GATE
                     and (getattr(a, 'gate_scored', False)
                          or getattr(a, 'relevance', 0) < WILDCARD_MAX_RELEVANCE)), None)
    if wildcard:
        wildcard.wildcard = True
        result.append(wildcard)

    slot_summary = ', '.join(f"{cat}:{n}" for cat, n in sorted(cat_counts.items()))
    print(f"📊 Feed slot allocation: {len(articles)} → {len(result)} articles [{slot_summary}]")
    if editorial_ids:
        print(f"   🗞️  {len(editorial_ids)} editorial-exempt article(s) on top of max_slots")
    if world_counts:
        world_summary = ', '.join(f"{cat}:{n}" for cat, n in sorted(world_counts.items()))
        print(f"   🌍 World lane: {world_summary} on top of max_slots")
    if wildcard:
        print(f"   🎲 Wildcard ({wildcard.category or 'news'}, q_gate {wildcard.q_gate}): "
              f"{getattr(wildcard, 'title', '')[:60]}")
    if below_floor_admitted:
        print(f"   🌱 {below_floor_admitted} below-floor article(s) admitted to hold min_slots")
    return result


def compute_composite_score(article: 'Article', weights: dict = None) -> int:
    """Compute composite score from Q, R, L dimensions using configured weights."""
    if weights is None:
        weights = SCORING_WEIGHTS.get(article.category, SCORING_WEIGHTS.get('general', {}))
    w_q = weights.get('w_quality', 0.25)
    w_r = weights.get('w_relevance', 0.55)
    w_l = weights.get('w_local', 0.20)
    return min(100, max(0, round(w_q * article.quality + w_r * article.relevance + w_l * article.local)))


_LOCAL_SCRAPE_SOURCES = frozenset(paper['source'] for paper in LOCAL_SCRAPES)
# The deep-score prompt's own band for "Williams Lake/Cariboo focus".
CARIBOO_FOCUS_MIN_LOCAL = 80


def _has_cariboo_anchor(article: Article, local_signals: List[str]) -> bool:
    """Whether a `local` article is anchored in the Cariboo-Chilcotin.

    `local` is the Cariboo feed (category_rules.json), but the deep-score prompt also
    files "BC Interior" community news under it, so a Canal Flats mayoral profile and
    a Vancouver-based Tyee piece on municipal taxes landed in feed-local on 2026-10-13.
    An anchor is a scraped Cariboo paper, a local score in the prompt's Cariboo-focus
    band, or a `local_signals` place in the title, description or source name.
    """
    if article.source in _LOCAL_SCRAPE_SOURCES or article.local >= CARIBOO_FOCUS_MIN_LOCAL:
        return True
    text = f"{article.title} {article.description or ''} {article.source}".lower()
    return any(signal in text for signal in local_signals)


def apply_dimension_adjustments(articles: List[Article]) -> List[Article]:
    """Apply dimension-level score adjustments and recompute composite scores.

    Replaces enforce_local_priority (L += local_keyword_bonus) and
    apply_source_preferences (Q += source quality adjustment).
    Articles lacking dimensional scores (quality=relevance=0) fall back to
    direct composite adjustment for backward-compatibility with the Cohere path.
    """
    local_signals = [s.lower() for s in FILTERS.get('local_signals', [])]
    local_bonus = SCORING_MODIFIERS.get('local_keyword_bonus', 25)
    wire_penalty = SCORING_MODIFIERS.get('wire_quality_penalty', -10)
    q_adjustments = SCORING_MODIFIERS.get('source_type_quality_adjustments', {})
    local_thin_day_floor = LIMITS.get('local_thin_day_score_floor', 80)

    source_map = SOURCE_PREFS.get('source_map', {})

    local_boosted = 0
    source_adjusted = 0

    for article in articles:
        # Cohere articles carry synthesized Q/R values (quality=relevance=score) so the
        # calibration histograms stay populated, but the composite must not be recomputed
        # from those synthetic values — keep the Cohere percentile score as-is.
        has_dimensions = (article.quality > 0 or article.relevance > 0) and not getattr(article, 'cohere_scored', False)

        # Local keyword signals → L dimension boost + category override
        title_text = article.title.lower()
        if any(signal in title_text for signal in local_signals):
            if has_dimensions:
                article.local = min(100, article.local + local_bonus)
            else:
                # Thin-day fallback: floor local content so it isn't suppressed
                # when Cohere gives it a low raw percentile score.
                article.score = max(article.score, local_thin_day_floor)
            article.category = 'local'
            local_boosted += 1
        elif article.category == 'local' and not _has_cariboo_anchor(article, local_signals):
            article.category = 'news'

        # Source type → Q dimension (or fallback composite adjustment)
        source_type = source_map.get(article.source)
        if source_type:
            adjustment = q_adjustments.get(source_type, 0)
            if adjustment != 0:
                if has_dimensions:
                    article.quality = max(0, min(100, article.quality + adjustment))
                else:
                    article.score = max(0, min(100, article.score + adjustment))
                source_adjusted += 1

        # Wire content type → Q penalty (applied after source adjustment intentionally:
        # wire content from a preferred outlet is still less valuable than original
        # reporting from that same outlet, so the penalty should dominate the boost).
        if has_dimensions and article.content_type == 'wire':
            article.quality = max(0, min(100, article.quality + wire_penalty))

        # Recompute composite only when dimensional scores are present
        if has_dimensions:
            article.score = compute_composite_score(article)

    if local_boosted:
        print(f"📍 Local dimension boost: {local_boosted} article(s) received L += {local_bonus}")
    if source_adjusted:
        print(f"📰 Source Q adjustments applied to {source_adjusted} article(s)")
    return articles


def filter_by_content_type(articles: List[Article]) -> Tuple[List[Article], Dict]:
    """Phase 3: Absolute content type filter — score-independent.

    - fluff, sponsored: always drop (except high-scoring AI/tech fluff — Haiku scrub
      handles those with score-aware leniency; dropping them here would override that)
    - recap: drop unless article.local >= 50 (local recaps may have community value)
    - wire: kept but flagged; dedup already prefers original reporting over wire
    - None/unknown: pass through (e.g. Cohere-scored articles)
    - EDITORIAL_EXEMPT_SOURCES: pass through regardless of type
    """
    ALWAYS_DROP = {'fluff', 'sponsored'}
    # AI/tech articles above this threshold have already been reviewed leniently by
    # scrub_feed_with_haiku (score >= 40 triggers "only remove clear fluff"). Dropping
    # them here unconditionally would contradict that leniency, so let them pass.
    ai_tech_fluff_threshold = LIMITS.get('ai_tech_fluff_score_threshold', 40)
    AI_TECH_CATEGORIES = {'ai-tech', 'homelab'}
    kept = []
    removed: Dict[str, int] = defaultdict(int)

    exempted = 0
    for article in articles:
        ct = article.content_type
        if not ct:
            kept.append(article)
            continue
        if article.source in EDITORIAL_EXEMPT_SOURCES:
            kept.append(article)
            exempted += 1
            continue
        if ct in ALWAYS_DROP:
            if (ct == 'fluff'
                    and article.category in AI_TECH_CATEGORIES
                    and article.score >= ai_tech_fluff_threshold):
                kept.append(article)
            else:
                removed[ct] += 1
            continue
        if ct == 'recap' and article.local < 50 and article.category != 'local':
            removed['recap_nonlocal'] += 1
            continue
        kept.append(article)

    if exempted:
        print(f"🛡️  Content type exempt: {exempted} article(s) from editorial-exempt sources")
    total = sum(removed.values())
    if total:
        breakdown = ', '.join(f"{v} {k}" for k, v in removed.items())
        print(f"🚫 Content type filter: removed {total} articles ({breakdown})")
    return kept, {'content_type_removed': dict(removed)}


# Niche interests (`source_types.niche`): outlets the reader enjoys now and then but rates
# "Too niche" or "No local hook" when they take a regular Design or AI/Tech slot. Their
# stories keep their category for scoring and the podcast pool, and ship in the Miscellany
# feed instead of their category's.
NICHE_SOURCE_TYPE = 'niche'
MISCELLANY_CATEGORY = 'miscellany'


def is_niche_source(source: str) -> bool:
    """Whether `source` is typed niche in source_preferences.json."""
    return SOURCE_PREFS.get('source_map', {}).get(source) == NICHE_SOURCE_TYPE


def reader_category(article) -> str:
    """The reader feed an article ships in: its category, except that a niche outlet's
    stories go to Miscellany. A local story stays local. An editorial source ships
    in its configured home (EDITORIAL_HOME), whatever the categorizer said."""
    home = EDITORIAL_HOME.get(getattr(article, 'source', ''))
    if home in CATEGORIES:
        return home
    category = getattr(article, 'category', None) or 'news'
    if (category != 'local' and MISCELLANY_CATEGORY in CATEGORIES
            and is_niche_source(getattr(article, 'source', ''))):
        return MISCELLANY_CATEGORY
    return category


def apply_diversity_limits(articles: List[Article], category: str) -> List[Article]:
    """Limit articles per source to ensure diversity, respecting source type preferences"""
    if category == 'local':
        default_max = LIMITS['max_per_local']
    else:
        default_max = LIMITS['max_per_source']

    source_map = SOURCE_PREFS.get('source_map', {})
    source_types = SOURCE_PREFS.get('source_types', {})

    source_counts = defaultdict(int)
    diverse_articles = []

    sorted_articles = sorted(articles, key=lambda a: a.score, reverse=True)

    for article in sorted_articles:
        # Determine per-source limit: use source type override if available
        source_type = source_map.get(article.source)
        if source_type and source_type in source_types:
            max_for_source = source_types[source_type].get('max_per_source', default_max)
        else:
            max_for_source = default_max

        if source_counts[article.source] < max_for_source:
            diverse_articles.append(article)
            source_counts[article.source] += 1

    print(f"📊 Diversity filter ({category}): {len(articles)} → {len(diverse_articles)} articles")
    return diverse_articles


_CT_EMOJI = {
    "analysis":  "🔍",
    "breaking":  "🚨",
    "opinion":   "💬",
    "feature":   "📖",
    "recap":     "📋",
    "fluff":     "🍭",
    "sponsored": "💰",
    "wire":      "📡",
}

_DAY_ABBREV = {
    "monday": "Mon", "tuesday": "Tue", "wednesday": "Wed",
    "thursday": "Thu", "friday": "Fri", "saturday": "Sat", "sunday": "Sun",
}

_DAY_EMOJI = {
    "monday":    "🎨",  # Arts & Culture
    "tuesday":   "🌾",  # Working Lands
    "wednesday": "🔧",  # Repair & Tech
    "thursday":  "🪶",  # Indigenous Lands
    "friday":    "🌲",  # Wild Spaces
    "saturday":  "🏔️",  # Cariboo Local
    "sunday":    "🔭",  # Science & Wonder
}

_BADGE_STYLE = (
    "margin:0 0 0.75em;padding:5px 10px;background:#f0f4f8;"
    "border-left:3px solid #7b9fc4;border-radius:3px;"
    "font-size:0.82em;color:#444;line-height:1.8;"
)

_REVIEW_URL = "https://zirnhelt.github.io/super-rss-feed/review.html"


def _make_score_badge(
    score: int,
    quality: int,
    relevance: int,
    local_score: int,
    content_type: Optional[str],
    tags: List[str],
    *,
    composite_score: Optional[int] = None,
    theme_score: Optional[int] = None,
    kw_matches: Optional[int] = None,
    is_bonus: bool = False,
    podcast_days: Optional[List[str]] = None,
    article_url: str = "",
) -> str:
    """Return a minimal day-routing badge for display in RSS readers like Inoreader."""
    if not podcast_days:
        return ""
    emojis = " ".join(_DAY_EMOJI.get(d, "📅") for d in podcast_days)
    fix_href = f"{_REVIEW_URL}?url={quote(article_url, safe='')}" if article_url else _REVIEW_URL
    fix_link = f'<a href="{fix_href}" style="color:#7b9fc4;text-decoration:none;">✏️</a>'
    return f'<p style="{_BADGE_STYLE}">{emojis} {fix_link}</p>\n'


_LEAD_IMAGE_STYLE = "width:100%;max-height:300px;object-fit:cover;"


def _lead_image_html(image_url: Optional[str]) -> str:
    """The <img> the pipeline USED to put above an item's text; '' for an unsafe URL.

    No writer calls this any more: the hero image lives in the item's ``image``
    field (and ``<media:content>``), and a second copy inside content_html showed
    twice in readers that render both. It stays so tests can build the legacy
    shape that ``_strip_generated_prefix`` must still remove from retained items.
    """
    url = safe_url(image_url)
    if not url:
        return ''
    return f'<img src="{html_escape(url)}" style="{_LEAD_IMAGE_STYLE}" />\n'


# What _lead_image_html (legacy) and _make_score_badge put in front of the article
# text, in either the raw or the sanitized serialization. Items published before
# the lead image was dropped still carry it, so retained items keep being stripped.
_GENERATED_PREFIX_RE = re.compile(
    r'\A(?:\s*<img [^>]*style="' + re.escape(_LEAD_IMAGE_STYLE) + r'"[^>]*>'
    r'|\s*<p style="' + re.escape(_BADGE_STYLE) + r'">.*?</p>)+\s*',
    re.DOTALL,
)


def _strip_generated_prefix(content_html: str) -> str:
    """Recover a retained item's article text from its published content_html.

    Retained items are rebuilt from the feed they were published in, and
    generate_json_feed() prepends the lead image and badge again; without this
    every nightly run stacked another copy (five of one photo on a live item).
    """
    return _GENERATED_PREFIX_RE.sub('', content_html or '', count=1)


def _item_image(article) -> Optional[str]:
    """The article's hero image, or None. A site-favicon stand-in is not a hero image."""
    image = getattr(article, 'image', None)
    return None if not image or is_favicon_fallback(image) else image


def _clamp_to_now(moment: datetime, now: Optional[datetime] = None) -> datetime:
    """Cap a publish time at the build time: a blog's timezone offset must not pin a post in the future."""
    now = now or datetime.now(timezone.utc)
    ceiling = now if moment.tzinfo else now.replace(tzinfo=None)
    return min(moment, ceiling)


def _published_iso(moment: datetime) -> str:
    """``date_published`` for an item: the article's time, never later than now."""
    return _clamp_to_now(moment).isoformat()


# Boilerplate that scrapers and feeds append to article text ---------------
# WordPress feeds close every item with "The post <a>Title</a> appeared first on
# <a>Site</a>." (plain or wrapped in a <p>); it is the last thing in the text, and
# the tempered gap stops the match starting at an earlier "The post" in the body.
_WP_FOOTER_RE = re.compile(
    r'(?:<p[^>]*>\s*)?The post\b(?:(?!The post\b).){0,500}?\bappeared first on\b.{0,300}?\s*\Z',
    re.DOTALL | re.IGNORECASE,
)
_HTML_TOKEN_RE = re.compile(r'(<[^>]*>)')
_SENTENCE_SPLIT_RE = re.compile(r'(?<=[.!?])(\s+)')
# Shorter than this a repeat is plausibly deliberate ("No. No."), so it stays.
_MIN_REPEAT_CHARS = 20


def _dedupe_repeated_sentences(text: str) -> str:
    """Drop a sentence that repeats the one before it (a photo caption a scraper emitted twice)."""
    parts = _SENTENCE_SPLIT_RE.split(text)
    out: List[str] = []
    last = ''
    for i in range(0, len(parts), 2):
        sentence = parts[i]
        key = ' '.join(sentence.split()).lower()
        if key and key == last and len(key) >= _MIN_REPEAT_CHARS:
            continue
        if i and out:
            out.append(parts[i - 1])
        out.append(sentence)
        if key:
            last = key
    return ''.join(out)


def _clean_scraped_text(text: str) -> str:
    """Strip the WordPress footer and consecutive duplicate sentences from text or HTML.

    Sentences are compared inside text nodes only, and a text node that repeats
    the previous one (``<p>Cap.</p><p>Cap.</p>``) is emptied, so tags never move.
    """
    if not text:
        return text
    text = _WP_FOOTER_RE.sub('', text).rstrip()
    tokens = _HTML_TOKEN_RE.split(text)
    previous_node = ''
    for i, token in enumerate(tokens):
        if i % 2 or not token.strip():  # a tag, or whitespace between tags
            continue
        cleaned = _dedupe_repeated_sentences(token)
        key = ' '.join(cleaned.split()).lower()
        if key and key == previous_node and len(key) >= _MIN_REPEAT_CHARS:
            cleaned = ''
        elif key:
            previous_node = key
        tokens[i] = cleaned
    return ''.join(tokens)


def write_feed(feed: Dict, output_path: str) -> None:
    """The one exit for a published JSON feed: sanitize, then write atomically.

    Sanitizing mutates ``feed`` in place, so an RSS mirror rendered from the
    same dict afterwards carries the same safe content.
    """
    sanitize_feed(feed, os.path.basename(output_path))
    atomic_write_json(output_path, feed, indent=2, ensure_ascii=False)


# RSS 2.0 mirror ---------------------------------------------------------
# Readers that speak JSON Feed (NetNewsWire, Reeder, Feedbin, Miniflux) get the
# .json file; everything else gets a .xml mirror of it. Which categories get a
# mirror is driven by `"rss": true` in config/feeds.json.

# A reader only needs a recent window, and content_html carries an image and a
# badge per item, so the mirror is capped well below `max_feed_size`. The JSON
# feed remains the full retention archive.
RSS_MAX_ITEMS = 100

# Characters outside these ranges are illegal in XML 1.0. Escaping does not
# rescue them — a single one makes the whole feed unparseable for every
# reader — so they are dropped.
_XML_ILLEGAL = re.compile(
    r'[^\x09\x0A\x0D\x20-\uD7FF\uE000-\uFFFD\U00010000-\U0010FFFF]'
)


def _xml_text(value: str) -> str:
    """Escape a string for use as XML character data."""
    return html_escape(_XML_ILLEGAL.sub('', value or ''), quote=True)


def _rfc822(iso_timestamp: str) -> str:
    """Convert an ISO-8601 timestamp to the RFC 822 form RSS 2.0 requires, never later than now."""
    dt = datetime.fromisoformat(iso_timestamp.replace('Z', '+00:00'))
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return format_datetime(_clamp_to_now(dt))


def generate_rss_feed(feed: Dict, output_path: str) -> None:
    """Render an RSS 2.0 file from an already-built JSON Feed dict.

    The mirror is a projection of the JSON feed rather than a second pass over
    the articles, so the two cannot drift. Mapping decisions worth knowing:

    * ``<link>`` is the item's ``url`` — the link the reader should follow,
      which is not always the publisher URL (see ``apply_subscriber_links``).
    * ``<guid isPermaLink="false">`` is the item's ``id``, which is always the
      publisher URL and is the identity key everywhere else in the pipeline.
      Keeping it here means a reader's read/unread state survives an Apple News
      link upgrade instead of resurfacing the article as new.
    * ``<description>`` carries the same ``content_html`` as the JSON feed —
      the day-routing badge included, the hero image not (that is
      ``<media:content>``, omitted when the item has no image) — escaped rather than wrapped in
      CDATA, which would break on a ``]]>`` inside scraped article text.
    * ``<dc:creator>`` holds the source name; RSS's own ``<author>`` is
      specified as an email address and readers render a bare name there badly.
    """
    self_url = f"{FEEDS_CONFIG['base_url']}/{os.path.basename(output_path)}"

    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom" '
        'xmlns:dc="http://purl.org/dc/elements/1.1/" '
        'xmlns:media="http://search.yahoo.com/mrss/">',
        '<channel>',
        f"<title>{_xml_text(feed['title'])}</title>",
        f"<link>{_xml_text(feed['home_page_url'])}</link>",
        f'<atom:link href="{_xml_text(self_url)}" rel="self" '
        'type="application/rss+xml" />',
        f"<description>{_xml_text(feed['description'])}</description>",
        f"<language>{_xml_text(feed.get('language', 'en'))}</language>",
        f'<lastBuildDate>{format_datetime(datetime.now(timezone.utc))}</lastBuildDate>',
        '<generator>Super RSS Feed Curator</generator>',
    ]

    if feed.get('icon'):
        lines += [
            '<image>',
            f"<url>{_xml_text(feed['icon'])}</url>",
            f"<title>{_xml_text(feed['title'])}</title>",
            f"<link>{_xml_text(feed['home_page_url'])}</link>",
            '</image>',
        ]

    for item in feed['items'][:RSS_MAX_ITEMS]:
        lines.append('<item>')
        lines.append(f"<title>{_xml_text(item['title'])}</title>")
        lines.append(f"<link>{_xml_text(item['url'])}</link>")
        lines.append(
            f'<guid isPermaLink="false">{_xml_text(item["id"])}</guid>'
        )
        lines.append(f"<pubDate>{_rfc822(item['date_published'])}</pubDate>")

        authors = item.get('authors') or []
        if authors and authors[0].get('name'):
            lines.append(f"<dc:creator>{_xml_text(authors[0]['name'])}</dc:creator>")

        for tag in item.get('tags', []):
            lines.append(f"<category>{_xml_text(tag)}</category>")

        if item.get('image'):
            lines.append(
                f'<media:content url="{_xml_text(item["image"])}" medium="image" />'
            )

        lines.append(
            f"<description>{_xml_text(item.get('content_html', ''))}</description>"
        )
        lines.append('</item>')

    lines += ['</channel>', '</rss>', '']

    atomic_write_text(output_path, '\n'.join(lines))

    item_count = min(len(feed['items']), RSS_MAX_ITEMS)
    print(f"✅ Generated RSS mirror: {output_path} ({item_count} articles)")


def generate_json_feed(articles: List[Article], category: str, output_path: str,
                       exposure: Optional[Dict[str, Dict]] = None):
    """Generate JSON Feed format output.

    An "Also in the news" story (``also_in_news``) is an ordinary item with the
    ``also-in-the-news`` tag, ``_also_in_news`` and its Kite label, so a refresh
    or tomorrow's merge rebuilds it as one.

    A feed listed in ``system.json`` -> ``clicks.feeds`` sends each article's link
    through the click Worker. Every writer wraps (the hot and editorial refreshes
    rebuild retained items too, and would otherwise turn them back to plain links);
    only the nightly passes ``exposure``, the ledger it persists.
    """
    click_base, click_key = _clicks_config() if category in _click_feeds() else ('', '')
    click_day = datetime.now(timezone.utc).date().isoformat()
    cat_config = CATEGORIES[category]
    feed_config = FEEDS_CONFIG['feeds'][category]
    podcast_shown_cache = load_podcast_shown_cache()

    feed = {
        "version": "https://jsonfeed.org/version/1.1",
        "title": f"{cat_config['emoji']} {feed_config['title']}",
        "home_page_url": FEEDS_CONFIG['base_url'],
        "feed_url": f"{FEEDS_CONFIG['base_url']}/feed-{category}.json",
        "description": feed_config['description'],
        "icon": f"{FEEDS_CONFIG['base_url']}/favicon.ico",
        "authors": [{"name": FEEDS_CONFIG['author']}],
        "language": "en",
        "items": []
    }

    for article in articles[:LIMITS['max_feed_size']]:
        clean_desc = _clean_scraped_text(_strip_markdown_links(article.description or ""))
        has_source_in_title = (article.title.startswith(f"[{article.source}]")
                               or article.source in article.title)

        # Collect tags and podcast appearances first (needed for badge)
        item_tags: List[str] = []
        if category == 'local':
            item_tags.append("local-priority")
        also_in_news = bool(getattr(article, 'also_in_news', False))
        if also_in_news:
            item_tags.append(ALSO_IN_NEWS_TAG)

        subscriber_label = SUBSCRIBER_ACCESS.get(article.source)
        if subscriber_label:
            item_tags.append("subscriber-access")

        _us_scope = us_policy_scope(article.title, article.description or "")
        if _us_scope:
            item_tags.append("us-policy")

        podcast_days = sorted({
            entry['day']
            for key, entry in podcast_shown_cache.items()
            if key.startswith(f"{article.link}:::")
        }, key=lambda d: list(_DAY_ABBREV.keys()).index(d) if d in _DAY_ABBREV else 99)

        badge = _make_score_badge(
            score=article.score,
            quality=article.quality,
            relevance=article.relevance,
            local_score=article.local,
            content_type=article.content_type,
            tags=item_tags,
            podcast_days=podcast_days or None,
            article_url=article.link,
        )

        # badge → description. The hero image is the item's `image`, not repeated here.
        # A retained item's text already carries its credit line.
        if also_in_news and ALSO_IN_NEWS_CREDIT not in clean_desc[:200]:
            clean_desc = _also_in_news_credit(article) + clean_desc
        content_html = badge + clean_desc

        item = {
            "id": article.link,
            "url": article.link,
            "title": article.title if has_source_in_title else f"[{article.source}] {article.title}",
            "content_html": content_html,
            "date_published": _published_iso(article.pub_date),
            "authors": [{"name": article.source, "url": article.source_url}],
            "image": _item_image(article),
        }

        item["_score"] = article.score
        item["_quality"] = article.quality
        item["_relevance"] = article.relevance
        item["_local_score"] = article.local
        if article.content_type:
            item["_content_type"] = article.content_type

        if category == 'local':
            item["_local"] = True

        if getattr(article, 'hot_refresh', False):
            item["_hot_refresh"] = True

        if also_in_news:
            item["_also_in_news"] = True
            item["_kite_label"] = getattr(article, 'kite_label', '') or ''

        if _us_scope:
            item["_us_policy"] = True
            item["_us_policy_scope"] = _us_scope

        if item_tags:
            item["tags"] = item_tags

        if subscriber_label:
            item["title"] = f"🔓 {item['title']}"
            apply_subscriber_links(item, article, subscriber_label)

        if click_base:
            target = apply_click_tracking(item, category, click_day, click_base, click_key)
            if target and exposure is not None:
                record_click_exposure(exposure, target, item, category, len(feed["items"]), click_day)

        feed["items"].append(item)

    write_feed(feed, output_path)

    print(f"✅ Generated {category} feed: {len(feed['items'])} articles")

    if feed_config.get('rss'):
        generate_rss_feed(feed, f"{os.path.splitext(output_path)[0]}.xml")


def load_podcast_schedule():
    """Load podcast schedule configuration"""
    try:
        return config_loader.load_podcast_schedule_config()
    except SystemExit:
        print("⚠️ podcast_schedule.json not found, skipping podcast feed")
        return None


# The whole-word keyword matcher; config_loader holds it so feed_discovery can share it.
_keyword_pattern = config_loader.keyword_pattern


def _keyword_match_count(text: str, keywords: List[str]) -> int:
    """Count how many keywords appear in the text (case-insensitive)."""
    text_lower = text.lower()
    return sum(1 for kw in keywords if _keyword_pattern(kw).search(text_lower))


def _net_keyword_match_count(text: str, keywords: List[str], anti_keywords: List[str]) -> int:
    """Keyword hits minus anti-keyword hits, floored at 0.

    Lets a theme day's keyword set be penalized by terms that belong to a
    neighboring theme's keyword set, so articles dominated by that
    neighboring theme's topic don't get bucketed here as strong matches.
    """
    hits = _keyword_match_count(text, keywords)
    if not anti_keywords:
        return hits
    anti_hits = _keyword_match_count(text, anti_keywords)
    return max(0, hits - anti_hits)


def charter_fingerprint(theme_prompt: str) -> str:
    """Short hash of a theme's scoring prompt. A single-charter rescore is stamped
    with it, so editing a charter re-asks its articles once instead of never: the
    `rescored` stamp used to be True, and a rewritten charter (2026-11-04, Repair
    Culture) left every confirmed score judged against the old one."""
    return hashlib.md5((theme_prompt or '').encode()).hexdigest()[:12]


def score_articles_for_theme(articles: List[Article], theme_prompt: str, theme_label: str, api_key: str,
                             force: bool = False) -> List[tuple]:
    """Score articles for thematic fit using Claude.

    Results are cached by (article URL, theme label) for THEME_SCORE_CACHE_TTL_DAYS days
    so repeated runs do not re-score the same articles.

    Args:
        force: Re-score even when a cached score exists, and bypass the Cohere
            branch. This is the targeted-rescore path (see
            ``rescore_underserved_themes``), whose entire purpose is to obtain a
            judgment against *this theme's charter alone* — a cached score from
            the joint 7-theme call is the thing being corrected, and Rerank
            cosine similarity is not a charter judgment either. Entries written
            under ``force`` are stamped ``rescored`` so the work is paid once.

    Returns list of tuples: (article, theme_score)
    where theme_score is 0-100 indicating fit to the daily theme.
    """
    if not articles:
        return []

    # Load cache and separate already-scored articles from those that need scoring
    theme_cache = load_theme_score_cache()
    now_iso = datetime.now(timezone.utc).isoformat()

    scored_results = []
    uncached = []
    for article in articles:
        cache_key = f"{article.link}:::{theme_label}"
        if cache_key in theme_cache and not force:
            scored_results.append((article, theme_cache[cache_key]['score']))
        else:
            uncached.append(article)

    cache_hits = len(articles) - len(uncached)
    if cache_hits:
        print(f"🎯 Theme scoring [{theme_label}]: {cache_hits} cached, {len(uncached)} need scoring")
    else:
        print(f"🎯 Scoring {len(uncached)} articles for theme: {theme_label}")

    if not uncached:
        return scored_results

    # Cohere Rerank branch — uses the theme's scoring_prompt as the relevance query.
    # Skipped under `force`: a rescore exists to get a charter judgment, and
    # embedding similarity to the charter text is not one.
    if cohere_integration.is_enabled() and not force:
        theme_results = cohere_integration.score_themes_with_rerank(
            uncached,
            {theme_label: {'label': theme_label, 'scoring_prompt': theme_prompt}},
        )
        for article in uncached:
            ts = theme_results.get(article.link, {}).get(theme_label, 50)
            scored_results.append((article, ts))
            cache_key = f"{article.link}:::{theme_label}"
            theme_cache[cache_key] = {'score': ts, 'cached_at': now_iso}
        save_theme_score_cache(theme_cache)
        return scored_results

    client = anthropic.Anthropic(api_key=api_key)

    # Theme fit must be judged by the theme's own editorial charter, NOT the
    # personal interest profile — embedding scoring_interests.txt here skewed
    # every theme score toward the news feed's interests. The quality charter
    # provides interest-independent background on what good journalism looks
    # like; the category guide supplies the content taxonomy. (Haiku 5.5 caches
    # prefixes from 512 tokens, so this path's system prompt now caches too.)
    quality_charter = config_loader.load_quality_charter().strip()

    category_lines = []
    for key, cat_data in CATEGORIES.items():
        if cat_data.get('source_routed'):
            continue  # filled by source type, never chosen by the model
        rules = CATEGORY_RULES.get(key, {})
        desc = rules.get('description', cat_data.get('description', ''))
        line = f"  {key}: {desc}"
        includes = rules.get('include', [])
        excludes = rules.get('exclude', [])
        if includes:
            line += f"\n    Signals: {', '.join(k.rstrip('*') for k in includes)}"
        if excludes:
            line += f"\n    Exclude: {', '.join(excludes)}"
        category_lines.append(line)
    category_guide = '\n'.join(category_lines)

    cached_theme_system = (
        f"You are evaluating news articles for thematic relevance. Respond only with valid JSON arrays.\n\n"
        f"BACKGROUND — quality charter (what good journalism looks like, independent of topic):\n{quality_charter}\n\n"
        f"CONTENT TAXONOMY (for reference):\n{category_guide}\n\n"
        f"{theme_prompt}"
        f"{US_POLICY_SCORING_GUIDANCE}"
    )

    batch_size = 30

    for i in range(0, len(uncached), batch_size):
        batch = uncached[i:i + batch_size]
        batch_start_count = len(scored_results)

        try:
            articles_text = "\n\n".join([
                f"Article {j+1}:\nTitle: {article.title}\nSource: {article.source}\nDescription: {(article.description or '')[:300]}"
                for j, article in enumerate(batch)
            ])

            prompt = f"""Rate each article 0-100 for theme fit.

Respond with ONLY a JSON array (no other text):
[
  {{"article": 1, "theme_score": 85}},
  {{"article": 2, "theme_score": 45}}
]

Articles to evaluate:
{articles_text}"""

            response = client.messages.create(
                model=api_usage.HAIKU_MODEL,
                extra_body=api_usage.HAIKU_EXTRA_BODY,
                max_tokens=1000,
                system=[
                    {
                        "type": "text",
                        "text": cached_theme_system,
                        "cache_control": {"type": "ephemeral", "ttl": "1h"}
                    }
                ],
                messages=[{"role": "user", "content": prompt}]
            )
            api_usage.record_claude_usage(response.usage, stage='theme')

            response_text = api_usage.response_text(response).strip()
            # Strip markdown code fences if model wraps the JSON
            if response_text.startswith('```'):
                lines = response_text.splitlines()
                inner = lines[1:]
                if inner and inner[-1].strip() == '```':
                    inner = inner[:-1]
                response_text = '\n'.join(inner).strip()
            # Extract just the JSON array to ignore any trailing text
            _start, _end = response_text.find('['), response_text.rfind(']') + 1
            if _start != -1 and _end > _start:
                response_text = response_text[_start:_end]
            scores = json.loads(response_text)

            for score_data in scores:
                idx = score_data['article'] - 1
                if 0 <= idx < len(batch):
                    article = batch[idx]
                    theme_score = score_data.get('theme_score', 0)
                    scored_results.append((article, theme_score))
                    cache_key = f"{article.link}:::{theme_label}"
                    entry = {'score': theme_score, 'cached_at': now_iso}
                    if force:
                        entry['rescored'] = charter_fingerprint(theme_prompt)
                    theme_cache[cache_key] = entry

        except json.JSONDecodeError as e:
            print(f"  ⚠️ JSON parsing error: {e}")
            for article in batch:
                scored_results.append((article, 50))

        except Exception as e:
            print(f"  ⚠️ API error: {e}")
            for article in batch:
                scored_results.append((article, 50))

        # Fallback: if Claude returned a valid but empty/incomplete response,
        # ensure every article in the batch gets a score so none are silently dropped
        scored_in_batch = {a.link for a, _ in scored_results[batch_start_count:]}
        for article in batch:
            if article.link not in scored_in_batch:
                scored_results.append((article, 50))

    save_theme_score_cache(theme_cache)
    return scored_results


def score_all_themes_at_ingest(articles: List[Article], schedule_config: Dict, api_key: str):
    """Score new articles against all podcast themes in one pass at ingest time.

    Called once per run after quality articles are saved to the podcast cache.
    Each article is scored for all 7 themes in a single Claude call per batch,
    with results written to the shared theme score cache.  Daily podcast feed
    generation then becomes a pure cache read with zero API calls.

    Uses prompt caching on the combined multi-theme system message (Option D).
    """
    if not articles or not schedule_config or not schedule_config.get('enabled', False):
        return

    schedule = schedule_config.get('schedule', {})
    if not schedule:
        return

    theme_cache = load_theme_score_cache()
    now_iso = datetime.now(timezone.utc).isoformat()

    # Collect articles that are missing a score for at least one theme
    uncached = []
    for article in articles:
        if any(f"{article.link}:::{cfg['label']}" not in theme_cache for cfg in schedule.values()):
            uncached.append(article)

    if not uncached:
        print(f"🎯 Ingest theme scoring: all {len(articles)} articles already cached for all themes")
        return

    print(f"🎯 Ingest theme scoring: {len(uncached)} articles × {len(schedule)} themes...")

    # Cohere Rerank branch — one synchronous Rerank call per theme (fast, no batch job needed)
    if cohere_integration.is_enabled():
        theme_scores = cohere_integration.score_themes_with_rerank(uncached, schedule)
        for article in uncached:
            link_scores = theme_scores.get(article.link, {})
            for cfg in schedule.values():
                label = cfg['label']
                score = link_scores.get(label, 50)
                theme_cache[f"{article.link}:::{label}"] = {'score': score, 'cached_at': now_iso}
        save_theme_score_cache(theme_cache)
        print(f"   ✅ Cohere theme scoring complete ({len(uncached)} articles × {len(schedule)} themes cached)")
        return

    client = anthropic.Anthropic(api_key=api_key)

    # Theme fit is judged by each theme's editorial charter alone — the personal
    # interest profile must NOT appear here (it skewed every theme score toward
    # the news feed's interests). The quality charter replaces it as background:
    # interest-independent, and together with the 7 theme prompts (~3.7k tokens)
    # forms one stable, cacheable system prompt.
    quality_charter = config_loader.load_quality_charter().strip()

    theme_descriptions = "\n\n".join(
        f"Theme key \"{day}\" — {cfg['label']}:\n{cfg.get('scoring_prompt', '')}"
        for day, cfg in schedule.items()
    )
    day_keys = list(schedule.keys())
    combined_system = (
        f"You are evaluating news articles for thematic relevance across multiple themes. "
        f"Respond only with valid JSON arrays.\n\n"
        f"BACKGROUND — quality charter (what good journalism looks like, independent of topic):\n{quality_charter}\n\n"
        f"Score each article 0-100 for each of the following themes:\n\n"
        f"{theme_descriptions}"
        f"{US_POLICY_SCORING_GUIDANCE}"
    )

    day_schema = ", ".join(f'"{d}": 0' for d in day_keys)
    batch_size = 30

    batch_requests = []
    article_batches_meta = []

    for i in range(0, len(uncached), batch_size):
        batch = uncached[i:i + batch_size]
        articles_text = "\n\n".join(
            f"Article {j+1}:\nTitle: {a.title}\nSource: {a.source}\nDescription: {(a.description or '')[:300]}"
            for j, a in enumerate(batch)
        )
        prompt = f"""Rate each article 0-100 for every theme key listed in the system prompt.

Respond with ONLY a JSON array (no other text):
[
  {{"article": 1, {day_schema}}},
  {{"article": 2, {day_schema}}}
]

Articles to evaluate:
{articles_text}"""
        custom_id = f"themes_{i // batch_size}"
        batch_requests.append({
            "custom_id": custom_id,
            "params": {
                "model": api_usage.HAIKU_MODEL,
                **api_usage.HAIKU_EXTRA_BODY,
                "max_tokens": 3500,
                "system": [{"type": "text", "text": combined_system,
                            "cache_control": {"type": "ephemeral", "ttl": "1h"}}],
                "messages": [{"role": "user", "content": prompt}]
            }
        })
        article_batches_meta.append({
            "custom_id": custom_id,
            "articles": [{"link": a.link, "title": a.title} for a in batch]
        })

    try:
        # anthropic==0.40.0 has Message Batches only under `beta`; the GA
        # `client.messages.batches` arrived later. Until 2026-10-08 this called
        # the missing attribute, so every submission fell through to the
        # synchronous path below at full price and no batch was ever polled.
        batch_job = client.beta.messages.batches.create(requests=batch_requests)
        save_pending_theme_batch({
            "batch_id": batch_job.id,
            "submitted_at": now_iso,
            "article_batches": article_batches_meta,
            "day_keys": day_keys,
            "schedule_labels": {day: cfg['label'] for day, cfg in schedule.items()}
        })
        print(f"   📤 Submitted async batch {batch_job.id} — results will be cached next run"
              f" ({len(uncached)} articles × {len(schedule)} themes)")
    except Exception as e:
        print(f"  ⚠️ Batch submission failed, falling back to synchronous scoring: {e}")
        for i in range(0, len(uncached), batch_size):
            batch = uncached[i:i + batch_size]
            articles_text = "\n\n".join(
                f"Article {j+1}:\nTitle: {a.title}\nSource: {a.source}\nDescription: {(a.description or '')[:300]}"
                for j, a in enumerate(batch)
            )
            prompt = f"""Rate each article 0-100 for every theme key listed in the system prompt.

Respond with ONLY a JSON array (no other text):
[
  {{"article": 1, {day_schema}}},
  {{"article": 2, {day_schema}}}
]

Articles to evaluate:
{articles_text}"""
            try:
                response = client.messages.create(
                    model=api_usage.HAIKU_MODEL,
                    extra_body=api_usage.HAIKU_EXTRA_BODY,
                    max_tokens=3500,
                    system=[{"type": "text", "text": combined_system,
                             "cache_control": {"type": "ephemeral", "ttl": "1h"}}],
                    messages=[{"role": "user", "content": prompt}]
                )
                api_usage.record_claude_usage(response.usage, stage='theme_ingest')
                response_text = api_usage.response_text(response).strip()
                if response_text.startswith('```'):
                    lines = response_text.splitlines()
                    inner = lines[1:]
                    if inner and inner[-1].strip() == '```':
                        inner = inner[:-1]
                    response_text = '\n'.join(inner).strip()
                _start, _end = response_text.find('['), response_text.rfind(']') + 1
                if _start != -1 and _end > _start:
                    response_text = response_text[_start:_end]
                scores = json.loads(response_text)
                scored_in_batch = set()
                for score_data in scores:
                    idx = score_data.get('article', 0) - 1
                    if 0 <= idx < len(batch):
                        article = batch[idx]
                        scored_in_batch.add(idx)
                        for day, cfg in schedule.items():
                            label = cfg['label']
                            theme_score = int(score_data.get(day, 50))
                            theme_cache[f"{article.link}:::{label}"] = {
                                'score': theme_score,
                                'cached_at': now_iso
                            }
                for idx, article in enumerate(batch):
                    if idx not in scored_in_batch:
                        for cfg in schedule.values():
                            key = f"{article.link}:::{cfg['label']}"
                            if key not in theme_cache:
                                theme_cache[key] = {'score': 50, 'cached_at': now_iso}
            except (json.JSONDecodeError, Exception) as sync_err:
                print(f"  ⚠️ Sync fallback error (batch {i//batch_size + 1}): {sync_err}")
                for article in batch:
                    for cfg in schedule.values():
                        key = f"{article.link}:::{cfg['label']}"
                        if key not in theme_cache:
                            theme_cache[key] = {'score': 50, 'cached_at': now_iso}
        save_theme_score_cache(theme_cache)
        print(f"   ✅ Sync fallback complete ({len(uncached)} articles × {len(schedule)} themes cached)")



def confirm_theme_contenders(scored: List[tuple], theme_name: str, theme_prompt: str,
                             theme_label: str, api_key: str, schedule_config: Dict) -> Tuple[List[tuple], int]:
    """Re-judge the day's highest unconfirmed theme scores against its charter alone.

    With Cohere on, a pool article's theme score is Rerank similarity to the first
    400 characters of the charter, which never reach its exclusions: on 2026-10-23
    a B.C. election poll scored 56 for Wild Spaces and led the feed, and West Bank
    settler violence scored 70. `rescore_underserved_themes` only lifts low scores,
    so a false high was never re-asked, and a false high is the one that airs.

    The band is the top `targeted_rescore.contender_band` of this day's own scored
    pool, not of the whole cache: category, quality and local scores decide the
    feed too, and the feed's top 30 sat anywhere down to rank 560 cache-wide. In
    the day's pool of 300, a band of 150 held 29-30 of every feed's top 30 over the
    week to 2026-10-24. Each article is paid for once (the `rescored` stamp), and a
    failed call keeps the old score.

    Returns the scores with confirmed ones replaced, and how many were confirmed.
    """
    cfg = schedule_config.get('targeted_rescore') or {}
    band = int(cfg.get('contender_band', 0))
    if not scored or band <= 0 or not cfg.get('enabled', False) or theme_name not in (cfg.get('days') or []):
        return scored, 0

    fingerprint = charter_fingerprint(theme_prompt)

    def _confirmed(cache: Dict, link: str) -> bool:
        entry = cache.get(f"{link}:::{theme_label}")
        return isinstance(entry, dict) and entry.get('rescored') == fingerprint

    cache = load_theme_score_cache()
    unconfirmed = sorted((t for t in scored if not _confirmed(cache, t[0].link)),
                         key=lambda t: t[1], reverse=True)
    contenders = [a for a, _ in unconfirmed[:band]]
    if not contenders:
        return scored, 0

    print(f"  🔎 Confirming {len(contenders)} contenders against the {theme_label} charter")
    results = dict((a.link, ts) for a, ts in score_articles_for_theme(
        contenders, theme_prompt, theme_label, api_key, force=True))
    cache = load_theme_score_cache()
    confirmed = {link: ts for link, ts in results.items() if _confirmed(cache, link)}
    if confirmed:
        pairs = [(ts, confirmed[a.link]) for a, ts in scored if a.link in confirmed]
        print(f"   📊 contenders mean {sum(b for b, _ in pairs) / len(pairs):.1f} → "
              f"{sum(n for _, n in pairs) / len(pairs):.1f}, "
              f"{sum(1 for b, n in pairs if n < b - 20)} fell by more than 20")
    return [(a, confirmed.get(a.link, ts)) for a, ts in scored], len(confirmed)


# ---------------------------------------------------------------------------
# Targeted single-theme rescore
# ---------------------------------------------------------------------------
#
# `score_all_themes_at_ingest` rates one article against all 7 charters in a
# single Haiku response. That is cheap, and for most of the corpus it is fine —
# but a model asked for 7 numbers at once apportions one general-interest
# magnitude across them instead of applying each charter independently. Measured
# over 2,004 fully-scored articles (2026-09-01 cache): "Science, Wonder & the
# Natural World" was the top-scoring theme for 82.4% of them, and Working Lands,
# Repair Culture, Arts and Indigenous Lands were top for *zero*. Repair Culture's
# maximum score over 2,121 articles was 35, against a charter whose own anchors
# put a Raspberry Pi weather-station build at 68 and a teardown at 98 — Hackaday's
# "Reviving an SD Card With Shorted Capacitors" scored 11.
#
# The effect is a fixed per-theme prior, not a reading of the material, so no
# amount of new subject-matter sourcing can lift a narrow theme: fresh forestry
# or repair articles land in the same 5-12 band and stay below `min_score`.
#
# The fix is to ask the question properly for the themes that need it, and only
# for the articles that could plausibly answer. Candidates come from two places:
#
#   - `rescore_sources` — outlets whose entire output is on-theme by
#     construction (Hackaday, iFixit, The Northern Miner, Western Producer).
#     This is the load-bearing half. Keyword matching alone misses precisely the
#     articles that matter, because trade-press headlines rarely restate their
#     own beat: "Reviving an SD Card With Shorted Capacitors" contains none of
#     Wednesday's 40 configured keywords.
#   - `min_keyword_hits` (default 2) against the day's keyword list, for on-theme
#     material from general outlets. Two hits, not one, for the reason
#     `_build_strict_theme_keywords` exists in the sibling repo: a single
#     generic word ("tool", "build", "resource") is not evidence.
#
# High scores are confirmed per day, inside feed generation, by
# `confirm_theme_contenders`. Here, already-strong scores are left alone (`score_ceiling`), each article is paid
# for once (the `rescored` stamp), and `max_articles_per_run` bounds a runaway
# day. It ran on Tuesday and Wednesday only until 2026-10-08, when Haiku 5.5
# made a Haiku call cost a tenth as much. Now it covers all seven days at 120
# articles each: Cohere's joint rerank does recall across the pool, and Haiku
# judges the shortlist one charter at a time. That is at most 28 calls
# (120 / 30 per batch x 7) while the backlog clears, about a cent at list price.
def rescore_underserved_themes(cached_articles: List[Dict], schedule_config: Dict, api_key: str) -> Dict:
    """Re-score selected articles against one theme's charter alone.

    Returns per-day stats for the run report: candidates considered, articles
    rescored, and the before/after mean.
    """
    stats: Dict[str, Dict] = {}
    if not cached_articles or not schedule_config or not schedule_config.get('enabled', False):
        return stats

    cfg = schedule_config.get('targeted_rescore') or {}
    if not cfg.get('enabled', False):
        return stats

    days = cfg.get('days') or []
    if not days:
        return stats

    schedule = schedule_config.get('schedule', {})
    min_hits = int(cfg.get('min_keyword_hits', 2))
    ceiling = int(cfg.get('score_ceiling', 55))
    max_per_run = int(cfg.get('max_articles_per_run', 40))

    theme_cache = load_theme_score_cache()

    class _PoolArticle:
        """Minimal shim — score_articles_for_theme reads only these four fields."""

        def __init__(self, data: Dict):
            self.link = data['link']
            self.title = data.get('title', '')
            self.source = data.get('source', '')
            self.description = data.get('description', '')

    for day in days:
        day_cfg = schedule.get(day)
        if not day_cfg:
            print(f"  ⚠️ Targeted rescore: unknown day '{day}' in config, skipping")
            continue

        label = day_cfg['label']
        fingerprint = charter_fingerprint(day_cfg.get('scoring_prompt', ''))
        keywords = day_cfg.get('keywords', [])
        sources = {s.lower() for s in (day_cfg.get('rescore_sources') or [])}

        candidates = []
        for item in cached_articles:
            key = f"{item['link']}:::{label}"
            entry = theme_cache.get(key)
            # Only rescore what the joint call has already judged and scored low.
            # An article with no cached score yet is still in flight in the async
            # batch; it becomes eligible next run, once there is a score to correct.
            if not isinstance(entry, dict) or entry.get('rescored') == fingerprint:
                continue
            if entry.get('score', 0) >= ceiling:
                continue
            if (item.get('source') or '').lower() in sources:
                candidates.append(item)
                continue
            text = f"{item.get('title', '')} {item.get('description', '')}"
            if _keyword_match_count(text, keywords) >= min_hits:
                candidates.append(item)

        if not candidates:
            continue

        # Worst-first would rescore the least promising material. Spend the
        # budget on the articles the joint call rated highest among the low
        # scorers — those are the ones nearest to clearing `min_score`.
        candidates.sort(key=lambda a: theme_cache.get(f"{a['link']}:::{label}", {}).get('score', 0),
                        reverse=True)
        considered = len(candidates)
        candidates = candidates[:max_per_run]

        before = [theme_cache[f"{a['link']}:::{label}"]['score'] for a in candidates]

        print(f"\n🔁 Targeted rescore [{day} — {label}]: "
              f"{len(candidates)} of {considered} candidates against the theme charter alone")

        results = score_articles_for_theme(
            [_PoolArticle(a) for a in candidates],
            day_cfg.get('scoring_prompt', ''),
            label,
            api_key,
            force=True,
        )

        after = [s for _, s in results]
        if not after:
            continue

        before_mean = round(sum(before) / len(before), 1)
        after_mean = round(sum(after) / len(after), 1)
        print(f"   📊 mean {before_mean} → {after_mean}  "
              f"(max {max(before)} → {max(after)}, "
              f"{sum(1 for s in after if s >= day_cfg.get('min_score', 30))} now clear min_score)")

        stats[day] = {
            'considered': considered,
            'rescored': len(after),
            'mean_before': before_mean,
            'mean_after': after_mean,
            'max_before': max(before),
            'max_after': max(after),
        }

        # score_articles_for_theme persists as it goes; reload so the next day's
        # pass sees the `rescored` stamps it just wrote.
        theme_cache = load_theme_score_cache()

    return stats


def route_articles_to_best_themes(
    cached_articles: List[Dict],
    schedule_config: Dict,
    today_name: str,
) -> Dict:
    """Proactively bank articles that score significantly better on a future day's theme.

    For each article in the podcast cache that has a complete set of cached
    theme scores (all 7 days), compare today's score against every other day.
    When another day's score beats today's by at least ``theme_routing_gap``
    points AND meets ``theme_routing_min_score``, the article is banked into
    that day's holdover cache so it surfaces at the right time.

    Articles are NOT excluded from today's feed — cross-theme reuse is
    intentional. An article that fits both today and a future day will appear
    in both episodes, with the second appearance carrying ``_cross_theme``
    metadata identifying the prior episode.

    Articles missing a cached score for any theme are left for normal
    today-centric processing — routing only acts on complete data.

    Comparisons run on percentile-normalized scores (see
    ``normalize_theme_scores``). On raw scores this function was structurally
    one-way: the narrow weekday charters top out below ``theme_routing_min_score``,
    so no article could ever be routed *to* them.
    """
    schedule = schedule_config.get('schedule', {})
    routing_gap = schedule_config.get('theme_routing_gap', 20)
    routing_min_score = schedule_config.get('theme_routing_min_score', 55)
    holdover_threshold = schedule_config.get('holdover_threshold', 30)

    if not schedule or today_name not in schedule:
        return {'routed_by_target_day': {}, 'routed_count': 0}

    theme_cache = load_theme_score_cache()
    pool_links = {item['link'] for item in cached_articles}
    normalized = normalize_theme_scores(theme_cache, schedule, pool_links)
    to_bank: Dict[str, list] = defaultdict(list)  # {day_name: [(item_dict, score)]}

    for item in cached_articles:
        url = item['link']
        all_scores: Dict[str, int] = {}
        complete = True
        for day, cfg in schedule.items():
            pct = normalized.get(f"{url}:::{day}")
            if pct is None:
                complete = False
                break
            all_scores[day] = pct

        if not complete:
            continue

        today_score = all_scores[today_name]
        best_day = max(all_scores, key=lambda d: all_scores[d])
        best_score = all_scores[best_day]

        if (best_day != today_name
                and best_score - today_score >= routing_gap
                and best_score >= routing_min_score):
            to_bank[best_day].append((item, best_score))

    if to_bank:
        now_iso = datetime.now(timezone.utc).isoformat()
        holdover = load_theme_holdover_cache()
        total_banked = 0
        for day_name, day_articles in to_bank.items():
            existing_urls = {a['link'] for a in holdover.get(day_name, [])}
            for item, theme_score in day_articles:
                url = item['link']
                if url not in existing_urls and theme_score >= holdover_threshold:
                    holdover.setdefault(day_name, []).append({
                        'link': url,
                        'title': item['title'],
                        'description': item['description'],
                        'summary': item.get('summary', ''),
                        'excerpt': item.get('excerpt', ''),
                        'pub_date': item['pub_date'],
                        'source': item['source'],
                        'source_url': item['source_url'],
                        'score': item['score'],
                        'quality': item.get('quality', 0),
                        'local': item.get('local', 0),
                        'q_gate': item.get('q_gate'),
                        'category': item['category'],
                        'image': item.get('image'),
                        'kite_sources': item.get('kite_sources', 0),
                        'kite_context': item.get('kite_context', ''),
                        'theme_score': theme_score,
                        'banked_at': now_iso,
                    })
                    existing_urls.add(url)
                    total_banked += 1
        if total_banked:
            save_theme_holdover_cache(holdover)

        day_summary = ', '.join(
            f"{d} ({schedule[d]['label']}): {len(arts)}"
            for d, arts in sorted(to_bank.items())
        )
        total_candidates = sum(len(arts) for arts in to_bank.values())
        print(
            f"  🗓️  Theme routing: {total_candidates} articles banked for better-fit days"
            f" (gap ≥ {routing_gap}pts, min {routing_min_score}) → {day_summary}"
        )
        if total_banked:
            print(f"  📦 Pre-banked {total_banked} articles into upcoming day holdovers")

    # Articles are no longer excluded from today's feed — cross-theme reuse is
    # intentional: the same article can appear in multiple themed episodes,
    # with _cross_theme metadata on the second appearance. Return routing
    # stats for the calibration agent's audit data.
    return {
        'routed_by_target_day': {d: len(arts) for d, arts in to_bank.items()},
        'routed_count': sum(len(arts) for arts in to_bank.values()),
    }


def _in_show_pool(article, pool_links) -> bool:
    """Whether the show can still draw on this article: cached in the pool and not
    dropped at the exclusion choke point as a gate reject."""
    return (article.link in pool_links
            and not (_gate_reject_honoured() and _show_verdict(article)))


def _refresh_bank_row(row: Dict, item: Dict) -> bool:
    """Bring a banked row's gate verdict and content type up to the pool's.

    A fresh ruling (True or False) replaces the stored one; a missing one never erases
    it. Returns True when the row changed.
    """
    changed = False
    verdict = item.get('gate_reject')
    if verdict is not None and row.get('gate_reject') != verdict:
        row['gate_reject'] = verdict
        changed = True
    if row.get('content_type') is None and item.get('content_type'):
        row['content_type'] = item['content_type']
        changed = True
    return changed


def bank_articles_for_all_themes(
    cached_articles: List[Dict],
    schedule_config: Dict,
) -> Dict[str, int]:
    """Bank qualifying articles into the holdover cache for every themed day.

    Called on every run so that by the time a day's podcast generates, its
    holdover pool holds up to a week's worth of pre-scored candidates.
    Articles already present in the holdover (regardless of status) are skipped
    to avoid overwriting USED/SKIPPED annotations set after generation.

    ``holdover_threshold`` is applied to the percentile-normalized score, so it
    means "top (100 - threshold)% of this theme's candidates" rather than a raw
    cutoff that only the broad charters could ever clear.
    """
    theme_cache = load_theme_score_cache()
    schedule = schedule_config.get('schedule', {})
    global_threshold = schedule_config.get('holdover_threshold', 30)
    holdover = load_theme_holdover_cache()
    pool_links = {item['link'] for item in cached_articles}
    normalized = normalize_theme_scores(theme_cache, schedule, pool_links)
    now_iso = datetime.now(timezone.utc).isoformat()
    newly_banked: Dict[str, int] = defaultdict(int)
    honour_reject = _gate_reject_honoured()
    # A row keeps the ruling it was banked with: none at all for the ~19,000 that
    # predate it, and a stale one whenever the rubric moves on. The pool holds the
    # latest ruling, so a banked copy takes it from there; otherwise a story rejected
    # after it was banked comes back out of the bank when its pool entry ages out.
    banked_rows = {(day, a['link']): a for day in schedule for a in holdover.get(day, [])}
    refreshed = 0

    for item in cached_articles:
        url = item['link']
        verdict = item.get('gate_reject')
        for day in schedule:
            row = banked_rows.get((day, url))
            if row is not None and _refresh_bank_row(row, item):
                refreshed += 1
        # A gate reject never airs (podcast_content_exclusion), so banking it would
        # only spend one of a day's bounded bank slots on a story that is dropped on
        # its way out.
        if honour_reject and verdict:
            continue
        for day, cfg in schedule.items():
            threshold = cfg.get('holdover_threshold', global_threshold)
            pct = normalized.get(f"{url}:::{day}")
            if pct is None or pct < threshold:
                continue
            if (day, url) in banked_rows:
                continue
            banked_rows[(day, url)] = row = {
                'link': url,
                'title': item['title'],
                'description': item['description'],
                'summary': item.get('summary', ''),
                'excerpt': item.get('excerpt', ''),
                'pub_date': item['pub_date'],
                'source': item['source'],
                'source_url': item['source_url'],
                'score': item['score'],
                'quality': item.get('quality', 0),
                'local': item.get('local', 0),
                'q_gate': item.get('q_gate'),
                # Carried so the exclusion choke point can judge a banked article:
                # without them a banked op-ed passed the opinion filter and a gate
                # reject came back out of the bank after four weeks.
                'content_type': item.get('content_type'),
                'gate_reject': item.get('gate_reject'),
                'category': item['category'],
                'image': item.get('image'),
                'kite_sources': item.get('kite_sources', 0),
                'kite_context': item.get('kite_context', ''),
                'theme_score': pct,
                # Raw charter output kept alongside the percentile so scale
                # drift stays auditable after normalization hides it.
                'theme_score_raw': (theme_cache.get(f"{url}:::{cfg['label']}") or {}).get('score'),
                'banked_at': now_iso,
            }
            holdover.setdefault(day, []).append(row)
            newly_banked[day] += 1

    if any(newly_banked.values()) or refreshed:
        save_theme_holdover_cache(holdover)
    if refreshed:
        print(f"  📦 Refreshed the gate verdict or content type on {refreshed} banked row(s)")

    total = sum(newly_banked.values())
    if total:
        summary = ', '.join(
            f"{d}: +{n}" for d, n in sorted(newly_banked.items()) if n
        )
        print(f"  📦 Banked {total} articles across all themes ({summary})")
    return dict(newly_banked)


# What curated-podcast-generator reads from feed-podcast-{day}.json. Its own copy
# (FEED_CONTRACT_ITEM_FIELDS / FEED_CONTRACT_FEED_FIELDS in podcast_generator.py)
# degrades the show's run when a key goes missing; this one is pinned against the
# literals below by tests/test_podcast_feed_contract.py, so a rename fails CI here
# first. Every read on that side defaults a missing key, so nothing else would
# notice: without `_is_bonus` every article reads as on-theme.
PODCAST_FEED_CONTRACT = {
    "items": ("id", "url", "title", "summary", "date_published", "authors", "ai_score",
              "_excerpt", "_is_bonus", "_keyword_matches", "_theme_score", "_theme_score_raw",
              "_theme_scores_raw", "_kite_sources", "_kite_context", "_niche"),
    "_podcast": ("theme", "theme_description"),
}


# Fresh Cariboo stories every daily feed carries on top of its theme selection, and
# the most any one outlet may take of them. The show leads its roundup with local
# news whatever the day's theme; the theme-fit floor below drops local civic news on
# a topical day by design, so without this lane a tech day's feed held only the
# local stories that had already aired (2026-10-28: five, all aired that week).
LOCAL_LANE_DEFAULT_SLOTS = 4
LOCAL_LANE_PER_SOURCE = 2
LOCAL_LANE_MAX_AGE_HOURS = 72
# The pool's own local bar (`_pool_quality_ok`). An outlet name is an anchor, so
# without it the Tribune's provincial syndication (a Penticton encampment, the BC
# Ferries CEO, local 0-15) qualified as Cariboo news.
LOCAL_LANE_MIN_LOCAL = 25
# The week lane (`local_lane_week`, the Saturday feed): the show's local day reads the
# whole week, not the last three days, and takes more from each of the few local outlets.
LOCAL_LANE_WEEK_MAX_AGE_HOURS = 168
LOCAL_LANE_WEEK_PER_SOURCE = 4


def select_local_lane(candidates: List, taken_links: set, podcast_shown_cache: Dict,
                      slots: int, local_signals: List[str], week: bool = False) -> List:
    """The most newsworthy recent Cariboo stories not yet aired.

    `candidates` have already passed the content and gate exclusions. A story aired
    in *any* recent episode is skipped, not only today's theme's: the show drops
    anything cited in the last 7 days, so a repeat here fills a lane slot with
    nothing. Ranked on `q_gate`, not recency: newest-first picked a snowfall
    bulletin over the councillors' farewells on 2026-10-28.

    `week` is the local day's lane. By Saturday the weekday episodes have aired the
    week's local news: on 2026-11-14 the feed carried 18 local stories already aired
    and 3 fresh. It reaches back the whole week; a story shown on another day
    stays eligible (shown is not aired: the show airs about a third of a feed, and
    recalls the ones it did air), behind the stories no feed has carried; and a
    BC story with no Cariboo anchor may take a slot the Cariboo leaves empty.
    """
    shown = {key.split(':::', 1)[0] for key in podcast_shown_cache}
    max_age = LOCAL_LANE_WEEK_MAX_AGE_HOURS if week else LOCAL_LANE_MAX_AGE_HOURS
    cutoff = datetime.now(timezone.utc) - timedelta(hours=max_age)
    pool = [a for a in candidates
            if a.link not in taken_links and (week or a.link not in shown)
            and (a.pub_date if a.pub_date.tzinfo else a.pub_date.replace(tzinfo=timezone.utc)) >= cutoff
            and getattr(a, 'local', 0) >= LOCAL_LANE_MIN_LOCAL
            and (week or _has_cariboo_anchor(a, local_signals))]
    pool.sort(key=lambda a: (_has_cariboo_anchor(a, local_signals), a.link not in shown,
                             _podcast_quality(a) or 0, getattr(a, 'local', 0)), reverse=True)
    per_source_cap = LOCAL_LANE_WEEK_PER_SOURCE if week else LOCAL_LANE_PER_SOURCE
    lane, per_source = [], defaultdict(int)
    for article in pool:
        if len(lane) >= slots:
            break
        if per_source[article.source] >= per_source_cap:
            continue
        lane.append(article)
        per_source[article.source] += 1
    return lane


PODCAST_OUTLET_CAP = 3


def cap_podcast_outlets(items_with_score: List[Tuple], local_day: bool = False) -> Tuple[List[Tuple], int]:
    """Keep at most `PODCAST_OUTLET_CAP` items an outlet, best first; returns (kept, dropped).

    Avoids 4+ articles from one outlet in an episode. On the local day
    (`local_lane_week`) a local story is exempt: four papers write the week's Cariboo
    news, and on 2026-11-14 the cap cut 23 local stories from the Saturday feed, 15 of
    them never aired, and kept three already-aired ones a paper.
    """
    counts: Dict[str, int] = defaultdict(int)
    kept, dropped = [], 0
    for score, item in items_with_score:
        outlet = (item.get('authors') or [{}])[0].get('name', '')
        if local_day and (item.get('_local') or 0) >= LOCAL_LANE_MIN_LOCAL:
            kept.append((score, item))
        elif counts[outlet] < PODCAST_OUTLET_CAP:
            kept.append((score, item))
            counts[outlet] += 1
        else:
            dropped += 1
    return kept, dropped


def generate_podcast_feed(theme_name: str, cached_articles: List[Dict], podcast_shown_cache: Dict,
                          reserved_urls: set = None) -> Tuple[set, Optional[Dict]]:
    """Generate a themed podcast feed from weekly cached articles.

    Args:
        theme_name: Day name (e.g., 'monday', 'tuesday')
        cached_articles: List of article dicts from the weekly cache
        podcast_shown_cache: Dict of {"{url}:::{day}": entry} tracking which articles
            have appeared in each day's recent episodes. An article is excluded from
            today's feed only if it was already shown in THIS theme's episode — the
            same article can appear in multiple themed episodes (cross-theme reuse).

    Returns:
        Set of article URLs that were included in the generated feed, so the
        caller can update the shown cache.

    Each theme has associated categories and a custom scoring prompt.
    Articles from the weekly cache are evaluated by Claude for thematic fit,
    then the top articles are selected. Articles from outside the theme categories
    can still appear as bonus picks if they score high enough.
    """
    schedule_config = load_podcast_schedule()
    if not schedule_config or not schedule_config.get('enabled', False):
        return set(), None

    schedule = schedule_config['schedule']

    if theme_name not in schedule:
        print(f"⚠️ No podcast schedule entry for {theme_name}")
        return set(), None

    today = schedule[theme_name]
    theme_categories = today['categories']
    theme_label = today['label']
    theme_description = today.get('theme_description', today.get('description', ''))
    theme_scoring_prompt = today.get('scoring_prompt', '')
    theme_keywords = [kw.lower() for kw in today.get('keywords', [])]
    theme_anti_keywords = [kw.lower() for kw in today.get('anti_keywords', [])]
    max_articles = schedule_config.get('max_articles', 10)
    min_score = today.get('min_score', schedule_config.get('min_score', 25))
    include_bonus = schedule_config.get('include_top_from_other', 0)
    bonus_min_score = schedule_config.get('other_min_score', 70)
    holdover_threshold = today.get('holdover_threshold', schedule_config.get('holdover_threshold', 30))

    # Get API key for theme scoring
    api_key = os.getenv('ANTHROPIC_API_KEY')
    if not api_key:
        print("⚠️ No API key available for theme scoring")
        return set(), None

    # Convert cached article dicts to Article objects
    # Create a simple Article-like class for cached articles
    class CachedArticle:
        def __init__(self, data):
            self.title = data['title']
            self.link = data['link']
            self.description = data['description']
            self.summary = data.get('summary', '') or _clean_text(data['description'], max_chars=300)
            self.excerpt = data.get('excerpt', '') or _clean_text(data['description'], max_chars=600)
            self.pub_date = datetime.fromisoformat(data['pub_date'])
            self.source = data['source']
            self.source_url = data['source_url']
            self.score = data['score']
            # Absent dimensions stay 0 — the podcast composite renormalizes
            # weights over missing dims instead of substituting the interest
            # composite (the old default made Q/R silently equal `score`).
            self.quality = data.get('quality', 0)
            self.relevance = data.get('relevance', 0)
            self.local = data.get('local', 0)
            self.q_gate = data.get('q_gate')
            self.content_type = data.get('content_type')
            self.gate_reject = data.get('gate_reject')
            self.category = data['category']
            self.image = data.get('image')
            self.kite_sources = data.get('kite_sources', 0)
            self.kite_context = data.get('kite_context', '')

    all_cached = [CachedArticle(item) for item in cached_articles]
    all_cached_urls = {a.link for a in all_cached}

    # Stage-by-stage pool composition tracing (PODCAST_POOL_DEBUG=1). "fresh" is
    # anything in the current 7-day weekly cache; "hold" is a cross-week holdover
    # carry-in. A feed whose final selection is 100% hold is a stale feed.
    _pool_debug = os.getenv('PODCAST_POOL_DEBUG') == '1'

    def _dbg(stage: str, items: List) -> None:
        if not _pool_debug:
            return
        links = [getattr(x, 'link', None) if not isinstance(x, tuple) else getattr(x[0], 'link', None)
                 for x in items]
        fresh = sum(1 for l in links if l in all_cached_urls)
        print(f"  🔬 [{theme_name}] {stage:<28} total={len(links):4d} fresh={fresh:4d} hold={len(links) - fresh:4d}")

    # Load cross-week holdover: articles that scored well on this theme in previous
    # runs and were banked for future episodes (28-day retention).
    holdover_cache = load_theme_holdover_cache()
    holdover_raw = holdover_cache.get(theme_name, [])

    def _holdover_eligible(item: Dict) -> bool:
        return (
            item.get('status') != 'USED'  # exclude articles already used in this theme's episode
            and f"{item['link']}:::{theme_name}" not in podcast_shown_cache
            and not _is_aggregator_url(item['link'])
            and item['link'] not in all_cached_urls  # already in 7-day pool
            # Quality floor on the interest-independent signal (q_gate/quality);
            # legacy entries without dims fall back to the stored composite.
            and (item.get('q_gate') or item.get('quality') or item.get('score', 0)) >= LIMITS['min_claude_score']
        )

    holdover_pool = []
    for item in holdover_raw:
        if not _holdover_eligible(item):
            continue
        carried = CachedArticle(item)
        # Percentile recorded when the article was banked. Carried through so the
        # bank can be ranked — and trimmed worst-first — when it has to make room
        # for current-week candidates at the pool cap below.
        carried.banked_theme_score = item.get('theme_score') or 0
        carried.banked_at = item.get('banked_at') or ''
        holdover_pool.append(carried)
    if holdover_pool:
        print(f"  📦 +{len(holdover_pool)} holdover articles from previous weeks")
    _dbg('holdover_pool', holdover_pool)
    _dbg('weekly_cache', all_cached)

    # The theme scoring prompt is the real semantic filter, so score ALL
    # quality-eligible articles — not just those in the day's primary categories.
    # theme_set marks which categories are "primary" for _is_bonus labelling only.
    theme_set = set(theme_categories)
    theme_pool = list(all_cached)

    # Filter by minimum quality: the per-day min_score is a floor on the
    # interest-independent quality signal (q_gate/quality dimension), NOT the
    # personal-interest composite — theme fit is judged by the theme prompt,
    # quality by the gate. Local articles pass on local strength; legacy
    # entries without dims fall back to the stored composite.
    def _pool_quality_ok(a) -> bool:
        if getattr(a, 'local', 0) >= 25:
            return True
        q = _podcast_quality(a)
        return (q if q is not None else a.score) >= min_score

    theme_pool = [a for a in theme_pool if _pool_quality_ok(a)]
    _dbg('after quality filter', theme_pool)

    # Track articles that qualify for this day's pool on upstream quality score
    # alone (not via rescue/holdover), so a theme-fit floor can be applied to
    # them after theme scoring below.
    direct_qualify_links = {a.link for a in theme_pool}

    # Percentile-normalized theme scores: raw charter output is not comparable
    # across themes, so every threshold below reads "top N% of this theme's
    # candidates" instead of an absolute cutoff only broad charters can clear.
    # Ranked over the 7-day pool so stale cache entries don't skew the spread.
    theme_score_cache = load_theme_score_cache()
    theme_pct = normalize_theme_scores(
        theme_score_cache, schedule, {a.link for a in all_cached}
    )

    def _theme_pct(link: str, default: int = 0) -> int:
        return theme_pct.get(f"{link}:::{theme_name}", default)

    # Rescue: include articles below the base threshold when they already rank
    # in this theme's top tier.  These proved their thematic fit even though
    # their general quality score is low (e.g. niche local sources).
    rescued = [
        a for a in all_cached
        if not _pool_quality_ok(a)
        and not _is_aggregator_url(a.link)
        and f"{a.link}:::{theme_name}" not in podcast_shown_cache
        and _theme_pct(a.link) >= holdover_threshold
    ]
    if rescued:
        print(f"  🌾 +{len(rescued)} theme-relevant articles rescued (base score < {min_score})")
        theme_pool.extend(rescued)
    _dbg('after rescue', theme_pool)

    # Merge holdover articles into the pool (already theme-qualified and quality-filtered above)
    theme_pool.extend(holdover_pool)
    _dbg('after holdover merge', theme_pool)

    # Podcast-only subject/type exclusion — see podcast_content_exclusion().
    # Placed here, after fresh + rescued + holdover have merged, because that is
    # the one point every candidate passes through: filtering at intake would
    # bake the rule into the cache, so widening the keyword list would leave
    # every already-banked article uncaught.
    if theme_pool:
        _excl_before = len(theme_pool)
        _excl_reasons: Dict[str, int] = defaultdict(int)
        _kept_pool = []
        for _a in theme_pool:
            _reason = podcast_content_exclusion(_a)
            if _reason:
                _excl_reasons[_reason] += 1
                if _pool_debug:
                    print(f"  \U0001f6ab [{theme_name}] {_reason}: {_a.title[:70]}")
                elif _reason == 'gate_reject':
                    _log_gate_reject(_a)
            else:
                _kept_pool.append(_a)
        theme_pool = _kept_pool
        if _excl_reasons:
            _breakdown = ', '.join(f"{v} {k}" for k, v in sorted(_excl_reasons.items()))
            print(f"  \U0001f6ab Podcast content filter: removed "
                  f"{_excl_before - len(theme_pool)} ({_breakdown})")
        _dbg('after content exclusion', theme_pool)

    # Exclude articles already used in a recent podcast episode.
    # Exception: allow articles shown *earlier today* for *today's theme* back into
    # the pool so the second daily run can do an additive refresh rather than
    # picking from the depleted remainder and overwriting the morning's better feed.
    before_shown_filter = len(theme_pool)
    _today_date_str = datetime.now(timezone.utc).strftime('%Y-%m-%d')

    def _available_for_today(link: str) -> bool:
        # An article is available unless it was already shown in THIS theme's episode.
        # The compound key allows the same article to appear in multiple themed episodes.
        entry = podcast_shown_cache.get(f"{link}:::{theme_name}")
        if entry is None:
            return True
        # Allow it back in if shown earlier today for this same theme (additive refresh)
        return entry.get('shown_at', '').startswith(_today_date_str)

    theme_pool = [a for a in theme_pool if _available_for_today(a.link)]
    shown_excluded = before_shown_filter - len(theme_pool)
    if shown_excluded:
        print(f"  🔄 Excluded {shown_excluded} articles already shown in recent podcast episodes")
    _dbg('after shown filter', theme_pool)

    # Exclude articles whose link goes through a search-engine aggregator
    # (e.g. Google News encoded proxy URLs). These opaque URLs defeat
    # cross-episode deduplication since the same story can have different
    # encoded links on different runs.
    before_agg = len(theme_pool)
    theme_pool = [a for a in theme_pool if not _is_aggregator_url(a.link)]
    agg_excluded = before_agg - len(theme_pool)
    if agg_excluded:
        print(f"  🚫 Excluded {agg_excluded} aggregator-URL articles (e.g. Google News)")
    _dbg('after aggregator filter', theme_pool)
    # Local lane candidates: current-week only, taken before the pool cap and the
    # theme-fit floor can drop them.
    local_lane_candidates = [a for a in theme_pool if a.link in all_cached_urls]

    # Articles banked for other days via theme routing are NOT excluded here.
    # Cross-theme reuse is intentional — the same article may appear in multiple
    # themed episodes with _cross_theme metadata on the second appearance.

    # Cap the pool: keep only the top direct-qualify candidates, ranked by theme
    # fit for a reserved share of the slots and by quality score for the rest
    # (see the two-list fill below). Rescued/holdover articles are exempt from
    # the *quality* sort — they already proved thematic fit via a cached theme
    # score, so sorting by upstream quality score would systematically cut them
    # (that's exactly why they needed rescuing). Scoring them costs nothing
    # extra since their theme score is already cached.
    #
    # They are NOT, however, exempt from the cap itself. The bank grows every run
    # and the exemption used to be unbounded, so once it passed POOL_CAP the
    # direct-qualify allowance `room` fell to zero and no current-week article
    # could enter the pool at all — the episode regenerated purely from holdover
    # and its newest item sat a full week behind the run date. FRESH_POOL_SHARE
    # reserves a floor for current-week candidates; the reserve shrinks to what
    # is actually available, so a genuinely thin week still fills from the bank.
    POOL_CAP = 300
    FRESH_POOL_SHARE = 0.5
    # Share of the direct-qualify allowance held for the strongest theme fits,
    # and the percentile an article must reach to compete for one of those slots.
    THEME_RESERVE_SHARE = 0.4
    THEME_RESERVE_MIN_PCT = 80
    if len(theme_pool) > POOL_CAP:
        rescued_links = {a.link for a in rescued}
        holdover_links = {a.link for a in holdover_pool} - rescued_links
        # Rescued articles are current-week too, so they count toward the fresh
        # side and are never trimmed; only the cross-week bank gives up slots.
        rescued_in_pool = [a for a in theme_pool if a.link in rescued_links]
        from_bank = [a for a in theme_pool if a.link in holdover_links]
        cappable = [a for a in theme_pool
                    if a.link not in rescued_links and a.link not in holdover_links]

        fresh_reserve = min(len(cappable), int(POOL_CAP * FRESH_POOL_SHARE))
        bank_room = max(0, POOL_CAP - len(rescued_in_pool) - fresh_reserve)
        if len(from_bank) > bank_room:
            from_bank.sort(
                key=lambda a: (getattr(a, 'banked_theme_score', 0),
                               getattr(a, 'banked_at', '')),
                reverse=True,
            )
            print(f"  ✂️ Holdover bank trimmed {len(from_bank)} → {bank_room} "
                  f"to reserve {fresh_reserve} pool slots for current-week articles")
            from_bank = from_bank[:bank_room]
        protected = rescued_in_pool + from_bank
        room = max(0, POOL_CAP - len(protected))

        # Fill the direct-qualify allowance from two ranked lists, not one.
        # Ranking solely by a.score is theme-blind by construction — it is the
        # general-interest composite — so on a day whose subject matter sits
        # outside the corpus's high-scoring mainstream, the most on-theme
        # articles are cut here, before theme scoring ever sees them. On
        # 2026-08-30 the Thursday episode was built entirely from articles whose
        # raw charter scores were 10-20, while eight APTN First Nations stories
        # sitting at the 97th-99th theme percentile were dropped for scoring
        # 47-57 upstream against a cutoff of 67. Percentile normalization then
        # rescaled the survivors to look like a 90-100 fit, hiding the failure.
        #
        # Articles with no cached theme score default to percentile 0, so they
        # never take a reserve slot; they compete on quality exactly as before.
        theme_reserve = max(0, int(room * THEME_RESERVE_SHARE))
        on_theme = [a for a in cappable if _theme_pct(a.link) >= THEME_RESERVE_MIN_PCT]
        on_theme.sort(key=lambda a: (_theme_pct(a.link), a.score), reverse=True)
        reserved = on_theme[:theme_reserve]
        reserved_links = {a.link for a in reserved}

        by_quality = [a for a in cappable if a.link not in reserved_links]
        by_quality.sort(key=lambda a: a.score, reverse=True)

        theme_pool = protected + reserved + by_quality[:max(0, room - len(reserved))]
        print(f"  📊 Pool capped at top {room} direct-qualify articles "
              f"({len(reserved)} held for theme fit ≥ p{THEME_RESERVE_MIN_PCT}, "
              f"rest by quality score; +{len(protected)} rescued/holdover exempted)")
    _dbg('after POOL_CAP', theme_pool)

    # Score articles for thematic fit using Claude
    theme_scored = score_articles_for_theme(theme_pool, theme_scoring_prompt, theme_label, api_key)
    theme_scored, contenders_confirmed = confirm_theme_contenders(
        theme_scored, theme_name, theme_scoring_prompt, theme_label, api_key, schedule_config)

    # Fallback: if scoring returned nothing despite having a pool, use quality scores directly
    if not theme_scored and theme_pool:
        print(f"  ⚠️ Theme scoring returned empty for {theme_label}, falling back to quality scores")
        theme_scored = [(article, article.score) for article in theme_pool]

    # Re-rank within the candidate set actually being selected from. This covers
    # holdover articles carried in from earlier weeks, which are absent from the
    # pool-wide ranking above. Raw scores are kept for stats and audit only.
    theme_raw = {a.link: ts for a, ts in theme_scored}
    theme_scored = [
        (article, pct)
        for (article, _), pct in zip(
            theme_scored, percentile_ranks([ts for _, ts in theme_scored])
        )
    ]
    _dbg('after theme scoring', theme_scored)
    if _pool_debug:
        _top = sorted(theme_scored, key=lambda x: x[1], reverse=True)[:max_articles * 3]
        _tf = sum(1 for a, _ in _top if a.link in all_cached_urls)
        print(f"  🔬 [{theme_name}] top-{len(_top)} by theme pct        "
              f"fresh={_tf:4d} hold={len(_top) - _tf:4d}")

    # Theme-fit floor for the direct-qualify path: articles that only entered the
    # pool via the upstream quality score (not rescue/holdover) must also rank
    # above the holdover_threshold percentile — unless they have a keyword hit —
    # so generic high-upstream-score content (e.g. local civic news boosted by
    # the Williams Lake bonus) doesn't crowd out genuinely on-theme picks on
    # its best-scoring but still-weak day.
    filtered_theme_scored = []
    floor_dropped = 0
    for article, theme_score in theme_scored:
        if article.link in direct_qualify_links and theme_score < holdover_threshold:
            kw_text = f"{article.title} {article.description or ''}".lower()
            if _net_keyword_match_count(kw_text, theme_keywords, theme_anti_keywords) == 0:
                floor_dropped += 1
                continue
        filtered_theme_scored.append((article, theme_score))
    if filtered_theme_scored:
        if floor_dropped:
            print(f"  🧹 Dropped {floor_dropped} direct-qualify articles below theme-fit floor "
                  f"({holdover_threshold}) with no keyword match")
        theme_scored = filtered_theme_scored
    elif floor_dropped:
        print(f"  ⚠️ Theme-fit floor would drop all {floor_dropped} candidates for {theme_label}; keeping unfiltered pool")
    _dbg('after theme-fit floor', theme_scored)

    # Keyword boost applies to T (theme dimension) before composite computation.
    # Rural context is no longer a hardcoded penalty — incorporate guidance into
    # the theme's scoring_prompt instead (configurable per day).
    kw_boost_val = schedule_config.get('keyword_boost', 10)
    kw_boost_cap = schedule_config.get('keyword_boost_cap', 5)
    bonus_thematic_boost = schedule_config.get('bonus_thematic_boost', 5)
    bonus_max_per_category = schedule_config.get('bonus_max_per_category', 3)

    _pod_weights = SCORING_WEIGHTS.get('podcast', {})
    _pod_w_q = _pod_weights.get('w_quality', 0.25)
    _pod_w_r = _pod_weights.get('w_relevance', 0.0)
    _pod_w_l = _pod_weights.get('w_local', 0.10)
    _pod_w_t = _pod_weights.get('w_theme', 0.65)

    def _podcast_composite(article, t_adjusted: float) -> int:
        # Use only dimensions that actually exist and renormalize weights over
        # the missing ones. The old `or score` fallback silently substituted
        # the personal-interest composite for Q and R on every Cohere-only,
        # cached, and holdover article — 30%+ of the podcast composite.
        parts = [(_pod_w_t, t_adjusted), (_pod_w_l, getattr(article, 'local', 0))]
        q = _podcast_quality(article)
        if q is not None:
            parts.append((_pod_w_q, q))
        r = getattr(article, 'relevance', 0)
        if _pod_w_r > 0 and r > 0 and not getattr(article, 'cohere_scored', False):
            parts.append((_pod_w_r, r))
        total_w = sum(w for w, _ in parts)
        raw = (sum(w * v for w, v in parts) / total_w) if total_w > 0 else t_adjusted
        return min(100, max(0, round(raw)))

    # Build scored pool: (article, composite_podcast, T_adjusted, T_raw, kw_hits)
    # Signals for deprioritizing legislative procedural milestone items without analysis
    _LEG_MILESTONES = ('second reading', 'third reading', 'first reading', 'royal assent', 'passes committee', 'committee stage')
    _ANALYSIS_SIGNALS = ('analysis', 'breakdown', 'what it means', 'what this means', 'would allow', 'would require', 'impact of', 'what the bill', 'what it does', 'proposes to')
    scored_pool = []
    for article, theme_score in theme_scored:
        kw_text = f"{article.title} {article.description or ''} {getattr(article, 'summary', '') or ''} {getattr(article, 'excerpt', '') or ''}".lower()
        raw_kw_hits = _net_keyword_match_count(kw_text, theme_keywords, theme_anti_keywords)
        kw_hits = min(raw_kw_hits, kw_boost_cap)
        t_adjusted = min(100, theme_score + kw_hits * kw_boost_val) if kw_boost_val > 0 else theme_score
        composite = _podcast_composite(article, t_adjusted)

        # Thin body: articles with < 280 chars of content across all text fields get
        # a composite penalty so they rank below articles with real reporting depth.
        _body_len = max(
            len((article.description or '').strip()),
            len((getattr(article, 'summary', '') or '').strip()),
            len((getattr(article, 'excerpt', '') or '').strip()),
        )
        if _body_len < 280:
            composite = max(0, composite - 15)

        # Legislation-only penalty: pure procedural milestone (passed X reading) with no
        # substantive analysis of what the bill actually does scores lower.
        _leg_text = f"{article.title} {article.description or ''}".lower()
        if (any(m in _leg_text for m in _LEG_MILESTONES)
                and not any(s in _leg_text for s in _ANALYSIS_SIGNALS)):
            composite = max(0, composite - 20)

        scored_pool.append((article, composite, t_adjusted, theme_score, raw_kw_hits))

    # Bank top-ranked articles for future episodes (percentile, same basis as
    # the threshold that will admit them back).
    banked_count = update_theme_holdover(theme_name, theme_label,
                          [(a, ts) for a, _, _, ts, _ in scored_pool],
                          holdover_threshold)

    if theme_keywords:
        # Split into theme-matched (>=1 keyword hit) and bonus candidates.
        # Bonus candidates from the day's primary categories get a small adjacency lift.
        kw_match = [t for t in scored_pool if t[4] > 0]
        non_match = [t for t in scored_pool if t[4] == 0]

        if bonus_thematic_boost:
            non_match = [
                (a, min(100, comp + bonus_thematic_boost) if a.category in theme_set else comp,
                 t_adj, ts, kh)
                for a, comp, t_adj, ts, kh in non_match
            ]

        kw_match.sort(key=lambda x: x[1], reverse=True)
        non_match.sort(key=lambda x: x[1], reverse=True)
        _dbg('kw_match candidates', kw_match)
        _dbg('non_match candidates', non_match)

        # Fill keyword-matched first, then bonus candidates capped per category.
        selected = list(kw_match[:max_articles])
        remaining = max_articles - len(selected)
        # Target ≥70% on-theme: when there are enough keyword-matched articles,
        # cap off-theme filler to 30% so the feed stays thematically coherent.
        if len(selected) >= int(max_articles * 0.70):
            remaining = min(remaining, max(2, int(max_articles * 0.30)))
        if remaining > 0 and non_match:
            category_counts = defaultdict(int)
            leftover = []
            added = 0
            for entry in non_match:
                article = entry[0]
                if added >= remaining or category_counts[article.category] >= bonus_max_per_category:
                    leftover.append(entry)
                    continue
                selected.append(entry)
                category_counts[article.category] += 1
                added += 1
            if remaining - added > 0:
                selected.extend(leftover[:remaining - added])

        selected.sort(key=lambda x: x[1], reverse=True)
        # theme_articles: (article, composite_podcast, T_raw)
        theme_articles = [(a, comp, ts) for a, comp, _, ts, _ in selected]
    else:
        scored_pool.sort(key=lambda x: x[1], reverse=True)
        theme_articles = [(a, comp, ts) for a, comp, _, ts, _ in scored_pool[:max_articles]]
    _dbg('SELECTED (theme_articles)', theme_articles)

    # Optionally include top articles from other categories as bonus picks
    # with theme-aware scoring for diversity
    bonus_entries = []
    if include_bonus > 0:
        # Collect all non-theme articles that meet minimum score
        other = []
        for article in all_cached:
            if article.category not in theme_set and article.score >= bonus_min_score \
                    and not _is_aggregator_url(article.link):
                other.append((article, article.category))

        theme_urls = {a.link for a, _, _ in theme_articles}
        other_filtered = [
            (a, c) for a, c in other
            if a.link not in theme_urls and f"{a.link}:::{theme_name}" not in podcast_shown_cache
        ]

        if other_filtered:
            # Score bonus articles for thematic fit
            other_articles = [a for a, _ in other_filtered]
            other_scored = score_articles_for_theme(other_articles, theme_scoring_prompt, theme_label, api_key)

            # Build scored list with category info
            scored_other = []
            cat_lookup = {a.link: c for a, c in other_filtered}
            for article, theme_score in other_scored:
                cat = cat_lookup.get(article.link, 'news')
                scored_other.append((article, theme_score, cat))

            # Sort by theme score descending
            scored_other.sort(key=lambda x: x[1], reverse=True)

            # Apply category diversity: cap each category in bonus set to prevent dominance
            max_per_category = schedule_config.get('bonus_max_per_category', 2)
            category_counts = defaultdict(int)

            for article, theme_score, cat in scored_other:
                # Check category cap
                if category_counts[cat] >= max_per_category:
                    continue

                bonus_composite = _podcast_composite(article, theme_score)
                bonus_entries.append((article, bonus_composite, theme_score))
                category_counts[cat] += 1

                if len(bonus_entries) >= include_bonus:
                    break

    all_entries = theme_articles + bonus_entries

    lane_week = bool(today.get('local_lane_week', False))
    local_lane = select_local_lane(
        local_lane_candidates, {a.link for a, _, _ in all_entries}, podcast_shown_cache,
        today.get('local_lane_slots',
                  schedule_config.get('local_lane_slots', LOCAL_LANE_DEFAULT_SLOTS)),
        [s.lower() for s in FILTERS.get('local_signals', [])], week=lane_week,
    )
    if local_lane:
        print(f"  📍 Local lane: +{len(local_lane)} "
              f"{'Cariboo and BC stories from the week' if lane_week else 'fresh Cariboo stories'}")
        all_entries += [(a, _podcast_composite(a, _theme_pct(a.link)), _theme_pct(a.link))
                        for a in local_lane]
    _dbg('FINAL (incl. bonus)', all_entries)

    if not all_entries:
        print(f"🎙️ Podcast feed ({theme_label}): no articles met criteria")
        return set(), None

    # Local BC sources that should never be marked _is_bonus on the Saturday feed
    LOCAL_BC_SOURCES = {
        "Williams Lake Tribune", "Quesnel Cariboo Observer", "100 Mile Free Press",
        "My Cariboo Now", "My East Kootenay Now", "CFJC Today Kamloops", "CBC Kamloops",
    }

    # Build the JSON Feed with podcast-specific metadata
    feed_config = FEEDS_CONFIG['feeds'].get('podcast', {})
    feed_filename = f"feed-podcast-{theme_name}.json"

    # Compute bonus_count for metadata using keyword-based logic
    def _is_bonus_article(article: object) -> bool:
        text = f"{article.title} {article.description or ''} {getattr(article, 'summary', '') or ''} {getattr(article, 'excerpt', '') or ''}".lower()
        kw_hits = _net_keyword_match_count(text, theme_keywords, theme_anti_keywords)
        if kw_hits > 0:
            return False
        # Local BC sources are never bonus on Saturday regardless of keyword score
        if theme_name == "saturday" and article.source in LOCAL_BC_SOURCES:
            return False
        return True

    bonus_count = sum(1 for a, _, _ in all_entries if _is_bonus_article(a))
    feed = {
        "version": "https://jsonfeed.org/version/1.1",
        "title": f"🎙️ {theme_label}",
        "home_page_url": FEEDS_CONFIG['base_url'],
        "feed_url": f"{FEEDS_CONFIG['base_url']}/{feed_filename}",
        "description": f"{theme_description} - {feed_config.get('description', 'Themed podcast feed from weekly articles')}",
        "icon": f"{FEEDS_CONFIG['base_url']}/favicon.ico",
        "authors": [{"name": FEEDS_CONFIG['author']}],
        "language": "en",
        "_podcast": {
            "theme": theme_label,
            "theme_description": theme_description,
            "theme_categories": theme_categories,
            "theme_scoring_prompt": theme_scoring_prompt,
            "day": theme_name,
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "article_count": len(all_entries),
            "bonus_count": bonus_count,
            "scoring_method": "claude_theme_evaluation_weekly_cache"
        },
        "items": []
    }

    items_with_score = []
    for article, composite_podcast, theme_score in all_entries:
        text = f"{article.title} {article.description or ''} {getattr(article, 'summary', '') or ''} {getattr(article, 'excerpt', '') or ''}".lower()
        kw_matches = _net_keyword_match_count(text, theme_keywords, theme_anti_keywords)
        is_bonus = _is_bonus_article(article)
        clean_desc = _clean_scraped_text(_strip_markdown_links(article.description or ""))
        has_source_in_title = (article.title.startswith(f"[{article.source}]")
                               or article.source in article.title)
        _item_body_len = max(
            len((article.description or '').strip()),
            len((getattr(article, 'summary', '') or '').strip()),
            len((getattr(article, 'excerpt', '') or '').strip()),
        )

        # Collect tags first (needed for badge)
        pod_tags: List[str] = []
        subscriber_label = SUBSCRIBER_ACCESS.get(article.source)
        if subscriber_label:
            pod_tags.append("subscriber-access")

        _us_scope = us_policy_scope(article.title, article.description or "")
        if _us_scope:
            pod_tags.append("us-policy")

        badge = _make_score_badge(
            score=article.score,
            quality=getattr(article, 'quality', article.score),
            relevance=getattr(article, 'relevance', article.score),
            local_score=getattr(article, 'local', 0),
            content_type=getattr(article, 'content_type', None),
            tags=pod_tags,
            composite_score=composite_podcast,
            theme_score=theme_score,
            kw_matches=kw_matches,
            is_bonus=is_bonus,
            podcast_days=[theme_name],
            article_url=article.link,
        )

        # badge → description (the hero image is the item's `image`)
        content_html = badge + clean_desc

        item = {
            "id": article.link,
            "url": article.link,
            "title": article.title if has_source_in_title else f"[{article.source}] {article.title}",
            "content_html": content_html,
            "summary": _clean_scraped_text(
                getattr(article, 'summary', '') or _clean_text(article.description, max_chars=300)
            ),
            "_excerpt": getattr(article, 'excerpt', '') or _clean_text(article.description, max_chars=600),
            "date_published": _published_iso(article.pub_date),
            "authors": [{"name": article.source, "url": article.source_url}],
            "ai_score": article.score,
            "_quality": getattr(article, 'quality', article.score),
            "_relevance": getattr(article, 'relevance', article.score),
            "_local": getattr(article, 'local', 0),
            "_theme_score": theme_score,
            # Charter's own 0-100 output, kept alongside the percentile because
            # normalization rescales the top of a collapsed distribution to
            # 90-100 and so cannot show scale drift. validate_podcast_feeds.py
            # reports on this field against a per-theme floor (the scales are
            # not comparable across themes — see its RAW_FIT_FLOORS).
            "_theme_score_raw": theme_raw.get(article.link),
            # The same raw fit for every day the story was scored against (day ->
            # 0-100; today's is `_theme_score_raw`), so the show can hold a story
            # for the day whose charter it fits far better.
            "_theme_scores_raw": {**theme_raw_by_day(article.link, schedule, theme_score_cache),
                                  **({theme_name: theme_raw[article.link]}
                                     if article.link in theme_raw else {})},
            # Outlets behind a Kagi News cluster (0 = one outlet): its `_excerpt` is
            # a researched multi-source body the show uses as-is.
            "_kite_sources": getattr(article, 'kite_sources', 0),
            # The cluster's research beyond the body ("Where:", "Perspective:",
            # "Quote:", "Timeline:", "Background:" lines; '' for an ordinary article).
            "_kite_context": getattr(article, 'kite_context', ''),
            "_composite_podcast": composite_podcast,
            "_keyword_matches": kw_matches,
            "_category": article.category,
            "_source_category": article.category,
            "_is_bonus": is_bonus,
            # A niche-interest outlet (`source_types.niche`): the show airs about one a
            # week, as the roundup's closer.
            "_niche": is_niche_source(article.source),
            **({"_thin_body": True} if _item_body_len < 280 else {}),
        }

        item["image"] = _item_image(article)

        if _us_scope:
            item["_us_policy"] = True
            item["_us_policy_scope"] = _us_scope

        if pod_tags:
            item["tags"] = pod_tags

        if subscriber_label:
            apply_subscriber_links(item, article, subscriber_label)

        # Mark articles that previously appeared in a different theme's episode
        prior_appearances = [
            v for k, v in podcast_shown_cache.items()
            if k.startswith(f"{article.link}:::") and v.get('day') != theme_name
        ]
        if prior_appearances:
            prior = max(prior_appearances, key=lambda x: x['shown_at'])
            prior_day = prior.get('day', '')
            prior_label = schedule.get(prior_day, {}).get('label', prior_day)
            item['_cross_theme'] = {
                'day': prior_day,
                'label': prior_label,
                'shown_at': prior['shown_at']
            }
        items_with_score.append((composite_podcast, item))

    items_with_score.sort(key=lambda x: x[0], reverse=True)

    items_with_score, _items_dropped_source = cap_podcast_outlets(items_with_score, lane_week)
    if _items_dropped_source:
        print(f"  ✂️ Source cap ({PODCAST_OUTLET_CAP}/outlet): dropped {_items_dropped_source} excess articles")

    feed["items"] = [item for _, item in items_with_score]

    write_feed(feed, feed_filename)

    avg_theme_score = sum(ts for _, _, ts in theme_articles) / len(theme_articles) if theme_articles else 0
    avg_final_score = sum(cp for _, cp, _ in all_entries) / len(all_entries) if all_entries else 0
    # Raw charter mean over the selected set. Percentiles are uniform by
    # construction, so only this can reveal a charter drifting off-scale.
    selected_raw = [theme_raw[a.link] for a, _, _ in theme_articles if a.link in theme_raw]
    avg_theme_raw = sum(selected_raw) / len(selected_raw) if selected_raw else 0
    cross_cat = bonus_count
    print(f"🎙️ Podcast feed {theme_name} ({theme_label}): {len(all_entries)} articles (avg theme score: {avg_theme_score:.1f}, {cross_cat} cross-category)")

    feed_stats = {
        'article_count': len(all_entries),
        'bonus_count': bonus_count,
        'mean_final_score': round(avg_final_score, 1),
        'mean_theme_score': round(avg_theme_score, 1),
        'mean_theme_score_raw': round(avg_theme_raw, 1),
        'contenders_confirmed': contenders_confirmed,
        'relative_scaled': True,
        'banked_count': banked_count,
    }
    return {a.link for a, _, _ in all_entries}, feed_stats


def generate_opml():
    """Generate OPML file with all category feeds and podcast feeds"""
    import xml.etree.ElementTree as ET

    opml = ET.Element('opml', version='1.0')
    head = ET.SubElement(opml, 'head')
    ET.SubElement(head, 'title').text = "Curated Feeds"
    ET.SubElement(head, 'dateCreated').text = datetime.now().strftime('%a, %d %b %Y %H:%M:%S GMT')

    body = ET.SubElement(opml, 'body')

    # Add category feeds
    category_folder = ET.SubElement(body, 'outline', {
        'text': 'Category Feeds',
        'title': 'Category Feeds'
    })

    for cat_key, cat_config in CATEGORIES.items():
        feed_title = f"{cat_config['emoji']} {cat_config['name']}"
        # Every outline is declared type="rss", so point at the real RSS mirror
        # wherever one exists — a reader that only speaks XML cannot do
        # anything with the JSON URL it would otherwise be handed.
        ext = 'xml' if FEEDS_CONFIG['feeds'].get(cat_key, {}).get('rss') else 'json'
        feed_url = f"{FEEDS_CONFIG['base_url']}/feed-{cat_key}.{ext}"

        ET.SubElement(category_folder, 'outline', {
            'type': 'rss',
            'text': feed_title,
            'title': feed_title,
            'xmlUrl': feed_url,
            'htmlUrl': FEEDS_CONFIG['base_url']
        })

    # Add podcast feeds
    schedule_config = load_podcast_schedule()
    if schedule_config and schedule_config.get('enabled', False):
        podcast_folder = ET.SubElement(body, 'outline', {
            'text': '🎙️ Themed Podcast Feeds',
            'title': '🎙️ Themed Podcast Feeds'
        })

        for day_name, day_config in schedule_config['schedule'].items():
            feed_title = f"🎙️ {day_config['label']}"
            feed_url = f"{FEEDS_CONFIG['base_url']}/feed-podcast-{day_name}.json"

            ET.SubElement(podcast_folder, 'outline', {
                'type': 'rss',
                'text': feed_title,
                'title': feed_title,
                'xmlUrl': feed_url,
                'htmlUrl': FEEDS_CONFIG['base_url']
            })

    tree = ET.ElementTree(opml)
    ET.indent(tree)  # the file is downloaded and read by hand; keep it legible
    tree.write('curated-feeds.opml', encoding='utf-8', xml_declaration=True)
    print("✅ Generated OPML file: curated-feeds.opml")


def _feed_item_terms(item: Dict) -> frozenset:
    """Title term set of a written feed item, without the 🔓 and [Source] prefixes."""
    raw_title = re.sub(r'^(?:🔓\s*)+', '', item.get('title', ''))
    return _term_set(re.sub(r'^\[.*?\]\s*', '', raw_title).lower())


def _overlaps_story(terms: frozenset, others: List[frozenset]) -> bool:
    """Whether ``terms`` tells the same story as any of ``others`` (feed-merge thresholds)."""
    min_terms = LIMITS.get('feed_merge_min_terms', 2)
    threshold = LIMITS.get('feed_merge_overlap_threshold', 0.50)
    if len(terms) < min_terms:
        return False
    return any(
        len(other) >= min_terms
        and _story_overlap(terms, other) >= threshold
        and len(terms & other) >= min_terms
        for other in others
    )


def _retained_is_fresh(item: Dict, new_urls: Set[str], new_term_sets: List[frozenset]) -> bool:
    """Whether a retained feed item survives beside this run's new articles.

    It does not when a new article has its URL, or tells the same story under
    the feed-merge thresholds — that keeps one story from accumulating across
    runs within the retention window.
    """
    item_url = item_source_link(item)
    if item_url in new_urls:
        return False
    if _story_dedup_exempt((item.get('authors') or [{}])[0].get('name', ''), item.get('title', '')):
        return True
    if '/weekly-report-' in item_url:
        # Weekly "State of the Feed" meta-article. Its title is short and
        # generic ("State of the Feed — Week of <Month> <year>"), so the
        # containment-similarity check false-positives against any ordinary
        # headline sharing two of those terms (e.g. a month/year date). It isn't
        # a news story that can duplicate one, so it's exempt from story-overlap
        # dedup entirely.
        return True
    return not _overlaps_story(_feed_item_terms(item), new_term_sets)


# ---------------------------------------------------------------------------
# Kagi News coverage: which clusters reached a feed, and the daily digest of the rest
# ---------------------------------------------------------------------------
# Outcomes, in the order they are tested. The first three mean the reader saw the
# story; the rest are misses, each named for the stage that dropped it.
KITE_SEEN_OUTCOMES = ('published', 'already_shown')
KITE_MISS_OUTCOMES = ('dedup', 'gate_reject', 'show_only', 'ranked_out')
# The single digest item of 2026-11-07..11-28. Its stories are feed items now
# (select_also_in_the_news); the prefix stays so a leftover digest is dropped, never retained.
DIGEST_ID_PREFIX = 'https://news.kagi.com/#digest-'
ALSO_IN_NEWS_TAG = 'also-in-the-news'
ALSO_IN_NEWS_LANE = 'also_in_news'   # the exposure ledger's mark, read by the audit
ALSO_IN_NEWS_CREDIT = 'Also in the news'
# Digest clicks (the podcast repo's cloudflare/clicks Worker, producer-approved 2026-11-20).
# With system.json -> clicks.base_url and the CLICKS_KEY secret both set, each digest link
# goes through the Worker, which notes the click and forwards to the story, and the nightly
# copies the clicks into CLICKS_DIR: beside the ratings, never as ratings. Either one unset:
# plain links, nothing read. The signature must match the Worker's sign().
CLICKS_DIR = str(config_loader.private_path('feedback/clicks'))
CLICKS_MAX_URL_CHARS = 900       # the Worker's cap: the URL rides in 1 KB of KV metadata
CLICKS_MAX_CATEGORY_CHARS = 80   # the Worker trims the category to this before checking
CLICKS_FETCH_TIMEOUT = 20
CLICKS_MAX_PAGES = 5             # 1000 clicks a page; the Worker keeps 60 days
# Feed-article clicks (phase 1 of a click training signal, 2026-11-24). The feeds listed in
# system.json -> clicks.feeds send each item's `url` through the same Worker, under the
# category `feed:<feed>` so the audit can tell them from the digest's Kite labels. The
# exposure ledger records what each feed offered (a click with nothing to compare against
# trains nothing); the nightly joins every click to its ledger entry. Podcast feeds are never
# wrapped: the show reads their links.
CLICK_FEED_PREFIX = 'feed:'
CLICK_EXPOSURE_FILE = os.path.join(CLICKS_DIR, 'exposure.json')
CLICK_EXPOSURE_KEEP_DAYS = 28    # after an article last sat in a feed


def _clicks_config() -> Tuple[str, str]:
    """(Worker base URL, CLICKS_KEY), or ('', '') unless both are set."""
    base = str((SYSTEM.get('clicks') or {}).get('base_url') or '').rstrip('/')
    key = ''.join(os.environ.get('CLICKS_KEY', '').split())  # as the deploy trims it: a pasted newline
    return (base, key) if base and key else ('', '')


def _click_signature(key: str, url: str, category: str, day: str) -> str:
    """The Worker's sign(): HMAC-SHA256 over url, category and day, first 32 hex characters."""
    return hmac.new(key.encode(), f'{url}\n{category}\n{day}'.encode(), hashlib.sha256).hexdigest()[:32]


def _digest_href(link: str, category: str, day: str, base: str, key: str) -> str:
    """A digest story's link: through the click Worker when configured, else the story itself."""
    if not base or not link.lower().startswith('https://') or len(link) > CLICKS_MAX_URL_CHARS:
        return link
    category = category[:CLICKS_MAX_CATEGORY_CHARS]
    return f"{base}/go?" + urlencode({'u': link, 'c': category, 'd': day,
                                      's': _click_signature(key, link, category, day)})


def _click_feeds() -> Set[str]:
    """The category feeds whose item links go through the click Worker (system.json -> clicks.feeds)."""
    return {str(k) for k in ((SYSTEM.get('clicks') or {}).get('feeds') or [])}


def apply_click_tracking(item: Dict, feed_key: str, day: str, base: str, key: str) -> Optional[str]:
    """Send a feed item's link through the click Worker; the URL it forwards to, or None if left plain.

    The Worker forwards to what the reader would have opened (the publisher's page, or an
    apple.news link). The publisher URL stays recoverable through ``item_source_link()``:
    ``external_url`` keeps it, unless Apple News already put it there.
    """
    target = item.get('url') or ''
    href = _digest_href(target, CLICK_FEED_PREFIX + feed_key, day, base, key)
    if href == target:
        return None
    item.setdefault('external_url', target)
    item['url'] = href
    return target


def record_click_exposure(exposure: Dict[str, Dict], target: str, item: Dict, feed_key: str,
                          position: int, day: str) -> None:
    """Note that a feed offered an article today, with what a click model would key on.

    ``exposure`` maps canonical forwarded URL -> entry. An article counts once a day however
    many runs write it; ``best_pos`` is its highest place in the feed (0 = top).
    """
    relevance = item.get('_relevance')
    authors = item.get('authors') or [{}]
    entry = exposure.setdefault(canonicalize_url(target), {
        'first': day, 'last': '', 'days': 0, 'best_pos': position})
    if entry['last'] != day:
        entry['days'] += 1
        entry['last'] = day
    entry.update({
        'link': item_source_link(item),
        'source': authors[0].get('name') or '',
        'feed': entry.get('feed') or feed_key,
        'content_type': item.get('_content_type'),
        'relevance_band': int(relevance) // 20 if isinstance(relevance, (int, float)) else None,
        'best_pos': min(entry['best_pos'], position),
    })
    if item.get('_also_in_news'):
        # The audit's "Also in the news" click-through reads these two.
        entry.update({'lane': ALSO_IN_NEWS_LANE, 'kite_label': item.get('_kite_label') or ''})


def load_click_exposure(path: str = CLICK_EXPOSURE_FILE) -> Dict[str, Dict]:
    """The exposure ledger; empty when absent or unreadable, like every cache."""
    try:
        with open(path, encoding='utf-8') as f:
            data = json.load(f)
    except (OSError, ValueError):
        return {}
    return {k: v for k, v in data.items() if isinstance(v, dict)} if isinstance(data, dict) else {}


def save_click_exposure(exposure: Dict[str, Dict], day: str, path: str = CLICK_EXPOSURE_FILE,
                        keep_days: int = CLICK_EXPOSURE_KEEP_DAYS) -> int:
    """Write the ledger without the articles that left the feeds ``keep_days`` ago; how many are kept."""
    cutoff = (datetime.strptime(day, '%Y-%m-%d') - timedelta(days=keep_days)).strftime('%Y-%m-%d')
    kept = {k: v for k, v in exposure.items() if str(v.get('last', '')) >= cutoff}
    os.makedirs(os.path.dirname(path) or '.', exist_ok=True)
    atomic_write_json(path, kept, separators=(',', ':'), sort_keys=True)
    return len(kept)


def _click_host(url: str) -> str:
    host = (urlparse(url).hostname or '').lower()
    return host[4:] if host.startswith('www.') else host


def fetch_digest_clicks(clicks_dir: str = CLICKS_DIR,
                        exposure: Optional[Dict[str, Dict]] = None) -> int:
    """Copy the Worker's new clicks into clicks_dir/<YYYY-MM>.json; how many were new.

    Rows are {at, url, category, digest_date}. A click on a feed article (category
    ``feed:<feed>``) also carries ``article``: its exposure-ledger entry (source, content
    type, relevance band, best position, days offered), when the ledger still has it.
    ``exposure`` is the nightly's in-memory ledger; without one it is read from clicks_dir.
    Reads from the newest click already saved, so a missed night is picked up the next
    (the Worker keeps 60 days). Never fails the run: a read that goes wrong writes nothing
    and says so.
    """
    base, key = _clicks_config()
    if not base:
        if (SYSTEM.get('clicks') or {}).get('base_url'):
            print("⚠️  Digest clicks: clicks.base_url is set but CLICKS_KEY is not; links stay plain")
        return 0
    try:
        if exposure is None:
            exposure = load_click_exposure(os.path.join(clicks_dir, os.path.basename(CLICK_EXPOSURE_FILE)))
        months = sorted(glob.glob(os.path.join(clicks_dir, '????-??.json')))
        since = max((r.get('at', '') for r in _read_click_rows(months[-1])), default='') if months else ''
        new: List[Dict] = []
        for _ in range(CLICKS_MAX_PAGES):
            resp = requests.get(f'{base}/clicks', params={'since': since},
                                headers={'Authorization': f'Bearer {key}'},
                                timeout=CLICKS_FETCH_TIMEOUT)
            resp.raise_for_status()
            body = resp.json()
            rows = [{'at': r['at'], 'url': str(r.get('u', ''))[:CLICKS_MAX_URL_CHARS],
                     'category': str(r.get('c', ''))[:CLICKS_MAX_CATEGORY_CHARS],
                     'digest_date': str(r.get('d', ''))[:10]}
                    for r in body.get('clicks', [])
                    if isinstance(r, dict) and isinstance(r.get('at'), str) and r['at'] > since]
            for row in rows:
                entry = exposure.get(canonicalize_url(row['url'])) if row['category'].startswith(CLICK_FEED_PREFIX) else None
                if entry:
                    row['article'] = entry
            new += rows
            if not body.get('more') or not rows:
                break
            since = max(r['at'] for r in rows)
    except Exception as e:  # ponytail: the clicks are evidence, never worth a failed nightly
        print(f"⚠️  Digest clicks not read: {e}")
        return 0
    by_month: Dict[str, List[Dict]] = defaultdict(list)
    for row in new:
        by_month[row['at'][:7]].append(row)
    for month, rows in by_month.items():
        path = os.path.join(clicks_dir, f'{month}.json')
        merged = {(r['at'], r['url']): r for r in _read_click_rows(path) + rows}
        os.makedirs(clicks_dir, exist_ok=True)
        atomic_write_json(path, sorted(merged.values(), key=lambda r: r['at']), indent=1)
    if new:
        print(f"🖱️  Digest clicks: {len(new)} new, saved to {clicks_dir}/")
    return len(new)


def _read_click_rows(path: str) -> List[Dict]:
    try:
        with open(path, encoding='utf-8') as f:
            rows = json.load(f)
        return [r for r in rows if isinstance(r, dict) and isinstance(r.get('at'), str)]
    except (OSError, ValueError, TypeError):
        return []


def _is_digest_item(item: Dict) -> bool:
    """Whether a written feed item is a Kagi News digest, not an article."""
    return str(item.get('id', '')).startswith(DIGEST_ID_PREFIX)


def _published_title_terms(title: str) -> frozenset:
    return _term_set(re.sub(r'^\[.*?\]\s*', '', re.sub(r'^(?:🔓\s*)+', '', title or '')).lower())


def kite_coverage(kite_articles: List[Article], published: List, unique_hashes: Set[str],
                  new_hashes: Set[str]) -> List[Tuple[Article, str]]:
    """Each Kagi News cluster of this run with what became of it.

    `published` is everything the category feeds carry after the merge (this run's
    articles and retained items alike). A cluster counts as published when its link
    or its story (feed-merge thresholds) is in one, so an outlet's version of the
    same event counts. Otherwise it is named for the stage that dropped it:
    `already_shown` (shown on an earlier run), `dedup` (lost to another version that
    then did not ship), `gate_reject` (the gate's "x"), `show_only` (a `[show]` line
    in a feed that honours it), `ranked_out` (filtered or out-ranked for a slot).
    """
    urls = {canonicalize_url(getattr(a, 'link', '') or '') for a in published}
    term_sets = [_published_title_terms(getattr(a, 'title', '')) for a in published]
    outcomes: List[Tuple[Article, str]] = []
    for k in kite_articles:
        if canonicalize_url(k.link) in urls or _overlaps_story(k.title_terms, term_sets):
            outcome = 'published'
        elif k.url_hash not in unique_hashes:
            outcome = 'dedup'
        elif k.url_hash not in new_hashes:
            outcome = 'already_shown'
        elif k.gate_reject:
            outcome = 'gate_reject'
        elif _feed_rejects(k):
            outcome = 'show_only'
        else:
            outcome = 'ranked_out'
        outcomes.append((k, outcome))
    return outcomes


def kite_coverage_stats(outcomes: List[Tuple[Article, str]], digest_count: int,
                        listed: Optional[List[Tuple[str, str]]] = None) -> Dict:
    """Counts only (run_stats holds no article text): every cluster and the headlines.

    `listed` is the digest's (Kite category, outlet host) per story, the denominators
    of the audit's digest click-through.
    """
    min_sources = SYSTEM.get('kagi_news', {}).get('headline_min_sources', 15)
    every = Counter(o for _, o in outcomes)
    heads = Counter(o for k, o in outcomes if k.kite_sources >= min_sources)
    return {
        'clusters': len(outcomes),
        'by_outcome': dict(every),
        'headline_min_sources': min_sources,
        'headlines': sum(heads.values()),
        'headline_by_outcome': dict(heads),
        'headline_missed': sum(heads[o] for o in KITE_MISS_OUTCOMES),
        'digest_items': digest_count,
        'digest_by_label': dict(Counter(label for label, _ in listed or [])),
        'digest_by_host': dict(Counter(host for _, host in listed or [])),
    }


def _same_kite_event(a: Article, b: Article) -> bool:
    """Whether two Kite clusters report one event: shared outlet links, or the same headline story."""
    la, lb = getattr(a, 'kite_links', frozenset()), getattr(b, 'kite_links', frozenset())
    if la and lb and len(la & lb) >= max(3, 0.2 * min(len(la), len(lb))):
        return True
    return _overlaps_story(a.title_terms, [b.title_terms])


def select_also_in_the_news(outcomes: List[Tuple[Article, str]],
                            in_feed: Optional[List] = None) -> List[Article]:
    """The widely covered news clusters no feed carried, as articles for the news feed.

    The reader's catch-up in place of a general news site: news-mapped Kite clusters
    with at least `min_sources` outlets that were not published and not already shown,
    most widely covered first. Gate junk ("x") stays out; a `[show]` match is in, since
    those lines are for the podcast. Each pick is marked `also_in_news`, and the feed
    item opens with the outlet count and the Kagi News credit (CC BY-NC,
    `_also_in_news_credit`). Costs nothing: the summaries are Kite's own. `in_feed` is the news feed's retained items: a story an
    earlier night already added is not added twice.
    """
    cfg = SYSTEM.get('kagi_news', {}).get('digest') or {}
    if not cfg.get('enabled', False):
        return []
    feed = cfg.get('category', 'news')
    min_sources = int(cfg.get('min_sources', 3))
    in_feed = in_feed or []
    feed_urls = {canonicalize_url(getattr(a, 'link', '') or '') for a in in_feed}
    feed_terms = [_published_title_terms(getattr(a, 'title', '')) for a in in_feed]
    candidates = sorted((k for k, o in outcomes
                         if o in ('dedup', 'show_only', 'ranked_out')
                         and k.kite_feed == feed and k.kite_sources >= min_sources
                         and canonicalize_url(k.link) not in feed_urls
                         and not _overlaps_story(k.title_terms, feed_terms)),
                        key=lambda k: k.kite_sources, reverse=True)
    # Kite files one event under several categories (World and USA, World and Europe)
    # with different headlines. Two such clusters share outlet URLs (32 and 49 on
    # 2026-11-07; unrelated ones 0), so the most widely covered telling stands for the rest.
    picks: List[Article] = []
    for k in candidates:
        if len(picks) >= int(cfg.get('max_items', 15)):
            break
        if not any(_same_kite_event(k, p) for p in picks):
            picks.append(k)
    for k in picks:
        k.also_in_news = True
    return picks


def _also_in_news_credit(article) -> str:
    """The line an "Also in the news" item opens with: why it is there, and Kagi's credit."""
    outlets = getattr(article, 'kite_sources', 0)
    return (f"<p><small>📰 {ALSO_IN_NEWS_CREDIT}"
            + (f" · {outlets} outlets" if outlets else '')
            + f" · {html_escape(getattr(article, 'kite_label', '') or 'Kagi News')}"
            + " · summary by Kagi News (CC BY-NC)</small></p>\n")


def _print_kite_coverage(outcomes: List[Tuple[Article, str]], stats: Dict) -> None:
    """The run log's view of the headline misses, titles included (run_stats has none)."""
    if not outcomes:
        return
    print(f"\n📰 Kagi News coverage: {stats['by_outcome'].get('published', 0)} of "
          f"{stats['clusters']} clusters published; headlines (≥{stats['headline_min_sources']} "
          f"outlets): {stats['headline_missed']} of {stats['headlines']} missed; "
          f"also in the news: {stats['digest_items']}")
    missed = sorted(((k, o) for k, o in outcomes
                     if o in KITE_MISS_OUTCOMES and k.kite_sources >= stats['headline_min_sources']),
                    key=lambda ko: ko[0].kite_sources, reverse=True)
    for k, o in missed[:12]:
        print(f"   · {o:<11} {k.kite_sources:>3} outlets [{k.kite_label}] {k.title[:80]}")


def _article_from_scrape(local_entry: Dict) -> 'Article':
    """Build a `local` Article from one scrape_local_news() entry."""
    article = Article(_AttrDict(local_entry), local_entry['source'], local_entry['base_url'])
    article.description = local_entry['description']  # kept even when it reads as a tagline
    article.summary = local_entry.get('summary', '') or _clean_text(local_entry['description'], max_chars=300)
    article.excerpt = local_entry.get('excerpt', '') or _clean_text(local_entry['description'], max_chars=600)
    article.image = local_entry.get('image')
    article.score = LIMITS['local_priority_score']
    article.category = 'local'
    return article


def main():
    api_key = os.getenv('ANTHROPIC_API_KEY')
    if not api_key:
        print("❌ Error: ANTHROPIC_API_KEY environment variable not set")
        sys.exit(1)

    run_timestamp = datetime.now(timezone.utc).isoformat()
    run_stats: Dict = {
        'run_id': run_timestamp,
        'timestamp': run_timestamp,
        'slot': 'morning' if datetime.now(timezone.utc).hour < 12 else 'evening',
    }

    opml_path = sys.argv[1] if len(sys.argv) > 1 else 'feeds.opml'
    feeds = parse_opml(opml_path)

    lookback_hours = SYSTEM['lookback_hours']
    cutoff_date = datetime.now(timezone.utc) - timedelta(hours=lookback_hours)
    print(f"\n📥 Fetching articles from last {lookback_hours} hours...")

    global _apple_news_cache
    _apple_news_cache = load_apple_news_cache()

    _feed_http_cache.load()
    # Feeds relocated or retired by the weekly health agent leave their old
    # OPML URL behind as a dead cache key. Drop those before the fetch loop so
    # the file tracks the live feed list rather than every URL ever polled.
    pruned = _feed_http_cache.prune_to(f['url'] for f in feeds)
    if pruned:
        print(f"  🧹 Pruned {pruned} HTTP cache entries for feeds no longer in the OPML")

    all_articles = []
    for feed in feeds:
        articles = fetch_feed_articles(feed, cutoff_date)
        all_articles.extend(articles)
    _feed_http_cache.save()

    all_articles = apply_prescore_filter(all_articles)

    all_articles.extend(_article_from_scrape(entry) for entry in scrape_local_news())

    topic_articles = fetch_topic_news(cutoff_date)
    all_articles.extend(topic_articles)

    kite_articles = fetch_kite_news(cutoff_date)
    all_articles.extend(kite_articles)

    print(f"\n📈 Total fetched: {len(all_articles)} articles")
    
    unique_articles = deduplicate_articles(all_articles)
    unique_articles = semantic_dedup_articles(unique_articles)
    unique_hashes = {a.url_hash for a in unique_articles}

    shown_cache = _shown_cache.load()
    shown_terms_cache = _shown_terms_cache.load()

    # Build a list of term-sets for all recently-shown articles so we can
    # detect the same story arriving from a new source / URL on a later run.
    stored_term_sets = [
        frozenset(v['terms'])
        for v in shown_terms_cache.values()
        if v.get('terms')
    ]

    new_articles = []
    story_dupes = 0
    for a in unique_articles:
        if a.url_hash in shown_cache:
            continue
        if _is_cross_run_story_dupe(a, stored_term_sets):
            story_dupes += 1
            continue
        new_articles.append(a)

    print(
        f"🆕 New articles (not previously shown): {len(unique_articles)} → {len(new_articles)}"
        + (f"  ({story_dupes} cross-run story dupes suppressed)" if story_dupes else "")
    )

    run_stats['ingest'] = {
        'fetched': len(all_articles),
        'deduped': len(unique_articles),
        'new': len(new_articles),
        'cross_run_story_dupes': story_dupes,
    }

    if kagi_key := os.environ.get('KAGI_API_KEY', ''):
        _kagi_enrich_articles(new_articles, kagi_key, max_calls=10, prescore_keywords=PRESCORE_KEYWORDS)

    scored_articles = score_articles_with_claude(new_articles, api_key)

    # Phase 4: Dimension adjustments (L += local_bonus, Q += source_adjustment)
    # Replaces enforce_local_priority + apply_source_preferences.
    scored_articles = apply_dimension_adjustments(scored_articles)

    # Podcast candidate branch: capture theme-relevant articles BEFORE destructive
    # main-feed filters (haiku scrub, content-type filter, quality floor).
    # Articles killed by those filters may still score 90+ on a podcast theme —
    # e.g. a CBC recap of wildfire news, or a niche local story below the quality floor.
    # The rescue mechanism in generate_podcast_feed() will pull them in if they earn
    # a strong theme score here.
    schedule_config = load_podcast_schedule()
    podcast_candidates: List[Article] = []
    if schedule_config and schedule_config.get('enabled', False):
        _pod_keywords = _build_all_podcast_keywords(schedule_config)
        _pod_floor = LIMITS.get('quality_gate', {}).get('podcast_floor', 20)
        _pod_min = LIMITS.get('podcast_candidate_min_score', 5)
        def _pool_eligible(a: Article) -> bool:
            # Excluded sources are rejected by save_podcast_cache() too; skipping
            # them here as well avoids paying for their theme scores at ingest.
            if _pool_source_excluded(a.source):
                return False
            if getattr(a, 'content_type', None) == 'sponsored' or _is_aggregator_url(a.link):
                return False
            # A gate reject (either flag) is dropped at the exclusion choke point before
            # any episode, so its seven theme scores and its place under the cap are waste.
            if _gate_reject_honoured() and _show_verdict(a):
                return False
            if getattr(a, 'local', 0) >= 25:
                return True
            q = _podcast_quality(a)
            if q is not None:
                # Absolute quality floor — no interest score, no keyword gate.
                # Theme fit is judged downstream by the theme scoring prompt;
                # keywords only boost T at generation time.
                return q >= _pod_floor
            # Legacy fallback (no gate ran, e.g. hybrid rollback mode): old
            # interest-composite + keyword gate.
            return a.score >= _pod_min and _article_matches_podcast_keywords(a, _pod_keywords)

        podcast_candidates = [a for a in scored_articles if _pool_eligible(a)]
        podcast_candidates, _reserved = cap_podcast_intake(
            podcast_candidates,
            podcast_reserved_sources(schedule_config),
            int(LIMITS.get('podcast_candidate_max_per_run', 250)),
            int(LIMITS.get('podcast_source_reserve_per_run', 60)),
        )

        print(f"🎙️  Podcast candidate branch: {len(podcast_candidates)} articles "
              f"(from {len(scored_articles)} scored, quality floor {_pod_floor}, "
              f"before scrub/quality-floor; {_reserved} via the theme-source reserve)")
        run_stats['podcast_intake'] = {'admitted': len(podcast_candidates), 'source_reserve': _reserved}
        save_podcast_cache(podcast_candidates, main_feed_quality=False)

    if scored_articles:
        _scores = sorted(a.score for a in scored_articles)
        _n = len(_scores)
        _floor = LIMITS['min_claude_score']
        _scrub_floor = LIMITS.get('haiku_scrub_floor', 15)
        _above_floor = sum(1 for s in _scores if s >= _floor)
        _above_scrub = sum(1 for s in _scores if s >= _scrub_floor)
        print(
            f"📊 Score dist: n={_n}  "
            f"p25={_scores[_n // 4]}  p50={_scores[_n // 2]}  p75={_scores[3 * _n // 4]}  "
            f"above_scrub_floor(>={_scrub_floor})={_above_scrub}  "
            f"above_quality_floor(>={_floor})={_above_floor}"
        )

    _dim_hists = _dimensional_histograms(scored_articles)
    # q_gate distribution (global, not per-category — the gate runs before
    # categorization) so the calibration agent can tune gate_floor/podcast_floor.
    _qg_buckets = ["0-19", "20-39", "40-59", "60-79", "80-100"]
    _qg_hist = {b: 0 for b in _qg_buckets}
    _qg_values = [a.q_gate for a in scored_articles if getattr(a, 'q_gate', None) is not None]
    for _qg in _qg_values:
        _qg_hist[_qg_buckets[min(max(0, min(100, _qg)) // 20, 4)]] += 1
    run_stats['scoring'] = {
        'scored_count': len(scored_articles),
        'score_histogram_by_category': _score_histogram(scored_articles),
        'quality_histogram_by_category': _dim_hists['quality'],
        'relevance_histogram_by_category': _dim_hists['relevance'],
        'local_histogram_by_category': _dim_hists['local'],
        'q_gate_histogram': _qg_hist,
        'q_gate_scored_count': len(_qg_values),
        'content_type_breakdown_by_category': _content_type_breakdown(scored_articles),
    }

    # Phase 3: Hard content type filter — absolute, score-independent.
    # Drops fluff, sponsored, and non-local recaps regardless of composite score.
    scored_articles, content_type_stats = filter_by_content_type(scored_articles)
    run_stats['content_type_filter'] = content_type_stats

    # Scrub: apply the topical reject verdicts the quality gate already returned,
    # plus the Cohere interest pre-filter. No Claude call — the verdict rides on
    # the gate response (see score_quality_gate / GATE_REJECT_RUBRIC).
    # SCRUB_FLOOR is now purely an exemption boundary: articles below it are held
    # back from removal so the per-category floor rescue still has a pool to draw
    # from when a niche category scored badly across the board.
    SCRUB_FLOOR = LIMITS.get('haiku_scrub_floor', 15)
    scrub_candidates = [a for a in scored_articles if a.score >= SCRUB_FLOOR]
    scrub_below = [a for a in scored_articles if a.score < SCRUB_FLOOR]
    print(f"\n✂️  Applying gate scrub verdicts ({len(scrub_candidates)} articles, "
          f"{len(scrub_below)} below floor exempt)...")
    scrubbed, scrub_stats = scrub_feed_with_haiku(scrub_candidates, api_key)
    run_stats['scrub'] = scrub_stats
    _scrubbed_hashes = {a.url_hash for a in scrubbed}
    haiku_rejected = [a for a in scrub_candidates if a.url_hash not in _scrubbed_hashes]

    # Selection is the slot allocator's job now, not the floor's. It receives the
    # whole clean pool — including the below-SCRUB_FLOOR articles the old
    # `min_per_category` rescue had to reach back for — and fills each category
    # best-first, guaranteeing min_slots and applying the floor only past that
    # (see apply_feed_slot_allocation). One mechanism instead of a filter, a rescue
    # that undoes part of it, and a slot pass that trims what is left.
    #
    # Below-floor articles now carry the gate's topical verdict, so a sports recap
    # can no longer be rescued into a starved category the way it could when this
    # pool was exempt from scrubbing entirely.
    selection_pool = scrubbed + [a for a in scrub_below if not _feed_rejects(a)]
    _at_floor = sum(1 for a in selection_pool
                    if a.score >= min_score_for_category(a.category))
    print(f"⭐ Selection pool: {len(selection_pool)} articles "
          f"({_at_floor} at/above their category floor; "
          f"min_claude_score={LIMITS['min_claude_score']}, "
          f"per-category overrides {LIMITS.get('min_score_by_category', {})})")

    # Phase 8: rank-based category slot allocation using feed_slots.json. When
    # FEED_SLOTS is empty (config missing) this is a no-op, so fall back to the
    # old hard floor rather than shipping the unranked pool.
    if FEED_SLOTS:
        quality_articles = apply_feed_slot_allocation(selection_pool)
    else:
        quality_articles = [a for a in selection_pool
                            if a.score >= min_score_for_category(a.category)]

    scrubbed_by_cat: Dict[str, int] = defaultdict(int)
    for a in selection_pool:
        scrubbed_by_cat[a.category or 'news'] += 1
    passed_by_cat: Dict[str, int] = defaultdict(int)
    for a in quality_articles:
        passed_by_cat[a.category or 'news'] += 1
    run_stats['quality_gate'] = {
        'passed_count': len(quality_articles),
        'passed_by_category': dict(passed_by_cat),
        # Included in passed_by_category, and on top of max_slots by design.
        'world_lane_count': sum(1 for a in quality_articles if getattr(a, 'world_lane', False)),
        'wildcard_count': sum(1 for a in quality_articles if getattr(a, 'wildcard', False)),
        'dropped_below_floor_by_category': {
            cat: max(0, scrubbed_by_cat.get(cat, 0) - passed_by_cat.get(cat, 0))
            for cat in scrubbed_by_cat
        },
    }

    # Fetch images for quality articles only (after filtering). The same page
    # fetch harvests any apple.news IDs the publisher exposes — no extra request.
    print(f"🖼️  Fetching images for quality articles...")
    _apple_before = len(_apple_news_cache.get('channels', {}))
    quality_articles = batch_fetch_images(
        quality_articles, max_fetch=50, apple_news_cache=_apple_news_cache
    )
    images_found = sum(1 for a in quality_articles if hasattr(a, 'image') and a.image)
    print(f"   Found images for {images_found}/{len(quality_articles)} articles")

    _apple_channels = _apple_news_cache.get('channels', {})
    print(
        f"📰 Apple News: {len(_apple_news_cache.get('articles', {}))} article links cached, "
        f"{len(_apple_channels)} channels known "
        f"(+{len(_apple_channels) - _apple_before} new)"
    )
    save_apple_news_cache(_apple_news_cache)
    
    categorized = defaultdict(list)
    for article in quality_articles:
        categorized[reader_category(article)].append(article)
    
    print(f"\n📂 Categorization results:")
    for cat_key in CATEGORIES.keys():
        count = len(categorized[cat_key])
        print(f"  {cat_key}: {count} articles")

    categorized = dedup_across_categories(categorized)

    # Save quality articles to weekly podcast cache
    save_podcast_cache(quality_articles)

    # Score all themes at ingest using the broader podcast candidate pool (not just
    # quality_articles) so articles captured before the scrub/quality-floor also get
    # theme scores. The rescue mechanism in generate_podcast_feed() then picks them up.
    process_pending_theme_batch(api_key)
    score_all_themes_at_ingest(podcast_candidates or quality_articles, schedule_config, api_key)

    # Load the weekly pool now: the targeted rescore corrects scores the joint
    # 7-theme call has already written, which for this run's articles means the
    # batch that just landed above — so it must run over the accumulated pool,
    # not this run's new candidates.
    podcast_cache = load_podcast_cache()
    rescore_stats = rescore_underserved_themes(podcast_cache, schedule_config, api_key)
    if rescore_stats:
        run_stats['targeted_rescore'] = rescore_stats

    # Snapshot per-theme score distributions for the calibration agent. This reflects
    # the full cumulative cache (not just this run's deltas), which is what matters
    # for detecting theme-score collapse over time.
    if schedule_config and schedule_config.get('enabled', False):
        theme_score_snapshot = load_theme_score_cache()
        buckets = ["0-19", "20-39", "40-59", "60-79", "80-100"]
        theme_scoring_stats: Dict[str, Dict] = {}
        for day, cfg in schedule_config.get('schedule', {}).items():
            label = cfg['label']
            suffix = f":::{label}"
            scores = [v['score'] for k, v in theme_score_snapshot.items() if k.endswith(suffix)]
            if not scores:
                continue
            hist = {b: 0 for b in buckets}
            for s in scores:
                idx = min(max(0, min(100, s)) // 20, 4)
                hist[buckets[idx]] += 1
            theme_scoring_stats[day] = {
                'scored': len(scores),
                'histogram': hist,
                'mean': round(sum(scores) / len(scores), 1),
                'max': max(scores),
            }
        run_stats['theme_scoring'] = theme_scoring_stats

        # Cross-theme argmax share — the signal per-theme histograms cannot show.
        # Each theme's own distribution looked merely "narrow" while the joint
        # 7-theme scoring call was in fact collapsing to a single general-interest
        # axis: on the 2026-09-01 cache, Science was the top-scoring theme for
        # 82.4% of 2,004 articles and four of the seven themes were top for none.
        # A theme that never wins any article is not a narrow theme, it is a theme
        # the scorer has stopped reading the charter for.
        labels = {cfg['label']: day for day, cfg in schedule_config.get('schedule', {}).items()}
        per_article: Dict[str, Dict[str, int]] = {}
        for key, val in theme_score_snapshot.items():
            link, _, label = key.rpartition(':::')
            if label in labels and isinstance(val, dict):
                per_article.setdefault(link, {})[label] = val['score']
        complete = [r for r in per_article.values() if len(r) == len(labels)]
        if complete:
            wins = {day: 0 for day in labels.values()}
            for row in complete:
                wins[labels[max(row, key=row.get)]] += 1
            run_stats['theme_argmax'] = {
                'articles': len(complete),
                'wins': wins,
                'never_wins': sorted(d for d, n in wins.items() if n == 0),
            }
            never = run_stats['theme_argmax']['never_wins']
            if never:
                print(f"  ⚠️ Theme scoring: {', '.join(never)} is the best-fit theme for "
                      f"0 of {len(complete)} articles — check charter adherence, not supply")

    # (podcast_cache was loaded above for the targeted rescore)

    # Generate ALL 7 themed podcast feeds from the accumulated weekly staging pool.
    # Ingest-time scoring (score_all_themes_at_ingest) already rates every cached
    # article against every theme, so regenerating a non-today feed is a pure
    # cache read with no extra Claude calls. Refreshing daily (instead of only on
    # each theme's calendar day) means a single failed/skipped run no longer
    # leaves a feed stale for up to a week.
    print(f"\n🎙️ Generating all themed podcast feeds from {len(podcast_cache)} cached articles...")
    if schedule_config and schedule_config.get('enabled', False):
        today_name = datetime.now(ZoneInfo('America/Vancouver')).strftime('%A').lower()
        podcast_shown_cache = load_podcast_shown_cache()
        # Bank qualifying articles into every day's holdover staging pool.
        banking_stats = bank_articles_for_all_themes(podcast_cache, schedule_config)
        run_stats['theme_routing'] = {
            'routed_by_target_day': banking_stats,
            'routed_count': sum(banking_stats.values()),
        }
        day_order = ['monday', 'tuesday', 'wednesday', 'thursday', 'friday', 'saturday', 'sunday']
        podcast_feed_stats: Dict[str, Dict] = {}
        now_iso = datetime.now(timezone.utc).isoformat()
        today_date_str = now_iso[:10]
        # Only the feed the next episode reads counts as shown. The podcast reads
        # feed-podcast-{weekday} at 08:05 UTC, inside the UTC day of every nightly
        # slot, and the same-day refresh in generate_podcast_feed keys on the UTC
        # date too. Marking all seven feeds burned each day's best material in feeds
        # nobody aired: by Friday 2026-10-23, 377 pool articles were excluded from
        # the Wild Spaces episode, two Williams Lake prescribed burns among them.
        episode_day = datetime.now(timezone.utc).strftime('%A').lower()
        for day in day_order:
            if day not in schedule_config['schedule']:
                continue
            label = schedule_config['schedule'][day]['label']
            selected_urls, feed_stats = generate_podcast_feed(
                day, podcast_cache, podcast_shown_cache
            )
            if feed_stats:
                podcast_feed_stats[day] = feed_stats

            # Mark this day's holdover entries as USED or SKIPPED for auditing.
            if selected_urls is not None and day == episode_day:
                _hov = load_theme_holdover_cache()
                day_staged = _hov.get(day, [])
                used_count = skipped_count = 0
                for article in day_staged:
                    if article['link'] in selected_urls:
                        article['status'] = 'USED'
                        used_count += 1
                    elif article.get('status') != 'USED':
                        article['status'] = 'SKIPPED'
                        skipped_count += 1
                if day_staged:
                    _hov[day] = day_staged
                    save_theme_holdover_cache(_hov)
                    print(f"  ♻️  [{label}] Holdover status: {used_count} USED, {skipped_count} SKIPPED")

            if selected_urls and day == episode_day:
                newly_marked = 0
                compound_key = lambda u: f"{u}:::{day}"
                for url in selected_urls:
                    existing = podcast_shown_cache.get(compound_key(url), {})
                    # Don't overwrite a same-day entry so the original shown_at is preserved
                    if not existing.get('shown_at', '').startswith(today_date_str):
                        podcast_shown_cache[compound_key(url)] = {'day': day, 'shown_at': now_iso}
                        newly_marked += 1
                print(f"  📌 [{label}] Marked {newly_marked} new articles as shown ({len(selected_urls) - newly_marked} already in episode)")

        save_podcast_shown_cache(podcast_shown_cache)
        run_stats['podcast_feeds'] = podcast_feed_stats

        holdover_cache_snapshot = load_theme_holdover_cache()
        run_stats['holdover'] = {
            'bank_size_by_day_eod': {
                day: len(arts) for day, arts in holdover_cache_snapshot.items()
            },
            'banked_today': sum(s.get('banked_count', 0) for s in podcast_feed_stats.values()),
        }

        print(f"\n📅 Podcast day buckets:")
        for day in day_order:
            if day not in schedule_config['schedule']:
                continue
            label = schedule_config['schedule'][day]['label']
            count = podcast_feed_stats.get(day, {}).get('article_count', 0)
            marker = ' [TODAY]' if day == today_name else ''
            print(f"  {day} ({label}): {count} articles{marker}")

    # Generate daily review feed for user training feedback
    generate_review_feed(quality_articles, scrubbed, schedule_config, haiku_rejected)

    # Load existing feeds to preserve old articles
    retention_days = LIMITS['feed_retention_days']
    retention_cutoff = datetime.now(timezone.utc) - timedelta(days=retention_days)

    final_feed_sizes: Dict[str, int] = {}

    new_by_cat: Dict[str, List[Article]] = {}
    for cat_key in CATEGORIES.keys():
        diverse_new = apply_diversity_limits(categorized[cat_key], cat_key)
        diverse_new = dedup_by_story_group(diverse_new)
        diverse_new = dedup_by_term_cluster(
            diverse_new,
            overlap_threshold=LIMITS.get('story_cluster_overlap_threshold', 0.60),
            max_per_cluster=LIMITS.get('max_per_story_cluster', 2),
        )

        cat_cap = LIMITS.get('max_new_per_category', {}).get(cat_key)
        if cat_cap and len(diverse_new) > cat_cap:
            print(f"🔢 Category cap ({cat_key}): {len(diverse_new)} → {cat_cap} articles")
            diverse_new = diverse_new[:cat_cap]
        new_by_cat[cat_key] = diverse_new

    # A hot-refresh item was placed between nightlies on the gate score and a
    # keyword category. Tonight's pick of the same article or story in *any*
    # category supersedes it, so it cannot sit in news while the nightly files
    # the same story under local.
    all_new = [a for arts in new_by_cat.values() for a in arts]
    all_new_urls = {a.link for a in all_new}
    all_new_term_sets = [a.title_terms for a in all_new if not _story_dedup_exempt(a.source, a.title)]

    evicted_blocked = 0
    final_items: Dict[str, List] = {}
    for cat_key in CATEGORIES.keys():
        feed_file = f"feed-{cat_key}.json"
        existing_articles = []
        
        if os.path.exists(feed_file):
            try:
                with open(feed_file, 'r') as f:
                    existing_feed = json.load(f)
                    for item in existing_feed.get('items', []):
                        if _is_digest_item(item):
                            continue  # replaced by tonight's digest, never retained
                        pub_date = datetime.fromisoformat(item['date_published'].replace('Z', '+00:00'))
                        if pub_date > retention_cutoff:
                            if is_blocked_source(((item.get('authors') or [{}])[0]).get('name')):
                                evicted_blocked += 1
                                continue
                            if _misfiled_editorial(item, cat_key):
                                continue  # an editorial source's copy outside its home feed
                            existing_articles.append(item)
            except Exception as e:
                print(f"⚠️ Error loading existing {cat_key} feed: {e}")
        if evicted_blocked:
            print(f"🚫 {cat_key}: dropped {evicted_blocked} retained item(s) from blocked sources")
            evicted_blocked = 0

        # Filter retained articles: drop any whose URL or story terms overlap with a new article.
        # Prevents the same story from accumulating across runs within the 7-day window.
        diverse_new = new_by_cat[cat_key]
        new_urls = {a.link for a in diverse_new}
        new_term_sets = [a.title_terms for a in diverse_new if not _story_dedup_exempt(a.source, a.title)]
        fresh_existing = [
            item for item in existing_articles
            if (_retained_is_fresh(item, all_new_urls, all_new_term_sets) if item.get('_hot_refresh')
                else _retained_is_fresh(item, new_urls, new_term_sets))
        ]
        if len(fresh_existing) < len(existing_articles):
            print(f"🗂️  Feed merge dedup ({cat_key}): {len(existing_articles)} → {len(fresh_existing)} retained articles")

        all_items = diverse_new + [_article_from_feed_item(item) for item in fresh_existing]
        
        all_items.sort(key=lambda a: a.pub_date, reverse=True)
        all_items = all_items[:LIMITS['max_feed_size']]

        final_items[cat_key] = all_items

    # The Kagi News clusters no feed carried: counted for the weekly audit, and the
    # widely covered news ones added to the news feed as "Also in the news" items.
    # A story an earlier night added that way is not the feeds' own selection, so it
    # does not count as published: the headline miss rate keeps its meaning.
    new_hashes = {a.url_hash for a in new_articles}
    outcomes = kite_coverage(kite_articles,
                             [a for items in final_items.values() for a in items
                              if not getattr(a, 'also_in_news', False)],
                             unique_hashes, new_hashes)
    also_cat = (SYSTEM.get('kagi_news', {}).get('digest') or {}).get('category', 'news')
    also_in_news = select_also_in_the_news(
        outcomes, [a for a in final_items.get(also_cat, []) if getattr(a, 'also_in_news', False)])
    if also_in_news and also_cat in final_items:
        merged = sorted(final_items[also_cat] + also_in_news, key=lambda a: a.pub_date, reverse=True)
        final_items[also_cat] = merged[:LIMITS['max_feed_size']]
    listed = [(k.kite_label or 'Kagi News', _click_host(k.link)) for k in also_in_news]
    run_stats['kite_coverage'] = kite_coverage_stats(outcomes, len(also_in_news), listed)
    _print_kite_coverage(outcomes, run_stats['kite_coverage'])

    click_exposure = load_click_exposure()
    for cat_key, all_items in final_items.items():
        final_feed_sizes[cat_key] = len(all_items)
        generate_json_feed(all_items, cat_key, f"feed-{cat_key}.json", exposure=click_exposure)

    # After the feeds, so a click on an article spliced in by a refresh since the last
    # nightly (it is retained in tonight's feed) still finds its ledger entry.
    if click_exposure:
        save_click_exposure(click_exposure, datetime.now(timezone.utc).date().isoformat())
    fetch_digest_clicks(exposure=click_exposure)

    run_stats['final_feeds'] = final_feed_sizes

    now_ts = datetime.now(timezone.utc).timestamp()
    for article in quality_articles + also_in_news:
        shown_cache[article.url_hash] = now_ts
        if _story_dedup_exempt(article.source, article.title):
            continue
        shown_terms_cache[article.url_hash] = {
            'ts': now_ts,
            'terms': list(article.title_terms),
        }
    _shown_cache.save(shown_cache)
    _shown_terms_cache.save(shown_terms_cache)
    
    generate_opml()
    
    print("\n📊 Final stats:")
    print(f"  Total sources: {len(feeds)}")
    print(f"  Articles fetched: {len(all_articles)}")
    print(f"  After dedup: {len(unique_articles)}")
    print(f"  New articles: {len(new_articles)}")
    print(f"  After scoring: {len(quality_articles)}")
    print(f"  Brave API calls: {_brave_call_count}")

    api_summary = api_usage.format_summary()
    if api_summary:
        print(api_summary)

    run_stats['api_usage'] = api_usage.get_summary_dict()
    record_run_stats(run_stats)

    print("\n✅ Feed generation complete!")


def _load_live_feedback() -> List[Tuple[str, List[Dict]]]:
    """(date, ratings) for every live `feedback/YYYY-MM-DD.json`, oldest first; unreadable files skipped."""
    days: List[Tuple[str, List[Dict]]] = []
    for f in sorted(config_loader.private_path('feedback').glob('????-??-??.json')):
        try:
            data = json.loads(f.read_text(encoding='utf-8'))
        except Exception:
            continue
        rows = [r for r in data.get('ratings', []) if isinstance(r, dict)]
        days.append((f.stem, rows))
    return days


def load_reviewed_urls() -> set:
    """Every URL the user has already rated, so review feeds never re-surface one.

    Reads `feedback/reviewed_urls.json` — the compact ledger maintained by
    feedback_archive.py — and unions in any live `feedback/YYYY-MM-DD.json` files, which
    covers ratings submitted since the last archiver run. Falls back cleanly to the live
    files alone when the ledger does not exist yet.
    """
    reviewed_urls: set = set()

    ledger_file = config_loader.private_path('feedback/reviewed_urls.json')
    try:
        ledger = json.loads(ledger_file.read_text(encoding='utf-8'))
        reviewed_urls.update(ledger.get('urls', {}).keys())
    except Exception:
        pass

    for _date, rows in _load_live_feedback():
        reviewed_urls.update(r['url'] for r in rows if r.get('url'))

    return reviewed_urls


# review.html offers these as one-tap reasons on each rating. They are merged with the
# notes the reader has typed most often on that rating, so both routes produce the same
# text and standing_preferences.py sees one phrasing per reason instead of five. The good
# and interesting defaults were guessed before any notes existed; typed notes displace them.
REVIEW_REASON_DEFAULTS = {
    'good': ['Local angle', 'Practical / how-to', 'Original reporting', 'Deep dive',
             'Indigenous voices', 'Land & ag', 'Podcast-worthy', 'Never filter these'],
    'interesting': ['Surprising', 'Rabbit hole', 'Offbeat', 'Niche but fun',
                    'Worth a follow-up', 'Future theme', 'Big idea', 'Wrong category'],
    'bad': ['Sports', 'US politics', 'No local hook', 'Listicle',
            'Sale / ad', 'Product review', 'Celebrity gossip', 'Opinion'],
    'podcast_only': ['Local civic', 'Election', 'Community event', 'Good talking point',
                     'Listeners would care', 'Not my reading'],
}
REVIEW_REASON_LIMIT = 10
REVIEW_STATS_WINDOW_DAYS = 30


def _normalise_note(note: str) -> str:
    text = re.sub(r'\s+', ' ', note or '').strip().rstrip('.')
    return text[:1].upper() + text[1:] if text else ''


def review_history_stats(today: str) -> Dict:
    """Rating history for the stats panel on review.html. Stdlib only, no API call.

    `by_bucket` is the positive rate *within* each stratum, which is unbiased; there is
    deliberately no corpus-wide good-rate here, because the review feed is a quota sample
    (see stratified_estimate() in article_review_audit.py).
    """
    live = _load_live_feedback()
    try:
        rollup = json.loads(config_loader.private_path('feedback/feedback_rollup.json').read_text(encoding='utf-8'))
        all_time = Counter(rollup.get('totals', {}))
    except Exception:
        all_time = Counter()

    today_date = datetime.strptime(today, '%Y-%m-%d').date()
    window_start = (today_date - timedelta(days=REVIEW_STATS_WINDOW_DAYS - 1)).isoformat()

    recent: Counter = Counter()
    bucket_counts: Dict[str, Counter] = defaultdict(Counter)
    rating_notes: Dict[str, Counter] = defaultdict(Counter)
    display_note: Dict[str, str] = {}
    reviewed_days: set = set()
    for date, rows in live:
        # review.html's "How was the episode?" saves rating 'episode' rows into the same file;
        # they are not article ratings, so they must not count toward the totals or the streak.
        rated = [r for r in rows if r.get('rating') and r['rating'] != 'episode']
        all_time.update(r['rating'] for r in rated)
        if date < window_start or not rated:
            continue
        reviewed_days.add(date)
        recent.update(r['rating'] for r in rated)
        for r in rated:
            # positive_pct is feed fit, so podcast_only counts in n but not as positive.
            if r.get('selection_bucket') and r['rating'] in ('good', 'interesting', 'podcast_only', 'bad'):
                bucket_counts[r['selection_bucket']][r['rating']] += 1
            if r['rating'] in REVIEW_REASON_DEFAULTS and r.get('note'):
                # A note can carry several tapped reasons, "; "-separated.
                for part in r['note'].split(';'):
                    note = _normalise_note(part)
                    if note:
                        rating_notes[r['rating']][note.lower()] += 1
                        display_note.setdefault(note.lower(), note)

    streak = 0
    day = today_date if today in reviewed_days else today_date - timedelta(days=1)
    while day.isoformat() in reviewed_days:
        streak += 1
        day -= timedelta(days=1)

    reasons: Dict[str, List[str]] = {}
    for rating, rating_defaults in REVIEW_REASON_DEFAULTS.items():
        defaults = {d.lower(): d for d in rating_defaults}
        frequent = [defaults.get(k, display_note[k])
                    for k, n in rating_notes[rating].most_common() if n >= 2]
        frequent += [d for d in rating_defaults if d not in frequent]
        reasons[rating] = frequent[:REVIEW_REASON_LIMIT]

    return {
        'window_days': REVIEW_STATS_WINDOW_DAYS,
        'all_time': dict(all_time),
        'recent': dict(recent),
        'days_reviewed': len(reviewed_days),
        'streak': streak,
        'by_bucket': {
            b: {'n': sum(c.values()),
                'positive_pct': round(100 * (c['good'] + c['interesting']) / sum(c.values()))}
            for b, c in bucket_counts.items() if sum(c.values())
        },
        'reasons': reasons,
    }


# The daily review batch: 12 articles, spent at the margin. A rating on an article the
# pipeline was sure about (a top score, a 10) teaches the scorer little; one on an article
# that missed a feed by a few points says which side of the line it belonged on.
# - near_miss: passed the gate but lost its slot, ranked by how close it came
#   (`review_near_misses`).
# - in_feed: the top of what shipped. Two a day is the regression canary: on 2026-08-25
#   the batch dropped the top bands and nothing could see the top of the feed go bad.
# - unfiltered: gate rejects, highest score first (the ones the verdict alone kept out).
# - wildcard: the day's wildcard (pass 3 of apply_feed_slot_allocation). It ships at the
#   bottom of a category, so in_feed would almost never sample it; its own stratum is
#   how the audit learns whether the slot earns its place (docs/MANIFESTO.md).
# The four partition the night's pool, so `pool / sampled` stays a valid stratum weight.
# in_feed went 2 -> 3, near_miss 7 -> 6, on 2026-12-01 (the producer's call, option A):
# small feeds ship nearly everything that passes, so homelab, homestead, scifi and
# outdoors had almost no near misses (2 of 63 slots in nine batches) and reached the
# batch only through in_feed's second slot, one category a day. The rotation already
# puts the thinnest first after the lead; the third slot gives a second one.
REVIEW_QUOTAS = {'wildcard': 1, 'near_miss': 6, 'in_feed': 3}
REVIEW_CURATED_TARGET = 10
# Gate rejects rate 91% bad (679 of 827 to 2026-09-24): the verdict is settled, so two a
# day keep the audit's false-negative rate measured.
REVIEW_UNFILTERED_CAP = 2
# A category under this many ratings in REVIEW_COVERAGE_DAYS goes first in the review
# rotation. It sits above the audit's floor (article_review_audit COVERAGE_MIN_RATINGS,
# 20), not on it: aiming at 20, homelab, homestead, scifi and outdoors reached it on
# 2026-12-10, then lost their place on most nights (the rotation counted them at 20-22
# on 12-14..12-17), and the Saturday audits of 12-13 and 12-19 both read 18-19.
REVIEW_COVERAGE_MIN = 25
REVIEW_COVERAGE_DAYS = 28


def review_pools(candidates: List[Article], shipped: List[Article],
                 rated: Optional[Counter] = None) -> Dict[str, List[Article]]:
    """The night's reviewable articles split into the REVIEW_QUOTAS strata.

    A partition: the wildcard is its own stratum and never also counts as in_feed, so
    each stratum's `pool / sampled` weight stays valid.
    """
    shipped_hashes = {a.url_hash for a in shipped}
    is_wildcard = lambda a: getattr(a, 'wildcard', False)  # noqa: E731
    return {
        'wildcard': [a for a in candidates if a.url_hash in shipped_hashes and is_wildcard(a)],
        'near_miss': rotate_review_categories(review_near_misses(
            [a for a in candidates if a.url_hash not in shipped_hashes], shipped), rated),
        'in_feed': rotate_review_categories(sorted(
            (a for a in candidates if a.url_hash in shipped_hashes and not is_wildcard(a)),
            key=lambda a: a.score, reverse=True), rated),
    }


def review_near_misses(cut: List[Article], shipped: List[Article]) -> List[Article]:
    """`cut` ordered by how narrowly each missed its category, closest first.

    The line is the lowest composite that shipped in the article's category (the world
    lane and editorial sources are placed on other terms and are left out); a category
    that shipped nothing uses its floor. The gap is score minus that line, so 0 is a tie
    with the last article in.
    """
    line: Dict[str, int] = {}
    for a in shipped:
        if (getattr(a, 'world_lane', False) or getattr(a, 'wildcard', False)
                or a.source in EDITORIAL_EXEMPT_SOURCES):
            continue
        cat = a.category or 'news'
        line[cat] = min(line.get(cat, a.score), a.score)

    def gap(a: Article) -> int:
        cat = a.category or 'news'
        return a.score - line.get(cat, min_score_for_category(cat))

    return sorted(cut, key=gap, reverse=True)


def rotate_review_categories(articles: List[Article],
                             rated: Optional[Counter] = None) -> List[Article]:
    """Round-robin across categories, each keeping its own order.

    Taking a stratum's top scores gave news, the largest category, 58% of the ratings
    in the 28 days to 2026-10-10, and left six categories under 20 ratings each: rates
    too noisy to read. Round r takes every category's r-th article, so a stratum's lead
    article is unchanged. The quotas and pool sizes are untouched, so the stratum
    weights stay valid.

    After the lead's category, the categories under REVIEW_COVERAGE_MIN ratings in
    `rated` (the trailing REVIEW_COVERAGE_DAYS) come next, fewest first; the rest
    follow in the order of their best article. Ordering every round by the best
    article alone handed the 7 near-miss slots to the same categories each night:
    in the 28 days to 2026-11-14 outdoors had 2 ratings, homestead 3, scifi 9 and
    homelab 10, five weeks after the rotation shipped.
    """
    rank_in_category: Counter = Counter()
    category_order: Dict[str, int] = {}
    keyed = []
    for article in articles:
        category = article.category or 'news'
        category_order.setdefault(category, len(category_order))
        keyed.append((rank_in_category[category], category, article))
        rank_in_category[category] += 1

    def priority(category: str) -> tuple:
        first = category_order[category]
        if first == 0 or rated is None or rated.get(category, 0) >= REVIEW_COVERAGE_MIN:
            return (first != 0, 1, 0, first)
        return (1, 0, rated.get(category, 0), first)

    return [article for _, _, article in
            sorted(keyed, key=lambda t: (t[0], priority(t[1])))]


# The verdicts the audit counts toward a category's coverage (article_review_audit.RATED;
# a test keeps the two equal). Skipped and exemplar rows carry a url and a category too,
# and counting them read homelab, scifi, outdoors and climate one or two higher than the
# audit in the 28 days to 2026-12-18.
REVIEW_COVERAGE_VERDICTS = ('good', 'interesting', 'podcast_only', 'bad')


def recent_ratings_by_category(days: int = 28, today: Optional[str] = None) -> Counter:
    """Article verdicts per shown category over the trailing `days`, from the live
    feedback files (the audit's count: `RATED` verdicts, `original_category`, else
    `category`)."""
    end = datetime.strptime(today, '%Y-%m-%d').date() if today \
        else datetime.now(timezone.utc).date()
    cutoff = (end - timedelta(days=days)).isoformat()
    counts: Counter = Counter()
    for day, rows in _load_live_feedback():
        if day <= cutoff:
            continue
        for r in rows:
            if r.get('url') and r.get('rating') in REVIEW_COVERAGE_VERDICTS:
                counts[r.get('original_category') or r.get('category') or 'news'] += 1
    return counts


def review_offered_ledger(previous: Optional[Dict], batch: str, keep_days: int) -> Dict[str, str]:
    """{url: batch} for every URL offered in a batch before `batch`, within `keep_days`.

    Each batch is offered once. An article the reader never got to (a missed day, a batch
    left half-rated) is not offered again the next night, so a missed day costs that
    day's batch instead of piling onto the next one. The ledger rides in feed-review.json
    itself and only has to span the fetch lookback, the window in which a URL can return.
    A same-day rerun keeps its own batch eligible, so it cannot swap one out mid-review.
    """
    if not isinstance(previous, dict):
        return {}
    ledger = {url: b for url, b in (previous.get('_offered') or {}).items() if isinstance(b, str)}
    # Feeds written before `_batch` existed carry only the generation timestamp (UTC).
    prev_batch = previous.get('_batch') or str(previous.get('_generated_at') or '')[:10]
    if prev_batch:
        for item in previous.get('items') or []:
            if isinstance(item, dict) and item.get('url'):
                ledger[item['url']] = prev_batch
    try:
        cutoff = (datetime.strptime(batch, '%Y-%m-%d') - timedelta(days=keep_days)).strftime('%Y-%m-%d')
    except ValueError:
        return {}
    return {url: b for url, b in ledger.items() if cutoff <= b < batch}


def _reader_model():
    """The fitted reader model from article_review_audit, or None to keep selection order."""
    try:
        import article_review_audit
        return article_review_audit.fit_reader_model(
            article_review_audit.load_ratings(config_loader.private_path('feedback')))
    except Exception as e:
        print(f"⚠️  Reader model unavailable, review batch keeps selection order: {e}")
        return None


def save_review_stats(today: str) -> Path:
    """review.html's stats panel, written to curator-data: rating counts and the reader's
    frequent notes never go out in the public feed-review.json."""
    path = config_loader.private_path('feedback/review_stats.json')
    atomic_write_json(path, review_history_stats(today), indent=2, ensure_ascii=False)
    return path


def generate_review_feed(quality_articles: List[Article], scrubbed: List[Article],
                         schedule_config: Optional[Dict],
                         haiku_rejected: Optional[List[Article]] = None):
    """Select the daily training sample and write feed-review.json."""
    # Load already-reviewed URLs so we don't surface the same article twice.
    reviewed_urls = load_reviewed_urls()

    # The batch is named for the UTC date of the run: the 06:00, 07:00 and 10:00 UTC runs
    # all build the same morning's batch, where a Pacific date would split them at midnight.
    batch = datetime.now(timezone.utc).strftime('%Y-%m-%d')
    try:
        previous_feed = json.loads(Path('feed-review.json').read_text(encoding='utf-8'))
    except Exception:
        previous_feed = None
    offered = review_offered_ledger(previous_feed, batch, SYSTEM['lookback_hours'] // 24 + 1)

    now_local = datetime.now(ZoneInfo('America/Vancouver'))
    today_name = now_local.strftime('%A').lower()
    try:
        save_review_stats(now_local.strftime('%Y-%m-%d'))
    except OSError as exc:   # the batch is worth more than the stats panel
        print(f"  ⚠️ Review stats not saved: {exc}")
    today_label = ''
    day_labels: Dict[str, str] = {}
    if schedule_config and schedule_config.get('enabled'):
        for day, cfg in schedule_config.get('schedule', {}).items():
            day_labels[day] = cfg.get('label', day.capitalize())
        today_label = day_labels.get(today_name, '')

    theme_cache = load_theme_score_cache()

    # Surface the same percentile-normalized scores the pipeline selects on, so
    # the day picker in review.html — and the routing_bug/scoring_miss split
    # article_review_audit.py derives from these ratings — reflect what actually
    # drove routing rather than the incomparable raw charter output.
    pool_links = {a['link'] for a in load_podcast_cache()}
    theme_pct = normalize_theme_scores(
        theme_cache,
        (schedule_config or {}).get('schedule', {}),
        pool_links,
    )

    def theme_scores(article: Article) -> Dict[str, int]:
        return {day: theme_pct.get(f"{article.link}:::{day}", 0) for day in day_labels}

    def theme_scores_raw(article: Article) -> Dict[str, int]:
        out: Dict[str, int] = {}
        for day, label in day_labels.items():
            entry = theme_cache.get(f"{article.link}:::{label}", {})
            out[day] = entry.get('score', 0) if isinstance(entry, dict) else 0
        return out

    # Merge pools: scrubbed is the superset (quality + below-floor).
    # quality_articles may have been enlarged by floor rescue so union both.
    all_by_hash: Dict[str, Article] = {a.url_hash: a for a in scrubbed}
    for a in quality_articles:
        all_by_hash[a.url_hash] = a
    candidates = [a for a in all_by_hash.values()
                  if a.link not in reviewed_urls and a.link not in offered]

    rated = recent_ratings_by_category(REVIEW_COVERAGE_DAYS)
    thin = sorted(c for c in CATEGORIES if rated.get(c, 0) < REVIEW_COVERAGE_MIN)
    if thin:
        print(f"📋 Review rotation: under {REVIEW_COVERAGE_MIN} ratings in "
              f"{REVIEW_COVERAGE_DAYS} days, offered first: "
              + ", ".join(f"{c} ({rated.get(c, 0)})" for c in thin))
    pools = review_pools(candidates, quality_articles, rated)

    selected: List[Article] = []
    # The bucket is recorded at pick time. Deriving it afterwards from each pool's first
    # N entries mislabelled any pick that sat past N because an earlier one was skipped
    # for a repeated source — a high-band article filed as 'mid', skewing the weights.
    bucket_of: Dict[str, str] = {}
    seen_sources: set = set()

    def take(a: Article, bucket: str) -> bool:
        if a.url_hash in bucket_of or a.source in seen_sources:
            return False
        selected.append(a)
        bucket_of[a.url_hash] = bucket
        seen_sources.add(a.source)
        return True

    for bucket, quota in REVIEW_QUOTAS.items():
        taken = 0
        for a in pools[bucket]:
            if taken >= quota:
                break
            taken += take(a, bucket)

    # Fill any shortfall from the margin first.
    for bucket in ('near_miss', 'in_feed'):
        for a in pools[bucket]:
            if len(selected) >= REVIEW_CURATED_TARGET:
                break
            take(a, bucket)

    # Unfiltered slot: the rejects that would have shipped on score alone, so
    # over-filtering stays visible where it costs most.
    unfiltered_taken = 0
    for a in rotate_review_categories(sorted(haiku_rejected or [], key=lambda a: a.score, reverse=True),
                                      rated):
        if unfiltered_taken >= REVIEW_UNFILTERED_CAP:
            break
        if a.link not in reviewed_urls and a.link not in offered:
            unfiltered_taken += take(a, 'unfiltered')

    def bucket_label(a: Article) -> str:
        return bucket_of[a.url_hash]

    # Sampling weights. The review feed is a QUOTA sample, not a proportional one:
    # it takes a handful from each stratum plus a few rejects, so the raw
    # good-rate across ratings describes the sample design, not the feed. Recording
    # each item's inverse sampling probability is what lets the audit reweight back
    # to the population. Without it the headline read 24% good on a feed measuring
    # ~41% once reweighted, because half of all ratings were on rejected articles.
    _stratum_pool = {b: len(pool) for b, pool in pools.items()}
    _stratum_pool['unfiltered'] = len(haiku_rejected or [])
    _stratum_sampled: Counter = Counter(bucket_of.values())

    def stratum_weight(a: Article) -> float:
        """Articles this one stands for: pool size / number sampled from that pool."""
        b = bucket_label(a)
        taken = _stratum_sampled.get(b, 0)
        if not taken:
            return 1.0
        return round(_stratum_pool.get(b, taken) / taken, 4)

    now_iso = datetime.now(timezone.utc).isoformat()
    feed = {
        "version": "https://jsonfeed.org/version/1.1",
        "title": "📋 Daily Review — Article Training Feedback",
        "home_page_url": FEEDS_CONFIG['base_url'],
        "feed_url": f"{FEEDS_CONFIG['base_url']}/feed-review.json",
        "description": "Daily stratified sample for training feedback",
        "authors": [{"name": FEEDS_CONFIG['author']}],
        "language": "en",
        "_generated_at": now_iso,
        # review.html keys its drafts and its "saved" flag on this, never on the
        # reader's calendar date: a batch that lands at 21:00 Pacific is a new batch.
        "_batch": batch,
        "_offered": offered,
        "_today": today_name,
        "_today_label": today_label,
        "_day_labels": day_labels,
        "_strata": {
            b: {"pool": _stratum_pool.get(b, 0), "sampled": _stratum_sampled.get(b, 0)}
            for b in (*REVIEW_QUOTAS, 'unfiltered')
        },
        "_categories": {
            slug: {"name": cfg["name"], "emoji": cfg.get("emoji", "")}
            for slug, cfg in CATEGORIES.items()
        },
        "items": [],
    }

    for article in selected:
        item = {
            "id": article.link,
            "url": article.link,
            "title": article.title,
            "content_html": _clean_scraped_text(_strip_markdown_links(article.description or "")),
            "date_published": _published_iso(article.pub_date),
            "authors": [{"name": article.source, "url": article.source_url}],
            "_score": article.score,
            "_quality": article.quality,
            "_relevance": article.relevance,
            "_local_score": article.local,
            "_category": article.category or 'news',
            "_content_type": article.content_type,
            "_selection_bucket": bucket_label(article),
            "_stratum_weight": stratum_weight(article),
            "_shipped": bucket_label(article) != 'unfiltered',
            # The pool is captured before the feed's scrub, so this is independent of
            # _shipped: the show and the feed are separate verdicts, not nested ones.
            # A gate reject is cached but dropped at the exclusion choke point, so it
            # is not in the show's pool.
            "_in_podcast_pool": _in_show_pool(article, pool_links),
            "_theme_scores": theme_scores(article),
            "_theme_scores_raw": theme_scores_raw(article),
            "_today": today_name,
            "_today_label": today_label,
        }
        item['image'] = _item_image(article)

        # review.html keys every rating on `url` and the feedback ledger has to
        # stay joinable with pipeline links, so `url` is always the publisher URL
        # here. Apple News rides along as a separate badge instead of a swap.
        subscriber_label = SUBSCRIBER_ACCESS.get(article.source)
        if subscriber_label:
            item['_subscriber_access'] = subscriber_label
            if subscriber_label.startswith('Apple News'):
                apple_url, _tier = resolve_apple_news_url(article, _apple_news_cache)
                if apple_url:
                    item['_apple_news_url'] = apple_url

        feed['items'].append(item)

    # Likeliest-wanted first. Only the order changes: which articles were sampled, and
    # their stratum weights, are settled above.
    predict = _reader_model()
    if predict:
        for article, item in zip(selected, feed['items']):
            item['_likely'] = round(100 * predict({
                'selection_bucket': item['_selection_bucket'],
                'source': article.source,
                'original_category': item['_category'],
                'content_type': article.content_type,
                'relevance': article.relevance,
            }))
        feed['items'].sort(key=lambda i: -i['_likely'])
        feed['_sorted_by'] = 'likely'

    write_feed(feed, 'feed-review.json')

    print(f"📋 Review feed {batch}: {len(feed['items'])} articles "
          f"({_stratum_sampled.get('wildcard', 0)} wildcard, "
          f"{_stratum_sampled.get('near_miss', 0)} near-miss, "
          f"{_stratum_sampled.get('in_feed', 0)} in-feed, "
          f"{unfiltered_taken} unfiltered, "
          f"{len(reviewed_urls)} already-reviewed and {len(offered)} offered-earlier excluded"
          f"{', sorted by likely verdict' if predict else ''})")


def bootstrap_feeds_from_podcast_cache(api_key: str = ''):
    """Repopulate empty feed JSON files from the podcast articles cache.

    Reads podcast_articles_cache.json (7-day retention) and re-scores every
    article through the live scoring pipeline (Cohere if enabled, Claude otherwise)
    so backlog articles get scores consistent with what new articles receive.
    Writes qualifying articles directly into the feed-*.json files, bypassing the
    shown-cache filter.  Intended as a one-time recovery after the Cohere scoring
    bug drained the feeds.  Run before the normal curator so the retention mechanism
    can merge these articles with new ones on the next scheduled CI run.
    """
    if not os.path.exists(PODCAST_CACHE_FILE):
        print("❌ podcast_articles_cache.json not found")
        return

    # Read-only here: bootstrap does no page fetching, so it can resolve against
    # links a previous run harvested but cannot learn new ones.
    global _apple_news_cache
    _apple_news_cache = load_apple_news_cache()

    try:
        with open(PODCAST_CACHE_FILE, 'r', encoding='utf-8') as f:
            cached = json.load(f)
    except Exception as e:
        print(f"❌ Failed to load podcast cache: {e}")
        return

    retention_cutoff = datetime.now(timezone.utc) - timedelta(days=LIMITS['feed_retention_days'])

    # Build Article objects from podcast cache entries so we can pass them through
    # the scoring pipeline rather than using their stored (Claude-era) scores.
    articles: List[Article] = []
    skipped = 0
    for item in cached:
        link = item.get('link', '')
        if not link:
            skipped += 1
            continue
        # Skip podcast-only candidates — bootstrap should only repopulate feeds with
        # articles that passed the full main-feed quality pipeline. Old cache entries
        # without the flag default to True for backward compatibility.
        if not item.get('main_feed_quality', True):
            skipped += 1
            continue
        try:
            pub_date = datetime.fromisoformat(item['pub_date'])
        except Exception:
            skipped += 1
            continue
        if pub_date <= retention_cutoff or is_blocked_source(item.get('source')):
            skipped += 1
            continue
        entry = _AttrDict({
            'title': item.get('title', ''),
            'link': link,
            'description': item.get('description', '') or item.get('summary', ''),
            'summary': item.get('summary', ''),
            'published_parsed': None,
            'updated_parsed': None,
            'media_thumbnail': [],
            'media_content': [],
            'enclosures': [],
        })
        try:
            article = Article(entry, item.get('source', ''), item.get('source_url', ''))
            article.pub_date = pub_date
            if item.get('image'):
                article.image = item['image']
            # Preserve original category as a hint; scoring may override it
            article.category = item.get('category') or 'news'
            article.score = item.get('score', 0)
            articles.append(article)
        except Exception:
            skipped += 1

    print(f"📦 Bootstrap: {len(cached)} cached → {len(articles)} within retention ({skipped} skipped)")

    # Score through the live pipeline so backlog articles get the same treatment
    # as new articles.  Check the scored_articles_cache first so articles already
    # scored with valid Q/R/L dimensional entries are not re-scored unnecessarily.
    # Only articles missing from the cache, or present in the old single-score
    # format (no 'quality' key), are sent to the scoring API.
    if cohere_integration.is_enabled():
        try:
            interests = config_loader.load_news_interests().strip()
        except Exception:
            interests = 'Technology, science, climate, local news'

        scored_cache = _scored_cache.load()
        already_cached: List[Article] = []
        uncached_bootstrap: List[Article] = []
        for article in articles:
            entry = scored_cache.get(article.url_hash)
            if entry and 'quality' in entry:
                article.score = entry['score']
                article.quality = entry['quality']
                article.relevance = entry['relevance']
                article.local = entry.get('local', 0)
                article.category = entry.get('category', article.category) or 'news'
                already_cached.append(article)
            else:
                uncached_bootstrap.append(article)

        print(f"🔮 Bootstrap Cohere scoring: {len(already_cached)} cached, "
              f"{len(uncached_bootstrap)} need scoring...")

        if uncached_bootstrap:
            rerank_scores = cohere_integration.score_with_rerank(uncached_bootstrap, interests)
            if not rerank_scores:
                print("⚠️  Cohere returned no scores — keeping stored podcast-cache scores")
            else:
                timestamp = datetime.now(timezone.utc).timestamp()
                for article in uncached_bootstrap:
                    # Fall back to the stored podcast-cache score so a Cohere API hiccup
                    # does not zero out every article and produce an empty bootstrap.
                    score, _ = rerank_scores.get(article.url_hash, (article.score, ''))
                    article.score = score
                    article.quality = score
                    article.relevance = score
                    article.local = 0
                    # Re-derive category from keywords so it matches the regular pipeline
                    article.category = (categorize_article(article.title, article.description)
                                         or article.category or 'news')
                    scored_cache.setdefault(article.url_hash, {}).update({
                        'score': score,
                        'quality': score,
                        'relevance': score,
                        'local': 0,
                        'category': article.category,
                        'story_group': None,
                        'timestamp': timestamp,
                    })
                _scored_cache.save(scored_cache)
                print(f"   ✅ Scored and cached {len(uncached_bootstrap)} new articles")

        articles = already_cached + uncached_bootstrap

    elif api_key:
        # Claude fallback — uses the scored_articles_cache so already-cached articles
        # are free; only articles not yet in cache will be billed.
        print(f"🤖 Scoring bootstrap articles through Claude...")
        articles = score_articles_with_claude(articles, api_key)
    else:
        print("⚠️  No scoring API available — using stored podcast-cache scores")

    articles = apply_dimension_adjustments(articles)

    quality_articles = [a for a in articles if a.score >= min_score_for_category(a.category)]
    print(f"⭐ Quality filter (score >= {LIMITS['min_claude_score']}, "
          f"per-category overrides {LIMITS.get('min_score_by_category', {})}): "
          f"{len(articles)} → {len(quality_articles)} articles")

    # Group by category
    categorized: Dict[str, List[Article]] = defaultdict(list)
    for article in quality_articles:
        cat = reader_category(article)
        if cat not in CATEGORIES:
            cat = 'news'
        categorized[cat].append(article)

    print(f"\n📂 Bootstrap categorization:")
    for cat_key in CATEGORIES.keys():
        print(f"  {cat_key}: {len(categorized[cat_key])} articles")

    total_written = 0
    for cat_key in CATEGORIES.keys():
        items: List[Article] = sorted(categorized.get(cat_key, []),
                                      key=lambda a: a.score, reverse=True)

        # Load any existing feed to avoid duplicates
        feed_file = f"feed-{cat_key}.json"
        existing_urls: set = set()
        existing_items: list = []
        if os.path.exists(feed_file):
            try:
                with open(feed_file, 'r', encoding='utf-8') as f:
                    existing_feed = json.load(f)
                for ei in existing_feed.get('items', []):
                    try:
                        pub_date = datetime.fromisoformat(ei['date_published'].replace('Z', '+00:00'))
                    except Exception:
                        continue
                    if pub_date > retention_cutoff:
                        existing_urls.add(item_source_link(ei))
                        existing_items.append(ei)
            except Exception:
                pass

        cat_config = CATEGORIES[cat_key]
        feed_config = FEEDS_CONFIG['feeds'][cat_key]
        feed = {
            "version": "https://jsonfeed.org/version/1.1",
            "title": f"{cat_config['emoji']} {feed_config['title']}",
            "home_page_url": FEEDS_CONFIG['base_url'],
            "feed_url": f"{FEEDS_CONFIG['base_url']}/feed-{cat_key}.json",
            "description": feed_config['description'],
            "icon": f"{FEEDS_CONFIG['base_url']}/favicon.ico",
            "authors": [{"name": FEEDS_CONFIG['author']}],
            "language": "en",
            "items": list(existing_items),
        }

        added = 0
        for article in items:
            if not article.link or article.link in existing_urls:
                continue
            feed_item = {
                "id": article.link,
                "url": article.link,
                "title": (article.title if article.title.startswith(f"[{article.source}]")
                          else f"[{article.source}] {article.title}"),
                "content_html": _clean_scraped_text(article.description or ''),
                "date_published": _published_iso(article.pub_date),
                "authors": [{"name": article.source, "url": article.source_url}],
                "_score": article.score,
                "image": _item_image(article),
            }
            if cat_key == 'local':
                feed_item['_local'] = True
                feed_item['tags'] = ['local-priority']

            subscriber_label = SUBSCRIBER_ACCESS.get(article.source)
            if subscriber_label:
                feed_item['title'] = f"🔓 {feed_item['title']}"
                feed_item.setdefault('tags', []).append('subscriber-access')
                apply_subscriber_links(feed_item, article, subscriber_label)

            feed['items'].append(feed_item)
            existing_urls.add(article.link)
            added += 1

        feed['items'].sort(key=lambda x: x.get('date_published', ''), reverse=True)
        feed['items'] = feed['items'][:LIMITS['max_feed_size']]

        write_feed(feed, feed_file)

        # Keep the RSS mirror in step, so a standalone bootstrap run does not
        # leave subscribers on a stale .xml.
        if feed_config.get('rss'):
            generate_rss_feed(feed, f"{os.path.splitext(feed_file)[0]}.xml")

        if added:
            print(f"  ✅ {cat_key}: wrote {added} bootstrap articles ({len(feed['items'])} total)")
            total_written += added
        else:
            print(f"  — {cat_key}: no new bootstrap articles (feed already has {len(existing_items)})")

    print(f"\n🎉 Bootstrap complete: {total_written} articles written across {len(CATEGORIES)} feeds")


def _fetch_feed_plain(feed: Dict, cutoff: datetime) -> List[Article]:
    """One unconditional GET of a feed, parsed and filtered; [] on any failure.

    Not fetch_feed_articles(): the conditional-GET state, the failure counts and
    the paid fallbacks belong to the nightly, which must still see these items
    as new and must not have its backoff ladder moved by a between-runs pass.
    """
    try:
        response = requests.get(feed['url'], timeout=10,
                                headers={'User-Agent': _BROWSER_UA, 'Accept': _FEED_ACCEPT})
        response.raise_for_status()
    except requests.RequestException as e:
        print(f"  ⚠️ {feed['title']}: {e}")
        return []
    return _articles_from_feed_bytes(response.content, feed, cutoff, feed['url'])


def _load_feed_items(cat_key: str) -> Optional[List[Dict]]:
    """Items of the published ``feed-<cat>.json`` in the working directory, or None if absent."""
    feed_file = f"feed-{cat_key}.json"
    if not os.path.exists(feed_file):
        return None
    with open(feed_file, 'r', encoding='utf-8') as f:
        return json.load(f).get('items', [])


def _write_spliced_feed(cat_key: str, items: List[Dict], new: List[Article], output_dir: str) -> List[str]:
    """Write ``new`` on top of a feed's existing items into ``output_dir``; return the paths written."""
    all_items = new + [_article_from_feed_item(item, keep_hot_mark=True)
                       for item in items if not _is_digest_item(item)]  # a leftover digest goes
    all_items.sort(key=lambda a: a.pub_date, reverse=True)
    out_path = os.path.join(output_dir, f"feed-{cat_key}.json")
    os.makedirs(output_dir, exist_ok=True)
    generate_json_feed(all_items, cat_key, out_path)
    written = [out_path]
    if FEEDS_CONFIG['feeds'][cat_key].get('rss'):
        written.append(f"{os.path.splitext(out_path)[0]}.xml")
    print(f"  ➕ {cat_key}: {', '.join(a.title for a in new)}")
    return written


def refresh_editorial_feeds(opml_path: str = 'feeds.opml', output_dir: str = 'output') -> List[str]:
    """Splice new items from editorial-exempt sources into the feeds already carrying them.

    The nightly run is at 06:00 UTC and the podcast publishes its episode review
    at about 10:05 UTC, so the review reached feed-local a day late. The podcast's
    review job dispatches this pass once the review is live. It makes no API call,
    writes no cache and makes no category decision: a source's new items go only
    into feeds that already carry that source, so a source the nightly has never
    placed is left to the nightly. The next nightly sees the same URL as new and
    replaces this copy through the ordinary retention merge.

    Writes each changed feed, and its RSS mirror, into ``output_dir`` and returns
    the paths written. Feeds are read from the working directory.
    """
    global _apple_news_cache
    _apple_news_cache = load_apple_news_cache()  # retained subscriber links must not change

    sources = [f for f in parse_opml(opml_path) if f['title'] in EDITORIAL_EXEMPT_SOURCES]
    cutoff = datetime.now(timezone.utc) - timedelta(hours=SYSTEM['lookback_hours'])
    fresh: List[Article] = []
    for feed in sources:
        fresh += _fetch_feed_plain(feed, cutoff)

    written: List[str] = []
    for cat_key in CATEGORIES:
        items = _load_feed_items(cat_key) if fresh else None
        if items is None:
            continue
        carried = {(item.get('authors') or [{}])[0].get('name') for item in items}
        known = {canonicalize_url(item_source_link(item)) for item in items}
        new = [a for a in fresh if a.source in carried and canonicalize_url(a.link) not in known
               and EDITORIAL_HOME.get(a.source, cat_key) == cat_key]
        if new:
            written += _write_spliced_feed(cat_key, items, new, output_dir)

    print(f"🗞️  Editorial refresh: {len(written)} file(s) written")
    return written


def _hot_provisional_category(article: Article, local_signals: List[str]) -> str:
    """The category a hot-refresh candidate would land in, without a Claude call.

    Mirrors what the nightly does before deep scoring: a scraped paper is
    `local`, a `local_signals` place in the title makes it `local`
    (apply_dimension_adjustments), and anything else takes its keyword category.
    """
    if article.category:
        return article.category
    if any(signal in article.title.lower() for signal in local_signals):
        return 'local'
    return categorize_article(article.title, article.description) or 'news'


def _hot_admits(article: Article, min_score: int, gate_floor: int) -> bool:
    """Whether a gated candidate clears the hot-refresh bar.

    Higher than the nightly's: this pass has no relevance score and no slot
    competition, so it admits only what the nightly would plainly ship. Cariboo
    news is admitted on its anchor; anything else needs a major world event (the
    world lane's flag, at the gate floor) or a top-band score — the gate score
    after the source-type adjustment, as the nightly ranks gate-scored articles.
    An unjudged article (gate outage) is held for the nightly: this pass fails
    closed, because the nightly is its safety net.
    """
    if article.gate_reject is not False or _feed_rejects(article):
        return False
    if article.category == 'local':
        return True
    if article.q_gate is None:
        return False
    return article.score >= min_score or (bool(article.gate_world) and article.q_gate >= gate_floor)


def refresh_hot_feeds(opml_path: str = 'feeds.opml', output_dir: str = 'output') -> List[str]:
    """Between nightlies, splice clearly newsworthy new articles into the hot categories.

    The nightly fetched at 04:00 UTC (9 PM Pacific), so a story that breaks in the
    evening (2026-10-17's municipal election results) waited a whole day. It now
    starts at 06:00 UTC (11 PM); later news still waits. This pass
    runs hourly on the same feeds and reuses the nightly's own
    stages, but only on the delta and only the cheap ones:

    - **Fetch** every OPML feed and the local scrapes with plain GETs. No
      conditional-GET state, no paid fallbacks, no topic queries. Kagi News
      (free) is read once a day, by the first run after its 12:00 UTC batch
      (`kite_batch_max_age_hours`), so World and Canada clusters reach `news`
      that afternoon rather than with the next nightly.
    - **Delta**: an article the nightly already gated is in the scored cache;
      the shown caches and the published feeds hold everything already placed.
      What is left was published since the nightly looked.
    - **Score** with the quality gate only: one Haiku call per 30 articles, no
      Cohere, no deep scoring. Only candidates headed for a hot category are
      gated at all.
    - **Admit** above a higher bar than the nightly's (_hot_admits), capped per
      category per run.

    It writes no cache and commits nothing: the next nightly sees every article
    placed here as new, judges it with the full pipeline, and supersedes this
    copy if it files the story differently (``_hot_refresh`` in the merge).

    Writes each changed feed into ``output_dir`` and returns the paths written.
    """
    cfg = SYSTEM.get('hot_refresh', {})
    if not cfg.get('enabled', False):
        print("🔥 Hot refresh: disabled (config/system.json)")
        return []
    api_key = os.getenv('ANTHROPIC_API_KEY', '')
    if not api_key:
        print("🔥 Hot refresh: ANTHROPIC_API_KEY not set — nothing to gate with")
        return []

    categories: List[str] = [c for c in cfg.get('categories', ['local', 'news']) if c in CATEGORIES]
    max_new: Dict[str, int] = cfg.get('max_new_per_run', {})
    min_score = int(cfg.get('min_score', 65))
    gate_floor = LIMITS.get('quality_gate', {}).get('gate_floor', 25)
    # The six-hourly GitHub backstop (Worker down) reads its whole gap; the hourly
    # Worker runs read 3 h, since each run re-gates its window (scheduling-and-ci.md).
    backstop = os.getenv('HOT_REFRESH_BACKSTOP', '').lower() == 'true'
    lookback = cfg.get('backstop_lookback_hours', 6) if backstop else cfg.get('lookback_hours', 6)
    cutoff = datetime.now(timezone.utc) - timedelta(hours=lookback)
    local_signals = [s.lower() for s in FILTERS.get('local_signals', [])]

    global _apple_news_cache
    _apple_news_cache = load_apple_news_cache()  # retained subscriber links must not change

    # Read before the gate writes to it: an entry here means the nightly judged it.
    seen_by_nightly = set(_scored_cache.load())
    shown = _shown_cache.load()
    shown_terms = [frozenset(v['terms']) for v in _shown_terms_cache.load().values()
                   if isinstance(v, dict) and v.get('terms')]

    feeds = [f for f in parse_opml(opml_path) if f['title'] not in EDITORIAL_EXEMPT_SOURCES]
    fetched: List[Article] = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
        for articles in pool.map(lambda f: _fetch_feed_plain(f, cutoff), feeds):
            fetched.extend(articles)
    if 'local' in categories:
        fetched.extend(_article_from_scrape(entry) for entry in scrape_local_news())
    fetched = apply_prescore_filter(fetched)
    kite_age = cfg.get('kite_batch_max_age_hours')
    if kite_age is not None:
        # A cluster's own articles are hours older than this pass's window; the
        # delta below is what keeps the nightly's copies out.
        fetched.extend(fetch_kite_news(
            datetime.now(timezone.utc) - timedelta(hours=SYSTEM['lookback_hours']),
            max_batch_age_hours=kite_age))

    unique = deduplicate_articles(fetched)
    fresh = [
        a for a in unique
        if a.url_hash not in seen_by_nightly and a.url_hash not in shown
        and a.source not in EDITORIAL_EXEMPT_SOURCES
        and not _is_cross_run_story_dupe(a, shown_terms)
    ]

    # Short-circuit before paying: only articles headed for a hot category are gated.
    candidates = []
    for a in fresh:
        a.category = _hot_provisional_category(a, local_signals)
        if reader_category(a) in categories:
            candidates.append(a)
    print(f"\n🔥 Hot refresh: fetched {len(fetched)} → unique {len(unique)} → "
          f"unseen {len(fresh)} → {len(candidates)} headed for {', '.join(categories)}")
    if not candidates:
        return []

    score_quality_gate(candidates, api_key)
    for a in candidates:
        if a.category != 'local':
            a.score = int(a.q_gate or 0)
            a.gate_scored = True
    apply_dimension_adjustments(candidates)  # local-signal floor; un-anchored local → news

    written: List[str] = []
    for cat_key in categories:
        items = _load_feed_items(cat_key)
        if items is None:
            continue  # the nightly has not built this feed yet
        known = {canonicalize_url(item_source_link(item)) for item in items}
        item_terms = [_feed_item_terms(item) for item in items if not _is_digest_item(item)]
        ranked = sorted((a for a in candidates if a.category == cat_key),
                        key=lambda a: (a.score, a.pub_date), reverse=True)
        new: List[Article] = []
        for a in ranked:
            if len(new) >= int(max_new.get(cat_key, 3)):
                break
            if not _hot_admits(a, min_score, gate_floor):
                continue
            if canonicalize_url(a.link) in known or _overlaps_story(a.title_terms, item_terms):
                continue
            if cat_key == 'local':
                a.score = max(a.score, LIMITS['local_priority_score'])
            a.hot_refresh = True
            new.append(a)
            item_terms.append(a.title_terms)
        if not new:
            continue
        new = batch_fetch_images(new, max_fetch=len(new), apple_news_cache=_apple_news_cache)
        written += _write_spliced_feed(cat_key, items, new, output_dir)

    print(f"🔥 Hot refresh: {len(written)} file(s) written")
    api_summary = api_usage.format_summary()
    if api_summary:
        print(api_summary)
    return written


if __name__ == '__main__':
    if '--bootstrap-feeds' in sys.argv:
        bootstrap_feeds_from_podcast_cache(api_key=os.getenv('ANTHROPIC_API_KEY', ''))
    elif '--refresh-editorial' in sys.argv:
        refresh_editorial_feeds()
    elif '--refresh-hot' in sys.argv:
        refresh_hot_feeds()
    else:
        main()
