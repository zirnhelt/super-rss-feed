"""The audit counts 'interesting' as wanted everywhere except day fit."""
import itertools
import json
import sys
from pathlib import Path
from typing import Dict, List, Optional

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import article_review_audit as audit

_ids = itertools.count()


def _r(rating: str, score: Optional[int] = None, source: str = 'S',
       category: str = 'news', today: Optional[str] = None) -> Dict:
    return {'url': f'u{next(_ids)}', 'rating': rating, 'score': score,
            'source': source, 'category': category, 'today': today}


def test_band_precision_reports_interesting_as_positive():
    ratings: List[Dict] = [_r('good', 45), _r('interesting', 45), _r('bad', 45), _r('bad', 45)]
    band = next(b for b in audit.band_precision(ratings) if b['band'] == '40-59')
    assert band['good_pct'] == 25.0
    assert band['interesting'] == 1
    assert band['positive_pct'] == 50.0


def test_threshold_sweep_counts_interesting_lost():
    ratings = [_r('good', 50), _r('interesting', 22), _r('interesting', 50), _r('bad', 10)]
    row = next(s for s in audit.threshold_sweep(ratings) if s['threshold'] == 25)
    assert row['good_lost'] == 0
    assert row['interesting_lost'] == 1
    assert row['interesting_lost_pct'] == 50.0
    assert row['positive_lost_pct'] == round(100 / 3, 1)
    assert row['bad_cut_pct'] == 100.0


def test_source_with_only_interesting_is_not_a_block_candidate():
    ratings = ([_r('bad', source='Edge') for _ in range(8)] + [_r('interesting', source='Edge')]
               + [_r('bad', source='RS') for _ in range(8)])
    dist = audit.rating_distribution(ratings)
    assert dist['worst_sources']['RS']['block_candidate'] is True
    assert dist['worst_sources']['Edge']['block_candidate'] is False
    assert list(dist['worst_sources'])[0] == 'RS'


def test_block_candidate_needs_eight_ratings():
    ratings = [_r('bad', source='Thin') for _ in range(7)]
    assert audit.rating_distribution(ratings)['worst_sources']['Thin']['block_candidate'] is False


def test_per_day_good_pct_is_day_fit_and_positive_pct_adds_interesting():
    ratings = [_r('good', today='monday'), _r('interesting', today='monday'),
               _r('bad', today='monday'), _r('bad', today='monday')]
    day = audit.theme_routing_audit(ratings)['per_day']['monday']
    assert day['good_pct'] == 25.0
    assert day['positive_pct'] == 50.0


# ── podcast_only: wanted on the show, not in the feed ──────────────────────────

def test_podcast_only_is_day_fit_but_not_feed_fit():
    ratings = [_r('podcast_only', today='saturday'), _r('interesting', today='saturday'),
               _r('bad', today='saturday'), _r('bad', today='saturday')]
    day = audit.theme_routing_audit(ratings)['per_day']['saturday']
    assert day['good_pct'] == 25.0        # day fit: good + podcast_only
    assert day['positive_pct'] == 25.0    # feed fit: good + interesting
    assert day['podcast_only'] == 1


def test_show_only_material_protects_a_source_from_blocking():
    # Blocking a source drops it from the podcast pool as well as the feed.
    ratings = [_r('bad', source='Tribune') for _ in range(8)] + [_r('podcast_only', source='Tribune')]
    cell = audit.rating_distribution(ratings)['worst_sources']['Tribune']
    assert cell['positive'] == 0
    assert cell['block_candidate'] is False


def test_podcast_only_is_loaded_and_counts_against_the_feed_rate(tmp_path):
    import json
    (tmp_path / '2026-09-30.json').write_text(json.dumps({'ratings': [
        {'url': 'a', 'rating': 'podcast_only', 'score': 45},
        {'url': 'b', 'rating': 'good', 'score': 45},
    ]}))
    ratings = audit.load_ratings(tmp_path)
    assert {r['rating'] for r in ratings} == {'podcast_only', 'good'}
    band = next(b for b in audit.band_precision(ratings) if b['band'] == '40-59')
    assert band['positive_pct'] == 50.0


# ── The reader model orders the review batch ──────────────────────────────────

def _row(rating: str, source: str, bucket: str = 'mid') -> Dict:
    return {'rating': rating, 'source': source, 'selection_bucket': bucket,
            'original_category': 'news', 'content_type': None, 'relevance': 40}


def test_reader_model_ranks_a_liked_source_above_a_disliked_one():
    history = ([_row('good', 'Liked') for _ in range(6)] + [_row('bad', 'Liked')]
               + [_row('bad', 'Disliked') for _ in range(6)] + [_row('interesting', 'Disliked')])
    predict = audit.fit_reader_model(history)
    liked, disliked, unseen = (predict(_row('bad', s)) for s in ('Liked', 'Disliked', 'New'))
    assert liked > unseen > disliked
    assert 0 < disliked < liked < 1


def test_reader_model_counts_podcast_only_as_wanted_and_ignores_skip():
    history = ([_row('podcast_only', 'Show') for _ in range(5)]
               + [_row('bad', 'Other') for _ in range(5)] + [_row('skip', 'Other') for _ in range(20)])
    predict = audit.fit_reader_model(history)
    assert predict(_row('bad', 'Show')) > 0.5 > predict(_row('bad', 'Other'))


