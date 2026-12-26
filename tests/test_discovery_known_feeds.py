"""Discovery must recognise a feed it already has under another URL.

passivehouseplus.ie puts a random query parameter in every feed link it serves
and advertises three formats, so exact-URL matching added three "new" feeds a
week from 2026-W46 to W52: 21 subscriptions to one magazine.
"""
import json
import subprocess
import sys
import types
import xml.etree.ElementTree as ET

import feed_discovery as fd
import generate_weekly_report as report
import integrate_discoveries as integrate

PHP = 'https://www.passivehouseplus.ie/'
PHP_TITLE = 'Articles - passivehouseplus.ie'
OPML = f'''<opml version="2.0"><head/><body>
<outline type="rss" title="{PHP_TITLE}" xmlUrl="{PHP}?format=feed"/>
<outline type="retired" title="Old Farm" xmlUrl="https://www.oldfarm.test/feed/"/>
<outline type="rss" title="Small Farm" xmlUrl="https://smallfarm.test/feed/"/>
</body></opml>'''


def _known():
    return integrate.known_feed_keys(ET.ElementTree(ET.fromstring(OPML)))


def _is_known(url, title=''):
    return bool(integrate.feed_keys(url, title) & _known())


def test_same_feed_under_another_url_is_known():
    assert _is_known(f'{PHP}?2srk=4314_86&format=feed&type=atom', PHP_TITLE)  # random parameter
    assert _is_known(f'{PHP}?format=feed&type=rss')                           # format variant
    assert _is_known('http://oldfarm.test/feed')                              # retired; www, slash, scheme


def test_different_feeds_stay_distinct():
    assert not _is_known(f'{PHP}magazine?format=feed', 'Magazine')
    assert not _is_known('https://other.test/feed', PHP_TITLE)
    yt = 'https://www.youtube.com/feeds/videos.xml?channel_id='
    assert not integrate.feed_keys(yt + 'A', 'One') & integrate.feed_keys(yt + 'B', 'Two')
    gn = 'https://news.google.com/rss/search?q=site:'
    assert not integrate.feed_keys(gn + 'a.ca', 'Google News') & integrate.feed_keys(gn + 'b.ca', 'Google News')


def test_relocated_url_is_known(tmp_path):
    path = tmp_path / 'http.json'
    path.write_text(json.dumps({'https://smallfarm.test/feed/': {
        'resolved_url': 'https://smallfarm.test/api/rss/content.rss'}}))
    known = integrate.known_feed_keys(ET.ElementTree(ET.fromstring(OPML)), str(path))
    assert integrate.feed_keys('https://smallfarm.test/api/rss/content.rss', 'Small Farm: tagline') & known


def test_repeats_are_dropped_before_scoring(monkeypatch):
    discovery = fd.FeedDiscovery.__new__(fd.FeedDiscovery)
    discovery.known_keys = _known()
    discovery.cache = {}
    sampled = []
    monkeypatch.setattr(discovery, '_save_cache', lambda: None)
    monkeypatch.setattr(discovery, '_sample_feed_articles', lambda c: sampled.append(c.url) or [])
    discovery.evaluate_candidates([
        fd.FeedCandidate(title=t, url=u, html_url='', source='brave_search', category='design')
        for t, u in [(PHP_TITLE, f'{PHP}?x9=1&format=feed'),
                     ('New Blog', 'https://new.test/feed'),
                     ('New Blog', 'https://new.test/feed?type=atom')]])
    assert sampled == ['https://new.test/feed']


def test_auto_add_takes_one_copy_and_no_known_feed(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / 'feeds.opml').write_text(OPML)
    feeds = [{'title': t, 'url': u, 'average_score': 80} for t, u in [
        (PHP_TITLE, f'{PHP}?x9=1&format=feed'),
        ('New Blog', 'https://new.test/rss.xml'), ('New Blog', 'https://new.test/notes/rss.xml')]]
    (tmp_path / 'feed_discovery_report.json').write_text(json.dumps(
        {'recommended_feeds': 3, 'categories': {'design': {'count': 3, 'feeds': feeds}}}))
    monkeypatch.setattr(sys, 'argv', ['x', '--auto-add-threshold', '65', '--actions-file', 'actions.json'])
    integrate.main()
    assert [f['url'] for f in json.loads((tmp_path / 'actions.json').read_text())] == ['https://new.test/rss.xml']
    assert (tmp_path / 'feeds.opml').read_text().count('new.test') == 1


def test_weekly_report_lists_only_feeds_that_are_really_new(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    added = f'''<outline type="rss" title="{PHP_TITLE}" xmlUrl="{PHP}?x9=1&amp;format=feed"/>
<outline type="rss" title="GN Old" xmlUrl="https://news.google.com/rss/search?q=site:old.ca" substituteFor="https://old.ca/feed"/>
<outline type="rss" title="New Blog" xmlUrl="https://new.test/feed"/>
<outline type="rss" title="New Blog" xmlUrl="https://new.test/feed?type=atom"/></body>'''
    (tmp_path / 'feeds.opml').write_text(OPML.replace('</body>', added))
    monkeypatch.setattr(subprocess, 'run', lambda cmd, **kw: types.SimpleNamespace(
        stdout='abc123' if cmd[1] == 'log' else OPML))
    assert [f['title'] for f in report.get_new_feeds_this_week()] == ['New Blog']
