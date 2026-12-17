"""Reader-app outlet names stay in curator-data: the public weekly article never names one."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import generate_weekly_report as report

OUTLET = 'Secret Gazette'


def _audit() -> dict:
    ignored = {'id': f'reader-ignored-source:{OUTLET}',
               'title': f"The reader rarely opens {OUTLET}'s well-scored stories",
               'detail': '0 of 12 stories scored 75+ opened in 28 days (0.0%).',
               'owner': 'reader', 'action': 'Decide.', 'done_when': 'later',
               'weeks': 3, 'escalate': True, 'movement': 'unmeasured'}
    other = {'id': 'reader-ignored-source:Other Times', 'title': 'x', 'detail': 'y',
             'owner': 'reader', 'action': 'Decide.', 'done_when': 'later', 'weeks': 1}
    kept = {'id': 'gate-miss', 'title': 'Gate misses', 'detail': 'd', 'owner': 'fixer',
            'action': 'Fix.', 'done_when': 'w', 'weeks': 1}
    return {
        'blind_spots': [ignored, other, kept],
        'closed_findings': [{'id': f'reader-ignored-source:{OUTLET}', 'weeks': 2,
                             'title': f"The reader rarely opens {OUTLET}'s stories",
                             'opened': '2026-11-01'}],
        'verdict': {'state': 'flat', 'stuck': 2, 'fixer_actions': 1, 'reader_actions': 2,
                    'headline': f' 2 finding(s) have been open 3+ weeks, and '
                                f'reader-ignored-source:{OUTLET} got worse'},
        'reader_engagement': {'by_source': [{'source': OUTLET}]},
    }


def test_public_audit_names_no_outlet():
    public = report.redact_reader_sources(_audit())
    actions = report.get_week_actions(public)
    assert OUTLET not in json.dumps(public) + json.dumps(actions)
    assert 'Other Times' not in json.dumps(public)
    assert 'reader_engagement' not in public
    ignored = [a for a in actions if a['id'] == 'reader-ignored-source']
    assert len(ignored) == 1 and not any(ch.isdigit() for ch in ignored[0]['title'])
    assert ignored[0]['weeks_open'] == 3
    assert [a['id'] for a in actions] == ['gate-miss', 'reader-ignored-source']
    assert public['closed_findings'][0]['id'] == 'reader-ignored-source'


def test_quality_review_loads_the_redacted_audit(tmp_path, monkeypatch):
    path = tmp_path / 'article_review_audit_summary.json'
    path.write_text(json.dumps(_audit()), encoding='utf-8')
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(report, 'private_path', lambda name: tmp_path / name)
    assert OUTLET not in json.dumps(report.get_quality_review())


def test_public_verdict_counts_one_reader_row():
    audit = _audit()
    audit['blind_spots'][1]['escalate'] = True
    verdict = report.redact_reader_sources(audit)['verdict']
    assert (verdict['reader_actions'], verdict['fixer_actions'], verdict['stuck']) == (1, 1, 1)
    assert verdict['headline'].startswith(' 1 finding(s) have been open')
    html = report.build_verdict_html(report.redact_reader_sources(audit))
    assert OUTLET not in html and 'Other Times' not in html
    assert '1 finding(s) have been open' in html and '2 finding(s)' not in html