def test_reader_model_needs_both_outcomes():
    assert audit.fit_reader_model([_row('good', 'A'), _row('interesting', 'B')]) is None
    assert audit.fit_reader_model([]) is None


# ── What one week cannot show (2026-10): repeats, scorecard, follow-through ───

from datetime import date, timedelta  # noqa: E402

TODAY = date(2026, 10, 10)


def _on(rating: str, days_ago: int, **fields) -> Dict:
    row = {'url': f'u{next(_ids)}', 'rating': rating,
           'rated_at': f'{(TODAY - timedelta(days=days_ago)).isoformat()}T12:00:00Z'}
    row.update(fields)
    return row


def test_auc_is_a_coin_flip_at_half_and_none_when_thin():
    assert audit.auc([(s, True) for s in range(50, 60)] + [(s, False) for s in range(10)]) == 1.0
    assert audit.auc([(5, True)] * 10 + [(5, False)] * 10) == 0.5
    assert audit.auc([(9, True)] * 3 + [(1, False)] * 30) is None
    assert audit.auc([(None, True)] * 20 + [(1, False)] * 20) is None


def test_blocked_sources_leave_the_worst_list():
    # Rolling Stone headed this list for two audits after it was blocked.
    ratings = [_r('bad', source='Rolling Stone') for _ in range(9)] + [_r('bad', source='Other') for _ in range(9)]
    worst = audit.rating_distribution(ratings, blocked=['rolling stone'])['worst_sources']
    assert list(worst) == ['Other'] and worst['Other']['blocked'] is False


def test_scorecard_grades_the_reader_model_out_of_time():
    # Before the test weeks the reader liked A; inside them, only B. A model that had
    # seen the test weeks would rank B first; one fitted on the past ranks A first.
    past = ([_on('good', 60, source='A', selection_bucket='mid') for _ in range(20)]
            + [_on('bad', 60, source='B', selection_bucket='mid') for _ in range(20)])
    test = ([_on('bad', d, source='A', selection_bucket='mid', score=80) for d in range(1, 21)]
            + [_on('good', d, source='B', selection_bucket='mid', score=20) for d in range(1, 21)])
    card = audit.signal_scorecard(past + test, TODAY)
    assert card['n'] == 40
    assert card['signals']['reader_model']['auc'] < 0.5
    assert card['signals']['score']['auc'] == 0.0


def test_stage_costs_sum_the_week_and_skip_older_runs():
    def run(day: date, gate: float) -> Dict:
        return {'timestamp': f'{day.isoformat()}T04:00:00+00:00',
                'api_usage': {'est_cost_usd': gate + 0.1,
                              'claude_by_stage': {'gate': {'calls': 2, 'est_cost_usd': gate}}}}
    costs = audit.stage_costs([run(TODAY - timedelta(days=9), 5.0), run(TODAY, 0.2),
                               run(TODAY - timedelta(days=1), 0.3)], TODAY)
    assert costs['runs'] == 2 and costs['runs_with_stages'] == 2
    assert costs['by_stage']['gate'] == {'calls': 4, 'est_cost_usd': 0.5}
    assert costs['est_cost_usd'] == 0.7


def _spots(ratings=(), runs=(), distribution=None, places=None, followthrough=(),
           history=()) -> Dict[str, Dict]:
    found = audit.blind_spots(list(ratings), list(runs), TODAY, distribution or {},
                              places or {'places': []}, list(followthrough), list(history))
    return {f['id']: f for f in found}


def test_unused_verdict_and_unmeasured_category(monkeypatch):
    monkeypatch.setattr(audit.config_loader, 'get_all_categories', lambda: ['news', 'scifi'])
    monkeypatch.setattr(audit, 'price_table_age', lambda today: 0)
    ratings = ([_on('bad', 2, original_category='news') for _ in range(40)]
               + [_on('good', 2, original_category='news') for _ in range(20)]
               + [_on('interesting', 3, original_category='scifi')])
    found = _spots(ratings)
    assert 'unused-verdict:podcast_only' in found
    assert 'unused-verdict:bad' not in found
    assert 'scifi (1)' in found['unmeasured-categories']['detail']
    assert 'news (' not in found['unmeasured-categories']['detail']


def test_a_source_routed_feed_is_not_an_unmeasured_category(monkeypatch):
    # Miscellany ships niche outlets' stories, which keep (and are rated under) their
    # own category, so no rating names it: it read "miscellany (0)" every week from
    # 2026-11-14 and kept the finding open however the rotation did.
    monkeypatch.setattr(audit.config_loader, 'get_all_categories',
                        lambda: ['news', 'design', 'miscellany'])
    monkeypatch.setattr(audit.config_loader, 'load_categories_config', lambda: {
        'news': {}, 'design': {}, 'miscellany': {'source_routed': True}})
    monkeypatch.setattr(audit, 'price_table_age', lambda today: 0)
    ratings = ([_on('good', 2, original_category='news') for _ in range(25)]
               + [_on('good', 2, original_category='design') for _ in range(25)])
    assert 'unmeasured-categories' not in _spots(ratings)
    thin = _spots(ratings[:25] + ratings[25:30])
    assert thin['unmeasured-categories']['detail'].startswith('Under 20 ratings in 28 days: design (5).')


