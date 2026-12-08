#!/usr/bin/env python3
"""Weekly calibration agent for the Super RSS Curator.

Reviews the rolling `calibration_stats_cache.json` (written each pipeline
run by `super_rss_curator_json.py::record_run_stats`) against the curator's
stated interests, maintains cross-week memory of recurring issues in
`calibration_memory/`, and proposes small, bounded adjustments to a
whitelisted set of config knobs (`config/calibration_bounds.json`).

Proposed changes are clamped to safety bounds, checked against
`global_caps` and a flip-flop guard, then either applied to
`config/limits.json` / `config/podcast_schedule.json` (auto-apply mode) or
left as a dry-run report. Every run appends a section to `CALIBRATION_LOG.md`
and updates the memory files.

Runs as its own weekly GitHub Actions job, separate from the twice-daily
pipeline. On any unexpected error this module logs "no changes" and exits 0
so it never fails the workflow.
"""

import json
import os
import re
import sys
import traceback
from collections import defaultdict
from copy import deepcopy
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import anthropic

import api_usage
import config_loader
import evolution_policy
from cache import atomic_write_text

BASE_DIR = Path(__file__).parent
MEMORY_DIR = BASE_DIR / 'calibration_memory'
CALIBRATION_LOG_FILE = BASE_DIR / 'CALIBRATION_LOG.md'
CALIBRATION_STATS_CACHE_FILE = BASE_DIR / 'calibration_stats_cache.json'

RECURRING_ISSUES_FILE = MEMORY_DIR / 'recurring_issues.json'
CHANGE_HISTORY_FILE = MEMORY_DIR / 'change_history.json'
NOTES_FILE = MEMORY_DIR / 'notes.md'
BENCHMARKS_FILE = MEMORY_DIR / 'benchmarks.json'
FEEDBACK_AUDIT_FILE = config_loader.private_path('article_review_audit_summary.json')

# Haiku 5.5 since 2026-10-08, at a twentieth of Sonnet 5's price. Thinking stays
# off (the answer is one JSON object, and thinking would share max_tokens with
# it); effort `high` buys the stricter instruction following this agent needs
# to stay inside calibration_bounds.json. `disabled` is accepted up to `high`.
MODEL = api_usage.HAIKU_MODEL
EFFORT = "high"
MAX_TOKENS = 8000
FEEDBACK_AUDIT_MAX_AGE_DAYS = 14
LOG_KEEP_DAYS = 56            # CALIBRATION_LOG.md keeps 8 weeks of full entries
NOTES_KEEP_ENTRIES = 6        # notes.md keeps this many dated entries raw
NOTES_LESSONS_MAX_TOKENS = 1200
EARLIER_RUNS_HEADER = '## Earlier runs (one line each)'
LESSONS_HEADER = '## Standing lessons'


# ---------------------------------------------------------------------------
# Audit data
# ---------------------------------------------------------------------------

