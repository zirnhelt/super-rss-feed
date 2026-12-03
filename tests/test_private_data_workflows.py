"""Reader data never re-enters the public repo, and every job that reads it checks out curator-data.

Moved paths are listed in docs/superpowers/plans/2026-12-03-private-reader-data.md.
"""
import subprocess
from pathlib import Path

import pytest
import yaml

REPO = Path(__file__).resolve().parent.parent
WORKFLOWS = REPO / '.github' / 'workflows'

MOVED = ['feedback/2026-01-01.json', 'feedback/clicks/2026-01.json', 'config/feedback_examples.txt',
         'config/standing_preferences.txt', 'config/news_interests.txt', 'FEEDBACK_TRAINING_LOG.md',
         'article_review_audit_summary.json', 'reports/weekly_metrics.jsonl',
         'reports/ARTICLE_REVIEW_AUDIT_2026-01-01.md', '_data/x']

# Scripts that read or write reader data. The --refresh-hot / --refresh-editorial passes
# import the curator but read no ratings and save no click exposure.
READERS = ('super_rss_curator_json.py feeds.opml', 'super_rss_curator_json.py --bootstrap-feeds',
           'article_review_audit.py', 'feedback_archive.py', 'feedback_trainer.py',
           'standing_preferences.py', 'calibration_agent.py', 'generate_weekly_report.py')
PRIVATE_REPO = 'zirnhelt/curator-data'


@pytest.mark.parametrize('path', MOVED)
def test_moved_path_is_ignored(path):
    result = subprocess.run(['git', 'check-ignore', '-q', '--no-index', path], cwd=REPO)
    assert result.returncode == 0, f'{path} is not git-ignored'


def _jobs():
    for wf in sorted(WORKFLOWS.glob('*.yml')):
        for name, job in (yaml.safe_load(wf.read_text(encoding='utf-8')).get('jobs') or {}).items():
            yield wf.name, name, job


def test_every_reader_job_checks_out_private_data():
    seen = 0
    for wf, name, job in _jobs():
        steps = job.get('steps', [])
        runs = '\n'.join(s.get('run', '') for s in steps)
        if not any(r in runs for r in READERS):
            continue
        seen += 1
        assert (job.get('env') or {}).get('CURATOR_DATA_DIR') == '${{ github.workspace }}/_data', (wf, name)
        checkout = [s for s in steps if (s.get('with') or {}).get('repository') == PRIVATE_REPO]
        assert checkout, (wf, name, 'no curator-data checkout')
        assert checkout[0]['with'].get('path') == '_data', (wf, name)
        assert 'CURATOR_DATA_TOKEN' in checkout[0]['with'].get('token', ''), (wf, name)
    assert seen >= 5   # generate-feed build + the weekly reader jobs


@pytest.mark.parametrize('needle', ['feedback/clicks', 'add -A feedback', 'feedback/standing_proposals.json',
                                    'config/feedback_examples.txt', 'config/standing_preferences.txt',
                                    'FEEDBACK_TRAINING_LOG.md', 'reports/ARTICLE_REVIEW_AUDIT_',
                                    'reports/weekly_metrics.jsonl', 'article_review_audit_summary.json'])
def test_no_public_commit_of_moved_paths(needle):
    # A moved path may appear only inside a step that works in _data/.
    for wf, name, job in _jobs():
        for step in job.get('steps', []):
            text = step.get('run', '') + str(step.get('with', ''))
            if needle in text:
                assert '_data' in text, (wf, name, step.get('name'), needle)


def test_validation_runs_tests_without_private_data():
    # The suite is hermetic to the public checkout, as in tests.yml; only config_loader.py
    # validates the private files.
    for wf, name, job in _jobs():
        if not (job.get('env') or {}).get('CURATOR_DATA_DIR'):
            continue
        for step in job.get('steps', []):
            run = step.get('run', '')
            if 'python -m pytest tests/' in run:   # the public suite; _data/tests needs the data
                assert 'env -u CURATOR_DATA_DIR python -m pytest tests/' in run, (wf, name, step.get('name'))


def test_artifacts_carry_no_private_files():
    for wf, name, job in _jobs():
        for step in job.get('steps', []):
            if 'upload-artifact' in step.get('uses', ''):
                paths = str((step.get('with') or {}).get('path', ''))
                for private in ('ARTICLE_REVIEW_AUDIT', 'article_review_audit_summary', 'weekly_metrics',
                                'feedback', '_data'):
                    assert private not in paths, (wf, name, private)


def test_nightly_checks_the_live_reader_config():
    # The assertions that name the reader's own lines live in curator-data/tests.
    build = yaml.safe_load((WORKFLOWS / 'generate-feed.yml').read_text(encoding='utf-8'))['jobs']['build']
    names = [s.get('name') for s in build['steps']]
    check = names.index('Check the live reader config')
    assert names.index('Check out private reader data') < check < names.index('Generate RSS feed')
    assert build['steps'][check]['run'].strip() == 'python -m pytest _data/tests -q'