def test_a_theme_that_never_wins_is_flagged_once_it_never_wins(monkeypatch):
    monkeypatch.setattr(audit, 'price_table_age', lambda today: 0)
    monkeypatch.setattr(audit.config_loader, 'get_all_categories', lambda: [])
    monkeypatch.setattr(audit.config_loader, 'load_podcast_schedule_config', lambda: {
        'targeted_rescore': {'days': ['tuesday']},
        'schedule': {'thursday': {'label': 'Indigenous Lands & Innovation'}}})

    def run(days_ago: int, thursday: int) -> Dict:
        wins = {d: 10 for d in audit.WEEKDAYS}
        wins['thursday'] = thursday
        return {'timestamp': f'{(TODAY - timedelta(days=days_ago)).isoformat()}T04:00',
                'theme_argmax': {'wins': wins}}
    found = _spots(runs=[run(2, 0), run(1, 0)])
    assert 'Not in targeted_rescore.days' in found['starved-theme:thursday']['detail']
    assert 'starved-theme:thursday' not in _spots(runs=[run(2, 0), run(1, 1)])


def test_findings_count_the_weeks_they_have_repeated(monkeypatch):
    monkeypatch.setattr(audit, 'price_table_age', lambda today: 0)
    monkeypatch.setattr(audit.config_loader, 'get_all_categories', lambda: [])
    distribution = {'worst_sources': {'Mother Jones': {'block_candidate': True}}}
    history = [{'week': '2026-W39', 'findings': ['unblocked-candidates']},
               {'week': '2026-W40', 'findings': ['unblocked-candidates']},
               {'week': '2026-W41', 'findings': []}]  # this week's own earlier run
    found = _spots(distribution=distribution, history=history)['unblocked-candidates']
    assert found['weeks'] == 3 and found['escalate'] is True
    gap = [{'week': '2026-W39', 'findings': ['unblocked-candidates']}, {'week': '2026-W40', 'findings': []}]
    assert _spots(distribution=distribution, history=gap)['unblocked-candidates']['weeks'] == 1


def test_starved_place_needs_appetite_ratings_and_thin_supply(monkeypatch):
    monkeypatch.setattr(audit, 'price_table_age', lambda today: 0)
    monkeypatch.setattr(audit.config_loader, 'get_all_categories', lambda: [])
    ratings = ([_on('good', 5, title='Quesnel council') for _ in range(6)]
               + [_on('bad', 5, title='Elsewhere') for _ in range(30)]
               + [_on('good', 5, title='Horsefly salmon')])
    pool = ([{'title': 'Quesnel bridge'}, {'title': 'Salmon count', 'excerpt': 'Horsefly River'}]
            + [{'title': 'other'}] * 198)
    places = audit.place_supply(ratings, pool, ['quesnel', 'horsefly', 'lac la hache'])
    assert places['places'][0] == {'place': 'quesnel', 'rated': 6, 'wanted_pct': 100.0,
                                   'in_pool': 1, 'pool_pct': 0.5}
    found = _spots(places=places)
    assert 'quesnel' in found['starved-places']['detail']
    # Horsefly reached the pool with one rating: few ratings is not a finding (the
    # reader, 2026-11-19), so nothing asks for more.
    assert 'unmeasured-places' not in found


def test_100_mile_house_counts_its_own_paper():
    # 2026-11-22: the pool held 11 stories from the 100 Mile Free Press, and the
    # full town name found 2 of them, so the audit called the place starved at 0.1%.
    ratings = [_on('good', 5, title='Coat drive', source='100 Mile Free Press')]
    pool = [{'title': 'Coat drive', 'source': '100 Mile Free Press'},
            {'title': '53 floats in the 100 Mile House parade', 'source': 'My Cariboo Now'},
            {'title': 'Mile markers on Highway 97'}, {'title': 'other'}]
    row = audit.place_supply(ratings, pool, ['100 mile house'])['places'][0]
    assert (row['rated'], row['in_pool']) == (1, 2)


def test_a_place_counts_when_only_the_source_or_excerpt_names_it():
    ratings = [_on('good', 5, title='Council votes', source='Williams Lake Tribune')]
    pool = [{'title': 'Council votes', 'source': 'Williams Lake Tribune'},
            {'title': 'Fire hall', 'excerpt': 'WILLIAMS LAKE, B.C. — The city'},
            {'title': 'other'}]
    row = audit.place_supply(ratings, pool, ['williams lake'])['places'][0]
    assert (row['rated'], row['in_pool']) == (1, 2)


