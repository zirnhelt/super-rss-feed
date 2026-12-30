# Scoring: ranked slot fill, fitted weights and the review corpus

*Moved verbatim from CLAUDE.md on 2026-09-23. CLAUDE.md keeps the standing rules; this file keeps the incidents and the reasoning behind them. Read it before changing the code it describes.*

# Ranked Slot Fill (`apply_feed_slot_allocation`)

Feed selection is a **ranking** problem, and for a long time it was solved with a
floor. Everything at or above `min_score_for_category` shipped, everything below was
cut, and `limits.min_per_category` patched back the categories that came out empty.

That makes feed size a function of where the day's scores happened to land — the
funnel swung between 50 and 101 articles a run — on a scale whose top band (>=80)
holds ~4% of the pool and whose 30-49 band holds ~50%. It also meant the floor could
not be tightened without starving a niche category, or loosened without flooding
`news`, so the one knob had to serve two purposes and served neither.

Now every category is filled best-first:

- **Pass 1 fills `min_slots` regardless of the floor.** This is what the
  `min_per_category` rescue did, folded in — one mechanism rather than a filter and
  its apology. Those quotas moved into `feed_slots.json`'s `min_slots` (ai-tech 5,
  homelab 3, science 3, scifi/wellness/homestead 2) and the `min_per_category` key is
  gone; a live config key nothing reads is a knob that silently does nothing.
- **Pass 2 fills to `max_slots`, floor-respecting.** Past the guarantee the floor is a
  real quality bar again.

**The floor still bounds quality; it no longer determines volume.** When `FEED_SLOTS`
is empty the old hard-floor filter is the fallback, so a missing config degrades
rather than shipping an unranked pool.

# Weights are fitted, `w_local` is not

`config/scoring_weights.json` was refitted against the 1,193 good/bad ratings by
5-fold CV on the rows carrying real Q/R/L. `news` had been `w_quality 0.65 /
w_relevance 0.15` — two thirds of the weight on the weaker dimension, and the blend
scored **below both of its own components** (composite AUC 0.544, quality 0.527,
relevance 0.609). It is now `0.15 / 0.65 / 0.20`, `general` `0.20 / 0.60 / 0.20`.

**Two things the fit asked for were deliberately not done**, and this is the part to
re-read before refitting:

- **`w_local → 0`.** The optimizer wants it in both heads because local articles are a
  small share of ratings. It encodes an editorial commitment — this is a Cariboo feed
  — not a prediction, and `apply_dimension_adjustments` routes the local keyword bonus
  through the `L` dimension, so zeroing the weight would silently disable local
  boosting entirely. Pinned at 0.20.
- **`w_quality → 0`.** Every fold picks it, and it is a range-restriction artifact:
  `q_gate` has already selected on quality by the time an article gets dimensional Q,
  so residual Q looks uninformative *conditional on surviving the gate*. Local
  articles bypass the gate, which is exactly where Q is still doing real work. The
  conservative Q=0.15/0.20 captures ~83% of the available AUC gain and keeps that.

The weights are **not** in `config/calibration_bounds.json` and should stay out: the
calibration agent tunes against pipeline histograms, and these are fitted against
ground-truth ratings.

## `q_gate` cannot ration relevance scoring (gotcha 16)

The deep-scoring queue decides which
articles ever get a real `relevance` score; anything below the slice cap keeps
`q_gate` as its score for good. `news` gets `2 × max_slots` = 50 slots against ~600
survivors, and the queue was sorted purely by `q_gate` — so ~550 news articles a
night never had relevance computed at all. Measured against the review corpus that
is the wrong signal to ration on: within news gate-only rows `q_gate` separates
kept-from-discarded at **AUC 0.42, worse than chance**, while relevance manages 0.76.

Sorting purely by interest rank is the opposite failure and is why the `q_gate` sort
was written — `news` is a broad survey category and a personalized queue drops the
day's biggest stories out of deep scoring. So the slots are **split**, not
reassigned: `NEWS_INTEREST_RESERVE_SHARE` (0.4) of the queue goes to interest rank
and the rest stays newsworthiness-first, the same shape as `THEME_RESERVE_SHARE` in
the podcast pool. `_interleave_reserved` holds the share at **every prefix length**,
because the consumer truncates the list — a reserve honoured only in the tail is a
reserve of nothing.

## The review corpus is a quota sample and its raw rates mean nothing (gotcha 15)

`review.html`
takes a fixed handful from each score band plus up to 10 scrub rejects, so the
corpus-wide good-rate describes the sampling design, not the feed. On 2026-08-25
`SHOW_BUCKETS` additionally dropped `high` and `mid`, which made every subsequent
rating a near-miss or a reject and left **no way to detect a quality regression at
the top of the feed, because the top was never shown**. The audit read 23.9% good
/ 67.5% bad on a feed measuring ~41% good once reweighted, and 563 of those 881
"bad" verdicts were on articles the scrub had correctly rejected — the pipeline
working, counted as the pipeline failing.

Every review item now carries `_stratum_weight` (pool size / number sampled from
that stratum) and `_shipped`, `SHOW_BUCKETS` covers all five strata again, and
`article_review_audit.py:stratified_estimate()` reports per-stratum rates plus a
reweighted estimate with its coverage. **Rates within a stratum are unbiased; the
corpus-wide rate is not.** Never compare across strata without reweighting, and
never quote the headline good-rate as a feed quality number.

On 2026-09-24 the sample was re-spent toward reinforcement signal. Gate rejects had
rated 91% bad (679 of 827), so the verdict was settled and their cap fell from 10 to
5. The freed slots went to a new `promising` stratum: sub-50 articles with relevance
>= 50, which rated 69% positive (111 of 162) against 45% for the sub-50 bands as a
whole. It is carved *out of* border/low/floor_fill by `review_stratum()`, so every
article still sits in exactly one stratum and the weights stay valid; it counts as
shipped in `SHIPPED_STRATA`. The same change records each pick's bucket at pick time:
the old post-hoc `high[:5]` lookup filed any pick past index 5 (after a same-source
skip) under `mid`.

On 2026-10-11 categories started rotating within each stratum
(`rotate_review_categories()`). Taking a stratum's top scores gave news 58% of the
ratings over 28 days and left homelab, homestead, climate, scifi, design and outdoors
under 20 each, which is too few to read a rate. Round r now takes every category's
r-th article, so the stratum's lead article stays first, and the gate-reject slot
rotates the same way. Quotas and pool sizes are unchanged, so the weights hold. The
pick inside a stratum was never random (it took the top scores); it is now spread
across categories instead of concentrated on one.

On 2026-10-14 the batch went from 27 to 12 because rating it had become a chore, and
was re-spent at the margin. The score bands (high … floor_fill) retired as daily strata;
the night's pool is now partitioned by outcome: `near_miss` (8: passed the gate, lost
its slot, ranked by `review_near_misses()` on the gap to the lowest composite that
shipped in its own category), `in_feed` (2: the top of what shipped, the canary the
2026-08-25 incident says must stay) and `unfiltered` (2: gate rejects, highest score
first). The retired buckets stay in `SHIPPED_STRATA` so old ratings keep counting. Two
costs: `near_miss` is the top of a much larger cut pool, so its rate describes the
margin, not everything cut, and the weighted estimate leans on it; and with two a day
the top-of-feed rate needs about a month to read.

The same report's `theme_routing` root-cause split is measuring a counterfactual:
`today` is the weekday the rating was made, not a routing decision, and
`podcast_routed` is **0** — essentially every rated article comes from a *category*
feed, so "the theme scorer already preferred your day" is not evidence of a bug in
`generate_podcast_feed()`. The theme-scorer disagreement half is still real signal.

## A place rule does not belong in the gate (2026-10-14)

Line 19 of `standing_preferences.txt` ("Local races and civic business outside the Cariboo") went in on 10-12 and was reworded around the `[LOCAL]` tag on 10-13. It did not hold. Both Cariboo "Meet the Candidates" profiles the gate judged under it were rejected (Mike Cave on 10-13 and 10-14, Sheila Boehm on 10-14), along with two Quesnel items that are not civic races (a footbridge fire, a foundation gala). Before the line, the four runs from 10-09 to 10-12 rejected no Cariboo civic story at all. Since the show began honouring gate rejects (10-13), each misfire also costs the podcast the story.

