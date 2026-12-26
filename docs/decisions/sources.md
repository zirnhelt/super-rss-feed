# Sources: feed health, rediscovery, comment feeds and article identity

*Moved verbatim from CLAUDE.md on 2026-09-23. CLAUDE.md keeps the standing rules; this file keeps the incidents and the reasoning behind them. Read it before changing the code it describes.*

# Feed Health Agent Safety

`integrate_discoveries.py --heal` is the only automation that edits the *feed list* rather than
config, so its bounds are about never losing a source by mistake.

**Evidence never decides anything on its own.** A feed becomes a *candidate* from failure
history — `feed_http_cache.json` counts, plus the last 7 days of `FEED_ERRORS.md` as a backstop
for a lost cache — and must clear both floors (`--heal-min-failures` 3, `--heal-min-days` 2)
before it is touched. What actually happens to it is decided by a **fresh probe against the
live network**, in the pipeline's own escalation order: still works → left alone; moved →
relocated; unreachable but still publishing → Google News stand-in; nothing answers → retired.

**Nothing is deleted.** Retirement flips `type="rss"` to `type="retired"`, which `parse_opml()`
stops selecting. The URL, title, reason and date stay in the file, `get_existing_feeds()` still
counts it so discovery cannot re-add it, and `recheck_retired()` restores it automatically once
the source answers again — removing any Google News stand-in that replaced it.

**A broken runner is not a week of dead outlets.** Every verdict is inferred from a failed
request, so before applying anything the agent probes up to 3 feeds with *no* failure history.
If none of them answers, the fault is local and the pass makes no changes at all. `--heal-max-feeds`
(25) caps the blast radius further, spending the budget worst-first.

Google News substitution additionally requires the search feed to carry an article from the last
30 days — the index still answers for a dead outlet, with years-old results, and adopting that
would quietly resurrect a source that stopped publishing.

**The probe can be answered by a feed the nightly cannot read.** Hacker News returned
`http_419` to every nightly from 2026-10-01 (29 runs in a row), while the Saturday 13:23 UTC
probe got a real feed each time, so the pass logged it "✓ Recovered on its own" four weeks running
with the streak climbing 4 → 10 → 17 → 24. A block keyed on time of day or burst rate answers one
request and refuses the 06:00 run beside ~150 others. So a passing probe only counts while the
streak is under `HEAL_PROBE_OVERRIDE_DAYS` (14). Past that the feed skips relocation (the URL
answers; any "new home" is the same feed behind the same block) and goes to the Google News
stand-in or retirement, marked `nightlyBlocked="1"`. Such a feed always answers the probe, so
`recheck_retired()` restores it after `HEAL_NIGHTLY_BLOCK_COOLOFF_DAYS` (28) instead, and once it
is back only the nights since `restoredAt` count against it — no instant re-retirement on the old
streak. A human retirement (`retiredBy="hand"`) is a decision, not a diagnosis, and no probe
undoes it. HN itself was retired by hand on 2026-10-30: one item reached any feed in its two working
months (Aug 2 – Sep 30 gh-pages snapshots).

## A rediscovered feed URL lives in the cache until the weekly heal promotes it (gotcha 11)

When `_discover_feed_url()` finds a moved feed mid-run it writes `resolved_url` into `feed_http_cache.json` rather than rewriting `feeds.opml`, because the OPML is user-curated and a curation run is the wrong place to edit it. The feed works again immediately but the fix is only as durable as the cache, so `--heal` re-verifies the resolved URL each Sunday and writes it into the OPML for real (recording `relocatedFrom`). If the resolved URL later fails it is cleared, so the next run rediscovers from the OPML URL rather than compounding one bad guess.

**That whole mechanism is inert unless `feed_http_cache.json` is persisted.** It is a runtime cache in a repo that gets a fresh checkout every run: until it was added to the gh-pages download, the `output/` copy and the commit list in `generate-feed.yml`, every failure count reset to zero nightly — the paid-fallback cutoff at 3 consecutive failures could never be reached, the backoff ladder never fired, and each moved feed was rediscovered again the next day. If failure counts ever read as implausibly low, check that plumbing first.