def test_followthrough_checks_the_latest_change_against_config(tmp_path, monkeypatch):
    import json
    history = tmp_path / 'change_history.json'
    history.write_text(json.dumps({'changes': [
        {'run_date': '2026-09-13', 'knob': 'source_preferences.kagi', 'old_value': 10, 'new_value': 12},
        {'run_date': '2026-09-20', 'knob': 'source_preferences.kagi', 'old_value': 10, 'new_value': 12},
        {'run_date': '2026-09-06', 'knob': 'limits.floor', 'old_value': 23, 'new_value': 25},
        {'run_date': '2026-09-06', 'knob': 'feed_slots.news', 'old_value': 25, 'new_value': 22},
        {'run_date': '2026-09-27', 'knob': 'limits.dry', 'old_value': 1, 'new_value': 2, 'dry_run': True},
    ]}))
    monkeypatch.setattr(audit, 'CHANGE_HISTORY_FILE', history)
    monkeypatch.setattr(audit.config_loader, 'load_calibration_bounds', lambda: {'knobs': {
        'source_preferences.kagi': {'file': 'config/source_preferences.json', 'path': ['kagi']},
        'limits.floor': {'file': 'config/limits.json', 'path': ['floor']},
        'feed_slots.news': {'file': 'config/feed_slots.json', 'path': ['news', 'max_slots']}}})
    monkeypatch.setitem(audit._KNOB_LOADERS, 'config/source_preferences.json', lambda: {'kagi': 10})
    monkeypatch.setitem(audit._KNOB_LOADERS, 'config/limits.json', lambda: {'floor': 25})
    monkeypatch.setitem(audit._KNOB_LOADERS, 'config/feed_slots.json', lambda: {'news': {'max_slots': 10}})
    rows = audit.calibration_followthrough([])
    assert [r['status'] for r in rows] == ['', 'not in config', 'in config', 'changed since']
    assert rows[3]['current'] == 10
    assert 'not-landed:source_preferences.kagi' in _spots(followthrough=rows)


def test_metrics_history_backfills_once_and_replaces_its_own_week():
    ratings = [_on('good', d) for d in (1, 8, 15, 22)]
    record = {**audit.week_record(ratings, TODAY), 'findings': ['x']}
    first = audit.merge_metrics_history([], record, ratings)
    assert [r['week'] for r in first] == ['2026-W38', '2026-W39', '2026-W40', '2026-W41']
    assert all(r.get('backfilled') for r in first[:-1]) and first[-1]['findings'] == ['x']
    again = audit.merge_metrics_history(first, {**record, 'findings': ['y']}, ratings)
    assert len(again) == 4 and again[-1]['findings'] == ['y']


def test_metrics_history_round_trips(tmp_path):
    path = tmp_path / 'reports' / 'weekly_metrics.jsonl'
    audit.write_metrics_history([{'week': '2026-W40', 'rated': 3}], path)
    assert audit.read_metrics_history(path) == [{'week': '2026-W40', 'rated': 3}]
    assert audit.read_metrics_history(tmp_path / 'missing.jsonl') == []


def test_price_table_age_reads_claude_md(tmp_path, monkeypatch):
    md = tmp_path / 'CLAUDE.md'
    md.write_text('**Anthropic prices** (USD per million tokens, checked 2026-09-01; refresh)')
    monkeypatch.setattr(audit, 'CLAUDE_MD_FILE', md)
    assert audit.price_table_age(TODAY) == 39
    monkeypatch.setattr(audit, 'CLAUDE_MD_FILE', tmp_path / 'missing.md')
    assert audit.price_table_age(TODAY) is None


def _week(n: int, **fields) -> Dict:
    return {'week': f'2026-W{n:02d}', **fields}


def test_recent_and_quarters_keeps_eight_weeks_and_folds_the_rest_by_quarter():
    rows = [_week(n) for n in range(20, 43)]
    quarters, latest = audit.recent_and_quarters(rows)
    assert [r['week'] for r in latest] == [f'2026-W{n}' for n in range(35, 43)]
    # W27 opens Monday 2026-06-29, so it is Q2's last week.
    assert [(q, len(g)) for q, g in quarters] == [('2026-Q2', 8), ('2026-Q3', 7)]
    assert audit.recent_and_quarters(rows[:3]) == ([], rows[:3])


def test_filler_moves_into_the_metrics_history_and_survives_the_report(tmp_path):
    (tmp_path / 'CORPUS_ALIGNMENT_REPORT_2026-10-03.md').write_text(
        '| Articles analysed | 400 |\n| Filler (upstream ≥ 40) | 40 (10% of corpus) |\n')
    (tmp_path / 'CORPUS_ALIGNMENT_REPORT_2026-10-04.md').write_text(
        '| Articles analysed | 500 |\n| Filler (upstream ≥ 40) | 25 (5% of corpus) |\n')
    filler = audit.filler_by_week(tmp_path)
    assert filler == {'2026-W40': {'filler_analysed': 500, 'filler': 25, 'filler_pct': 5}}
    records = [_week(40), _week(41)]
    audit.backfill_filler(records, filler)
    assert records[0]['filler_pct'] == 5 and 'filler_pct' not in records[1]
    audit.backfill_filler(records, {})
    assert records[0]['filler_pct'] == 5