The gate returns a yes or no with no reason, and a place rule needs the model to hold "outside X" against a subject it is told to reject, which it does not do reliably. The line is gone and the rubric wording is back to the original. The same intent now lives in `filters.json` → `blocked_keywords_unless_local` ("mayoral", "council candidate", "council seat", "mayor's seat", "trustee candidate"…), which is deterministic and free: a place in the title, description or **source name** overrides it. Replayed on the 7-day pool it blocks exactly the 4 out-of-region items (three Kootenay, one Vancouver) and none of the 5 Cariboo profiles. Scraped Cariboo papers bypass `should_filter()` by construction. A story from an outlet that names no Cariboo place anywhere (a 100 Mile Free Press RSS copy: "100 mile" is not a `local_signals` entry) can still be filtered; its scraped copy survives while it is on the homepage.

Rule of thumb: a place or geography test goes in code or config, never in a standing preference. Keep the lines for subjects.

### Earlier note, same incident (2026-10-13)

Line 19 originally contradicted the built-in rubric ("KEEP Canadian politics at every level… No subject line above removes it").

Line 19 of `standing_preferences.txt` (civic races outside the Cariboo) went in on 10-12. The first night scrubbed "Meet the Candidates: Mike Cave… City of Quesnel", a Cariboo race the line's own KEEP clause names, and kept a Canal Flats mayoral profile. Two causes. The built-in rubric ended "KEEP Canadian politics at every level… No subject line above removes it", which told Haiku the opposite, and "KEEP local community news" had no tag to hang on. The rubric now keeps `[LOCAL]`-tagged community news, carves out a line that limits civic coverage to places outside the Cariboo, and the line says never to apply it to a `[LOCAL]` article or one naming a Cariboo-Chilcotin place. Canal Flats itself was not the gate's miss: the deep scorer re-filed it as `local` (see sources.md).

The same night showed that the gate's reject verdicts do not reach the podcast pool. The pool is captured before the scrub on purpose, so 24 of 57 rejected articles entered it. `standing_preferences.txt` used to say a match was dropped "from the podcast pool"; it now says it is not. A reject rule shapes the reader's feeds, not the show. To change that, store `gate_reject` on pool rows and drop them at the choke point in `generate_podcast_feed`; that reverses the pre-scrub capture and is a decision about the show, not this file.

Do not read the B.C.-wide election scrubs of 10-13 ("Eby slams U.S.-style health care", the DRIPA analysis) as this line's doing. The old rubric already rejected about 1 in 6 B.C.-wide election stories (5 distinct in 10-09 to 10-11), a same-series story was kept the same night, and 9 of 16 old rejects flipped to keep when re-asked under any changed rubric. Per-article Haiku verdicts on this subject are noisy.

## Source-level verdicts must count `interesting`, not just `good` (gotcha 17)

Filtering the
rating corpus on good/bad alone showed nine outlets with zero good ever and made
them look like free cuts. Four of them (Edge, Ideal Home, Domino, Country Life) carry
`interesting` ratings; blocking them would have removed material the reader wanted.
Only three outlets have zero positive rating of **any** kind at n>=8, where the
rule-of-three upper bound on their true positive rate is <=37.5%: Rolling Stone (24),
The New Yorker (9), Cottage Life (8). Those are in `filters.blocked_sources`. Two
more (The Atlantic n=5, Live for the Outdoors n=6) are held back as too thin.

### The whole audit, not just sources (2026-09-25)

The rule above lived in the docs, but `article_review_audit.py` only applied it in the
stratified estimate — the one table calibration never received. `band_precision`,
`threshold_sweep` and `worst_sources` counted `good` alone, and those are exactly what
the calibration agent is told to tune from. `worst_sources` still listed Edge as "0 good
/ 34 bad" as a blocking candidate.

The cost was hidden where it matters most. `interesting` articles score low on
relevance (mean R ~23 vs ~42 for good), so a floor raise loses them first: at
`min_score` 25 the sweep reported 9.8% of good lost while 15.3% of interesting went
with it. And the 40-59 band is 45% positive against 43% for 60-79 — the composite
does not separate the middle, which good-only precision hid.

The reader's definition: **`interesting` is a good candidate for every day with no
specific day fit.** So every feed-quality metric counts good+interesting
(`POSITIVE`), and the only good-only number is `theme_routing.per_day.good_pct`,
which measures whether a day's theme pulls articles that belong to it; `positive_pct`
sits beside it. `worst_sources` ranks on positive rate and flags `block_candidate`
only at n >= 8 with zero positives. Calibration now also receives
`stratified.weighted_positive_pct`, the only corpus-wide figure the quota sample
supports.

### Feed and podcast are separate verdicts (2026-09-29)

The old review card had one row of verdicts plus day chips, and tapping a day set the
rating to `good`. So "I want this on the show but not in my feed" could only be recorded
as `good`, which the trainer then fed to the relevance scorer as a feed positive. The
pipeline never nested the two: the podcast pool is captured before the feed's scrub, and
33 of the reader's `good` ratings since 2026-09-01 were on articles that were not in the
pool at all. (Since 2026-10-13 the pool is still captured
before the scrub but honours the gate's verdict at the exclusion point, so a story the gate
rejects can no longer air and `podcast_only` cannot rescue one; see podcast-pool.md.)

The card now asks both questions separately and stores one verdict:

| | podcast day(s) | no day |
|---|---|---|
| in my feed | `good` | `interesting` |
| not in my feed | `podcast_only` | `bad` |

`good`, `interesting` and `bad` mean what they always meant, so the history is
unchanged. `podcast_only` is not a feed positive and not a dislike: it counts toward day
fit, protects a source from `block_candidate` (a blocked source leaves the podcast pool
too), goes to the trainer as its own "do not boost" block, and never reaches
`standing_preferences.py`, which reads `bad` notes only. The page strips tapped reasons
whenever a card crosses the `bad` line, so a "Local civic" left on a show-only card
cannot become a reject rule when its last day is untapped. Unknown verdicts fail safe:
every consumer that has not learned `podcast_only` drops it.

Expect the feed positive rate to dip slightly from here: show-only picks that used to be
filed as `good` now count against it. That is a measurement correction, not a regression.

**The zero `podcast_only` count from 10-01 to 10-10 was the page, not the reader.** Picking
days and leaving the feed blank reads as "the show, not my feed", but the page held such a
card as unrated, saved only the finished cards, and then wiped the draft: the 10-10 batch
saved 18 of 27 cards, and the show-only picks among the other 9 left no trace. Save now asks once (OK files them as
`podcast_only`, Cancel saves nothing) and never drops a card that has days. Read day fit and
`block_candidate` for that window knowing the show-only answers are missing.

Suggested days are dashed hints, no longer pre-selected. Percentile theme scores put a
pooled article over 45 on five to seven days at once, and the seeded set survived
untouched on 12 of 117 `good` ratings; the reader was clearing it, not accepting it. The
hint is the top two days above 45 (the argmax is among the reader's picks 58% of the time,
the top two 73%).

### The episode verdict (2026-10-14)

Article ratings grade story choice. The polish never changes which stories are chosen, so a
polish-model trial could not be graded by them; only a verdict on the whole episode can grade
the writing. `review.html` has an **Episode** tab (beside Articles and Example, each with its
own save button; one token box below serves all three): the last two episode dates
(today and yesterday; **today is preselected**), **Keep / Meh / Skip**, and optional reason
chips (Stories, Writing, Wrong fact, Too long, Repetitive, Hosts). Whether "Writing" or
"Stories" is ticked is what separates a polish effect from story choice.

*2026-11-05:* the default was yesterday, on the guess that the reader rates the episode heard the
day before. In practice the reader rates the day's episode, rarely yesterday's and never older:
a verdict went out against the wrong day. The default moved to today and the day-before option
was dropped. Today's episode publishes ~08:05 UTC (just after midnight Pacific), so it exists
whenever the page is realistically opened.