## WordPress comment feeds are not article feeds (gotcha 12)

`/comments/feed/` (title "Comments for …") carries reader comments: no headline, no body, nothing scoreable. Discovery used to score them like any other feed and four reached `feeds.opml`; they are also disproportionately WAF-blocked, so each cost a failed fetch plus a search fallback every run. `integrate_discoveries.is_comment_feed()` is the single predicate. Never add one by hand.

**A score threshold will never catch them, because they score well.** A comment
entry is titled `Comment on <Article Title> by <Name>`, so `score_articles_with_claude`
is reading the *host blog's* headlines and rating those — "Comments for Investing in
regenerative agriculture" scored 87.5. That number is a true statement about the blog
and a meaningless one about the feed, which is why the check is structural.

**The gate was correct and ran one stage too late.** It sat only in
`add_feeds_to_opml()`/`--heal`, so nothing reached `feeds.opml` — but
`feed_discovery.py` still fetched each one, spent Haiku on it, and wrote it into
`feed_discovery_report.json`, where the weekly report read it back as a source that
"warrants evaluation for inclusion". That recurred in W36, W37 and W38 of 2026 and
reads exactly like a repeat failure of the gate. It now also runs at the top of
`evaluate_candidates()` (one choke point for the OPML, Brave and Kagi paths, ahead of
the cache split so a stale cached score cannot smuggle one back) and in
`_probe_page_for_feeds()`, which drops the comment feed a WordPress post page
advertises beside its site feed — the site feed is on the same page, so the blog is
still discovered. That is how `mariaadey.com/feed/` was added in W37 while its own
comment feed was being recommended separately.

Two forms carry no `/comments/feed` marker and are covered by the title prefix and
the Blogger path respectively: WordPress serves a *per-post* comment feed at
`<post-slug>/feed/` (title "Comments on: …"), and Blogger uses `/feeds/comments/default`.

## Feed item `url` is not article identity (gotcha 7)

`url` is whatever link the reader should follow; whenever that is not the publisher URL, the publisher URL lives in `external_url` and `id` always stays the publisher URL. Any code reading a written feed back in must use `item_source_link(item)`, never `item['url']`, or those articles stop matching themselves across runs and duplicate nightly. See `FEEDS_MAINTENANCE.md` § "add a source you can read paywall-free".

## `applenews://search?term=` is not a real URL (gotcha 8)

It was tried and reverted; the scheme launches the News app but has no search path, and feed readers drop non-`http(s)` links entirely. Only `https://apple.news/…` works, and its ID must be **discovered, never constructed** — Apple assigns them opaquely and a fabricated ID is a dead link. `resolve_apple_news_url()` tiers a harvested per-article `A…` ID over a per-publication `T…` channel ID over the publisher URL; only the article tier is promoted to `url` by default. See `FEEDS_MAINTENANCE.md` § "the tiered Apple News resolver".

## Editorial-exempt sources skip story-overlap dedup

`editorial_exempt_sources` (`source_preferences.json`) first exempted a source only from the two subjective content gates. Dedup still compared its titles, and the Cariboo Signals episode review has a templated title ("Episode Review — Cariboo Signals, September 29, 2026"). The day number is under `_term_set`'s three-character floor, so every review in a month had the identical term set `{episode, review, cariboo, signals, september, 2026}`. The Sept 26 review reached `feed-local.json`, and the cross-run check counted every later one as a repeat of it. Nothing appeared from Sept 27 on, and the feed looked alive because the retained Sept 26 item stayed.

`_story_dedup_exempt()` now takes these sources out of every story-overlap check: in-run (`deduplicate_articles`), cross-run (`_is_cross_run_story_dupe`), and the retained-item merge. Their term sets are no longer banked in `shown_terms_cache`, so a review can't suppress a news story either. URL-hash dedup still applies. The podcast also puts the day's theme in the review title, but this repo no longer depends on that.

## Headline series skip story-overlap dedup too (2026-10-10)