def test_prune_reports_keeps_recent_html_and_unrecorded_alignment(tmp_path):
    names = ['ARTICLE_REVIEW_AUDIT_2026-06-01.md', 'FEED_REVIEW_2026-06-01.md',
             'CORPUS_ALIGNMENT_REPORT_2026-06-01.md', 'CORPUS_ALIGNMENT_REPORT_2026-06-08.md',
             'ARTICLE_REVIEW_AUDIT_2026-10-03.md', 'weekly-report-2026-W22.html',
             'weekly_metrics.jsonl']
    for name in names:
        (tmp_path / name).write_text('x')
    (tmp_path / 'CORPUS_ALIGNMENT_REPORT_2026-05-25.md').write_text('x')  # W22: before the history
    # 2026-06-01 is W23 (recorded); 06-08 is W24, in the history without a filler figure.
    history = [{'week': '2026-W23', 'filler_pct': 9}, {'week': '2026-W24'}]
    removed = audit.prune_reports(history, TODAY, tmp_path)
    assert sorted(p.name for p in removed) == ['ARTICLE_REVIEW_AUDIT_2026-06-01.md',
                                              'CORPUS_ALIGNMENT_REPORT_2026-05-25.md',
                                              'CORPUS_ALIGNMENT_REPORT_2026-06-01.md',
                                              'FEED_REVIEW_2026-06-01.md']
    assert sorted(p.name for p in tmp_path.iterdir()) == [
        'ARTICLE_REVIEW_AUDIT_2026-10-03.md', 'CORPUS_ALIGNMENT_REPORT_2026-06-08.md',
        'weekly-report-2026-W22.html', 'weekly_metrics.jsonl']
    assert audit.prune_reports(history, TODAY, tmp_path) == []


def test_closed_findings_records_span_and_calibration_changes(tmp_path, monkeypatch):
    import json
    changes = tmp_path / 'change_history.json'
    changes.write_text(json.dumps({'changes': [
        {'run_date': '2026-09-27', 'knob': 'limits.floor', 'old_value': 20, 'new_value': 25},
        {'run_date': '2026-09-27', 'knob': 'limits.dry', 'old_value': 1, 'new_value': 2, 'dry_run': True},
        {'run_date': '2026-08-01', 'knob': 'limits.old', 'old_value': 1, 'new_value': 2}]}))
    monkeypatch.setattr(audit, 'CHANGE_HISTORY_FILE', changes)
    history = [
        {'week': '2026-W38', 'through': '2026-09-19', 'findings': []},
        {'week': '2026-W39', 'through': '2026-09-26', 'findings': ['a', 'b']},
        {'week': '2026-W40', 'through': '2026-10-03', 'findings': ['a', 'b'],
         'finding_titles': {'a': 'Gate misses'}},
        {'week': '2026-W41', 'through': '2026-10-10', 'findings': ['x']},  # this week: ignored
    ]
    closed = audit.closed_findings([{'id': 'b'}], history, TODAY)
    assert closed == [{'id': 'a', 'title': 'Gate misses', 'opened': '2026-W39', 'weeks': 2,
                       'calibration_changes': ['limits.floor 20 → 25']}]
    assert audit.closed_findings([], [], TODAY) == []


def test_section_unchanged_collapses_only_inside_noise_and_never_in_week_one():
    mid_month = date(2026, 10, 17)
    assert audit.section_unchanged(20.0, 1000, 20.8, mid_month)
    assert not audit.section_unchanged(20.0, 1000, 24.0, mid_month)
    assert not audit.section_unchanged(20.0, 1000, None, mid_month)
    assert not audit.section_unchanged(20.0, 1000, 20.0, date(2026, 10, 3))


def test_report_slice_is_the_rolling_window_skips_included():
    ratings = [_on('good', 0), _on('skip', 10), _on('bad', 89), _on('bad', 90)]
    assert [r['rating'] for r in audit.report_slice(ratings, TODAY)] == ['good', 'skip', 'bad']


def test_every_finding_gets_an_owner_and_the_verdict_names_cycling():
    week = lambda n, wanted, gate: {  # noqa: E731
        'week': audit._iso_week(TODAY - timedelta(days=7 * n)), 'findings': ['gate-misses'],
        'shipped_wanted_pct_28d': wanted, 'gate_miss_pct_28d': gate}
    trend = [week(4, 45.4, 11.8), week(3, 44.0, 14.0), week(2, 42.0, 22.0),
             week(1, 40.0, 31.0), week(0, 38.1, 32.7)]
    findings = [
        {'id': 'headline-misses', 'title': 'h', 'detail': '', 'weeks': 1, 'escalate': False},
        {'id': 'gate-misses', 'title': 'g', 'detail': '', 'weeks': 5, 'escalate': True},
        {'id': 'starved-theme:monday', 'title': 's', 'detail': '', 'weeks': 2, 'escalate': False},
    ]
    audit.assign_actions(findings, trend, TODAY)
    assert [f['id'] for f in findings] == ['gate-misses', 'starved-theme:monday', 'headline-misses']
    gate = findings[0]
    assert (gate['owner'], gate['metric_then'], gate['metric_now'], gate['movement']) == \
        ('fixer', 11.8, 32.7, 'worse')
    assert all(f['action'] and f['done_when'] for f in findings)
    verdict = audit.week_verdict(findings, trend)
    assert verdict['state'] == 'worse' and verdict['cycling'] and verdict['stuck'] == 1
    assert 'gate-misses got worse' in verdict['headline']
    # Improving, or nothing stuck, is not cycling; too little history says so.
    assert not audit.week_verdict([], trend)['cycling']
    assert audit.week_verdict(findings, trend[-2:])['state'] == 'unmeasured'


def test_playbook_covers_every_finding_the_audit_can_raise():
    import inspect
    import re
    raised = re.findall(r"add\(f?'([a-z-]+)", inspect.getsource(audit.blind_spots))
    assert raised and set(raised) <= set(audit.FINDING_PLAYBOOK)