def _load_stats_records() -> List[Dict]:
    if not CALIBRATION_STATS_CACHE_FILE.exists():
        return []
    try:
        with open(CALIBRATION_STATS_CACHE_FILE, 'r', encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return []


def gather_audit_data(window_days: int = 14) -> Dict:
    """Summarize the rolling run-stats cache for the calibration prompt.

    Returns aggregate/time-series data only; per-run analysis (e.g. detecting
    "theme score collapse") is left to the model, which has the full series.
    """
    records = _load_stats_records()
    cutoff = datetime.now(timezone.utc) - timedelta(days=window_days)
    in_window = []
    for r in records:
        try:
            if datetime.fromisoformat(r['timestamp']) > cutoff:
                in_window.append(r)
        except (KeyError, ValueError):
            continue
    in_window.sort(key=lambda r: r.get('timestamp', ''))

    summary: Dict[str, Any] = {
        'window_days': window_days,
        'run_count': len(in_window),
        'run_ids': [r.get('run_id') for r in in_window],
    }
    if not in_window:
        return summary

    summary['date_range'] = {
        'first': in_window[0].get('timestamp'),
        'last': in_window[-1].get('timestamp'),
    }

    # Ingest / dedup trend
    summary['ingest'] = [
        {
            'run_id': r.get('run_id'),
            'fetched': r.get('ingest', {}).get('fetched'),
            'deduped': r.get('ingest', {}).get('deduped'),
            'new': r.get('ingest', {}).get('new'),
            'cross_run_story_dupes': r.get('ingest', {}).get('cross_run_story_dupes'),
        }
        for r in in_window
    ]

    # Composite score histograms per category, aggregated across the window
    score_hist_totals: Dict[str, Dict[str, int]] = defaultdict(lambda: defaultdict(int))
    for r in in_window:
        for cat, hist in r.get('scoring', {}).get('score_histogram_by_category', {}).items():
            for bucket, count in hist.items():
                score_hist_totals[cat][bucket] += count
    summary['score_histogram_by_category'] = {
        cat: dict(buckets) for cat, buckets in score_hist_totals.items()
    }

    # Dimensional histograms (Q/R/L) per category — only present in records from post-rearchitecture runs
    for dim_key in ('quality', 'relevance', 'local'):
        dim_hist_totals: Dict[str, Dict[str, int]] = defaultdict(lambda: defaultdict(int))
        for r in in_window:
            for cat, hist in r.get('scoring', {}).get(f'{dim_key}_histogram_by_category', {}).items():
                for bucket, count in hist.items():
                    dim_hist_totals[cat][bucket] += count
        summary[f'{dim_key}_histogram_by_category'] = {
            cat: dict(buckets) for cat, buckets in dim_hist_totals.items()
        }

    # Content type breakdown per category, aggregated across the window
    content_type_totals: Dict[str, Dict[str, int]] = defaultdict(lambda: defaultdict(int))
    for r in in_window:
        for cat, breakdown in r.get('scoring', {}).get('content_type_breakdown_by_category', {}).items():
            for ct, count in breakdown.items():
                content_type_totals[cat][ct] += count
    summary['content_type_breakdown_by_category'] = {
        cat: dict(cts) for cat, cts in content_type_totals.items()
    }

    # Scrub removals aggregated by category
    cohere_removed: Dict[str, int] = defaultdict(int)
    haiku_removed: Dict[str, int] = defaultdict(int)
    for r in in_window:
        scrub = r.get('scrub', {})
        for cat, n in scrub.get('cohere_removed_by_category', {}).items():
            cohere_removed[cat] += n
        for cat, n in scrub.get('haiku_removed_by_category', {}).items():
            haiku_removed[cat] += n
    summary['scrub_removed_by_category'] = {
        'cohere': dict(cohere_removed),
        'haiku': dict(haiku_removed),
    }

    # Quality gate pass/drop totals by category
    passed: Dict[str, int] = defaultdict(int)
    dropped: Dict[str, int] = defaultdict(int)
    world_lane = 0
    for r in in_window:
        qg = r.get('quality_gate', {})
        for cat, n in qg.get('passed_by_category', {}).items():
            passed[cat] += n
        for cat, n in qg.get('dropped_below_floor_by_category', {}).items():
            dropped[cat] += n
        world_lane += qg.get('world_lane_count', 0)
    summary['quality_gate_totals_by_category'] = {
        'passed': dict(passed),
        'dropped_below_floor': dict(dropped),
        # Counted inside passed['news'] and on top of its max_slots by design
        # (feed_slots.news.world_slots, a forbidden knob).
        'news_world_lane': world_lane,
    }

    # Theme scoring trend per day (time series of mean/scored/histogram)
    theme_score_trends: Dict[str, List[Dict]] = defaultdict(list)
    for r in in_window:
        for day, stats in r.get('theme_scoring', {}).items():
            theme_score_trends[day].append({
                'run_id': r.get('run_id'),
                'mean': stats.get('mean'),
                'max': stats.get('max'),
                'scored': stats.get('scored'),
                'histogram': stats.get('histogram'),
            })
    summary['theme_score_trends'] = dict(theme_score_trends)

    # Theme routing trend (cross-day banking)
    summary['theme_routing'] = [
        {'run_id': r.get('run_id'), **r.get('theme_routing', {})}
        for r in in_window if r.get('theme_routing')
    ]

    # Podcast feed composition per day (one entry per run that generated that day's feed)
    podcast_feed_trends: Dict[str, List[Dict]] = defaultdict(list)
    for r in in_window:
        for day, fs in r.get('podcast_feeds', {}).items():
            podcast_feed_trends[day].append({'run_id': r.get('run_id'), **fs})
    summary['podcast_feed_trends'] = dict(podcast_feed_trends)

    # Holdover bank size trend (end-of-run snapshot) + banked-today counts
    summary['holdover'] = [
        {
            'run_id': r.get('run_id'),
            'bank_size_by_day_eod': r.get('holdover', {}).get('bank_size_by_day_eod', {}),
            'banked_today': r.get('holdover', {}).get('banked_today', 0),
        }
        for r in in_window if r.get('holdover')
    ]

    # Final feed sizes trend
    summary['final_feeds'] = [
        {'run_id': r.get('run_id'), **r.get('final_feeds', {})}
        for r in in_window
    ]

    # Noise-to-signal ratio per run: (fetched - final_total) / final_total
    # "Signal" = total articles in final feeds; "noise" = everything fetched that didn't make it.
    nts_series = []
    for r in in_window:
        fetched = r.get('ingest', {}).get('fetched')
        final_counts = r.get('final_feeds', {})
        final_total = sum(v for v in final_counts.values() if isinstance(v, (int, float)))
        if fetched is not None and final_total > 0:
            nts_series.append({
                'run_id': r.get('run_id'),
                'fetched': fetched,
                'final_total': int(final_total),
                'noise_to_signal': round((fetched - final_total) / final_total, 2),
            })
    if nts_series:
        ratios = [e['noise_to_signal'] for e in nts_series]
        summary['noise_to_signal'] = {
            'series': nts_series,
            'mean': round(sum(ratios) / len(ratios), 2),
            'min': round(min(ratios), 2),
            'max': round(max(ratios), 2),
        }
    else:
        summary['noise_to_signal'] = {}

    # API cost
    costs = [r.get('api_usage', {}).get('est_cost_usd', 0) for r in in_window]
    summary['api_cost'] = {
        'total_usd': round(sum(costs), 4),
        'mean_per_run_usd': round(sum(costs) / len(costs), 4) if costs else 0,
    }

    return summary


def gather_feedback_audit() -> Dict:
    """Compact ground-truth summary of user review ratings for the prompt.

    Reads `article_review_audit_summary.json` (written weekly by
    `article_review_audit.py` in the quality-review job). Returns {} when the
    file is missing or older than FEEDBACK_AUDIT_MAX_AGE_DAYS, so the prompt
    section is simply omitted rather than feeding the model stale verdicts.
    """
    if not FEEDBACK_AUDIT_FILE.exists():
        return {}
    try:
        with open(FEEDBACK_AUDIT_FILE, 'r', encoding='utf-8') as f:
            summary = json.load(f)
    except Exception:
        return {}

    try:
        generated = datetime.strptime(summary.get('generated_at', ''), '%Y-%m-%d %H:%M UTC')
        age = datetime.now(timezone.utc) - generated.replace(tzinfo=timezone.utc)
        if age.days > FEEDBACK_AUDIT_MAX_AGE_DAYS:
            return {}
    except ValueError:
        return {}

    routing = summary.get('theme_routing', {})
    strat = summary.get('stratified') or {}
    return {
        'generated_at': summary.get('generated_at'),
        'window': summary.get('window'),
        'total_rated': summary.get('total_rated'),
        'counts': summary.get('counts'),
        'bad_pct': summary.get('bad_pct'),
        'positive_pct': summary.get('positive_pct'),
        # The only corpus-wide quality figure that survives the quota sampling.
        'stratified': {
            'weighted_positive_pct': strat.get('weighted_positive_pct'),
            'weight_coverage_pct': strat.get('weight_coverage_pct'),
            'bad_shipped': strat.get('bad_shipped'),
            'bad_correctly_rejected': strat.get('bad_correctly_rejected'),
            'reject_false_negative_pct': strat.get('reject_false_negative_pct'),
            'per_stratum_positive_pct': {
                b: c.get('positive_pct') for b, c in (strat.get('per_stratum') or {}).items()},
        },
        'score_by_rating': summary.get('score_by_rating'),
        'band_precision': summary.get('band_precision'),
        'threshold_sweep': summary.get('threshold_sweep'),
        'current_min_score': summary.get('current_min_score'),
        'by_category': summary.get('by_category'),
        'worst_sources': summary.get('worst_sources'),
        'theme_routing': {
            'rated_with_day': routing.get('rated_with_day'),
            'corrections': routing.get('corrections'),
            'correction_pct': routing.get('correction_pct'),
            'root_cause': routing.get('root_cause'),
            'per_day': routing.get('per_day'),
        },
    }


# ---------------------------------------------------------------------------
# Memory
# ---------------------------------------------------------------------------

def load_memory_context() -> Dict:
    def _load_json(path: Path, default: Dict) -> Dict:
        if not path.exists():
            return default
        try:
            with open(path, 'r', encoding='utf-8') as f:
                return json.load(f)
        except Exception:
            return default

    recurring = _load_json(RECURRING_ISSUES_FILE, {'issues': []})
    try:
        history = sync_change_history()
    except Exception as e:   # the ledger is a refinement; an unreadable one must not stop the run
        print(f"⚠️ change_history not synced with the evolution ledger: {e}")
        history = _load_json(CHANGE_HISTORY_FILE, {'changes': []})
    benchmarks = _load_json(BENCHMARKS_FILE, {'weeks': []})
    notes = ''
    if NOTES_FILE.exists():
        try:
            notes = NOTES_FILE.read_text(encoding='utf-8')
        except Exception:
            notes = ''

    try:
        blocked = config_loader.get_blocked_sources()
    except Exception:
        blocked = []

    return {
        'recurring_issues': recurring,
        'change_history': history,
        'benchmarks': benchmarks,
        'notes': notes,
        'blocked_sources': blocked,
    }


def _split_sections(text: str) -> Tuple[str, List[Tuple[str, str]]]:
    """(text before the first '## ' heading, [(heading line, body up to the next heading)])."""
    parts = re.split(r'^(## .*)$', text, flags=re.MULTILINE)
    return parts[0], list(zip(parts[1::2], parts[2::2]))


def _dated(heading: str) -> Optional[Tuple[str, str]]:
    m = re.match(r'## (\d{4}-\d{2}-\d{2})(.*)$', heading)
    return (m.group(1), m.group(2).strip()) if m else None


def _log_line(day: str, suffix: str, body: str) -> str:
    """One line for an old CALIBRATION_LOG.md entry: what it applied, or why it did not."""
    label = f'- **{day}**' + (f' {suffix}' if suffix else '')
    applied = re.search(r'\*\*Changes applied[^\n]*\*\*\n(.*?)(?=\n\*\*|\Z)', body, re.DOTALL)
    if applied:
        items = re.findall(r'^- (`[^`]+`: .*?)(?: — .*)?$', applied.group(1), re.MULTILINE)
        return f'{label} — applied {"; ".join(items)}'
    failed = re.search(r'^No changes:.*$', body, re.MULTILINE)
    if failed:
        return f'{label} — {failed.group(0).strip()}'
    if 'Audit window:' in body:
        recs = re.search(r'\*\*Human recommendations\*\*\n(.*?)(?=\n\*\*|\Z)', body, re.DOTALL)
        n_recs = len(re.findall(r'^- ', recs.group(1), re.MULTILINE)) if recs else 0
        return f'{label} — no changes' + (f', {n_recs} human recommendations' if n_recs else '')
    first = ' '.join(body.strip().split('\n\n')[0].split())
    return f'{label} — {first[:200]}' + ('…' if len(first) > 200 else '')


def compact_calibration_log(text: str, today: datetime, keep_days: int = LOG_KEEP_DAYS) -> str:
    """Cut entries older than `keep_days` to one line each, under EARLIER_RUNS_HEADER.

    Idempotent. The full rationale for every applied change stays in change_history.json,
    and git keeps the original text.
    """
    head, sections = _split_sections(text)
    cutoff = (today - timedelta(days=keep_days)).strftime('%Y-%m-%d')
    earlier: List[str] = []
    kept: List[str] = []
    folded = False
    for heading, body in sections:
        if heading == EARLIER_RUNS_HEADER:
            earlier += [line for line in body.splitlines() if line.startswith('- ')]
            continue
        dated = _dated(heading)
        if dated and dated[0] < cutoff:
            earlier.append(_log_line(dated[0], dated[1], body))
            folded = True
        else:
            kept.append(heading + body)
    if not folded:
        return text
    earlier.sort(key=lambda line: line[4:14])
    return (head.rstrip('\n') + '\n\n' + EARLIER_RUNS_HEADER + '\n\n'
            '_Older entries cut to one line. Every applied change, with its rationale, is in '
            '`calibration_memory/change_history.json`._\n\n'
            + '\n'.join(earlier) + '\n\n' + ''.join(kept))


def build_lessons_prompt(previous: str, entries: List[str], blocked: List[str]) -> str:
    prior = previous.strip() or '(none yet)'
    return f"""You keep the standing lessons for a weekly calibration agent that tunes a personal RSS
curator's config knobs. The journal entries below are being folded away; this text is the only
form in which they survive, and the agent reads it every week.

EXISTING LESSONS (keep what still holds; revise what the entries contradict):
{prior}

ENTRIES BEING FOLDED (oldest first):
{chr(10).join(entries)}

ALREADY DONE (drop any lesson or recommendation about these):
- Blocked sources: {', '.join(blocked) or 'none'}

Write 8-12 plain bullets (- ...), under 350 words: which knob changes moved what, what did not
work, standing human directives, open questions. Drop week-specific numbers unless one is a
reference baseline. Merge rather than append: this replaces the existing lessons entirely and
must not grow over time."""


def compact_notes(api_key: str, keep_entries: int = NOTES_KEEP_ENTRIES) -> bool:
    """Fold notes.md entries older than the last `keep_entries` into LESSONS_HEADER.

    One Haiku call, only when there is something to fold. Never raises: on any failure
    the notes stay as they were, so the run loses nothing. Returns True when it folded.
    """
    if not NOTES_FILE.exists():
        return False
    head, sections = _split_sections(NOTES_FILE.read_text(encoding='utf-8'))
    lessons = ''.join(body for heading, body in sections if heading == LESSONS_HEADER)
    lessons = re.sub(r'^_Folded from .*_$', '', lessons, flags=re.MULTILINE).strip()
    entries = [heading + body for heading, body in sections if _dated(heading)]
    if len(entries) <= keep_entries:
        return False
    fold, keep = entries[:-keep_entries], entries[-keep_entries:]
    try:
        blocked = config_loader.get_blocked_sources()
    except Exception:
        blocked = []
    try:
        response = anthropic.Anthropic(api_key=api_key).messages.create(
            model=MODEL,
            max_tokens=NOTES_LESSONS_MAX_TOKENS,
            extra_body=api_usage.HAIKU_EXTRA_BODY,
            messages=[{'role': 'user',
                       'content': build_lessons_prompt(lessons, [e.strip() for e in fold], blocked)}],
        )
        api_usage.record_claude_usage(response.usage, stage='calibration_notes')
        text = api_usage.response_text(response).strip()
    except Exception as e:
        print(f"  ⚠️ Notes compaction failed ({type(e).__name__}: {e}); keeping notes as they are")
        return False
    if not text or response.stop_reason == 'max_tokens':
        print("  ⚠️ Notes compaction returned no usable text; keeping notes as they are")
        return False
    through = _dated(fold[-1].split('\n', 1)[0])[0]
    atomic_write_text(NOTES_FILE, (
        head.rstrip('\n') + '\n\n' + LESSONS_HEADER + '\n\n'
        f'_Folded from journal entries through {through}; rewritten each fold, not appended._\n\n'
        + text + '\n\n' + ''.join(keep)))
    print(f"  🗜️ Folded {len(fold)} old notes entries into standing lessons")
    return True


# ---------------------------------------------------------------------------
# Prompt construction
# ---------------------------------------------------------------------------

OUTPUT_SCHEMA = """Respond with a single JSON object (no markdown fences) with this shape:
{
  "analysis": "2-4 paragraph summary of what you observed in the audit window",
  "proposed_changes": [
    {"knob": "limits.min_score_by_category.ai-tech", "new_value": 25, "rationale": "..."}
  ],
  "proposed_keyword_changes": [
    {"knob": "podcast.schedule.saturday.anti_keywords", "additions": ["..."], "removals": ["..."], "rationale": "..."}
  ],
  "issue_updates": [
    {"id": "tuesday-theme-score-collapse", "theme": "tuesday", "status": "open|monitoring|resolved",
     "description": "...", "actions_taken": "summary of what this run did about it (or 'none')",
     "recommendation_pending": false}
  ],
  "human_recommendations": [
    "Free-text recommendations for changes outside the auto-tunable whitelist (e.g. scoring_prompt rewrites, category definitions)."
  ]
}
Only propose changes for knobs listed in calibration_bounds.json's "knobs" or "keyword_lists" sections.
Never propose changes to anything in the "forbidden" list — raise those as human_recommendations instead.
If nothing needs to change, return empty lists for proposed_changes/proposed_keyword_changes/issue_updates,
and still fill in "analysis"."""

PHILOSOPHY = """You are the weekly calibration agent for a personal RSS/podcast curation pipeline.
Your job is to keep the article scoring, filtering, and podcast theme routing aligned with the
maintainer's stated interests, based on aggregate statistics from recent runs (no article text or
URLs are available to you, only counts/histograms/means).

Scoring model: articles are scored on three dimensions — Q (quality: journalistic depth/sourcing,
0-100), R (relevance: match to curator interests, 0-100), and L (local: Cariboo/BC specificity,
0-100). The composite score is w_q*Q + w_r*R + w_l*L (general weights: 0.25/0.55/0.20; podcast
adds a theme weight w_t). Articles also receive a content_type label (analysis, breaking, opinion,
feature, recap, fluff, sponsored, wire); fluff and sponsored are hard-dropped before quality
gating. Wire content gets a wire_quality_penalty applied to its Q score; articles matching local
Cariboo/BC keywords get a local_keyword_bonus added to their L score. Both modifiers live in
scoring_modifiers.json and appear in the calibration bounds as tunable knobs. The audit data
includes per-dimension histograms (quality/relevance/local) starting from the first pipeline run
after the 2026-06-15 rearchitecture; older records in the 14-day window will show empty
dimensional histograms — note the data transition when interpreting trends.

Guidelines:
- Be conservative. Prefer small steps (the bounds file enforces max_step, but you should usually
  propose less than the max unless evidence is strong).
- Use memory: don't propose reversing a change made in the last few runs unless you have new
  evidence the previous change made things worse. If a change you made previously hasn't had
  enough time to show effect, say so in "analysis" and don't touch that knob again yet.
- Distinguish between "this knob is the right lever" vs "the real fix is a prompt/category
  change" (those are forbidden for auto-edit — surface them as human_recommendations).
- A theme whose mean score is collapsing toward 0 across multiple consecutive runs is a strong
  signal (often caused by a scoring_prompt change) — flag it as a recurring issue. If lowering
  min_score/holdover_threshold won't fix a near-zero mean, say so and recommend a prompt review
  instead of just lowering thresholds repeatedly.
- Keyword list changes should be small, specific, and grounded in what's plausible for the theme.
- When diagnosing low composite scores, check whether the issue is in a specific dimension (e.g.
  Q collapsing for a category, or L stuck at zero for articles that should be local). Propose
  dimensional modifier changes only if the histogram evidence is clear.
- The audit data may include a "User feedback audit" section derived from the maintainer's explicit
  good/interesting/bad ratings and theme-day corrections in the review UI. That section is ground
  truth: when it conflicts with pipeline-side histograms, the user's verdicts win. 'good' and
  'interesting' are both wanted articles: 'good' fits a specific podcast day, 'interesting' is a
  candidate for any day with no specific fit. 'podcast_only' is wanted on a podcast day but not
  in the feed. Judge feed quality on positives (good+interesting, the *_positive_pct /
  positive_lost_pct fields); judge day fit on theme_routing.per_day good_pct (good+podcast_only). Quote stratified.weighted_positive_pct as feed quality, never
  the raw positive_pct (the corpus is a quota sample). Use it to justify changes — e.g. the
  threshold_sweep table shows how many user-rated bad articles each candidate min_score floor would
  cut vs. positives lost (interesting articles score low on relevance and are lost first),
  band_precision shows whether the composite score separates positives from bad at all,
  worst_sources with block_candidate=true are candidates for human_recommendations (source
  blocking is not auto-tunable; never recommend blocking a source with any positive rating), and
  theme_routing.root_cause splits day corrections into selection bugs vs. theme-scoring misses.
- Noise-to-signal ratio = (total articles fetched − sum of final feed sizes) / final_total.
  Lower = more efficient pipeline. The audit data includes per-run series and window mean/min/max;
  the benchmark history shows week-over-week trend. Use this to evaluate whether recent changes
  improved efficiency. Upstream volume is set by feeds.opml, which no knob reaches, so a rising
  ratio is a sourcing question for the human, not a reason to tighten floors. The knobs that
  move it are `haiku_scrub_floor` (articles below it are exempt from the gate's reject
  verdicts) and `min_score_by_category` (final quality gate). If feeds are running thin,
  consider raising feed_slots.max_slots.* to allow more qualifying articles through before
  lowering quality thresholds.
"""


def build_audit_prompt(
    audit_data: Dict,
    memory: Dict,
    current_config: Dict,
    bounds: Dict,
    interests_text: str,
    feedback_audit: Optional[Dict] = None,
) -> Tuple[str, str]:
    system_prompt = PHILOSOPHY + "\n\n" + OUTPUT_SCHEMA

    user_parts = [
        "## Curator interests/profile (for context, do not propose changes to this file)\n",
        interests_text.strip(),
        "\n\n## Whitelisted knobs and bounds (config/calibration_bounds.json)\n",
        json.dumps(bounds, indent=2),
        "\n\n## Current values of relevant config\n",
        json.dumps({
            'limits': current_config.get('limits', {}),
            'scoring_modifiers': current_config.get('scoring_modifiers', {}),
            'scoring_weights': current_config.get('scoring_weights', {}),
            'feed_slots': current_config.get('feed_slots', {}),
            'podcast_schedule_top_level': {
                k: v for k, v in current_config.get('podcast_schedule', {}).items()
                if k != 'schedule'
            },
            'podcast_schedule_per_theme': {
                day: {
                    'min_score': cfg.get('min_score'),
                    'holdover_threshold': cfg.get('holdover_threshold'),
                    'keywords': cfg.get('keywords', []),
                    'anti_keywords': cfg.get('anti_keywords', []),
                }
                for day, cfg in current_config.get('podcast_schedule', {}).get('schedule', {}).items()
            },
        }, indent=2),
        "\n\n## Audit data (rolling window)\n",
        json.dumps(audit_data, indent=2),
    ]
    if feedback_audit:
        user_parts += [
            "\n\n## User feedback audit (ground truth from review ratings)\n",
            json.dumps(feedback_audit, indent=2),
        ]
    user_parts += [
        "\n\n## Memory: recurring issues\n",
        json.dumps(memory.get('recurring_issues', {}), indent=2),
        "\n\n## Memory: recent change history\n",
        json.dumps(memory.get('change_history', {}), indent=2),
        "\n\n## Memory: noise-to-signal benchmark history (week-over-week)\n",
        json.dumps(memory.get('benchmarks', {}), indent=2),
        "\n\n## Memory: free-text notes\n",
        memory.get('notes', '') or '(empty)',
        "\n\n## Already blocked sources (never recommend blocking these)\n",
        ', '.join(memory.get('blocked_sources') or []) or '(none)',
        "\n\nReview the above and produce your JSON response per the schema in the system prompt.",
    ]
    return system_prompt, "\n".join(user_parts)


# ---------------------------------------------------------------------------
# Claude call
# ---------------------------------------------------------------------------

def _parse_json_response(raw: str) -> Dict:
    raw = raw.strip()
    if raw.startswith("```"):
        lines = raw.splitlines()
        inner = lines[1:]
        if inner and inner[-1].strip() == "```":
            inner = inner[:-1]
        raw = "\n".join(inner).strip()

    start = raw.find('{')
    if start == -1:
        raise ValueError("No JSON object in response")
    result, _ = json.JSONDecoder().raw_decode(raw, start)
    return result


def call_claude_with_memory(
    system_prompt: str, user_prompt: str, api_key: str
) -> Tuple[Optional[Dict], Optional[str]]:
    """Run the calibration analysis. Returns (result, error_detail).

    One retry with a larger max_tokens covers truncated responses; the SDK
    already retries transient 429/5xx itself. error_detail carries the real
    failure so the changelog never records generic boilerplate.
    """
    client = anthropic.Anthropic(api_key=api_key)
    last_error: Optional[str] = None
    for max_tokens in (MAX_TOKENS, MAX_TOKENS * 2):
        try:
            response = client.messages.create(
                model=MODEL,
                max_tokens=max_tokens,
                # anthropic==0.40.0 predates these kwargs; send them raw.
                extra_body={**api_usage.HAIKU_EXTRA_BODY,
                            "output_config": {"effort": EFFORT}},
                system=system_prompt,
                messages=[{"role": "user", "content": user_prompt}],
            )
            api_usage.record_claude_usage(response.usage)

            if response.stop_reason == 'max_tokens':
                last_error = f'response truncated at max_tokens={max_tokens}'
                print(f"  ⚠️ Calibration response truncated at {max_tokens} tokens; retrying larger")
                continue

            text = api_usage.response_text(response)
            return _parse_json_response(text), None
        except (ValueError, json.JSONDecodeError) as e:
            last_error = f'response parse failed: {e}'
            print(f"  ⚠️ Calibration agent could not parse Claude response: {e}; retrying once")
            continue
        except Exception as e:
            last_error = f'{type(e).__name__}: {e}'
            print(f"  ⚠️ Calibration agent Claude call failed: {last_error}")
            traceback.print_exc()
            break
    return None, last_error


# ---------------------------------------------------------------------------
# Validation / clamping
# ---------------------------------------------------------------------------

def _get_current_value(config: Dict, path: List[str]) -> Any:
    node = config
    for key in path:
        if not isinstance(node, dict) or key not in node:
            return None
        node = node[key]
    return node


def _is_forbidden(knob: str, forbidden: List[str]) -> bool:
    parts = knob.split('.')
    for pattern in forbidden:
        pparts = pattern.split('.')
        if len(pparts) != len(parts):
            continue
        if all(pp == '*' or pp == p for pp, p in zip(pparts, parts)):
            return True
    return False


POLICY_START = '2026-12-04'   # evolution/tunables.yaml baseline: calibration only proposes from here


def _proposal_branch(day: str, knob: str) -> str:
    return f"auto-tune/{day}-{re.sub(r'[^A-Za-z0-9._-]+', '-', knob)}"


def change_landed(change: Dict) -> bool:
    """On main: `applied` once the evolution ledger says so; pre-policy rows, unless a dry run."""
    return bool(change.get('applied', not change.get('dry_run')))


def _ledger_outcome(rows: List[Dict]) -> Tuple[str, bool]:
    """(outcome, applied) from every ledger row of one change, oldest first. Applied only
    once a live row merged and no row reverted it (feed audit 29a); a stuck revert is
    still on main. Reads all rows, not current_entries: same-day ids collide."""
    merged = [r for r in rows if r.get('mode') == 'live' and r.get('merged_at')]
    row = (merged or rows)[-1]
    applied = bool(merged) and not any(r.get('outcome') == 'reverted' for r in rows)
    if row.get('status') == 'stuck':
        return 'stuck', applied
    return row.get('outcome') or ('merged' if merged else row.get('status') or 'pending'), applied


def derive_applied(changes: List[Dict]) -> List[Dict]:
    """Each change with `outcome`/`applied` read from the evolution ledger as it is now
    (read-only). A change's rows share its branch, knob and new value: a same-day re-run
    shares the branch name (review-fix7 I2). No row yet: the change is left as written."""
    ledger = evolution_policy.read_ledger(evolution_policy.LEDGER_PATH)
    out = []
    for change in changes:
        # A policy-era row written before change_history knew the ledger (review-gap2 I1):
        # rebuild its branch, and it is not applied until the ledger shows it landed.
        legacy = ('applied' not in change and not change.get('dry_run') and change.get('knob')
                  and str(change.get('run_date', '')) >= POLICY_START)
        if legacy:
            change = dict(change, applied=False, outcome='pending',
                          ledger_branch=_proposal_branch(str(change['run_date']), change['knob']))
        key = (change.get('ledger_branch'), change.get('knob'), change.get('new_value'))
        rows = [r for r in ledger if key[0] and (r.get('branch'), r.get('knob'), r.get('new')) == key]
        if not rows:
            out.append(change)
            continue
        outcome, applied = _ledger_outcome(rows)
        out.append(dict(change, outcome=outcome, applied=applied))
    return out


def sync_change_history() -> Dict:
    """Bring each proposed change's outcome in change_history.json up to date with the
    evolution ledger; write only if something changed."""
    history = (json.loads(CHANGE_HISTORY_FILE.read_text(encoding='utf-8'))
               if CHANGE_HISTORY_FILE.exists() else {'changes': []})
    derived = derive_applied(history.get('changes', []))
    if derived != history.get('changes', []):
        history['changes'] = derived
        atomic_write_text(CHANGE_HISTORY_FILE, json.dumps(history, indent=2, ensure_ascii=False) + '\n')
    return history


def _recent_changes_for_knob(change_history: Dict, knob: str, lookback_runs: int) -> List[Dict]:
    """The flip-flop guard reads only changes that landed on main (feed audit 29a)."""
    changes = [c for c in change_history.get('changes', []) if c.get('knob') == knob and change_landed(c)]
    changes.sort(key=lambda c: c.get('run_date', ''), reverse=True)
    return changes[:lookback_runs]


def validate_and_clamp_changes(
    result: Dict,
    bounds: Dict,
    current_config: Dict,
    memory: Dict,
    envelope: Optional[Dict] = None,
) -> Tuple[List[Dict], List[Dict], List[Dict]]:
    """Validate proposed_changes/proposed_keyword_changes against calibration_bounds.json.

    With an evolution `envelope` (evolution/tunables.yaml), at most one change is
    accepted, scalar knobs must also sit inside the envelope's drift budget, and
    scoring-weight profiles (`scoring_weights.<profile>`, never in
    calibration_bounds.json) are accepted when `evolution_policy.check_group` passes.

    Returns (accepted, rejected, clamping_notes). `accepted` entries have
    'knob', 'file', 'path', 'old_value', 'new_value', 'rationale', and for
    keyword lists 'additions'/'removals' instead of old/new value.
    """
    knobs = bounds.get('knobs', {})
    keyword_lists = bounds.get('keyword_lists', {})
    forbidden = bounds.get('forbidden', [])
    global_caps = bounds.get('global_caps', {})
    flip_flop = bounds.get('flip_flop_guard', {})
    lookback_runs = flip_flop.get('lookback_runs', 4)
    change_history = memory.get('change_history', {})

    accepted: List[Dict] = []
    rejected: List[Dict] = []
    clamping_notes: List[Dict] = []
    files_touched = set()

    # --- scalar knobs ---
    for change in result.get('proposed_changes', []) or []:
        knob = change.get('knob', '')
        rationale = change.get('rationale', '')
        new_value = change.get('new_value')

        if envelope and knob in envelope.get('groups', {}):
            group = envelope['groups'][knob]
            old_profile = _get_current_value(current_config, ['scoring_weights'] + list(group['path'])) or {}
            problems = (evolution_policy.check_group(group, old_profile, new_value)
                        if isinstance(new_value, dict) else ['new_value is not a weight profile'])
            if problems:
                rejected.append({**change, 'reason': 'outside the evolution envelope: ' + '; '.join(problems)})
                continue
            accepted.append({'knob': knob, 'file': group['file'], 'path': list(group['path']),
                             'old_value': old_profile, 'new_value': new_value, 'rationale': rationale})
            files_touched.add(group['file'])
            continue

        if _is_forbidden(knob, forbidden):
            rejected.append({**change, 'reason': 'forbidden knob'})
            continue

        spec = knobs.get(knob)
        if not spec:
            rejected.append({**change, 'reason': 'unknown knob (not in calibration_bounds.json)'})
            continue

        old_value = _get_current_value(current_config, [_config_root(spec)] + spec['path'])
        if old_value is None:
            rejected.append({**change, 'reason': 'current value not found in config'})
            continue

        try:
            if spec['type'] == 'int':
                new_value = int(round(float(new_value)))
            elif spec['type'] == 'float':
                new_value = float(new_value)
        except (TypeError, ValueError):
            rejected.append({**change, 'reason': 'new_value not numeric'})
            continue

        original_proposed = new_value

        # Clamp to [min, max]
        clamped_to_bounds = max(spec['min'], min(spec['max'], new_value))

        # Clamp step size relative to current value
        max_step = spec.get('max_step')
        if max_step is not None:
            delta = clamped_to_bounds - old_value
            if abs(delta) > max_step:
                step = max_step if delta > 0 else -max_step
                clamped_to_bounds = old_value + step
                if spec['type'] == 'int':
                    clamped_to_bounds = int(round(clamped_to_bounds))

        new_value = clamped_to_bounds
        if new_value != original_proposed:
            clamping_notes.append({
                'knob': knob, 'proposed': original_proposed, 'clamped_to': new_value,
            })

        if new_value == old_value:
            rejected.append({**change, 'reason': 'no-op after clamping (already at/near value)'})
            continue

        # Flip-flop guard: reject if this reverses a recent change without a linked issue update
        recent = _recent_changes_for_knob(change_history, knob, lookback_runs)
        if recent:
            last_delta = recent[0].get('delta', 0)
            this_delta = new_value - old_value
            has_issue_evidence = bool(result.get('issue_updates'))
            if last_delta and this_delta and (last_delta > 0) != (this_delta > 0) and not has_issue_evidence:
                rejected.append({**change, 'reason': 'flip-flop guard: reverses a recent change with no new evidence'})
                continue

        if envelope and knob in envelope.get('knobs', {}):
            problems = evolution_policy.check_knob(envelope['knobs'][knob], old_value, new_value)
            if problems:
                rejected.append({**change, 'reason': 'outside the evolution envelope: ' + '; '.join(problems)})
                continue

        accepted.append({
            'knob': knob,
            'file': spec['file'],
            'path': spec['path'],
            'old_value': old_value,
            'new_value': new_value,
            'rationale': rationale,
        })
        files_touched.add(spec['file'])

    # --- keyword list knobs ---
    for change in result.get('proposed_keyword_changes', []) or []:
        knob = change.get('knob', '')
        rationale = change.get('rationale', '')
        additions = [a for a in (change.get('additions') or []) if isinstance(a, str)]
        removals = [r for r in (change.get('removals') or []) if isinstance(r, str)]

        if _is_forbidden(knob, forbidden):
            rejected.append({**change, 'reason': 'forbidden knob'})
            continue

        # Match against templated keyword_lists, e.g. "podcast.schedule.saturday.keywords"
        spec = None
        spec_key = None
        for template_key, template_spec in keyword_lists.items():
            prefix, _, suffix = template_key.partition('<day>')
            if not suffix:
                continue
            prefix = prefix.rstrip('.')
            suffix = suffix.lstrip('.')
            if knob.startswith(prefix + '.') and knob.endswith('.' + suffix):
                day = knob[len(prefix) + 1: -(len(suffix) + 1)]
                if day in template_spec.get('applies_to_days', []):
                    spec = template_spec
                    spec_key = (template_key, day)
                break

        if not spec:
            rejected.append({**change, 'reason': 'unknown or inapplicable keyword list knob'})
            continue

        day = spec_key[1]
        path = [p.format(day=day) for p in spec['path_template']]
        old_list = _get_current_value(current_config, ['podcast_schedule'] + path)
        if old_list is None:
            old_list = []

        max_add = spec.get('max_additions_per_run', 0)
        max_rem = spec.get('max_removals_per_run', 0)

        if spec.get('mode') == 'additions_only':
            removals = []
        if len(additions) > max_add:
            clamping_notes.append({'knob': knob, 'note': f'additions truncated to {max_add}'})
            additions = additions[:max_add]
        if len(removals) > max_rem:
            clamping_notes.append({'knob': knob, 'note': f'removals truncated to {max_rem}'})
            removals = removals[:max_rem]

        additions = [a for a in additions if a not in old_list]
        removals = [r for r in removals if r in old_list]

        if not additions and not removals:
            rejected.append({**change, 'reason': 'no-op (no new valid additions/removals)'})
            continue

        accepted.append({
            'knob': knob,
            'file': spec['file'],
            'path': path,
            'additions': additions,
            'removals': removals,
            'rationale': rationale,
        })
        files_touched.add(spec['file'])

    # --- global caps ---
    max_total = global_caps.get('max_total_changes_per_run')
    if envelope:
        max_total = 1
    if max_total is not None and len(accepted) > max_total:
        overflow = accepted[max_total:]
        accepted = accepted[:max_total]
        cap_reason = ('evolution policy: one change at a time' if envelope
                      else f'exceeded global cap of {max_total} changes per run')
        for change in overflow:
            rejected.append({**change, 'reason': cap_reason})

    max_files = global_caps.get('max_config_files_touched_per_run')
    if max_files is not None:
        kept_files = set()
        final_accepted = []
        overflow = []
        for change in accepted:
            f = change['file']
            if f in kept_files or len(kept_files) < max_files:
                kept_files.add(f)
                final_accepted.append(change)
            else:
                overflow.append(change)
        accepted = final_accepted
        for change in overflow:
            rejected.append({**change, 'reason': f'exceeded global cap of {max_files} config files touched per run'})

    return accepted, rejected, clamping_notes


def _config_root(spec: Dict) -> str:
    """Map a knob's `file` to the key used in current_config."""
    if spec['file'] == 'config/limits.json':
        return 'limits'
    if spec['file'] == 'config/podcast_schedule.json':
        return 'podcast_schedule'
    if spec['file'] == 'config/scoring_modifiers.json':
        return 'scoring_modifiers'
    if spec['file'] == 'config/source_preferences.json':
        return 'source_preferences'
    if spec['file'] == 'config/feed_slots.json':
        return 'feed_slots'
    return ''


# ---------------------------------------------------------------------------
# Apply changes
# ---------------------------------------------------------------------------

def _set_path(node: Dict, path: List[str], value: Any) -> None:
    for key in path[:-1]:
        node = node.setdefault(key, {})
    node[path[-1]] = value


def apply_bounded_adjustments(accepted: List[Dict], dry_run: bool) -> List[Dict]:
    """Write accepted changes to their config files (unless dry_run).

    Returns the list of applied changes (same shape as `accepted`, with
    keyword changes resolved to their resulting before/after lists) for the
    changelog, regardless of dry_run.
    """
    by_file: Dict[str, List[Dict]] = defaultdict(list)
    for change in accepted:
        by_file[change['file']].append(change)

    applied: List[Dict] = []
    for file_rel, changes in by_file.items():
        file_path = BASE_DIR / file_rel
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                config = json.load(f)
        except Exception as e:
            for change in changes:
                applied.append({**change, 'error': f'failed to load {file_rel}: {e}'})
            continue

        for change in changes:
            path = change['path']
            if 'new_value' in change:
                _set_path(config, path, change['new_value'])
                applied.append(change)
            else:
                current = _get_current_value(config, path) or []
                updated = [v for v in current if v not in change.get('removals', [])]
                updated.extend(change.get('additions', []))
                _set_path(config, path, updated)
                applied.append({**change, 'old_value': current, 'new_value': updated})

        if not dry_run:
            try:
                atomic_write_text(file_path, json.dumps(config, indent=2, ensure_ascii=False) + '\n')
            except Exception as e:
                for change in changes:
                    print(f"  ⚠️ Failed to write {file_rel}: {e}")

    return applied


def write_evolution_proposal(applied: List[Dict], path: Path) -> Optional[str]:
    """Hand the one applied change to the workflow, which commits it to a branch and
    runs `evolution_policy.py propose`. An empty object means nothing to propose.
    Returns the branch, by which change_history.json finds the change's ledger rows."""
    if not applied:
        atomic_write_text(path, '{}\n')
        return None
    change = applied[0]
    day = datetime.now(timezone.utc).strftime('%Y-%m-%d')
    atomic_write_text(path, json.dumps({
        'knob': change['knob'], 'old': change.get('old_value'), 'new': change.get('new_value'),
        'hypothesis': change.get('rationale') or 'calibration agent proposal',
        'metric': 'episode grade and run health (7-day baseline)',
        'branch': _proposal_branch(day, change['knob']),
    }, indent=2, ensure_ascii=False) + '\n')
    return _proposal_branch(day, change['knob'])


# ---------------------------------------------------------------------------
# Changelog + memory updates
# ---------------------------------------------------------------------------

def write_changelog(
    result: Optional[Dict],
    applied: List[Dict],
    rejected: List[Dict],
    clamping_notes: List[Dict],
    audit_data: Dict,
    dry_run: bool,
    reason: Optional[str] = None,
    proposal_branch: Optional[str] = None,
    under_policy: bool = False,
) -> None:
    now = datetime.now(timezone.utc)
    run_date = now.strftime('%Y-%m-%d')

    lines = [f"\n## {run_date}{' (dry run)' if dry_run else ''}\n"]

    if result is None:
        if reason == 'no_api_key':
            lines.append("No changes: ANTHROPIC_API_KEY not set.\n")
        elif reason == 'no_stats':
            lines.append("No changes: no calibration stats in the 14-day window.\n")
        elif reason:
            lines.append(f"No changes: Claude analysis failed — {reason}\n")
        else:
            lines.append("No changes: Claude analysis failed for an unknown reason. See job logs.\n")
    else:
        lines.append(f"Audit window: {audit_data.get('run_count', 0)} runs "
                      f"({audit_data.get('date_range', {}).get('first', '?')} to "
                      f"{audit_data.get('date_range', {}).get('last', '?')}).\n")
        lines.append(f"\n**Analysis**\n\n{result.get('analysis', '').strip()}\n")

        if applied:
            lines.append("\n**Changes applied" + (" (dry run, not written)" if dry_run else "") + "**\n")
            for c in applied:
                if 'additions' in c or 'removals' in c:
                    parts = []
                    if c.get('additions'):
                        parts.append(f"+{c['additions']}")
                    if c.get('removals'):
                        parts.append(f"-{c['removals']}")
                    lines.append(f"- `{c['knob']}`: {', '.join(parts)} — {c.get('rationale', '')}")
                else:
                    lines.append(f"- `{c['knob']}`: {c['old_value']} → {c['new_value']} — {c.get('rationale', '')}")
        else:
            lines.append("\nNo changes applied this run.\n")

        if clamping_notes:
            lines.append("\n**Clamped**\n")
            for n in clamping_notes:
                if 'clamped_to' in n:
                    lines.append(f"- `{n['knob']}`: proposed {n['proposed']} clamped to {n['clamped_to']}")
                else:
                    lines.append(f"- `{n['knob']}`: {n.get('note', '')}")

        if rejected:
            lines.append("\n**Rejected**\n")
            for r in rejected:
                lines.append(f"- `{r.get('knob', '?')}`: {r.get('reason', '')}")

        if result.get('human_recommendations'):
            lines.append("\n**Human recommendations**\n")
            for rec in result['human_recommendations']:
                lines.append(f"- {rec}")

    section = "\n".join(lines) + "\n"

    existing = CALIBRATION_LOG_FILE.read_text(encoding='utf-8') if CALIBRATION_LOG_FILE.exists() else "# Calibration Log\n"
    atomic_write_text(CALIBRATION_LOG_FILE, compact_calibration_log(existing + section, now))

    # Persist noise-to-signal benchmark snapshot (one entry per run date, rolling 52
    # weeks). Runs regardless of whether the Claude analysis succeeded — it only
    # depends on audit_data, which gather_audit_data() computes by pure arithmetic
    # and which is available even when result is None.
    nts = audit_data.get('noise_to_signal', {})
    if nts.get('mean') is not None:
        benchmarks = json.loads(BENCHMARKS_FILE.read_text(encoding='utf-8')) if BENCHMARKS_FILE.exists() else {'weeks': []}
        benchmarks['weeks'] = [w for w in benchmarks.get('weeks', []) if w.get('week_date') != run_date]
        benchmarks['weeks'].append({
            'week_date': run_date,
            'mean': nts['mean'],
            'min': nts['min'],
            'max': nts['max'],
            'run_count': len(nts.get('series', [])),
        })
        benchmarks['weeks'] = sorted(benchmarks['weeks'], key=lambda w: w['week_date'])[-52:]
        MEMORY_DIR.mkdir(exist_ok=True)
        atomic_write_text(BENCHMARKS_FILE, json.dumps(benchmarks, indent=2, ensure_ascii=False) + '\n')

    if result is None:
        return

    # Update change_history.json
    history = json.loads(CHANGE_HISTORY_FILE.read_text(encoding='utf-8')) if CHANGE_HISTORY_FILE.exists() else {'changes': []}
    for c in applied:
        if 'additions' in c or 'removals' in c:
            continue
        history['changes'].append({
            'run_date': run_date,
            'knob': c['knob'],
            'old_value': c['old_value'],
            'new_value': c['new_value'],
            'delta': c['new_value'] - c['old_value'],
            'rationale': c.get('rationale', ''),
            'dry_run': dry_run,
            # Under the evolution policy the change is only proposed here: it is applied once
            # the ledger shows it merged live (derive_applied, feed audit 29a).
            **({'applied': False, 'outcome': 'not written'} if 'error' in c else
               {'applied': False, 'outcome': 'pending', 'ledger_branch': proposal_branch}
               if under_policy and not dry_run else {}),
        })
    MEMORY_DIR.mkdir(exist_ok=True)
    atomic_write_text(CHANGE_HISTORY_FILE, json.dumps(history, indent=2, ensure_ascii=False) + '\n')

    # Update recurring_issues.json
    issues_data = json.loads(RECURRING_ISSUES_FILE.read_text(encoding='utf-8')) if RECURRING_ISSUES_FILE.exists() else {'issues': []}
    issues_by_id = {issue['id']: issue for issue in issues_data.get('issues', []) if 'id' in issue}
    for update in result.get('issue_updates', []) or []:
        issue_id = update.get('id')
        if not issue_id:
            continue
        existing = issues_by_id.get(issue_id)
        if existing:
            existing['last_observed'] = run_date
            existing['status'] = update.get('status', existing.get('status', 'open'))
            existing['description'] = update.get('description', existing.get('description', ''))
            existing.setdefault('actions_taken', []).append({
                'run_date': run_date, 'action': update.get('actions_taken', '')
            })
            existing['recommendation_pending'] = update.get('recommendation_pending', existing.get('recommendation_pending', False))
        else:
            new_issue = {
                'id': issue_id,
                'theme': update.get('theme'),
                'first_observed': run_date,
                'last_observed': run_date,
                'status': update.get('status', 'open'),
                'description': update.get('description', ''),
                'evidence_runs': list(audit_data.get('run_ids', [])),
                'actions_taken': [{'run_date': run_date, 'action': update.get('actions_taken', '')}],
                'recommendation_pending': update.get('recommendation_pending', False),
            }
            issues_data.setdefault('issues', []).append(new_issue)
            issues_by_id[issue_id] = new_issue
    atomic_write_text(RECURRING_ISSUES_FILE, json.dumps(issues_data, indent=2, ensure_ascii=False) + '\n')

    # Append to notes.md
    notes = NOTES_FILE.read_text(encoding='utf-8') if NOTES_FILE.exists() else ''
    atomic_write_text(NOTES_FILE, notes + f"\n## {run_date}{' (dry run)' if dry_run else ''}\n\n{result.get('analysis', '').strip()}\n")

# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def _run() -> None:
    api_key = os.environ.get('ANTHROPIC_API_KEY')
    dry_run = os.environ.get('CALIBRATION_DRY_RUN', 'true').strip().lower() not in ('0', 'false', 'no')

    if not api_key:
        print("❌ ANTHROPIC_API_KEY not set; skipping calibration run")
        write_changelog(None, [], [], [], {}, dry_run, reason='no_api_key')
        return

    audit_data = gather_audit_data()
    if audit_data.get('run_count', 0) == 0:
        print("ℹ️ No calibration stats in window; skipping calibration run")
        write_changelog(None, [], [], [], audit_data, dry_run, reason='no_stats')
        return

    compact_notes(api_key)
    memory = load_memory_context()
    current_config = {
        'limits': config_loader.load_limits_config(),
        'podcast_schedule': config_loader.load_podcast_schedule_config(),
        'scoring_modifiers': config_loader.load_scoring_modifiers(),
        'scoring_weights': config_loader.load_scoring_weights(),
        'source_preferences': config_loader.load_source_preferences(),
        'feed_slots': config_loader.load_feed_slots_config(),
    }
    bounds = config_loader.load_calibration_bounds()
    interests_text = config_loader.load_news_interests()
    feedback_audit = gather_feedback_audit()
    if feedback_audit:
        print(f"ℹ️ Including user feedback audit from {feedback_audit.get('generated_at')} "
              f"({feedback_audit.get('total_rated')} ratings)")

    system_prompt, user_prompt = build_audit_prompt(
        audit_data, memory, current_config, bounds, interests_text, feedback_audit)
    result, error = call_claude_with_memory(system_prompt, user_prompt, api_key)

    if result is None:
        write_changelog(None, [], [], [], audit_data, dry_run, reason=error)
        return

    envelope = evolution_policy.load_envelope() if evolution_policy.ENVELOPE_PATH.exists() else None
    accepted, rejected, clamping_notes = validate_and_clamp_changes(
        result, bounds, current_config, memory, envelope=envelope)
    applied = apply_bounded_adjustments(accepted, dry_run)
    proposal_out = os.environ.get('EVOLUTION_PROPOSAL_OUT')
    branch = None
    if envelope and proposal_out:
        branch = write_evolution_proposal([a for a in applied if 'error' not in a], Path(proposal_out))
    # With EVOLUTION_PROPOSAL_OUT set the workflow, not this run, decides what reaches main.
    write_changelog(result, applied, rejected, clamping_notes, audit_data, dry_run,
                    proposal_branch=branch, under_policy=bool(proposal_out))

    print(f"✅ Calibration run complete: {len(applied)} applied, {len(rejected)} rejected, {len(clamping_notes)} clamped"
          + (" (dry run, not written)" if dry_run else ""))
    summary = api_usage.format_summary()
    if summary:
        print(summary)


def main():
    # The docstring contract: this job must never fail the workflow. Any
    # unexpected error is logged truthfully and the process exits 0.
    try:
        _run()
    except Exception as e:
        print(f"❌ Calibration run aborted: {type(e).__name__}: {e}")
        traceback.print_exc()
        dry_run = os.environ.get('CALIBRATION_DRY_RUN', 'true').strip().lower() not in ('0', 'false', 'no')
        try:
            write_changelog(None, [], [], [], {}, dry_run,
                            reason=f'unexpected error: {type(e).__name__}: {e}')
        except Exception:
            pass


if __name__ == '__main__':
    main()
