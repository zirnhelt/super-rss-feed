"""Feed cleanup: no duplicate hero image, no favicon stand-in, scraper boilerplate,
future dates. The keys the podcast reads (`image`, `summary`, `content_html`, ...)
must stay present."""
import json
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone

import pytest

import fetch_images
import super_rss_curator_json as m
from test_sanitize import _article

FAVICON = 'https://www.google.com/s2/favicons?domain=news.test&sz=128'
NOW = datetime(2026, 12, 12, 12, 0, tzinfo=timezone.utc)


def _read(tmp_path, name='feed-local.json'):
    return json.loads((tmp_path / name).read_text(encoding='utf-8'))['items'][0]


# 1. hero image lives in `image` / <media:content> only
def test_hero_image_is_not_injected_into_content_or_description(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    m.generate_json_feed([_article('https://news.test/a', image='https://img.test/a.jpg',
                                   description='<p>Body</p>')], 'local', 'feed-local.json')
    item = _read(tmp_path)
    assert item['image'] == 'https://img.test/a.jpg'
    assert '<img' not in item['content_html']
    rss = (tmp_path / 'feed-local.xml').read_text(encoding='utf-8')
    ET.fromstring(rss.encode())
    assert '<media:content url="https://img.test/a.jpg"' in rss
    assert 'width:100%' not in rss


def test_legacy_lead_image_is_stripped_from_retained_items(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    legacy = m._lead_image_html('https://img.test/a.jpg') + '<p>Body</p>'
    retained = m._article_from_feed_item({
        'id': 'https://news.test/a', 'url': 'https://news.test/a', 'title': 'T',
        'content_html': legacy, 'date_published': NOW.isoformat(),
        'authors': [{'name': 'S', 'url': 'https://news.test'}],
        'image': 'https://img.test/a.jpg'})
    assert retained.description == '<p>Body</p>'


# 2. no favicon stand-in
def test_no_og_image_means_null_and_no_media_content(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    m.generate_json_feed([_article('https://news.test/a', image=None)], 'local', 'feed-local.json')
    item = _read(tmp_path)
    assert 'image' in item and item['image'] is None
    assert '<media:content' not in (tmp_path / 'feed-local.xml').read_text(encoding='utf-8')


def test_favicon_image_on_an_article_or_retained_item_is_dropped(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    m.generate_json_feed([_article('https://news.test/a', image=FAVICON)], 'local', 'feed-local.json')
    assert _read(tmp_path)['image'] is None
    retained = m._article_from_feed_item({
        'id': 'u', 'url': 'u', 'title': 'T', 'content_html': '', 'image': FAVICON,
        'date_published': NOW.isoformat(), 'authors': [{'name': 'S', 'url': 'x'}]})
    assert retained.image is None


def test_image_fetcher_never_falls_back_to_a_favicon(monkeypatch):
    monkeypatch.setattr(fetch_images, 'fetch_page_metadata',
                        lambda url: {'image': None, 'apple_article': None, 'apple_channel': None})
    image, _, _ = fetch_images.get_article_image('https://news.test/a', 'https://news.test', cache={})
    assert image is None
    stale = {fetch_images.hashlib.md5(b'https://news.test/b').hexdigest():
             {'image_url': FAVICON, 'source': 'favicon'}}
    assert fetch_images.get_article_image('https://news.test/b', 'https://news.test', cache=stale)[0] is None


# 3. boilerplate
@pytest.mark.parametrize('raw', [
    'Body text. The post <a href="https://x.test/p">Title</a> appeared first on <a href="https://x.test">Site</a>.',
    '<p>Body text.</p><p>The post <a href="https://x.test/p">Title</a> appeared first on Site.</p>',
])
def test_wordpress_footer_is_stripped(raw):
    out = m._clean_scraped_text(raw)
    assert 'appeared first on' not in out and 'Body text.' in out


def test_footer_regex_leaves_body_mentions_alone():
    body = 'The post office closed. It reopened later, and the post was staffed.'
    assert m._clean_scraped_text(body) == body


def test_consecutive_duplicate_sentences_collapse():
    cap = 'Crews work on the Mackenzie Avenue bridge.'
    assert m._clean_scraped_text(f'{cap} {cap} The road reopened.') == f'{cap} The road reopened.'
    assert m._clean_scraped_text(f'<p>{cap}</p><p>{cap}</p><p>Next.</p>') == f'<p>{cap}</p><p></p><p>Next.</p>'
    assert m._clean_scraped_text('No. No. Yes.') == 'No. No. Yes.'  # short repeats stay
    assert m._clean_scraped_text(f'{cap} Other. {cap}') == f'{cap} Other. {cap}'  # not consecutive


def test_summary_and_content_html_are_cleaned_in_the_feed(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    desc = ('<p>Same caption here, twice. Same caption here, twice.</p>'
            '<p>The post T appeared first on Site.</p>')
    m.generate_json_feed([_article('https://news.test/a', description=desc)], 'local', 'feed-local.json')
    html = _read(tmp_path)['content_html']
    assert html.count('Same caption here, twice.') == 1
    assert 'appeared first on' not in html


# 4. future timestamps
def test_future_dates_are_capped_in_json_and_rss(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    future = datetime.now(timezone.utc) + timedelta(hours=9)
    m.generate_json_feed([_article('https://news.test/a', pub_date=future)], 'local', 'feed-local.json')
    published = datetime.fromisoformat(_read(tmp_path)['date_published'])
    assert published <= datetime.now(timezone.utc)
    root = ET.fromstring((tmp_path / 'feed-local.xml').read_bytes())
    from email.utils import parsedate_to_datetime
    assert parsedate_to_datetime(root.find('.//item/pubDate').text) <= datetime.now(timezone.utc)


def test_past_and_naive_dates_pass_through_unchanged():
    past = NOW - timedelta(days=2)
    assert m._clamp_to_now(past, NOW) == past
    naive_future = (NOW + timedelta(hours=3)).replace(tzinfo=None)
    assert m._clamp_to_now(naive_future, NOW) == NOW.replace(tzinfo=None)