def test_followthrough_counts_only_changes_the_ledger_landed(tmp_path, monkeypatch):
    # Feed audit 29a / review-fix7 M1: a shadow change, and a live one reverted since the
    # file was last synced, never read as landed.
    import json
    import evolution_policy as ev
    history = tmp_path / 'change_history.json'
    history.write_text(json.dumps({'changes': [
        {'run_date': '2026-12-12', 'knob': 'limits.floor', 'old_value': 23, 'new_value': 25, 'dry_run': False,
         'applied': True, 'outcome': 'merged', 'ledger_branch': 'auto-tune/b'},
        {'run_date': '2026-12-12', 'knob': 'limits.shadow', 'old_value': 1, 'new_value': 2, 'dry_run': False,
         'applied': False, 'outcome': 'pending', 'ledger_branch': 'auto-tune/s'}]}))
    monkeypatch.setattr(audit, 'CHANGE_HISTORY_FILE', history)
    monkeypatch.setattr(ev, 'LEDGER_PATH', tmp_path / 'ledger.jsonl')
    ev.append_entry({'id': 'x', 'branch': 'auto-tune/b', 'knob': 'limits.floor', 'new': 25, 'mode': 'live',
                     'status': 'closed', 'outcome': 'reverted', 'merged_at': '2026-12-12'}, ev.LEDGER_PATH)
    ev.append_entry({'id': 'y', 'branch': 'auto-tune/s', 'knob': 'limits.shadow', 'new': 2, 'mode': 'shadow',
                     'status': 'measuring', 'outcome': 'would_merge', 'merged_at': '2026-12-12'}, ev.LEDGER_PATH)
    monkeypatch.setattr(audit.config_loader, 'load_calibration_bounds', lambda: {'knobs': {
        'limits.floor': {'file': 'config/limits.json', 'path': ['floor']},
        'limits.shadow': {'file': 'config/limits.json', 'path': ['shadow']}}})
    monkeypatch.setitem(audit._KNOB_LOADERS, 'config/limits.json', lambda: {'floor': 23, 'shadow': 1})
    assert audit.calibration_followthrough([]) == []


# ---------------------------------------------------------------- reader engagement

READER_TODAY = date(2026, 12, 12)


def _ev(article_id: str, event: str = 'seen', days_ago: int = 0, score: float = 70.0,
        publisher: str = 'Tribune', cluster_id: Optional[str] = None, feed: str = 'ai-tech') -> Dict:
    at = f'{(READER_TODAY - timedelta(days=days_ago)).isoformat()}T12:00:00+00:00'
    return {'at': at, 'article_id': article_id, 'event': event, 'feed': feed,
            'publisher': publisher, 'score': score, 'local_score': None, 'content_type': 'news',
            'cluster_id': cluster_id, 'published_at': at}


def test_reader_stories_ignore_a_resent_line():
    a = _ev('a', publisher='Tribune', cluster_id='c1')
    b = _ev('b', publisher='Herald', cluster_id='c1')
    once = audit._reader_stories([a, b], READER_TODAY, READER_TODAY)
    resent = audit._reader_stories([a, b, dict(a)], READER_TODAY, READER_TODAY)
    assert [s['source'] for s in resent] == [s['source'] for s in once] == ['Tribune']


def test_load_reader_events_skips_bad_lines(tmp_path):
    (tmp_path / '2026-12-12.jsonl').write_text(
        json.dumps(_ev('a')) + '\n{not json\n\n', encoding='utf-8')
    assert [e['article_id'] for e in audit.load_reader_events(tmp_path)] == ['a']
    assert audit.load_reader_events(tmp_path / 'missing') == []


def test_reader_engagement_counts_each_story_once():
    events = [_ev('A'), _ev('A'), _ev('A', 'snippet'),
              _ev('B', cluster_id='c1'), _ev('C', 'snippet', cluster_id='c1'),
              _ev('C', 'click_through', cluster_id='c1')]
    eng = audit.reader_engagement(events, [], READER_TODAY)
    assert eng['recorded'] is True
    assert (eng['shown_7d'], eng['opened_7d'], eng['clicked_7d']) == (2, 2, 1)


def test_reader_engagement_windows():
    eng = audit.reader_engagement([_ev('old', 'snippet', days_ago=10), _ev('new')], [], READER_TODAY)
    assert eng['shown_7d'] == 1 and eng['opened_7d'] == 0
    assert eng['open_pct_28d'] == 50.0


def test_reader_week_ends_on_the_last_finished_friday():
    friday = date(2027, 1, 1)
    for run_day in range(2, 9):   # Saturday 2 January to the next Friday, still in progress
        assert audit.reader_week_end(date(2027, 1, run_day)) == friday
    assert audit.reader_week_end(date(2027, 1, 9)) == date(2027, 1, 8)


def test_reader_engagement_by_feed_has_the_week_beside_the_28_days():
    events = [{**_ev('old', 'click_through', days_ago=10), 'feed': 'local'},
              {**_ev('new'), 'feed': 'local'},
              {**_ev('gone', days_ago=10), 'feed': 'scifi'}]
    eng = audit.reader_engagement(events, [], READER_TODAY)
    local, scifi = eng['by_feed']
    assert (local['shown'], local['opened'], local['clicked'], local['open_pct']) == (2, 1, 1, 50.0)
    assert (local['shown_7d'], local['opened_7d'], local['clicked_7d'], local['open_pct_7d']) == (1, 0, 0, 0.0)
    assert (scifi['shown'], scifi['shown_7d'], scifi['open_pct_7d']) == (1, 0, None)
    text = '\n'.join(audit._reader_engagement_lines(eng))
    assert '| local | 1 | 0 | 0 | 0.0 | 50.0 |' in text
    assert '| scifi | 0 | 0 | 0 | — | 0.0 |' in text


