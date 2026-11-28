# Article Review Audit

_Generated: 2026-11-28 21:14 UTC — ratings window 2026-08-31 → 2026-11-27 (rolling 90 days; 2704 rated all time)_

## Executive Summary

| Metric | Value |
|---|---|
| Articles rated (unique URLs) | 1503 |
| Rated **bad** — reached you (pipeline failed) | 450 |
| Rated **bad** — correctly rejected (pipeline worked) | 310 |
| Rated **good** | 316 (21.0%) |
| Rated **interesting** (wanted, no specific day) | 291 |
| Rated **podcast only** (for the show, not your feed) | 135 |
| Rated good or interesting (raw, quota-biased) | 40.4% |
| Reweighted good-or-interesting rate of the **shipped** feed | 41.2% (from 97.0% of shipped ratings) |
| Scrub false-negative rate (wanted articles thrown away) | 15.2% of 381 rejects |
| Theme-day corrections (`better_theme`) | 379 (25.2% of day-routed ratings) |
| …where the theme scorer already preferred your day | 213 |
| …where the theme scorer disagreed with you | 166 |
| …of those, actually routed by podcast selection | 0 |
| Category retags | 75 (5.0% of categorized ratings) |

## Needs Attention

_Checks one week of numbers cannot make on its own. **Weeks** counts the weekly audits in a row that reported it; at 3+ it has been seen and not acted on._

**Verdict: worse, cycling.** The shipped feed is 38.2% wanted, down 4.2 points from 42.4% 4 weeks ago. 4 finding(s) have been open 3+ weeks, and gate-misses got worse while open: reported every week, none closed.

_**Owner** `fixer` is a defect a session can root-cause and PR; `reader` is yours to decide or rate. **Moved** is the finding's own metric since the audit that opened it._

| Finding | Detail | Weeks | Owner | Next action | Done when | Moved |
|---|---|---|---|---|---|---|
| ⚠️ The gate threw away 36.5% of the rejects you wanted | 19 of 52 rated rejects in 28 days. Most often, all time: NYT Well (14), MacRumors (9), Outside Online (8), 100 Mile Free Press (7), Fast Company (6), The Northern Miner (5). | 8 | fixer | Read the wanted rejects from the named sources in feedback/, find what in quality_charter.txt or the gate prompt rejects them, and fix that one cause. | wanted share of rated rejects under 10% | 11.8 → 36.5 (worse) |
| ⚠️ 4 categories are unmeasured | Under 20 ratings in 28 days: homelab (13), homestead (11), scifi (15), outdoors (9). Their rates are noise, not "fine"; news took 20.5% of the ratings. | 8 | fixer | Find why rotate_review_categories() leaves these categories short: a 12-a-day batch can give every category the floor. Fix the rotation, not the quota. | every category has 20+ ratings in 28 days | — |
| ⚠️ Places you want that the pool barely carries | 100 mile house: 75.5% wanted, 10 in the pool (0.7%). Baseline 42.5% wanted. | 8 | fixer | Trace the place's own outlets through a run (feed failing, filtered, or unanchored) and fix what keeps them out of the pool; add a source only if none exists. | the place is in 1%+ of the pool | — |
| ⚠️ The feeds missed 84.7% of the week's headlines | 332 of 392 widely covered Kagi News stories in 7 runs reached no feed (dedup 30, gate_reject 41, show_only 1, ranked_out 260). gate_reject is the gate's junk flag, show_only a [show] line outside news, ranked_out the slots or the score. | 3 | reader | Decide whether to build the headlines lane (TODO.md, roadmap B): ranked_out misses are the interest ranking working as designed, not a defect. | under 50% of widely covered stories missed | 85.8 → 84.7 (flat) |

### Sampling strata

The review feed is a **quota** sample: a fixed handful from each score band plus up to 10 scrub rejects. Rates within a stratum are unbiased; the corpus-wide rate is not, because half the ratings come from the reject pile. Reweight before comparing anything across strata.