- **Row shape**, saved into the same `feedback/YYYY-MM-DD.json` as the article ratings:
  `{rating: 'episode', episode_date, episode_verdict: 'keep'|'meh'|'skip', episode_reasons: [...], rated_at}`.
  The answer is in `episode_verdict`, **never in `rating`**: `skip` is already an article
  verdict. The row has **no `url`**, so the page merges it by date (`feedbackKey`); a second verdict
  the same day, or a changed mind about a date, replaces rather than collides.
- **It must not count as an article rating.** `article_review_audit.py`, `feedback_archive.py`,
  `standing_preferences.py`, `load_reviewed_urls()` and the page's own stats already skip a value
  they do not know. Two places counted every row and now filter it: `review_history_stats()` (totals,
  recent counts, `days_reviewed` and the streak) and the trainer's per-file minimum
  (`MIN_RATINGS_PER`). A new reader of these files must do the same.
- **The card renders on its own.** It is static markup rendered before `init()`, so an empty or
  failed article batch cannot hide it.
- **Dates are calendar arithmetic on the Pacific date string**, never 24-hour steps from a
  timestamp, which land on the wrong date just after midnight on the two days a year the clocks change.
  They are read when used, not when the page loaded, and dealt again (with a blank answer) when
  a page left open comes back into view on a new Pacific day: the installed app is resumed, not
  reloaded, so load-time dates kept offering the old "yesterday" and the reader graded the wrong
  episode. Every save on the page now gives up after 20 seconds with a message, instead of
  leaving the button disabled until a reload.
- The podcast's weekly review reads these rows from `main` and groups them by the episode's polish
  model and outcome (`episode.models` in its citations JSON). With about 14 episodes per arm only
  a large gap shows (6 keeps against 12 is about p=0.05; 7 against 11 is not): read anything
  smaller as no detectable difference.

### The review batch: offered once, sorted by likely verdict (2026-09-29)

The batch never accumulated (it is a fixed quota), but a missed day leaked: consecutive
batches after the 2026-09-19..21 gap shared 2-3 of 30 articles, because anything still
inside the 48 h fetch lookback was eligible again. `review_offered_ledger()` now keeps
every earlier batch's URLs out; a same-day rerun keeps its own batch. The page also keyed
its "saved" flag on the Pacific calendar date, so a batch landing at 21:00 Pacific on a
day already reviewed showed "All done" until midnight; it keys on `_batch` now.

The order comes from `fit_reader_model()`: per-field log-odds (stratum, source, category,
content type, relevance band), each shrunk toward the base rate, summed. On a time split
(fit before 2026-09-15, rank each of the 11 later days) it scored within-day AUC 0.81 and
72% positives in the top ten, against 0.75 and 63% for the old stratum-then-score order.
A logistic fit on the same fields did no better. Only the order uses it: the sample and
its stratum weights are drawn before sorting. Two costs to watch: stopping early would
bias within-stratum rates toward positives (the reader rates the whole batch, so this is
theoretical today), and seeing keepers first may anchor later verdicts. Each saved rating
records `likely`, so the model's live accuracy can be checked from the ratings alone.

## The reject rubric's scoped rules leak (2026-09-23)