def test_reader_engagement_by_feed_keeps_a_feed_only_the_week_credits():
    """A story opened in one feed, then only seen in another, is credited differently per window."""
    events = [{**_ev('a', 'snippet', days_ago=10), 'feed': 'news', 'cluster_id': 'c1'},
              {**_ev('b'), 'feed': 'local', 'cluster_id': 'c1'}]
    rows = {r['feed']: r for r in audit.reader_engagement(events, [], READER_TODAY)['by_feed']}
    assert (rows['local']['shown'], rows['local']['shown_7d']) == (0, 1)
    assert (rows['news']['shown'], rows['news']['shown_7d']) == (1, 0)


def test_reader_engagement_bands_and_extremes():
    eng = audit.reader_engagement([_ev('hi', score=90), _ev('lo', 'snippet', score=50)],
                                  [], READER_TODAY)
    assert eng['ignored_high']['count'] == 1
    assert eng['opened_low']['count'] == 1
    band = next(b for b in eng['by_band'] if b['band'] == '80-100')
    assert band['shown'] == 1 and band['open_pct'] == 0.0


def test_reader_engagement_source_minimum():
    four = [_ev(f'x{i}', publisher='Small') for i in range(4)]
    five = [_ev(f'y{i}', publisher='Big') for i in range(5)]
    sources = [r['source'] for r in audit.reader_engagement(four + five, [], READER_TODAY)['by_source']]
    assert sources == ['Big']


def test_reader_engagement_rating_agreement():
    ratings = [{'url': 'u1', 'rating': 'good'}, {'url': 'u2', 'rating': 'bad'}]
    eng = audit.reader_engagement([_ev('u1', 'snippet'), _ev('u2')], ratings, READER_TODAY)
    assert eng['rating_agreement']['good'] == {'n': 1, 'open_pct': 100.0}
    assert eng['rating_agreement']['bad'] == {'n': 1, 'open_pct': 0.0}


def test_reader_engagement_empty():
    assert audit.reader_engagement([], [], READER_TODAY)['recorded'] is False


def _band_events(prefix: str, score: float, shown: int, opened: int) -> List[Dict]:
    return [_ev(f'{prefix}{i}', 'snippet' if i < opened else 'seen', score=score,
                publisher=f'P{i % 7}') for i in range(shown)]


def _inverted_engagement(shown: int = 30) -> Dict:
    events = _band_events('hi', 90, shown, 3) + _band_events('mid', 70, shown, 15)
    return audit.reader_engagement(events, [], READER_TODAY)


def _reader_week(days_ago: int, **kw) -> Dict:
    return {'week': audit._iso_week(READER_TODAY - timedelta(days=days_ago)), **kw}


def test_inversion_needs_volume():
    assert audit.reader_inverted(_inverted_engagement(30)) is True
    assert audit.reader_inverted(_inverted_engagement(29)) is False
    assert audit.reader_inverted({'recorded': False}) is False


def test_inversion_needs_three_audits():
    eng = _inverted_engagement()
    once = [_reader_week(7, reader_inverted=True)]
    assert not [f for f in audit.reader_findings(eng, once, READER_TODAY, True)
                if f['id'] == 'reader-score-inversion']
    twice = [_reader_week(14, reader_inverted=True), _reader_week(7, reader_inverted=True)]
    found = [f for f in audit.reader_findings(eng, twice, READER_TODAY, True)
             if f['id'] == 'reader-score-inversion']
    assert len(found) == 1
    audit.assign_actions(found, twice, READER_TODAY)
    assert found[0]['owner'] == 'fixer'
    assert not [f for f in audit.reader_findings(eng, twice, READER_TODAY, False)
                if f['id'] == 'reader-score-inversion']


def test_ignored_source_finding():
    ten = audit.reader_engagement([_ev(f'x{i}', score=80, publisher='Outlet X') for i in range(10)],
                                  [], READER_TODAY)
    found = audit.reader_findings(ten, [], READER_TODAY, False)
    assert [f['id'] for f in found] == ['reader-ignored-source:Outlet X']
    audit.assign_actions(found, [], READER_TODAY)
    assert found[0]['owner'] == 'reader'
    nine = audit.reader_engagement([_ev(f'x{i}', score=80, publisher='Outlet X') for i in range(9)],
                                   [], READER_TODAY)
    assert audit.reader_findings(nine, [], READER_TODAY, False) == []


def test_reader_section_absent_without_events():
    assert audit._reader_engagement_lines({'recorded': False}) == []
    eng = audit.reader_engagement([_ev('a', 'snippet', score=85)], [], READER_TODAY)
    text = '\n'.join(audit._reader_engagement_lines(eng))
    assert 'Reader engagement' in text and '80-100' in text