| Stratum | n | good | interesting | podcast only | bad | % good | % good+int |
|---|---|---|---|---|---|---|---|
| unfiltered | 381 | 17 | 41 | 13 | 310 | 4.5 | 15.2 |
| near_miss | 300 | 40 | 78 | 82 | 100 | 13.3 | 39.3 |
| mid | 279 | 87 | 52 | 2 | 138 | 31.2 | 49.8 |
| promising | 153 | 53 | 52 | 6 | 42 | 34.6 | 68.6 |
| border | 131 | 29 | 26 | 0 | 76 | 22.1 | 42.0 |
| in_feed | 82 | 37 | 9 | 27 | 9 | 45.1 | 56.1 |
| high | 73 | 48 | 17 | 0 | 7 | 65.8 | 89.0 |
| low | 40 | 3 | 5 | 0 | 32 | 7.5 | 20.0 |
| floor_fill | 36 | 2 | 7 | 0 | 27 | 5.6 | 25.0 |
| wildcard | 28 | 0 | 4 | 5 | 19 | 0.0 | 14.3 |

## 1. Scoring Precision vs. Your Verdicts

### Pipeline score by verdict

| Verdict | n | Mean score | Median | Mean quality (Q) | Mean relevance (R) |
|---|---|---|---|---|---|
| good | 316 | 62.2 | 65.0 | 45.3 | 47.3 |
| interesting | 291 | 49.3 | 47 | 37.0 | 34.3 |
| podcast_only | 135 | 50.7 | 47 | 56.6 | 50.0 |
| bad | 760 | 41.2 | 41.5 | 20.5 | 16.3 |

### Precision by score band

| Score band | n | good | interesting | bad | % good | % good+int | % bad |
|---|---|---|---|---|---|---|---|
| 80-100 | 115 | 69 | 22 | 12 | 60.0 | 79.1 | 10.4 |
| 60-79 | 330 | 102 | 58 | 142 | 30.9 | 48.5 | 43.0 |
| 40-59 | 562 | 117 | 135 | 250 | 20.8 | 44.8 | 44.5 |
| 20-39 | 356 | 24 | 60 | 237 | 6.7 | 23.6 | 66.6 |
| 0-19 | 140 | 4 | 16 | 119 | 2.9 | 14.3 | 85.0 |

### Threshold sweep — what a higher quality floor would have done

Current `min_claude_score` floor: **25** (manually lowered 20 → 13 on 2026-06-24).

`interesting` articles score low on relevance, so a higher floor costs them first. Weigh **% of bad cut** against **% of good+int lost**.

| Floor | Bad cut | % of bad | Good lost | % of good | Interesting lost | % of int | % of good+int |
|---|---|---|---|---|---|---|---|
| 13 | 1 | 0.1 | 0 | 0.0 | 0 | 0.0 | 0.0 |
| 15 | 29 | 3.8 | 1 | 0.3 | 1 | 0.3 | 0.3 |
| 20 | 119 | 15.7 | 4 | 1.3 | 16 | 5.5 | 3.3 |
| 25 | 172 | 22.6 | 9 | 2.8 | 23 | 7.9 | 5.3 |
| 30 | 264 | 34.7 | 15 | 4.7 | 35 | 12.0 | 8.2 |
| 35 | 317 | 41.7 | 20 | 6.3 | 55 | 18.9 | 12.4 |
| 40 | 356 | 46.8 | 28 | 8.9 | 76 | 26.1 | 17.1 |
| 45 | 418 | 55.0 | 45 | 14.2 | 108 | 37.1 | 25.2 |
| 50 | 563 | 74.1 | 125 | 39.6 | 197 | 67.7 | 53.0 |
| 60 | 606 | 79.7 | 145 | 45.9 | 211 | 72.5 | 58.6 |

### By category