The Williams Lake Tribune ran "MEET THE CANDIDATES: City councillor candidate <name>" for the council field from Oct 7 to 9, after "MEET THE CANDIDATES: Mayoral candidate Surinderpal Rathor" on Oct 6. The mayoral profile went out; every councillor profile after it shared `{meet, candidates, candidate}` with it at 0.5 containment, and the cross-run check dropped all seven (the in-run check would have kept one a night). The podcast's Saturday election deep dive then researched those candidates from directory sites. `series_title_patterns` exempts a headline whose kicker names a series, the way `editorial_exempt_sources` exempts a source. The pattern is anchored at the start of the title, so a story that only mentions meeting the candidates is still deduplicated like any other.

## The episode review reaches the feed the morning it is written (2026-10-10)

The podcast writes its review at about 10:05 UTC (rung 3, so it can describe all three triggers), six hours after this repo's 04:00 UTC run. Every review therefore reached `feed-local.json` with the *next* night's run, beside the next day's episode. Some never arrived: the review scores 22-29 against the local floor of 25, so `apply_feed_slot_allocation()` ranked it out whenever local had three better items (Oct 6 never shipped).

Two changes. Editorial-exempt sources now ride on top of the slots, like the world lane: the composite measures news value, which is the wrong test for the pipeline reporting on itself. And `refresh_editorial_feeds()` (`--refresh-editorial`, `refresh-editorial.yml`) splices new editorial items in once the podcast's review job sees its review live on Pages and dispatches it. The refresh makes no API call and writes no cache; it reads the feeds from the gh-pages tip, not the CDN, because it deploys back what it read. It shares the `generate-feed` concurrency group for the same reason. It places a source only in feeds that already carry it, so the category stays the nightly's decision. The nightly later sees the same URL as new and replaces the copy through the retention merge, and the retained-item path keeps an editorial item even when the nightly's own pass does not pick it.

## Quesnel and 100 Mile are scraped like the Tribune (2026-10-11)

The three Black Press papers' RSS feeds carry the chain's provincial syndication beside the local stories ("Disgraced Vernon lawyer…", "B.C. Greens release…" arrived through the Quesnel feed). From 10-03 to 10-11, `feed-local.json` carried 36 Tribune stories, which are scraped from the homepage, against 11 from 100 Mile and 7 from Quesnel, which came through RSS alone. The weekly audit flagged both towns as wanted well above baseline with under 1% of the pool. `scrape_local_news()` now runs the Tribune's scraper over every paper in `system.json` → `local_scrapes`. They share the CMS and the selector list, and they share `wlt_cache.json` (keyed by URL hash, so CI's cache round-trip is unchanged). A paper that fails to load is logged and skipped; the others still run. Scraped stories are pre-scored local, as the Tribune's always were, so an occasional syndicated card on a homepage lands in `local` too: the Tribune's cache held 2 of 17 that way.

## What the first scrape night showed (2026-10-13)

Four changes came out of the first nightly run with the Quesnel and 100 Mile scrapes.