def test_run_audit_carries_reader_keys(tmp_path, monkeypatch):
    events_dir = tmp_path / 'reader'
    events_dir.mkdir()
    today = date.today()
    friday = audit.reader_week_end(today)
    rows = [{**_ev('a', 'snippet'), 'at': f'{friday.isoformat()}T12:00:00+00:00'},
            {**_ev('b'), 'at': f'{(friday + timedelta(days=1)).isoformat()}T12:00:00+00:00'}]
    (events_dir / f'{friday:%Y-%m-%d}.jsonl').write_text(
        '\n'.join(json.dumps(r) for r in rows) + '\n', encoding='utf-8')
    monkeypatch.setattr(audit, 'READER_EVENTS_DIR', events_dir)
    result = audit.run_audit(today, history_path=tmp_path / 'weekly_metrics.jsonl')
    assert result['reader_engagement']['recorded'] is True
    assert result['reader_engagement']['week_end'] == friday.isoformat()
    assert result['reader_engagement']['shown_7d'] == 1   # Saturday's story waits for next week
    record = result['trend'][-1]
    for key in ('reader_shown_7d', 'reader_open_pct_7d', 'reader_click_pct_7d', 'reader_inverted'):
        assert key in record
    assert audit.build_summary(result)['reader_engagement']['recorded'] is True
    assert 'Reader engagement' in audit.build_report(result)


def test_load_reader_events_reads_day_files_and_survives_cut_utf8(tmp_path):
    good = json.dumps(_ev('a', publisher='Montréal')).encode('utf-8')
    (tmp_path / '2026-12-11.jsonl').write_bytes(good + b'\n')
    (tmp_path / '2026-12-12.jsonl').write_bytes(good[:-3] + b'\xc3')  # cut mid-character
    events = audit.load_reader_events(tmp_path)
    assert [e['article_id'] for e in events] == ['a']


def test_local_pins_stay_out_of_ranking_checks():
    """Scraped local stories are pinned at 100: their open rate says nothing about the score."""
    pins = [_ev(f'l{i}', score=100, publisher='Williams Lake Tribune', feed='local')
            for i in range(12)]
    eng = audit.reader_engagement(pins, [], READER_TODAY)
    assert eng['shown_7d'] == 12
    assert next(b for b in eng['by_band'] if b['band'] == '80-100')['shown'] == 0
    assert eng['ignored_high']['count'] == 0
    assert audit.reader_findings(eng, [], READER_TODAY, False) == []


def test_inversion_metric_is_the_band_gap():
    assert audit.FINDING_PLAYBOOK['reader-score-inversion']['metric'] == 'reader_band_gap_28d'
    eng = _inverted_engagement()
    assert audit.reader_band_gap(eng) == 40.0   # 60-79 opened 50%, 80-100 opened 10%
    assert audit.reader_band_gap({'recorded': False}) is None
    assert audit._movement(40.0, 20.0) == 'better'


def test_main_writes_the_report_for_reader_events_without_ratings(tmp_path, monkeypatch):
    """A week with reader events and no ratings still reaches the report and summary."""
    monkeypatch.setattr(audit, 'run_audit', lambda history_path=None: {
        'distribution': {'total': 0}, 'reader_engagement': {'recorded': True},
        'theme_routing': {'corrections': 0}, 'category_retag': {'corrections': 0}, 'blind_spots': []})
    monkeypatch.setattr(audit, 'build_report', lambda a: 'report\n')
    monkeypatch.setattr(audit, 'build_summary', lambda a: {'reader_engagement': {'recorded': True}})
    out, summary = tmp_path / 'r.md', tmp_path / 's.json'
    monkeypatch.setattr(sys, 'argv', ['x', '--output', str(out), '--json-summary', str(summary)])
    audit.main()
    assert out.read_text() == 'report\n'
    assert json.loads(summary.read_text())['reader_engagement']['recorded'] is True


def test_main_still_skips_an_empty_week(tmp_path, monkeypatch):
    monkeypatch.setattr(audit, 'run_audit', lambda history_path=None: {
        'distribution': {'total': 0}, 'reader_engagement': {'recorded': False}})
    out = tmp_path / 'r.md'
    monkeypatch.setattr(sys, 'argv', ['x', '--output', str(out)])
    audit.main()
    assert not out.exists()


def test_load_reader_events_drops_rows_with_wrong_types(tmp_path):
    rows = [_ev('ok'), {**_ev('bad'), 'cluster_id': ['x']}, {**_ev('bad2'), 'article_id': 5},
            {**_ev('bad3'), 'event': 'scrolled'}, {**_ev('bad4'), 'publisher': {'n': 1}}]
    (tmp_path / '2026-12-12.jsonl').write_text('\n'.join(json.dumps(r) for r in rows) + '\n',
                                               encoding='utf-8')
    events = audit.load_reader_events(tmp_path)
    assert [e['article_id'] for e in events] == ['ok']
    audit.reader_engagement(events, [], READER_TODAY)  # never raises on what it loaded


def test_load_reader_events_drops_text_that_cannot_be_written(tmp_path):
    bad = json.dumps(_ev('bad')).replace('"ai-tech"', '"\\ud800"')
    (tmp_path / '2026-12-12.jsonl').write_text(json.dumps(_ev('ok')) + '\n' + bad + '\n',
                                               encoding='utf-8')
    assert [e['article_id'] for e in audit.load_reader_events(tmp_path)] == ['ok']