| Category | n | good | interesting | bad | % good+int | % bad |
|---|---|---|---|---|---|---|
| news | 655 | 73 | 77 | 482 | 22.9 | 73.6 |
| ai-tech | 199 | 30 | 96 | 63 | 63.3 | 31.7 |
| local | 161 | 82 | 22 | 38 | 64.6 | 23.6 |
| wellness | 122 | 34 | 20 | 53 | 44.3 | 43.4 |
| science | 102 | 39 | 10 | 14 | 48.0 | 13.7 |
| design | 69 | 3 | 21 | 44 | 34.8 | 63.8 |
| climate | 68 | 26 | 12 | 20 | 55.9 | 29.4 |
| homelab | 45 | 17 | 11 | 10 | 62.2 | 22.2 |
| scifi | 31 | 0 | 13 | 17 | 41.9 | 54.8 |
| outdoors | 28 | 4 | 6 | 15 | 35.7 | 53.6 |
| homestead | 23 | 8 | 3 | 4 | 47.8 | 17.4 |

### Sources (≥ 5 ratings)

**Highest good+interesting rate**

| Source | n | good | interesting | bad | % good+int |
|---|---|---|---|---|---|
| InsideEVs | 6 | 4 | 2 | 0 | 100.0 |
| Bicycling | 6 | 4 | 2 | 0 | 100.0 |
| The Walrus | 6 | 0 | 5 | 1 | 83.3 |
| MacRumors | 6 | 2 | 3 | 1 | 83.3 |
| Vancouver Sun | 11 | 5 | 4 | 1 | 81.8 |
| APTN News | 5 | 3 | 1 | 0 | 80.0 |
| Neuroscience News | 5 | 3 | 1 | 0 | 80.0 |
| The Tyee | 33 | 20 | 6 | 3 | 78.8 |
| New Atlas | 13 | 5 | 5 | 2 | 76.9 |
| Williams Lake Tribune | 60 | 35 | 8 | 10 | 71.7 |

**Lowest good+interesting rate** — block candidate only at n ≥ 8 with zero positives of any kind

| Source | n | good | interesting | bad | % good+int | Block candidate |
|---|---|---|---|---|---|---|
| Live for the Outdoors (Country Walking) | 6 | 0 | 0 | 6 | 0.0 |  |
| My East Kootenay Now | 5 | 0 | 0 | 5 | 0.0 |  |
| Edge (GamesRadar) | 43 | 0 | 1 | 42 | 2.3 |  |
| Ideal Home (Country Homes & Interiors) | 19 | 0 | 1 | 18 | 5.3 |  |
| Country Life | 16 | 1 | 0 | 15 | 6.2 |  |
| NYT Top Stories | 47 | 1 | 4 | 41 | 10.6 |  |
| Country Living UK | 15 | 1 | 1 | 13 | 13.3 |  |
| Boing Boing | 14 | 0 | 2 | 12 | 14.3 |  |
| Dwell | 7 | 1 | 0 | 6 | 14.3 |  |
| Country Guide | 7 | 0 | 1 | 6 | 14.3 |  |

## 2. Fluff Quantification

### Verdicts by content type

| Content type | good | interesting | bad |
|---|---|---|---|
| unlabeled | 99 | 114 | 500 |
| analysis | 80 | 78 | 75 |
| breaking | 62 | 39 | 74 |
| feature | 47 | 40 | 76 |
| opinion | 7 | 9 | 16 |
| news | 15 | 5 | 10 |
| recap | 2 | 2 | 6 |
| fluff | 3 | 2 | 0 |
| wire | 1 | 1 | 1 |
| investigation | 0 | 1 | 1 |
| essay | 0 | 0 | 1 |

### Verdicts by selection bucket