The gate sees each article as `[category]` plus title, and one rubric covers every
category. The "Fluffy AI/tech" rule said *ONLY for ai-tech or homelab*, but its
wording ("raises $X million", "valued at", "goes public") matched business headlines
tagged `[news]`, and Haiku applied it there anyway: over two nights it flagged ~20
mining, commodity and tech-finance items ("Capstone sells Mexican mine", "Cameco …
Westinghouse listing", "Province invests $11M in … critical mineral processing").
"Deals/promotions" had the same risk, since a takeover is also called a deal.

The fix names the scope in both directions (the rule never applies to any other
tag) and makes "deals" retail. The reader's ratings still reject most routine
mining news (Northern Miner 10 good / 16 bad: financings, drill results, sponsored
posts, foreign takeovers bad; BC and Canadian policy, industry structure good), so
that judgment moved into `config/standing_preferences.txt` as an explicit line with
its own KEEP clause, instead of riding on a misapplied AI rule.

The same night a reader line on a foreign country's politics (PR #308) dropped "Carney Downplays Trump's
Threat", "Trump rejects AI regulation … in U.N. address" and a story on NIH
funding. Its KEEP clause now names a Canadian principal actor, a US leader's
AI-policy stance and US science agencies explicitly. The model does not generalise a
KEEP clause's examples; list the case or expect it flagged.

Verdicts are cached with the score for 48 h, the same as the lookback window, so a
rubric edit reaches every article by the second night.

**Follow-up, 2026-09-24.** The first run under that fix still dropped B.C. election
coverage: "A fourth B.C. NDP cabinet minister says she won't seek re-election", "B.C.
Greens Leader Lowan to run in Saanich North", and the night before "Key dates for the
2026 B.C. provincial election". That foreign-politics line listed elections,
and Haiku read that as elections anywhere. The line now names its one country
and excludes Canada, and the pipeline's own rubric carries a KEEP for Canadian
politics at every level, which no reader line can override. These drops also reach
the podcast pool, whose Saturday show covers the local election.

The same night showed the cache hides a rubric fix: a verdict is cached with the
score for 48 h, so a story wrongly rejected stays rejected for as long as it is
eligible. Each verdict now carries `gate_rubric`, a hash of the rubric that made it,
and a verdict from a different rubric is asked again (verdict-only; the cached score
is kept). The cost is one re-verdict pass over the cache when the rubric changes,
including when a standing-preference PR is merged: about 10 to 35 Haiku batches, a
few cents.

## News gets a world lane (2026-09-29)

The reader asked for the big international events back after the news feed went
light on them. Four things had stacked up, none of them a "bad news" filter:

- **The composite ranks on the personal profile.** News is `0.15Q + 0.65R + 0.20L`,
  and `news_interests.txt` has no line for world affairs, docks non-Cariboo stories
  10-15 for the listener hook and wire copy another 10. Deep-scored world stories
  landed at R 8-32: "What Israel Knew Before October 7" (Atlantic, Q73) composite 23,
  "The Hidden State Russia Is Building Inside Ukraine" (Q84) 33, a Guardian Gaza
  feature (Q77) 17. The news floor is 20.
- **The ratings agreed.** 39 of 44 rated world-news items were "bad" (the notes named
  two of the reader's reject subjects), which fed `feedback_examples.txt` and the 25 → 10 news slot
  cut on 2026-09-23.
- **Ten slots against ~700 candidates a night**, 160-236 of them gate-rejected.
- **The world news that did ship came in by accident.** An article outside the
  deep-scoring slice keeps `q_gate` as its score, and q_gate (55-73) outranks a
  deep-scored composite. So the top-q_gate world stories were deep-scored *down* and
  the second tier shipped, alongside gadget posts that took the same side door.

Tuning the profile would put world news back into the personal ranking the reader's
ratings keep voting down, so the fix is a separate lane. The gate, which already
reads every article against the interest-free charter, returns a third answer, `w`
(`GATE_WORLD_RUBRIC`), for a major event outside Canada: a war's major turn, a
summit or sanctions move, an election or coup, an international-body decision, a
national-scale disaster. Battle logs, military-tech features, opinion and routine
domestic politics are `w` 0. `feed_slots.news.world_slots` (4) are filled first
from flagged news articles by `q_gate`, above `gate_floor`, **on top of**
`max_slots`, so nothing the reader already gets is displaced. It costs about five
output tokens an article in the call the gate already makes, plus one re-verdict
pass when the rubric id changes.

The lane respects the reader's reject lines: a standing preference that covers an
article still drops it. (Superseded 2026-11-07: a `[show]` line no longer does; see
"Standing preferences get a scope" below.) It is in `calibration_bounds.json` → `forbidden`, because
ratings are what starved it; change `world_slots` by hand. `run_stats` records
`quality_gate.world_lane_count`, and the lane's articles are counted inside
`passed_by_category.news`, so news can read 14 against `max_slots` 10.

**Leave the q_gate side door open.** A raw `q_gate` still competes with composites
in one `news` ranking, and that is how Hackaday, Adafruit and TechRadar gadget posts
reach the feed. It looks like a bug, but the reader called those posts "a great
addition" (2026-09-29). Ask before closing it.

## What one week's audit cannot see (2026-10-05)

By October the audit had four months of ratings, and each week's
`article_review_audit_summary.json` overwrote the last, so every trend had to be
rebuilt by hand from the raw ratings. Rebuilt, they showed findings the weekly
snapshot reported and nobody acted on, and some it never reported at all:

- **Mother Jones** sat at 19 of 19 bad, a block candidate since at least 09-27,
  unblocked. Rolling Stone, The New Yorker and Cottage Life were blocked on 09-24 and
  still headed the worst-sources list (old ratings never age out), and the calibration
  notes kept recommending those blocks.
- **A logged change is not proof it landed**: the Kagi result limit was "raised"
  10 → 12 on both 09-13 and 09-20, because the workflow committed only two config files.
- **`podcast_only` was used 0 times** in the ~215 ratings after it shipped (09-29).
- **Thursday (Indigenous Lands & Innovation) won 0 argmax** in all 15 runs from 09-22
  to 10-05, while Sunday took 65-76% of the pool. Monday sat at 0 until 10-01.
  `run_stats['theme_argmax']` is the documented guard, and nothing weekly read it.
- **News was 61-78% of the ratings in every 28-day window** since late July, so
  scifi, homestead and outdoors went a season with under 20 ratings each. Their rates
  were noise, not "fine".
- **The gate threw away 13-24% of the rejects the reader wanted** in every 28-day
  window since late July: NYT Well, MacRumors, Outside Online. The gate ignores interests by design
  and runs before the interest ranking, so these never reach `news_interests.txt`.

So the audit now keeps a history and checks across weeks. All of it is stdlib, with no
API call:

- **`reports/weekly_metrics.jsonl`**, one line per ISO week (`--metrics-history`, CI
  only): rating counts for the 7 days, rates over 28 days (one week is too few to read a
  rate from), the scorecard, cost by stage, theme wins and the week's finding ids. The
  first run rebuilds the rating-derived half from the archive, marked `backfilled`.
- **Needs Attention** (`blind_spots()`): unmeasured categories, the gate's miss rate
  and its most-missed sources, unused verdicts, themes that never win, local places
  (`filters.json` → `local_signals`) with high appetite and thin pool supply (a place
  counts when the title, description, excerpt or source names it; until 2026-10-11
  only title and description were read, which showed Williams Lake at 12 pool items
  of 39), unrated places the pool carries (one it never carries is a supply gap, not a
  rating gap), unblocked block candidates, calibration changes not in config, a stale price table.
  Each carries **weeks**, the consecutive audits that reported it; at 3 it is
  escalated. Blocked sources leave `worst_sources`.
- **What each score buys** (`signal_scorecard()`): AUC of every rated score against
  the verdicts over the last 4 weeks, with the reader model refit each week on earlier
  ratings only. On 2026-10-05 (684 ratings, 421 news): on news, Q, R and L were 0.51-0.52,
  a coin flip, against 0.71 for the final score, 0.71 for that day's theme fit and 0.77
  for the reader model. `api_usage` now records each Claude call's `stage`, so the
  stage costs (`claude_by_stage` in `calibration_stats_cache.json`) sit beside the
  scores they pay for. That is the evidence a paid stage has to beat before anyone
  spends on a shadow test of an alternative, and before the deep pass is cut.
- **Did calibration changes land?** (`calibration_followthrough()`): the latest change
  per knob checked against config, with the reweighted shipped wanted rate 14 days
  either side. That is a correlation, since everything else changed too.

The weekly report renders the findings and the scorecard. Its cost table now prices
vendors from `api_usage.FLAT_COST_PER_CALL`: its own copy said Brave was free for weeks
after `api_usage` began charging $0.005 a call, and Claude now shows a figure instead
of "token-based —".

## The weekly review stops growing (2026-10-18)

By W42 the audit had picked up length without saying more. The volume trend went back
34 weeks to W09, the filler trend had 21 rows (with duplicate dates), and Week over Week
gained a row every week. The executive summary, strata, sources and routing tables all
covered every rating since 06-17, so their numbers barely moved and read the same each
week. `calibration_memory/notes.md` (43 KB) went into the calibration prompt whole,
and it was the only place the 10-10 and 10-17 runs could have got "block Rolling
Stone, Mother Jones, The New Yorker, Cottage Life". All four had been blocked since
09-24, and none of them appears in the audit summary.

How much history a question needs, given about 130-190 ratings a week across ten strata:

| Question | Runway |
|---|---|
| Read a rate | 4 weeks: about 300 ratings, ±5-6 points (`TREND_WINDOW_DAYS`) |
| Call a change in a rate | 8 weeks, 4 either side: a 10-point move at ~45% needs ~400 a side |
| Did a calibration change land | 3-4 weeks after it, as a correlation |
| Structural or seasonal shifts | 13 weeks: outdoors and homestead are seasonal here |

So:

- **The corpus tables read a rolling 90 days** (`REPORT_WINDOW_DAYS`, matching
  `feedback_retention_days`); the header still gives the all-time count. Block candidates
  are judged on that window too. A source has to keep failing to stay on the list.
- **Trend tables show 8 weeks, then one row a quarter** (`recent_and_quarters()`).
  `weekly_metrics.jsonl` keeps every week. The filler figure moved into it
  (`backfill_filler()`) because the table used to be read back out of the alignment reports.
- **Routing and retag collapse to one line** when their rate sits inside its 95% noise
  band of last week's (`section_unchanged()`). The first audit of each month prints them
  in full.
- **Closed Findings** (`closed_findings()`, section 9): a finding that stops firing is
  recorded in that week's metrics line, with its span and the calibration changes
  applied while it was open. The question it answers: did acting on a finding clear it?
- **Dated `.md` reports are pruned at 13 weeks** (`--prune-reports`; git keeps them). An
  alignment report waits until its filler figure is in the metrics history. The weekly
  HTML reports stay: gh-pages deploys `reports/weekly-report-*.html` with
  `keep_files: false`, so pruning one would take it off the site. Links from old weekly
  HTML to pruned `.md` reports on `blob/main` 404 after that.
- **`CALIBRATION_LOG.md` keeps 8 weeks of full entries**; older ones become one line
  each under "Earlier runs" (`compact_calibration_log()`). Rationale stays in
  `change_history.json`.
- **`notes.md` keeps its last 6 entries raw.** Older ones fold into "Standing lessons"
  (`compact_notes()`): one Haiku call, made only when there is something to fold. The
  lessons are rewritten each time, not appended, and the call is told which sources are
  already blocked. The calibration prompt now carries the blocked list as well, because
  the six raw entries still repeat the old recommendation.

## Haiku 5.5 (2026-10-08)

Every Haiku call moved from Haiku 4.5 to Haiku 5.5, which costs a tenth as much
($0.10 / $0.50 per million tokens for prompts up to 100K). The weekly calibration
agent moved off Sonnet 5 to it too. Nothing was trialled first: the feed is not
business-critical, and a few odd days were accepted as the cost of learning the
new model. Expect the score distributions to move, since the floors and weights were
fitted to 4.5. Read the next weekly audit before retuning anything by hand.

The savings went to Haiku doing more work, with Cohere kept for what it is good at:

- **Cohere ranks, Haiku judges.** The deep-scoring slice went from 2x to 6x each
  category's `max_slots` (`quality_gate.deep_slice_multiplier`). Cohere's interest rank
  still decides who gets in when a category has more survivors than slots.
- **Cohere recalls, Haiku rescores.** `targeted_rescore` runs on all seven days at 120
  articles each, up from Tuesday and Wednesday at 40. Cohere's joint rerank still scores
  the whole pool at ingest, and its scores still pick and order the rescore candidates.
- `THEME_SCORE_CACHE_VERSION` went to v6 so 4.5 and 5.5 rescores are not mixed.

The 2026-10-05 scorecard put Q, R and L at AUC 0.51-0.52 on news. A wider slice gives
those dimensions more articles; it does not make them better predictors. If the
scorecard has not moved after four weeks, the extra deep scoring has bought nothing
and the multiplier can come back down.

## Thinner minimums and a daily wildcard (2026-10-27)

The curator manifesto (`curated-podcast-generator/docs/MANIFESTO.md`) says short and
strong beats full and thin, but the producer chose to soften padding, not end it.
`min_slots` was halved and rounded up (ai-tech 5→3, local, homelab and science 3→2,
climate, wellness, scifi, homestead and news 2→1), so every category still ships
something but fewer below-floor articles get in.

It also asks for one deliberate surprise a day. Pass 3 of `apply_feed_slot_allocation()`
adds one article on top of the slots: the highest `q_gate` at or above
`WILDCARD_MIN_Q_GATE` (55, p90 of the scored cache) among articles the interest profile
missed: relevance under `WILDCARD_MAX_RELEVANCE` (40), or never deep-scored because
Cohere ranked it out of the slice. Gate rejects never qualify. Like the world lane, it is
left out of the near-miss line. `run_stats['quality_gate']['wildcard_count']` records it.

The wildcard gets its own review stratum (2026-10-28). It ships at the bottom of a category,
so the two `in_feed` picks (top of the feed) would almost never sample it, and the reader
could not judge the slot. `REVIEW_QUOTAS` takes 1 `wildcard` from the near-miss quota (8→7,
batch still 12); `review_pools()` keeps it out of `in_feed` so the strata stay a partition
and their weights valid. The weekly audit reports its positive rate with the other strata.

## Standing preferences get a scope; the Kagi News digest (2026-11-07)

The reader went back to Google News to catch up on the world. The 09-29 world lane had
not held, because its own text said "the lane respects the reader's reject lines", and
by November four of those lines covered most of what a world front page carries.
They rode in the gate's one reject flag (`x`),
which drops an article from every feed and the pool. On 2026-11-06, 49 of ~2,180 cached
verdicts carried the world flag against 549 rejects, and a crude title match of the
day's Kagi World and Canada clusters (24) against `feed-news.json` found 5. The
rejected ones included an Iran strike (42 outlets) and the White House chief of staff (64).
The rest, such as the Canadian jobs report and Carney on free trade, no rule blocked:
they ranked out on the interest profile and the 10 + 4 slots.

The reader's intent was "keep this off the show", which is the manifesto's answer 2 (the
feed follows curiosity, the show serves the community) and answer 7 (distant bad news
stays off the **show**). So:

- **A `[show]` tag on a standing-preference line** (`config_loader.SHOW_SCOPE_TAG`). The
  gate asks it as a separate flag, `s`, in the same call (`_GATE_SHOW_ONLY_SECTION`, about
  four more output tokens an article). `_feed_rejects()` drops an `s` match from every
  feed except `system.json` → `standing_preferences.show_only_open_categories` (`news`).
  `_show_verdict()` (either flag) is what pool and bank rows store as `gate_reject`, so the
  podcast side still reads one field meaning "not for the show". The four lines above
  were tagged with the reader's approval. Product reviews, ragebait, doomsaying, police
  blotter and the rest stay untagged: those are about what a story is, not where it
  happens. The rubric id changed, so the first night re-asks every cached verdict once
  (about 35 Haiku batches, a few cents).
- **Gate rejects are no longer podcast candidates** (`_pool_eligible`). The choke point
  dropped them anyway, so their seven theme scores were waste and they took places under
  `podcast_candidate_max_per_run`.
- **Kagi News went from 11 categories to 27, 12 stories each.** Kite publishes about 12
  clusters per category in its daily batch. The additions are regions (USA, Europe, Asia,
  Middle East, Africa, Central and South America), Economy and Diplomacy into news, plus
  Energy and Nuclear Power (climate), Space (science), Medicine (wellness), Privacy (ai-tech),
  Smart Home, 3D Printing and Linux & OSS (homelab). Defense and the sports categories are
  left out on purpose. Each category is one free GET. Measured on the 2026-11-07 batch:
  238 clusters, 39 of them one event filed under two categories with different headlines
  (World and USA both carried the chief-of-staff story). Title dedup cannot see those, but the
  pairs share outlet URLs (32 and 49 shared; unrelated clusters 0), so
  `_collapse_kite_events()` keeps the most widely covered telling (`_same_kite_event`).
  That leaves about 200 clusters, roughly 100 more than before, at about +5 gate batches a night.
- **The digest** (`build_kite_digest`, `kagi_news.digest`). This is one item at the top of
  `feed-news.json` listing up to 15 news-mapped clusters with ≥ 3 outlets that reached no
  feed: not published (link or story), not already shown, not gate junk. They are ordered by
  outlet count, and the summaries are Kite's own. It costs nothing to build and replaces itself
  nightly (`_is_digest_item`, never retained). It passes through the hot and editorial refreshes
  verbatim (`generate_json_feed(passthrough_items=)`).
  **2026-11-11:** the item's `url` was `news.kagi.com`, so in a reader that shows a text
  snippet the per-story links were unreachable and a tap opened Kagi's World page. The item
  now links `also-in-the-news.html` (`write_digest_page()`), the same content as a page on
  gh-pages. The `id` keeps `DIGEST_ID_PREFIX`. The page is gitignored like the feeds.
  **2026-11-28:** the page and the single item are gone; the stories are feed items (see
  "Also in the news goes back into the feed" below).
- **Headline coverage** (`kite_coverage`, `run_stats.kite_coverage`, counts only). Every
  cluster gets one outcome: `published`, `already_shown`, `dedup`, `gate_reject`,
  `show_only` or `ranked_out`. Clusters with ≥ `headline_min_sources` (15) outlets are headlines.
  The weekly audit reads the week's headline miss rate (`headline_coverage`, recorded in
  `weekly_metrics.jsonl` as `headline_miss_pct_7d`) and raises `headline-misses` at ≥ 50% of
  ≥ 20 headlines. A digest listing still counts as a miss: the question is whether the feeds'
  own selection carries the day's big stories. The nightly log lists the missed headlines by title.

**Not done yet, on the roadmap (TODO.md):** a headlines lane ranked by outlet count
instead of the interest profile, once the miss rate says how big the gap is. The
proposer (`standing_preferences.py`) still writes untagged lines; teaching it to
propose `[show]` when the notes say "not for the show" is the next step, along with
rating world stories `interesting` (feed only) rather than `bad`.

## The weekly review concludes, and hands its findings to the roadmap fixer (2026-11-15)

By W46 the State of the Feed listed six findings, four of them "6 weeks running", under three
paragraphs that recited the week's counts. Nobody owned them: the calibration agent can only
turn whitelisted knobs, and the podcast's roadmap fixer and weekly triage read the episode
ledger, never this report. Meanwhile PRs merged daily against episode symptoms and the audit's
own headline slid: the shipped feed went from 45.4% wanted (W42) to 38.1% (W46), and the gate's
miss rate from 11.8% to 32.7% while `gate-misses` sat open. The reader's word was "cycling".

- **Each finding carries a decision** (`FINDING_PLAYBOOK`, keyed by id prefix): `owner`
  (`fixer`: a defect a session can root-cause and PR; `reader`: a call or rating effort only
  the reader can make), one `action`, and `done_when`. Where a finding has a weekly metric, the
  report shows it at the audit that opened the finding and now (`assign_actions`).
- **The report opens with a verdict** (`week_verdict`): the reweighted wanted share against
  the same 28-day rate four weeks earlier (non-overlapping windows, 2 points of margin), and
  `cycling` when findings are 3+ weeks open and that rate is flat or worse.
- **The handoff is data, not a prompt.** `generate_weekly_report.py` writes `_verdict` and
  `_actions` beside `_changes` in `weekly-state-article.json` (plain text, capped, stripped
  from the feed item). The roadmap fixer's prompt takes `owner: "fixer"` rows as candidates
  under its own drop rules and reports `reader` rows without building. No model is involved
  and nothing is spent.


## The review rotation serves the thinnest categories first (2026-11-17)

The audit's `unmeasured-categories` row (owner fixer, open 6 weeks) read "Under 20 ratings
in 28 days: homelab (10), homestead (3), scifi (9), outdoors (2), miscellany (0)", five weeks
after `rotate_review_categories()` shipped to fix exactly that. The feedback files agree:
in the 28 days to 2026-11-14, news had 76 ratings and outdoors 2. The rotation took every
category's r-th article in round r, but ordered the categories by their best article.
The near-miss stratum has 7 slots and 12 categories, so round 0 never reached past the
seventh, and the same ones led every night: the closest misses come from the big,
high-scoring categories.

After the stratum's lead (kept, so the in-feed canary is still the top of the feed), the
categories under `REVIEW_COVERAGE_MIN` (20, the audit's floor) in the trailing
`REVIEW_COVERAGE_DAYS` (28) now come next, fewest ratings first; measured categories keep
the order of their best article. The counts come from the live feedback files
(`recent_ratings_by_category`, the audit's `original_category`, else `category`). Quotas
and pool sizes are unchanged, so the stratum weights hold. Once every category clears 20,
the order is the old one. Not fixed here: Miscellany. A review item records
`article.category`, not `reader_category()`, so a Dezeen rating counts under design and
Miscellany reads 0 whatever the rotation does.

**2026-11-22, the Miscellany half.** The W47 audit still listed `unmeasured-categories`
after the rotation, with `miscellany (0)` among them. The other four were moving (homelab
10 to 11, homestead 3 to 6, scifi 9 to 12, outdoors 2 to 5 in the 28-day window; about one
rating a day each since 11-18) and need the window to fill. Miscellany could never move:
its stories are rated under their scoring category. The coverage check now skips
`source_routed` categories, so the finding can close once the four reach 20. Measuring
Miscellany as a feed would need the review row to record `reader_category()`; that waits
until someone wants its rate.

**2026-11-23, starved-places counts 100 Mile House's own paper.** The W47 row said
"100 mile house: 69.6% wanted, 2 in the pool (0.1%)". The pool held 11 stories from the 100
Mile Free Press; `_place_text` reads the source, but "100 Mile Free Press" doesn't contain
"100 mile house", and its stories say "100 Mile" or "South Cariboo". `PLACE_ALIASES` lets
the place also match "100 mile", on both sides (ratings and pool): 47 rated at 74.5% wanted,
11 in the pool (0.7%). The row stays open on real numbers, under the 1% bar; what's left
is the gate (the 100 Mile Free Press is 6 of the `gate-misses` wanted rejects), which is
the reader's call, not the fixer's.

## The Proposals tab (2026-11-18)

The roadmap fixer (the podcast repo's daily scheduled Claude task) ends every run with the
producer's episode notes diagnosed and numbered for approval, plus the unmerged work on both repos.
Approvals came back as chat replies ("1,2&3", "build 1-5"), so anything not answered that morning
scrolled away: on Nov 18 four proposals from Nov 12 to 16 were still waiting. The producer asked for
them on the review page, with a way to comment.

**Design.** Two files on main, one writer each:

- `proposals/queue.json`, written by the fixer through the Contents API at the end of each run
  (`[skip ci]`). `{"generated_at", "items": [...], "done": [...]}`. An item is
  `{"id", "kind": "proposal"|"pr"|"branch", "repo", "title", "detail", "fix", "url", "links":
  [{"label", "url"}], "since": "YYYY-MM-DD", "draft", "ci": "green"|"red"|"pending"|"none",
  "merge": "clean"|"conflict", "response", "acted": {"decided_at", "outcome"}}`. Ids are
  `note:<date>:<slug>`, `pr:<repo>#<n>`, `branch:<repo>:<name>`. Plain text only; links https.
  `done` holds the past 7 days' finished items `{"title", "outcome", "at", "url"}`.
- `proposals/decisions.json`, written only by the page with the token it already uses (fine-grained,
  this repo only, Contents). `{"updated_at", "decisions": [{"id", "kind", "title", "verdict":
  "approve"|"decline"|null, "comment", "decided_at"}]}`. Rows are appended; the latest row per id is
  the producer's whole answer (a comment alone carries the pending call, a withdrawn call saves as
  null). Rows older than 90 days drop off on the next save. Edits from a session are denied in
  settings, like `feedback/`.

The fixer acts on every item whose latest row is newer than its `acted.decided_at`: approve builds a
proposal, merges a PR on green (a draft is marked ready first) or opens a PR for a branch and merges
it on green; decline drops a proposal, closes a PR or deletes a branch; a comment is answered in
`response` and folded into the work. It then copies the row's `decided_at` into `acted`.

**Why the page does not merge.** It could, with a wider token (the podcast repo, pull requests
write). That would put a second merge path beside the fixer's, without its checks (green `pytest` on
the current head, `mergeable_state` clean, `expectedHeadSha`), on a public page. The cost of keeping
one path is latency: a call made after the morning run waits for the next one. Approving in the
fixer's chat thread still works for anything urgent.

## The wildcard skips the reader's misses (2026-11-19)

Of the 18 wildcards the reader rated in November, 1 was wanted in the feed, 5 for the show
only and 12 were bad: 4 noted one foreign-politics subject (NYT Top Stories, NYT Business, Science-Based
Medicine, NYT Well) and 3 "Bad news" (Kühne's death, Mexico's femicide squad, Deutsche Bank and
Russian oligarchs). Offered retiring the slot, the reader kept it: keep the wildcard, but screen
out bad news and the outlets behind those notes.

`_wildcard_screened` passes over three kinds of story and the next-best candidate takes the slot:

- **Anything the gate flagged under a reader line, `[show]` included.** The slot only checked
  `_feed_rejects`, which lets a `[show]` flag through in news; the reader's show lines already
  cover most of those misses. The same day added one more line, which the slot now honours.
- **`wildcard_excluded_sources`:** outlets with a note naming that subject on at least 20% of their
  rated stories (n >= 7) across the live ratings: Mother Jones 50%, NYT Top Stories 46%, KFF
  Health News 43%, STAT News 33%, The Atlantic 29%, The Atlantic Culture 23%, NYT Business 21%.
  WIRED (14%) and NYT Well (9%) stay eligible.
- **`wildcard_bad_news_terms`:** a whole word or phrase in the title about a death or an atrocity
  (died, killed, murder, femicide, genocide...). The podcast's own bad-news list is violent-death
  phrases; this adds the deaths and atrocities the wildcard ratings named.

Replayed on the 18 November wildcards (titles and outlets only; gate flags were not stored), the
outlet and title screens skip 6 of the 12 bad ones and none of the 6 the reader liked. The
reader-line check is what catches the other two, through the new line.

## Few ratings is not a finding (2026-11-19)

`unmeasured-places` (owner reader) asked the reader to rate stories from any local place with
under 5 ratings that had reached the pool; Lac La Hache held it open for four weeks. The
reader: "a lack of ratings is not a message or signal." The finding is retired. The places
table in the full report still shows the counts, and `starved-places` (supply: wanted but barely
in the pool) is unchanged.

## Digest clicks are evidence, not ratings (2026-11-20)

The audit's `headline-misses` row said 317 of 384 missed headlines were ranked out by the
interest profile. Nothing showed whether those were stories the reader wanted: the digest
listed them with direct links, and nothing recorded what was opened. The producer approved
recording it (Proposals tab, `note:2026-11-19:digest-clicks`).

- **A separate Worker**, `cloudflare/clicks/` in the podcast repo, not the scheduler: the
  scheduler is cron-only with no public URL so nothing public can touch the crons that start
  the show. It stores the story URL, the Kite category, the digest date and the time, nothing
  about the device, for 60 days.
- **Signed links** (`_digest_href`, `_click_signature`): HMAC-SHA256 with `CLICKS_KEY` over
  URL, category and date. The Worker follows only a link it can verify, so it is never an open
  redirect. A test pins the signature against a vector from the Worker's own `sign()`: a change
  on either side turns every digest link into a 400. An `http` or over-long URL stays plain.
- **Off until configured.** `system.json` → `clicks.base_url` and the `CLICKS_KEY` secret
  must both be set; either one missing leaves plain links and reads nothing.
- **The nightly copies the clicks** (`fetch_digest_clicks`) into `feedback/clicks/<YYYY-MM>.json`
  from the newest click already saved, so a missed night is caught up the next. It never fails
  the run. The ratings readers glob only `feedback/????-??-??.json`, so the clicks are never
  counted as ratings.
- **The audit reports click-through** (`digest_clicks`) by Kite category and outlet over 7
  days, against what the digest listed (`run_stats.kite_coverage.digest_by_label` /
  `digest_by_host`). It shows nothing until a click is recorded: no clicks is not a signal.
- A prefetch (`Sec-Purpose: prefetch`) or `HEAD` is not counted, but a reader app that fetches
  links with a plain `GET` would be. Check the first weeks of rows against what was really opened.

**Not done yet:** the reader model taking a click as a weak positive. A click row has the
outlet's host and Kite's category, while `fit_reader_model` keys on feed source names,
selection bucket and relevance band, none of which a digest story has. The mapping wants
real rows to check against; revisit after about four weeks of clicks.

## Feed clicks, phase 1 of a click signal (2026-11-24)

The producer wants clicks as a training signal, not only a digest report. The digest's click rows
carry an outlet host and a Kite category, which `fit_reader_model` cannot use (it keys on source,
category, content type and relevance band). A feed article has every one of those fields when the
feed is written, so the feeds are instrumented instead, and the click is joined back to the article.

- **Which feeds:** `system.json` → `clicks.feeds` (`news`, `local`, `ai-tech`, the ones the reader
  opens most). Same Worker, same signed `/go` link (`apply_click_tracking`, which reuses
  `_digest_href`), category `feed:<feed>`, date the run's UTC day. The Worker needed no change: it
  takes any category up to 80 characters and an ISO date. The audit's `digest_clicks` skips `feed:`
  rows (`FEED_CLICK_PREFIX`, pinned to the curator's constant by a test), so they never touch the
  digest's click-through.
- **`url` is wrapped, `external_url` keeps the publisher URL** (unless Apple News already put it
  there). `id` and the RSS `<guid>` stay the publisher URL, and `item_source_link()` still returns
  it, so retained items are rebuilt from the publisher link and re-wrapped, never stacked. The cost
  is that a copied or shared link is a workers.dev link.
- **Every writer wraps, only the nightly records.** `refresh-hot` and `refresh-editorial` rebuild
  retained items through `generate_json_feed()`, so both workflows carry `CLICKS_KEY`; without it a
  refresh would turn the day's links back to plain. Only the nightly passes the exposure ledger.
- **Podcast feeds are never wrapped.** The show reads their links (`PODCAST_FEED_CONTRACT`); a test
  checks `generate_podcast_feed` never calls the wrapper.
- **The exposure ledger** (`feedback/clicks/exposure.json`, committed by the nightly with the clicks)
  maps each article offered to what a click model keys on: source, feed, content type, relevance band,
  best position, first and last day, days offered. A click without what was *not* clicked trains
  nothing, and position bias (top-of-feed items get opened regardless of quality) needs `best_pos`.
  Entries leave 28 days after the article last sat in a feed. Corrupt or absent loads as empty.
- **The join runs after the feeds are written** (`fetch_digest_clicks(exposure=…)`), so a click on an
  article a refresh spliced in since the last nightly still finds its entry. A click the ledger no
  longer has is kept, unjoined.
- **Evidence, not ratings.** Nothing here reads a click into a score, the gate, the reader model or
  calibration. Phase 2 is a separate click model, P(click | shown), fitted with the reader model's
  shrunk log-odds method; a click means the headline pulled the reader in, a rating means the
  article was worth it, so the two stay apart. Phase 3 blends it into `fit_reader_model` as one weak
  term for the review batch's order. Revisit after about four weeks of rows.

**Limits:** one reader gives a few dozen clicks a week, so only coarse fields will be learnable. An
unclicked item is a weak negative at best. A reader app that fetches links with a plain `GET` would be
counted (the Worker skips `HEAD` and `Sec-Purpose: prefetch` only): check the first rows against what
was really opened.

## Category keywords match whole words (2026-11-26)

`categorize_article()`, the prescore gate (`_apply_prescore_filter` and Kagi enrichment's
title check) and `feed_discovery`'s candidate gate all tested the `category_rules.json`
keywords as substrings, after the theme keywords had already moved to whole words. Found while
fixing the same bug in `blocked_keywords` ("mma" in "summary"). Measured on 2,475 articles
(published feeds plus `feedback/`): 92 changed category and 76 stopped passing the gate. The
gate admissions were coincidences: "cern" in concern (29), "aging" in managing, imaging,
damaging and foraging (16), "llm" in hallmark and installment, "canning" in scanning, "4-h"
in 24-hour. The category moves were mostly those same articles leaving `wellness` and `science`,
plus "AI safety concerns" stories going from science to ai-tech. Stems whose inflections were
real hits gained a `*`: health (healthy), nutrition, sleep, diet, stress, geriatric, canoe,
snowshoe, AI agent (agentic). `keyword_pattern` moved to `config_loader` so `feed_discovery`
can share it. The two scoring prompts print the keywords with the `*` stripped, so their
cached prefix is unchanged.

## Also in the news goes back into the feed; every category feed is click-tracked (2026-11-28)

The reader's call: a separate page for the stories they may have missed was one tap too many,
and they scan the news feed anyway. Two changes:

- **The digest's picks are news-feed items** (`select_also_in_the_news`, same selection as
  `build_kite_digest`: news-mapped, ≥ `min_sources` outlets, not shipped or shown, no gate junk,
  one telling per event, up to `max_items`). Each is an ordinary item sorted by date, tagged
  `also-in-the-news`, carrying `_also_in_news` and `_kite_label`, and opening with
  "📰 Also in the news · N outlets · label · summary by Kagi News (CC BY-NC)"
  (`_also_in_news_credit`, added only when the text lacks it, so a retained item never stacks it).
  A tap opens the story. `write_digest_page()`, `DIGEST_PAGE` and the workflow's copy step are gone;
  `DIGEST_ID_PREFIX` stays so a leftover digest is dropped by the next writer.
- **They are retained and marked shown**, like any item, so a story is not added twice
  (`in_feed` check against retained ones too). **They never count as `published`** in
  `kite_coverage`: the headline miss rate asks whether the feeds' own selection carried the story.
- **Their clicks are `feed:news` rows**, and the exposure entry gets `lane: also_in_news` plus the
  Kite label, so the audit's digest click-through (`_also_in_news_click`) still files them by Kite
  category against `digest_by_label` / `digest_by_host`. The lane string is pinned across the two
  files by a test.
- **`clicks.feeds` widens from news, local and ai-tech to all twelve category feeds.** The phase-1
  limit was that one reader gives a few dozen clicks a week; the other nine feeds add rows at no
  cost (no API call, one KV write a click on the Worker). Podcast feeds stay unwrapped. A test pins
  the list to `CATEGORIES`, so a new category feed is tracked or the test says why not.

## The review batch's in_feed stratum takes three (2026-12-01, the producer's option A)

The Saturday audit of 2026-11-28 still listed `unmeasured-categories`: homelab 13, homestead 11,
scifi 15 and outdoors 9 ratings in 28 days, under `REVIEW_COVERAGE_MIN` (20). The rotation
(`rotate_review_categories`) already offered them first after each stratum's lead; the slots
weren't there. Small feeds ship nearly everything that passes, so they had almost no near misses
(2 of 63 near-miss slots over the nine batches 11-21..11-29), and reached the batch only through
in_feed's second slot (one category a day, the thinnest) and the two unfiltered slots: about 2.5
slots a day for four categories that need about 2.9. Homelab, the third-thinnest, got 2 ratings in
the last week. The audit playbook's "fix the rotation, not the quota" could not be met, so the
producer chose among three options on the Proposals tab: (a) in_feed 3 and near_miss 6, (b) a
coverage bar of 15, (c) leave it. They chose (a). The batch stays 12, the strata stay a partition
and each item's stratum weight still reweights the sample; in_feed's lead (the canary) is unchanged.


## The rotation aims above the audit's floor (2026-12-19)

The Saturday audits of 12-13 and 12-19 both listed `unmeasured-categories` with the same
counts: homelab 19, homestead 19, scifi 19 and outdoors 18 ratings in 28 days (the audit's
own loader over curator-data agrees; W48 had read 13, 11, 15 and 9). Option A (above) had
done its job: the four climbed until 12-10, then stopped. `REVIEW_COVERAGE_MIN` was the
audit's floor itself, 20, so a category lost its place in the rotation the night it
reached 20. Rebuilt from the feedback files, the rotation saw the four at 19-22 every
night from 12-10 and at 20 or more on 12-14..12-17, when they got 1-3 of the 12 slots a
day; the audit's window, which ends on the Saturday and counts by rating time, then read
them a rating or two lower. The rotation aimed at the pass mark and hovered on it.
`REVIEW_COVERAGE_MIN` is now 25, so the thin categories keep their place until they are
clear of the audit's 20, and a test keeps it above `COVERAGE_MIN_RATINGS`. Quotas, pool
sizes and stratum weights are unchanged. With six categories under 25 (climate and design
are at 20-22), they share the slots after each lead, fewest first, and news (50 ratings)
gives up the most. Their slot supply is still capped by what each stratum holds: small
feeds have almost no near misses, so if the four settle under 20 again the next lever is a
quota, which is the producer's call. The rotation's count also took skipped and exemplar rows, which the audit
leaves out (CodeRabbit on #441): 7 in those 28 days read homelab, scifi, outdoors and climate one
or two higher than the audit. It now counts the audit's verdicts only
(`REVIEW_COVERAGE_VERDICTS`, kept equal to `RATED` by a test).

## Reader data moved to a private repo (2026-12-03)

The repos were opened as a public showcase. Ratings, everything derived from them that reveals taste (the trainer's examples and log, the audit and its metrics, click history) and the reader's own config (`news_interests.txt`, `standing_preferences.txt`) moved to the private `zirnhelt/curator-data`, mirroring their old paths so the code change is one helper, `config_loader.private_path()`. Encrypting in place was rejected: crypto in every reader and in the browser, and a lost key loses the ratings. The public repo ships generic examples under `config/examples/`; `feedback_examples.txt` never falls back to its example, because it is pasted into the scoring prompt. Tests that named the reader's own preference lines moved verbatim to `curator-data/tests/` and run nightly; the public suite checks the same properties on the examples. Design: `docs/superpowers/specs/2026-12-03-private-reader-data-design.md`.

## Reader-app signals (2026-12-16)

The producer reads the local and category feeds in a self-hosted reader
(`cariboo-signals-reader`, on the home network behind Tailscale). It records three events per
article: `seen` (scrolled past), `snippet` (opened the headline) and `click_through` (went to the
original). `seen` is the first denominator the audit has had: ratings say what the reader judged,
clicks what was opened, and only `seen` says what was shown and left.

- **Transport.** GitHub Actions can't reach the reader, so it pushes: nightly, through the contents
  API, to `curator-data/feedback/reader/YYYY-MM-DD.jsonl` with a token limited to that repo. Google
  Drive was considered as the store and rejected: the audit would need a Google credential and a
  client library in Actions, and the fixer and triage can't read Drive. A Monday scheduled task
  copies a plain-text summary to Drive for the producer instead.
- **Join.** The feed item id is the article link, the reader stores it as `article_id`, and ratings
  dedupe by the same URL, so events and ratings join on `article_id == url`.
- **One file per day.** The contents API returns no content for a file over 1 MB, and a write
  after that read would replace the file; a month of `seen` events passes 1 MB, a day doesn't.
  The reader also refuses to write when a read comes back without content.
- **Local pins stay out of the ranking checks.** Scraped local stories carry
  `limits.local_priority_score` (100), so the bands, the extremes, the ignored-source question
  and the inversion use the other feeds only (`READER_UNRANKED_FEEDS`); the local feed keeps its
  own row in the feed table. Otherwise the audit would ask whether to demote a local paper.
- **Counting.** A story cluster counts once; its score and source come from the version opened.
  The feed clicks the Worker records (`feed:` categories, above) stay out of this section, so the
  two are never added together.
- **The week ends on Friday (2026-12-29).** The audit runs Saturday around 18:00 UTC, before
  that day's reading arrives. Ending on the run day dropped Saturday from every weekly count (the
  26 December audit said 1,078 shown; the full week was 1,224). Both windows now end on the last
  finished Friday, UTC days (`reader_week_end`), and `week_end` records it. Each feed row carries
  its 7-day numbers (`*_7d`) beside the 28-day ones.
- **Findings.** `reader-score-inversion` (owner `fixer`, metric `reader_band_gap_28d`, the 60-79
  open rate minus the 80-100 one, lower is better) needs 30 stories shown in each of the
  80-100 and 60-79 bands and the top band opened less, three audits running: the score is ranking
  against what gets read. `reader-ignored-source:<source>` (owner `reader`) asks whether to demote
  a source with 10+ stories scored 75+ in 28 days and an open rate under 10%. The thresholds are
  first guesses in module constants, not tunables.
- **Outlet names stay private** (producer, 2026-12-16). An ignored-source finding names an
  outlet the reader skips, and `_actions`, `_verdict` and the article are public.
  `generate_weekly_report.redact_reader_sources()` runs where the audit summary is loaded, so
  every public surface gets one unnamed `reader-ignored-source` row (open and closed alike) and no
  `reader_engagement` block. The named rows stay in the private report and summary.
- **Reader events stay in curator-data** (producer, 2026-12-17). The reader box's token can
  write all of curator-data, tests included, not only `feedback/reader/`. A separate events repo
  with its own token would close that; the producer kept one repo, since the box sits behind
  Tailscale on the home network. Revisit if the reader is ever exposed beyond it.
- **What it never does.** Change weights, the trainer, the reader's interests or the gate. A
  change there stays a proposal (evolution policy, hard stop 2). Reader ratings, when the app gets
  them, go into `feedback/<date>.json` in `review.html`'s schema with `source: "reader"` and `url`
  set to the article id, so every existing consumer reads them unchanged.

Design: [docs/superpowers/specs/2026-12-15-reader-signals-design.md](../superpowers/specs/2026-12-15-reader-signals-design.md).

## A forum wishlist or support story is opinion, not news (2026-12-30, the producer's call)

On 2026-12-30 the reader marked a 3D-printer forum thread as opinion. It was one buyer's account of a wrong order and the support that followed, and it shipped in homelab at score 27. Only the podcast pool excludes opinion (`podcast_content_exclusion`). The category feeds' content filter drops fluff, sponsored and non-local recaps, and most forum threads carry no content type at all, because they aren't deep-scored. So a filter on the tag would have caught 1 of the 2 threads marked this way in two months.

The ten threads rated from that forum's feed split cleanly by kind:
- **Wanted:** how-tos and troubleshooting, and two detailed reports of a new printer failing, one of them complaining about support too.
- **Not wanted:** two wishlists or feature requests, the order-and-support story, a promotional listicle, and one too-niche annoyance.

The producer chose a charter line over a filter or a source block. The 0-19 band now names a forum post that is one user's wishlist, feature request, or order, delivery or support experience as opinion. A post that documents how a product fails, or how to fix or use something, is judged as technical content, so the wanted kinds keep their score.

The cost is about 75 more input tokens per quality-gate batch, well under a cent a night. `charter_fingerprint` hashes only each day's theme prompt, so the edit re-asks no cached scores. Cached `q_gate` values stay as they are; the line applies to new articles.