- **Network cards.** Black Press runs a syndicated story at the same slug on every paper's site, and each homepage carries a module of them: 4 of the 6 cards from each sister paper were network stories (a Vernon pickleball tournament, a Thanksgiving quiz, a goat rescue), and "New Kamloops facility" reached feed-local under the Tribune's name. `_drop_network_cards()` drops a scraped card that names no `local_signals` place when its slug is on two or more scraped homepages, or its permalink date is more than 4 days old (a bear-cub story ran on the Tribune's homepage for 18 days). Replayed on two weeks of scrapes it drops 18 of 23 syndicated cards and 0 local ones. A card that names a place is always kept. What it cannot catch: a syndicated card on one homepage only, and a Tribune RSS copy of the same URL.
- **`local` needs a Cariboo anchor.** The deep-score prompt filed "BC Interior community content" under `local`, so a Canal Flats mayoral profile and The Tyee's piece on municipal taxes shipped in feed-local. `apply_dimension_adjustments()` now moves a `local` article to `news` unless it is from a scraped Cariboo paper, scores 80+ on the local dimension, or names a `local_signals` place in the title, description or source. The prompt says "Cariboo-Chilcotin community content (other BC towns are news)". Replayed on feed-local: 2 of 32 items move. A Cariboo story from an outlet that names only a place outside `local_signals` (Bella Coola, Chilcotin) and scores under 80 is demoted; add the place to `filters.json`.
- **`blocked_sources` applies to everything reused.** It was checked at fetch only, so Mother Jones stayed in the category feeds (5-day retention), the podcast pool (7 days) and the holdover bank (28 days) after the block, and 4 podcast items came back from the bank. `is_blocked_source()` is now the single check, used at intake, in the retention merge, the bootstrap, and the pool and bank loaders and writers. The substring `"hn"` in the list matched "Tec**hn**ica" and "Tec**hn**ology" and had silently blocked MIT Technology Review, Ars Technica, GN CleanTechnica and MIT News since it was added; Hacker News stays covered by `"hacker news"` and `news.ycombinator.com`. Kite and topic-query articles use the domain as their source, hence `motherjones.com`.
- **Deep scoring merges into the scored cache.** It replaced the whole entry, which erased `gate_reject`, `gate_rubric` and `gate_world`, so the next run sent about 200 articles a night back to the gate for a second verdict that could flip. Both writers now `update()` the entry.

## Published content is made inert at one exit (2026-10-03)

Every item carries text, markup and URLs from someone else's feed, search result or page, and
its consumers do not all escape: Inoreader and other readers render `content_html`, `index.html`
assigns `url` to a link's `href`, `review.html` does the same while it holds a token with write
access to this repo, and the podcast pastes titles and URLs into the HTML of its public episode
notes. So `write_feed()` sanitizes every published feed (`sanitize.sanitize_feed`) before an
atomic write. Decisions worth knowing:

- **Text fields are stripped, not escaped.** JSON Feed `title`, `summary` and `_excerpt` are text;
  entity-escaping them would show `&amp;` in every reader and in the show's prompts. Escaping
  belongs at each HTML or XML render (`_xml_text`, `escHtml`).
- **Inline styles are filtered per declaration, not dropped.** The day badge, the lead image,
  third-party image floats and the weekly report's tables all depend on them. Nothing that
  positions (`position`, `z-index`) or loads (`url()`, `image-set()`) survives.
- **Relative `src`/`href` resolve against the item's own URL**, as readers do. Dropping them lost
  real images (a Home Assistant post with root-relative paths, 2026-10-02).
- **An item whose own link is unsafe or a private address is dropped; optional URL fields are
  removed; nothing else is.** The podcast contract keys survive, and `authors[0]['url']` is emptied rather than
  removed because the retained-item rebuild indexes it.
- Measured on the 1,040 live items of 2026-10-03: nothing dropped, no text field changed,
  idempotent, about 2 seconds for all 19 feeds.

**Markdown logs and reports are written atomically too (2026-10-04).** `FEED_LOG.md`, `TODO.md`
(its Notes section is hand-written), `FEED_HEALTH_LOG.md`, `CALIBRATION_LOG.md`,
`calibration_memory/notes.md`, `FEEDBACK_TRAINING_LOG.md` and `config/standing_preferences.txt`
grow by append or prepend, and CI commits them; an append cut short committed a torn file, and the
prepend writers' `write_text` truncated first, so a crash mid-write committed the history as empty.
Each is now read and rewritten whole through `atomic_write_text`. The dated `reports/` writers and
the weekly report's HTML were switched too (one line each): only a same-day re-run regenerates a dated report, so
a torn one would stay torn. Left as plain writes, because a torn copy costs nothing durable: the
`*_summary.json` artifacts handed between weekly jobs (their reader warns and carries on),
`discovery_summary.md` and `standing_preferences_pr.md` (PR bodies used in the same job),
`tools/filter_priority_review.md` (rewritten whole every week) and the job summary.

**Retained items used to stack a lead image every night.** The nightly rebuilds retained items
from their published `content_html`, and `generate_json_feed()` prepended the lead image and
badge again, so a week-old local story carried five copies of its photo. `_strip_generated_prefix()`
recovers the article text first; already-stacked items heal on their next run.

**The pipeline's own fetches of third-party URLs check `is_public_http_url()`**, before the
request and again on the final URL after redirects: `_fetch_article_excerpt` (the excerpt is
published), `_fetch_url_bytes` (rediscovery follows hrefs read off pages) and the image and title
scrapes in `fetch_images.py`. It rejects loopback, private, link-local (cloud metadata),
`localhost` and `.internal`/`.local` hosts, including `inet_aton` spellings such as `127.1`. It
reads the literal host only.

**Since 2026-10-04 those fetches go through `get_public()`**, which adds the two checks the literal
guard could not make: each hop's hostname is resolved and refused unless every address is global
(an unresolvable name is refused too), and redirects are followed by hand, at most five, cookies
carried, so a hop into a private address is never requested at all instead of being requested and
then not read. `is_public_http_url` itself is unchanged, so the sanitizer drops exactly what it did.

Was it worth it on GitHub-hosted runners? Barely, today: nothing listens on the runner's private
addresses, and Azure's metadata service answers only requests carrying a `Metadata: true` header,
which these fetches never send. It was built anyway because what these fetches read is published,
the cost was about 30 lines and no dependency, and the day this pipeline moves to a self-hosted
runner on a home network the gap becomes a way to publish a router's admin page. The trade-offs
kept: it resolves and checks but does not pin, so `requests` resolves again and a DNS answer that
changes between the two lookups (a rebinding server with a zero TTL) still gets through; one extra
lookup per hop; and behind an HTTP proxy that does its own DNS, a name the runner cannot resolve
locally is refused. The Azure WireServer address (168.63.129.16) is a global address and passes
both checks; it needs headers these fetches do not send.

## Kagi News clusters enter as the finished story (2026-10-22)

Kite (`fetch_kite_news`) has run since September on six categories; on 2026-10-22 it went to eleven (adding AI, Agriculture, Cloud Computing, Cybersecurity, Climate Change). A Kite story is not an article: it is one event already merged across 3-15 outlets with a written summary, talking points and inline `[domain#n]` citations. Three things were wrong with how it entered:

- It was built from an empty synthetic entry, then had its title set afterwards, so `title_normalized` and `title_terms` stayed empty. Fuzzy and term-set dedup never matched it, and the same story ran twice (Kite and an OPML outlet).
- It linked `articles[0]`. Kite orders that list by fetch, not relevance: on 2026-10-22 the Agriculture cluster on Uganda's tractor plan linked an Italian page on machinery trends. The summary's first citation names the article the headline was written from; Google News redirects among them are skipped because the podcast pool refuses them.
- The raw citation markers went into the published summaries.

How a cluster differs from an article now:

- **Dedup:** it outranks any single outlet (`_source_priority` → `(2, _NO_SUBSCRIBER_RANK + 1)`), and loses to every local article.
- **Enrichment:** none. Its description is past the 150-char thin cutoff, so Kagi Extract never sees it.
- **Body:** `excerpt` is the summary plus talking points with citations as "(domain, ...)", up to `KAGI_EXCERPT_CHARS`. `_kite_sources` (outlet count, 0 for an ordinary article) rides to the podcast feed, which takes the body as researched and spends no fetch, Extract or Brave call on it.
- **Category:** `kagi_news.category_map` sets a provisional category; deep scoring can still move it. Agriculture is unmapped: `homestead` is hobby-scale, and commodity markets belong to the podcast's Working Lands day.
- **Not different:** it still goes through the quality gate (reject and world verdicts) and relevance scoring. Kite's selection is general newsworthiness, not this reader's interests.

Kite's content is CC BY-NC with credit to Kagi News, the same licence as the show; the podcast credits it on any day a Kite body reaches the script.

### The cluster's research rides as `_kite_context` (2026-10-24)

A Kite story carries more than its summary: `perspectives` (who says what, with the outlet; 27 of 32 stories on 2026-10-23), `timeline` (25), `quote` (23), `historical_background` (20), `location` (14). Summary + talking points alone had a median of 1923 chars against `KAGI_EXCERPT_CHARS` (2000), so appending to `_excerpt` would have been truncated away. `_kite_context()` writes them as labelled lines ("Where:", "Perspective:", "Quote:", "Timeline:", "Background:", "Did you know:") in that priority, up to 3 perspectives and the last 4 timeline steps, each clipped to `KITE_CONTEXT_ITEM_CHARS`, and keeps whole lines inside `KITE_CONTEXT_CHARS` (1500; median 1316 on the live batch). It is stored with every pool and bank row and written to podcast items as `_kite_context` ('' for an ordinary article), which is in `PODCAST_FEED_CONTRACT`. The show ignores it until its matching list reads it.

### Kite's feed lists seed discovery (2026-10-24)

`kite_feeds.json` (kagisearch/kite-public) is a community-vetted feed list per category. `feed_discovery.py` reads the mapped categories (`KITE_DISCOVERY_CATEGORIES`) as the source "Kagi News Feeds". A host already in `feeds.opml` is skipped, not only the exact URL, because Kite lists many section feeds of outlets we already read. Kite needs 25+ feeds before it surfaces a category, so the lists favour breadth. The source is gated like Kagi Small Web (`discovery_prescore_filter`: 25 uncached candidates a run, a keyword prefilter before any Haiku call), and its categories are interleaved so each week samples all of them. On 2026-10-24 it yielded 988 candidates: about 40 weeks to drain at the default cap; `DISCOVERY_MAX_NEW_CANDIDATES_PER_RUN` runs a catch-up.

### Kite publishes once a day, so a cluster yields to newer coverage (2026-10-22)

Kite's batch API shows one batch a day at 12:00 UTC (31 of 32 days to 2026-10-22; 2026-10-15 landed at 16:46). The nightly reads it at 06:00 UTC, 18 h later, and the median article inside a batch is about 16 h older than the cut, so a cluster's coverage is ~34 h old when the nightly ranks it. Letting it win dedup outright swapped a fresh outlet update for a stale summary on any story that moved after noon.

- `_dedup_wins`: a cluster yields to any single-outlet article published after `kite_batch_at`; otherwise source priority decides.
- The hot refresh reads the batch once, on the first run after it lands (`hot_refresh.kite_batch_max_age_hours`: 2, so the 12:41 run). Only clusters headed for `news` or `local` are gated, under the hot bar and caps. Tech and science clusters still wait for the nightly. The podcast gains nothing: it writes at 08:05 UTC and the 12:00 batch is already the newest it can read.
- Kite passes through publishers' dates, future ones included; `pub_date` is clamped to now.

## ArchDaily is a project showcase, demoted and capped (2026-11-08)

The reader rated 29 ArchDaily articles to 2026-11-08: 21 bad (five with the note "No local hook", four of those in the week of Nov 2), 6 interesting, 1 good, 1 podcast-only. The split is the headline format: the "Name / Firm" single-building showcases were 16 of 18 bad, while the essays ("How Surface Materials Shape Contemporary Interiors", "The Invisible Brief", "Integrating Solar Protection as an Envelope Strategy") were mostly interesting or good. Showcases were also reaching the Saturday and Wednesday podcast pools. A block would cost the essays, so ArchDaily gets its own source type, `project_showcase` (score −10, at most 2 a day, like `personal_listicle`): the stronger essays still clear the floor, and the showcases stop filling near-miss slots.

## Niche interests get a Miscellany feed, not a demotion (2026-11-14)

To 2026-11-13 the reader rated Dezeen 6 bad and 5 interesting: "Niche but fun" on some, then
"No local hook" three days running (a Manhattan apartment, a Cornwall barn, Mexico City
slides). Architizer was rated bad twice ("Too niche"), and a PyTorch TPU post and a Dark Reading
patch story got "Too niche". The ArchDaily fix (a −10 demotion) was offered for Dezeen. The
producer declined it: these are interests that matter now and then, not formats to suppress.

They are typed `niche` in `source_preferences.json` (score adjustment 0, 2 an outlet) and
`reader_category()` ships their stories in a twelfth feed, `feed-miscellany.json`, instead of
Design, AI/Tech or News:

- **Slots, not score:** Miscellany has its own allocation (`feed_slots.json`: 1 to 3) at the
  default floor. The pool measured about 20 niche-outlet stories a week, scored 33-55, so a
  thin day ships one and a busy one three. Design's 6 slots go to the rest of the design pool.
- **The category stays.** `article.category` is untouched, so scoring, the cached verdicts and
  the podcast pool see what they saw. Only the slot allocator, the nightly's per-feed grouping,
  `--bootstrap-feeds` and the hot refresh read `reader_category()`.
- **The model never sees it.** `categories.json` marks Miscellany `source_routed`, so both
  category guides skip it and no keyword rule names it: a story arrives there by outlet only.
- **The podcast:** every podcast-feed item carries `_niche` (a contract key now), and the show
  airs about one a week, as the roundup's closer.

ArchDaily stays `project_showcase`: its showcases are rated bad, its essays interesting, and a
move to `niche` would fill the three slots with showcases.

### Music blogs arrive as niche (2026-11-15)

The reader asked for Pitchfork and Stereogum. Nothing in the config wanted them: `filters.json`
blocks "pop music" and "hip hop" by title, and `news_interests.txt` lists album releases under
AVOID, so in a regular category they would cost a gate call each and never ship. Both are typed
`niche` instead (`https://pitchfork.com/feed/rss`, `https://www.stereogum.com/feed/`, about 70
items a night between them), so the best two an outlet compete for Miscellany's three slots and
no category rule or interest line changes. Two things to watch in the first week: whether music
crowds Dezeen and the others out of three slots (raise `miscellany.max_slots`, don't demote), and
whether a music story is what the show should close on (`_niche` feeds the weekly closer).

The producer answered the second the same day: music stays off the show unless it is local or
community oriented. `podcast_content_exclusion()` now returns `music_outlet` for a story from
the two blogs (`excluded_content.music_outlets`) unless it names a Cariboo place, scores in the
Cariboo-focus local band, or carries a community phrase. The rule is by outlet, not subject, so
a Tribune story about a local band and CBC Arts on Monday are untouched; a third music outlet
has to be added to `sources`.

## Outside fetches are bounded, and discovery uses the guard (2026-11-11)

A code review found two gaps. `get_public` checked where a URL pointed but not how much it sent or
for how long (`timeout=` bounds each read, not the call). And `feed_discovery.py` did not use it at
all: pages from Brave results and the feed links on them were fetched with bare `requests` and
`feedparser.parse(url)`, which also opens `file://`, and each candidate feed was fetched three times
(validate, title, sample).

- The body is capped at `MAX_BODY_BYTES` while reading. The time cap is a daemon thread and
  `join(MAX_FETCH_SECONDS)`: a deadline checked between chunks never fires on a slow drip, because
  requests yields a chunk only once it is full (measured: a 2-second cap took 20 seconds).
- Discovery fetches through `_fetch_feed`, which keeps a parsed feed until the candidate is sampled.
  It passes feedparser the response's Content-Type, which is what `parse(url)` used for the charset.
- The path probe (`/feed`, `/rss`, ...) now asks for a feed with entries, not a 200: many sites answer
  an unknown path with an HTML page.

The podcast repo carries the same guard (`_get_public`) and got the same size and time caps.

## The scraper reads below the homepage's top block (2026-11-18)

The audit's `starved-places` row (owner fixer, open 6 weeks): "100 mile house: 69.6% wanted, 0
in the pool". The 7-day podcast pool held 1,551 items, none naming 100 Mile House, and 4 from
the 100 Mile Free Press against 22 from the Tribune. Every Free Press local story the scraper
saw reached the pool (one hospital event was a gate reject). The scraper just saw few of them.
`_try_wlt_selector` read the first 10 cards of each homepage. The Free Press opens with a
"latest" block of ten (that night: four South Cariboo stories, six syndicated from Vernon,
Victoria, Sidney and the Okanagan) and runs its local section in cards 11-25. Five South
Cariboo stories sat there unread: Remembrance Day, two holiday-market pieces, the PSO haunted
house and an evening of song.

The top `SCRAPE_TOP_CARDS` (10) cards are still read whole. Below them, up to
`SCRAPE_MAX_CARDS` (40), a card is read only when its title or dek names a `local_signals`
place, checked before the body fetch, so a syndicated card further down costs nothing. A
story listed twice on one page is read once. Replayed on that night's homepage: 6 cards
became 11, the five South Cariboo stories, and none of the sports or entertainment cards
below them. Whether this clears the row is the next audit's call. Most Free Press stories
say "South Cariboo", not "100 Mile House", and the audit's place test needs the town's name
in the text or excerpt.

## An editorial source has one home feed (2026-11-21)

The reader saw each Cariboo Signals episode review twice, in Williams Lake Local and in Canadian and Global News. The nightly's categorizer filed one review under news around Nov 17-18. `refresh_editorial_feeds()` places a source in every feed that already carries it, so news now counted, and each morning's refresh spliced the new review into both. The nightly's retention merge only compares a retained item with its own category's new URLs, so the news copies were kept for the full retention window. The Nov 17 refresh wrote two files (local JSON + RSS mirror); the Nov 21 one wrote three.

`source_preferences.json` → `editorial_home_category` names the one feed a source ships in. `reader_category()` returns it regardless of the categorizer, the refresh splices only into it, and the retention merge drops a retained copy filed elsewhere, which clears the existing news copies on the next nightly. A source with no entry behaves as before.

## Blocked keywords match whole words (2026-11-26)

`Article.should_filter()` tested `blocked_keywords` and `blocked_keywords_unless_local` as plain
substrings of the title and description. The podcast's 2026-11-26 episode review said
`script/debate-summary`, and `"mma"` is inside "su**mma**ry", so the review was dropped at fetch by
both the nightly and `refresh-editorial` (the editorial exemption applies only after this filter).
An audit of the published feeds and `feedback/` found the same leak in daily news: `"mma"` hit
"summary", "command", "Emma" and "immaculate" (671 occurrences), and `"nfl"` hit "inflation",
"conflict", "influence" and "sunflower" (122). `"nba"` showed up only in escaped-newline artifacts. Both lists now go through
`_keyword_pattern`, the whole-word matcher the category keywords moved to after the same lesson
("nation" in "international"). No sports term in the corpus relied on a substring hit.

## Discovery looks for the podcast's starved weeks (2026-12-03, the producer's calls)

Two of the podcast's themed weeks had no source to draw on. Tuesday's Tourism & the Outdoor
Economy week: `feeds.opml` carried no tourism or outdoor-economy outlet, and the 12-02 pool of
1,544 stories held one tourism mention. Wednesday's Repair Culture: the pool was hobby
electronics (Hackaday 28, 3D Printing Industry 15, Hackster 7), while the household repair outlets
already subscribed, The Family Handyman and Popular Woodworking, had nothing in it. The Family
Handyman's feed is mostly lifestyle (the reader rated two of its three stories bad), so it is
scored out. Four `BRAVE_SEARCH_TOPICS` now look for tourism and outdoor-economy outlets, and for
small-engine, farm-equipment and household repair how-tos; candidates go through the weekly PR
like any other. Four more Brave calls a week, $0.02.

## A feed URL is not feed identity (2026-12-26)

The weekly report listed "Articles - passivehouseplus.ie" three times as a new feed, five weeks
running. Discovery matched on the exact URL. That site puts a random query parameter in every link
it serves (`?3jv=…`, `?qyt4=…`, `?2srk=…`) and advertises three formats (`format=feed`, `&type=rss`,
`&type=atom`), so each Saturday found three unseen URLs, paid Haiku to score them and subscribed.
With the .co.uk edition that made 21 subscriptions to one magazine, each fetched nightly.

`feed_keys()` gives a feed two identities, and sharing either makes it the same feed: the URL
without scheme, `www.`, trailing slash and format parameter, and the host plus the feed's title.
The title catches random parameters, which no list of tracking names can. Google News and YouTube
are exempt from it (one host, many publishers). The cost: two sections of one site that share a
title count as one feed. Add the second by hand if it is wanted.

URLs in `feed_http_cache.json` → `resolved_url` count as known too: the nightly had moved Small
Farm Canada to its new feed in September, and discovery then "found" that URL. The report's list
uses the same keys and skips Google News stand-ins, which are repairs. 28 duplicate entries left
`feeds.opml`; they were deleted, not retired, because the surviving entry is the same feed.