| Bucket | good | interesting | bad |
|---|---|---|---|
| border | 29 | 26 | 76 |
| low | 3 | 5 | 32 |
| unfiltered | 17 | 41 | 310 |
| high | 48 | 17 | 7 |
| mid | 87 | 52 | 138 |
| floor_fill | 2 | 7 | 27 |
| promising | 53 | 52 | 42 |
| near_miss | 40 | 78 | 100 |
| in_feed | 37 | 9 | 9 |
| wildcard | 0 | 4 | 19 |

### Filler trend (from the corpus alignment reports, kept in weekly_metrics.jsonl)

| Week | Articles analysed | Filler | Filler % |
|---|---|---|---|
| 2026-Q2 (3 wk) | 2234 | 170 | 8 |
| 2026-Q3 (12 wk) | 16538 | 1637 | 10 |
| 2026-W41 | 467 | 40 | 9 |
| 2026-W42 | 1333 | 56 | 4 |
| 2026-W43 | 1318 | 81 | 6 |
| 2026-W44 | 1296 | 0 | 0 |
| 2026-W45 | 1322 | 3 | 0 |
| 2026-W46 | 1315 | 13 | 1 |
| 2026-W47 | 1348 | 14 | 1 |
| 2026-W48 | 1370 | 12 | 1 |

## 3. Theme-Bucket Routing Accuracy

_Day corrections: 25.2% of 1503 — within noise of 2026-W47, so the tables are left out. They print in full in the first audit of each month._

## 3b. Category Retag Accuracy

_Category retags: 5.0% of 1503 — within noise of 2026-W47, so the tables are left out. They print in full in the first audit of each month._

## 4. Volume Trend — Is the Feed Lighter?

_Average per-run articles fetched and passing the quality gate, by ISO week (from FEED_LOG.md). The quality floor was manually dropped 20 → 13 in week 2026-W26._

| Week | Runs | Avg fetched/run | Avg quality/run |
|---|---|---|---|
| 2026-Q1 (6 wk) | 105 | 872 | 198 |
| 2026-Q2 (13 wk) | 193 | 1012 | 102 |
| 2026-Q3 (13 wk) | 101 | 1374 | 80 |
| 2026-W41 | 7 | 1367 | 84 |
| 2026-W42 | 7 | 1364 | 80 |
| 2026-W43 | 7 | 1421 | 84 |
| 2026-W44 | 7 | 1492 | 85 |
| 2026-W45 | 7 | 1540 | 88 |
| 2026-W46 | 7 | 1665 | 90 |
| 2026-W47 | 7 | 1646 | 91 |
| 2026-W48 | 5 | 1683 | 92 |

### Current funnel (calibration stats window)

| Run | Fetched | New | Quality passed | Dropped below floor | Scrub removed |
|---|---|---|---|---|---|
| 2026-11-15T06:01:15.252773+00:00 | 1503 | 1114 | 87 | 696 | 196 |
| 2026-11-16T06:00:49.156801+00:00 | 990 | 752 | 81 | 465 | 127 |
| 2026-11-17T06:00:57.397441+00:00 | 1479 | 1105 | 96 | 711 | 163 |
| 2026-11-18T06:00:59.979187+00:00 | 1938 | 1496 | 93 | 955 | 262 |
| 2026-11-19T06:00:54.838421+00:00 | 1981 | 1505 | 103 | 990 | 236 |
| 2026-11-20T06:00:51.255214+00:00 | 1958 | 1481 | 91 | 960 | 233 |
| 2026-11-21T06:00:50.447630+00:00 | 1865 | 1441 | 87 | 951 | 215 |
| 2026-11-22T06:00:52.515796+00:00 | 1340 | 1061 | 84 | 664 | 181 |
| 2026-11-23T06:00:47.608592+00:00 | 962 | 773 | 81 | 456 | 135 |
| 2026-11-24T06:00:48.387967+00:00 | 1485 | 1120 | 97 | 682 | 177 |
| 2026-11-25T06:00:54.598184+00:00 | 1941 | 1475 | 93 | 969 | 206 |
| 2026-11-26T06:00:55.730301+00:00 | 1909 | 1439 | 91 | 876 | 261 |
| 2026-11-27T06:00:49.715084+00:00 | 1634 | 1242 | 92 | 792 | 199 |
| 2026-11-28T06:00:47.727722+00:00 | 1448 | 1047 | 89 | 638 | 144 |

