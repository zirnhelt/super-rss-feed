"""The review page saves ratings to the private curator-data repo; roadmap proposals stay here."""
from pathlib import Path

SRC = (Path(__file__).resolve().parent.parent / 'review.html').read_text(encoding='utf-8')


def test_ratings_save_to_private_repo():
    assert "const FEEDBACK_CONTENTS = 'https://api.github.com/repos/zirnhelt/curator-data/contents/';" in SRC
    assert '`${FEEDBACK_CONTENTS}feedback/${todayKey}.json`' in SRC


def test_proposals_stay_public():
    assert "const GITHUB_CONTENTS = 'https://api.github.com/repos/zirnhelt/super-rss-feed/contents/';" in SRC
    assert '${GITHUB_CONTENTS}feedback/' not in SRC


def test_rejected_token_still_named():
    # A token without curator-data access must say so, not fail generically.
    save = SRC[SRC.index('async function saveFeedbackEntries'):SRC.index('async function saveDecisions')]
    assert 'throw new Error(TOKEN_REJECTED)' in save


def test_rating_stats_come_from_the_private_repo():
    # The stats panel is the reader's ratings: read with the token from curator-data, never
    # from the public feed-review.json.
    assert 'feed._review_stats' not in SRC
    assert '`${FEEDBACK_CONTENTS}feedback/review_stats.json`' in SRC
    loader = SRC[SRC.index('async function loadReviewStats'):]
    assert "Bearer ${token}" in loader[:1500]
