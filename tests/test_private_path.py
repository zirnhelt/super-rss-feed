"""Reader data (ratings, taste files, audits) lives in the private curator-data repo.

`config_loader.private_path` resolves against $CURATOR_DATA_DIR when set (CI checks the
private repo out into _data/) and against the repo root otherwise, so local runs and
these tests need no env. See docs/superpowers/specs/2026-12-03-private-reader-data-design.md.
"""
import pytest

import config_loader


def test_private_path_defaults_to_repo_root(monkeypatch):
    monkeypatch.delenv('CURATOR_DATA_DIR', raising=False)
    assert config_loader.private_path('feedback') == config_loader.BASE_DIR / 'feedback'


def test_private_path_uses_data_dir(monkeypatch, tmp_path):
    monkeypatch.setenv('CURATOR_DATA_DIR', str(tmp_path))
    assert config_loader.private_path('feedback/x.json') == tmp_path / 'feedback/x.json'


def test_private_path_missing_root_raises(monkeypatch, tmp_path):
    # A failed checkout must not read as "no ratings".
    monkeypatch.setenv('CURATOR_DATA_DIR', str(tmp_path / 'nope'))
    with pytest.raises(FileNotFoundError, match='CURATOR_DATA_DIR'):
        config_loader.private_path('feedback')


def test_private_config_falls_back_to_example(monkeypatch, tmp_path):
    monkeypatch.setenv('CURATOR_DATA_DIR', str(tmp_path))
    path = config_loader.private_config_path('news_interests.txt')
    assert path == config_loader.CONFIG_DIR / 'examples' / 'news_interests.example.txt'


def test_private_config_prefers_private(monkeypatch, tmp_path):
    (tmp_path / 'config').mkdir()
    (tmp_path / 'config' / 'news_interests.txt').write_text('x')
    monkeypatch.setenv('CURATOR_DATA_DIR', str(tmp_path))
    assert config_loader.load_news_interests() == 'x'


def test_standing_preferences_read_private(monkeypatch, tmp_path):
    (tmp_path / 'config').mkdir()
    (tmp_path / 'config' / 'standing_preferences.txt').write_text('# c\nSubject: thing.\n')
    monkeypatch.setenv('CURATOR_DATA_DIR', str(tmp_path))
    assert config_loader.load_standing_preferences() == ['Subject: thing.']


@pytest.mark.parametrize('name', ['news_interests.txt', 'standing_preferences.txt',
                                  'feedback_examples.txt'])
def test_example_configs_exist(name):
    stem, suffix = name.rsplit('.', 1)
    assert (config_loader.CONFIG_DIR / 'examples' / f'{stem}.example.{suffix}').is_file()


def test_examples_validate(monkeypatch, tmp_path):
    # The public fallback must pass the same validation as the real files.
    monkeypatch.setenv('CURATOR_DATA_DIR', str(tmp_path))
    errors = config_loader.validate_config()
    assert not errors.get('news_interests.txt') and not errors.get('standing_preferences.txt')


# --- every reader and writer goes through private_path ------------------------

import json
from pathlib import Path

import article_review_audit

PRIVATE_PATH_MODULES = ['super_rss_curator_json', 'article_review_audit', 'feedback_archive',
                        'feedback_trainer', 'standing_preferences', 'calibration_agent',
                        'generate_weekly_report', 'feed_discovery', 'cohere_integration']
HARDCODED = ("Path('feedback')", 'Path("feedback")', "BASE_DIR / 'feedback'", 'BASE_DIR / "feedback"',
             "os.path.join('feedback'", "CONFIG_DIR / 'feedback_examples.txt'",
             "Path('config/feedback_examples.txt')", '"config" / "standing_preferences.txt"',
             "Path('FEEDBACK_TRAINING_LOG.md')", "BASE_DIR / 'article_review_audit_summary.json'",
             'Path("article_review_audit_summary.json")', "'reports' / 'weekly_metrics.jsonl'",
             'Path("reports/weekly_metrics.jsonl")', 'f"reports/ARTICLE_REVIEW_AUDIT_')
REPO = Path(__file__).resolve().parent.parent


@pytest.mark.parametrize('mod', PRIVATE_PATH_MODULES)
def test_no_hardcoded_private_paths(mod):
    src = (REPO / f'{mod}.py').read_text(encoding='utf-8')
    for needle in HARDCODED:
        assert needle not in src, f'{mod} hardcodes {needle!r}'


def test_weekly_report_links_audit_in_private_repo():
    src = (REPO / 'generate_weekly_report.py').read_text(encoding='utf-8')
    assert '{PRIVATE_REPO_URL}/blob/main/reports/ARTICLE_REVIEW_AUDIT_' in src


def test_load_ratings_reads_data_dir(tmp_path):
    (tmp_path / 'feedback').mkdir()
    (tmp_path / 'feedback' / '2026-12-01.json').write_text(json.dumps(
        {'date': '2026-12-01', 'ratings': [{'url': 'https://a.test/x', 'rating': 'good'}]}))
    assert len(article_review_audit.load_ratings(tmp_path / 'feedback')) == 1


@pytest.mark.parametrize('rel', ['config/feeds.json', 'index.html', 'feeds.opml', 'curated-feeds.opml',
                                 'super_rss_curator_json.py', 'generate_weekly_report.py'])
def test_published_titles_carry_no_personal_name(rel):
    assert 'Erich' not in (REPO / rel).read_text(encoding='utf-8'), rel