### Current category feed sizes

| Feed | Items |
|---|---|
| news | 102 |
| ai-tech | 85 |
| climate | 57 |
| local | 52 |
| wellness | 50 |
| science | 38 |
| homelab | 37 |
| design | 25 |
| homestead | 13 |
| outdoors | 7 |
| scifi | 3 |

### Headline coverage (Kagi News, last 7 days)

_Clusters covered by many outlets, over 7 runs: 332 of 392 (84.7%) reached no feed. The news feed carries the widest-covered ones as Also in the news items; the per-story list is in each nightly's log._

| Outcome | Headlines |
|---|---|
| published | 54 |
| already_shown | 6 |
| dedup | 30 |
| gate_reject | 41 |
| show_only | 1 |
| ranked_out | 260 |

### Digest clicks (Also in the news, last 7 days)

_You opened 0 of the 105 Also in the news stories (0.0%). Evidence for the headline-misses question, never a rating._

| Kite category | Listed | Opened | % |
|---|---|---|---|
| Europe | 26 | 0 | 0.0 |
| Asia | 25 | 0 | 0.0 |
| Middle East | 23 | 0 | 0.0 |
| Central and South America | 10 | 0 | 0.0 |
| USA | 7 | 0 | 0.0 |
| World | 7 | 0 | 0.0 |
| Economy | 4 | 0 | 0.0 |
| Africa | 2 | 0 | 0.0 |
| Business | 1 | 0 | 0.0 |

## 5. Process Health

| Check | State |
|---|---|
| Calibration log entries / "No changes" entries | 32 / 9 |
| Calibration stats runs available | 14 |
| Calibration stats range | 2026-11-15 → 2026-11-28 |
| theme_holdover_cache.json present | True |

## 6. Week over Week

_Counts are the 7 days to each date; rates cover 28 days. Weeks older than the last 8 fold into one row a quarter (counts summed, rates averaged). Weeks marked * were rebuilt from the ratings archive and carry no cost or scorecard data._

| Week | Through | Rated | good | interesting | podcast only | bad | Notes | Shipped wanted % (reweighted) | Gate miss % | News share of ratings % |
|---|---|---|---|---|---|---|---|---|---|---|
| 2026-Q2 (3 wk) |  | 432 | 172 | 7 | 0 | 253 | 12 |  | 22.2 | 79.4 |
| 2026-Q3 (13 wk) |  | 1503 | 291 | 227 | 0 | 985 | 152 | 41.6 | 17.3 | 75.2 |
| 2026-W41 | 2026-10-10 | 177 | 53 | 29 | 0 | 95 | 84 | 42.5 | 11.8 | 58.3 |
| 2026-W42 | 2026-10-17 | 134 | 32 | 35 | 14 | 53 | 39 | 45.4 | 14.1 | 49.6 |
| 2026-W43 | 2026-10-24 | 84 | 12 | 20 | 23 | 29 | 21 | 44.2 | 16.5 | 42.9 |
| 2026-W44 | 2026-10-31 | 60 | 11 | 13 | 14 | 22 | 11 | 42.4 | 22.6 | 38.0 |
| 2026-W45 | 2026-11-07 | 84 | 12 | 11 | 23 | 38 | 32 | 40.6 | 31.2 | 28.5 |
| 2026-W46 | 2026-11-14 | 84 | 16 | 15 | 23 | 30 | 22 | 38.1 | 32.7 | 24.4 |
| 2026-W47 | 2026-11-21 | 72 | 14 | 17 | 18 | 23 | 14 | 39.0 | 38.0 | 22.7 |
| 2026-W48 | 2026-11-28 | 72 | 6 | 19 | 20 | 27 | 18 | 38.2 | 36.5 | 20.5 |

