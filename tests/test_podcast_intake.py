"""Each theme's own outlets get a lane into the podcast pool past the quality-ranked cap.

On 2026-12-01 the intake cap admitted 250 of 1,472 articles by quality alone, and CBC
Arts (20 stories that week), Atlas Obscura (16) and The Narwhal (7) reached the pool
once each: Monday's targeted rescore had three candidates to work with.
"""
import json
import re
import sys
import types
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import super_rss_curator_json as m

ROOT = Path(__file__).resolve().parent.parent


def _article(slug: str, source: str, q_gate: int, local: int = 0) -> types.SimpleNamespace:
    return types.SimpleNamespace(link=f'https://example.com/{slug}', title=slug, source=source,
                                 q_gate=q_gate, local=local)


def test_reserved_outlet_enters_past_a_full_general_cap():
    general = [_article(f'g{i}', 'Big Newsroom', 90) for i in range(5)]
    niche = [_article('arts', 'CBC Arts', 30)]

    admitted, reserved = m.cap_podcast_intake(general + niche, {'cbc arts'}, cap=3, reserve_cap=2)

    assert reserved == 1
    assert 'arts' in {a.title for a in admitted}
    assert len(admitted) == 4  # three general places plus the reserved one


def test_reserve_is_bounded_and_overflow_competes_for_general_places():
    niche = [_article(f'n{q}', 'CBC Arts', q) for q in (80, 70, 60, 10)]
    general = [_article('g', 'Big Newsroom', 50)]

    admitted, reserved = m.cap_podcast_intake(niche + general, {'cbc arts'}, cap=2, reserve_cap=2)

    titles = [a.title for a in admitted]
    assert reserved == 2
    assert titles[:2] == ['n80', 'n70']           # the reserve takes the best
    assert set(titles[2:]) == {'n60', 'g'}        # overflow outranks weaker general
    assert 'n10' not in titles


def test_zero_reserve_is_the_old_quality_cap():
    articles = [_article('a', 'CBC Arts', 10), _article('b', 'Big Newsroom', 90)]

    admitted, reserved = m.cap_podcast_intake(articles, {'cbc arts'}, cap=1, reserve_cap=0)

    assert reserved == 0
    assert [a.title for a in admitted] == ['b']


def test_zero_reserve_keeps_the_old_tie_order():
    articles = [_article('arts', 'CBC Arts', 50), _article('other', 'Big Newsroom', 50)]

    admitted, _ = m.cap_podcast_intake(articles, {'cbc arts'}, cap=1, reserve_cap=0)

    assert [a.title for a in admitted] == ['arts']


def test_reserved_sources_union_every_day_case_insensitively():
    schedule = {'schedule': {
        'monday': {'rescore_sources': ['CBC Arts']},
        'tuesday': {'rescore_sources': ['The Northern Miner', 'cbc arts']},
        'sunday': {},
    }}

    assert m.podcast_reserved_sources(schedule) == {'cbc arts', 'the northern miner'}
    assert m.podcast_reserved_sources(None) == set()


def test_light_days_name_live_feeds():
    """A misspelt or dead source name silently reserves nothing.

    A `GN <name>` Google News stand-in does not count: its articles keep their
    news.google.com links, which `_pool_eligible` rejects (`_is_aggregator_url`),
    so they never reach the intake cap.
    """
    opml = (ROOT / 'feeds.opml').read_text(encoding='utf-8')
    live = {t for t, url in re.findall(r'<outline type="rss"[^>]*\btitle="([^"]*)"[^>]*\bxmlUrl="([^"]*)"', opml)
            if 'news.google.com' not in url}
    schedule = json.loads((ROOT / 'config' / 'podcast_schedule.json').read_text(encoding='utf-8'))

    for day in ('monday', 'thursday', 'friday'):
        names = schedule['schedule'][day].get('rescore_sources') or []
        assert names, f'{day} has no rescore_sources'
        assert not set(names) - live, f'{day}: {sorted(set(names) - live)} not live in feeds.opml'