## 7. What Each Score Buys

Graded on the last 4 weeks of ratings (312 rated, 64 news). AUC is the chance a wanted article outscores an unwanted one: 0.5 is a coin flip. The reader model is refit each week on earlier ratings only; it uses the relevance band, so it is not wholly free of the paid pass.

| Signal | Paid by | AUC | AUC, news only |
|---|---|---|---|
| final score | gate + deep_score | 0.66 | 0.679 |
| quality (Q) | deep_score; q_gate elsewhere | 0.596 | 0.504 |
| relevance (R) | deep_score | 0.684 | 0.56 |
| local (L) | deep_score | 0.578 | 0.632 |
| theme fit for that day's theme | theme_ingest / theme / theme_batch | 0.646 | 0.62 |
| reader model | free: your earlier ratings | 0.729 | 0.687 |

### Claude cost by stage (last 7 days)

7 of 7 runs recorded stages; all vendors together est. $1.2689.

| Stage | Calls | Est. cost |
|---|---|---|
| gate | 204 | $0.1786 |
| theme | 200 | $0.1519 |
| deep_score | 99 | $0.1097 |

### Local places: appetite vs. supply

Wanted % among rated articles mentioning the place (baseline 42.5%), against its share of the 1509-article podcast pool.

| Place | Rated | Wanted % | In pool | Pool % |
|---|---|---|---|---|
| williams lake | 99 | 77.8 | 30 | 2.0 |
| cariboo | 135 | 73.3 | 39 | 2.6 |
| quesnel | 60 | 56.7 | 12 | 0.8 |
| 100 mile house | 49 | 75.5 | 10 | 0.7 |
| horsefly | 1 | 100.0 | 0 | 0.0 |
| lac la hache | 1 | 100.0 | 1 | 0.1 |

## 8. Did Calibration Changes Land?

_Status is checked for the latest change to each knob. Before/after is the reweighted wanted rate of the shipped feed over 14 days either side (weighted ratings in brackets): everything else changed too, so read it as a correlation._

| Date | Knob | Change | In config now? | Before | After |
|---|---|---|---|---|---|
| 2026-07-12 | limits.min_claude_score | 13 → 16 | superseded | — | — |
| 2026-07-12 | limits.haiku_scrub_floor | 10 → 13 | in config | — | — |
| 2026-07-19 | limits.min_claude_score | 16 → 18 | superseded | — | — |
| 2026-07-26 | limits.min_claude_score | 18 → 20 | superseded | — | — |
| 2026-08-24 | limits.min_claude_score | 20 → 23 | superseded | — | — |
| 2026-09-06 | limits.min_claude_score | 23 → 25 | in config | — | 41.2% (201) |
| 2026-09-06 | feed_slots.max_slots.news | 25 → 22 | changed since (10) | — | 41.2% (201) |
| 2026-09-13 | source_preferences.kagi_search_result_limit | 10 → 12 | superseded | 40.8% (80) | 41.2% (223) |
| 2026-09-20 | source_preferences.kagi_search_result_limit | 10 → 12 | superseded | 41.2% (201) | 45.6% (255) |

## 9. Closed Findings

_A Needs Attention finding that stopped firing, with how long it ran and the calibration changes applied while it was open. "None logged" means a hand fix or drift: check git log for that span. One week open usually means it sat on a threshold._

| Closed | Finding | Opened | Weeks open | Calibration changes while open |
|---|---|---|---|---|
| 2026-W47 | The Anthropic price table is stale | 2026-W46 | 1 | none logged |
| 2026-W47 | Local places with almost no ratings | 2026-W43 | 4 | none logged |
| 2026-W46 | Block candidates still unblocked | 2026-W41 | 5 | none logged |

