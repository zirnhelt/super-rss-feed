# Cache Corpus Alignment Report

_Generated: 2026-12-13 05:27 UTC_

## Executive Summary

| Metric | Value |
|--------|-------|
| Articles analysed | 1684 |
| Articles missing theme-score data (skipped) | 271 |
| Direct-qualify (upstream score gates them in for their best theme) | 1609 |
| Rescue-dependent (good theme fit, upstream below day minimum) | 51 |
| Stranded (good theme fit, upstream below per-category quality floor — never bankable) | 24 |
| Filler (upstream ≥ 50 but best theme fit < 30 for ALL 7 themes) | 10 (1% of corpus) |


**Interpretation:** *Filler* articles clear a quality bar on upstream interest score alone and so are eligible to be picked for whichever day's bucket they happen to score (marginally) highest on — even though that score reflects a poor fit for every theme. *Stranded* and *rescue-dependent* articles are the mirror problem: content that fits a theme well but is filtered out (or only conditionally rescued) because the upstream score underrates it.


**Content type breakdown** (fluff/sponsored are hard-dropped before articles enter this cache; their absence here is expected):

| Content type | Count |
|-------------|-------|
| None | 1044 |
| analysis | 440 |
| breaking | 238 |
| feature | 140 |
| opinion | 43 |
| recap | 23 |
| fluff | 11 |
| wire | 8 |
| news | 8 |


## Per-Category: Upstream Score vs. Best Theme Fit

| Category | n | Avg upstream score | Avg best-theme-fit | Δ (theme − upstream) | Direct | Rescue | Stranded | Filler |
|----------|---|---------------------|---------------------|----------------------|--------|--------|----------|--------|
| news | 1133 | 48.4 | 80.2 | +31.8 | 1079 | 32 | 22 | 7 |
| ai-tech | 190 | 41.1 | 69.4 | +28.2 | 184 | 5 | 1 | 0 |
| science | 130 | 43.5 | 80.2 | +36.7 | 129 | 0 | 1 | 1 |
| climate | 88 | 43.2 | 75.6 | +32.5 | 87 | 1 | 0 | 1 |
| wellness | 63 | 38.5 | 76.2 | +37.6 | 57 | 6 | 0 | 1 |
| local | 31 | 71.7 | 98.6 | +26.9 | 31 | 0 | 0 | 0 |
| homelab | 24 | 39.7 | 76.7 | +37.0 | 24 | 0 | 0 | 0 |
| design | 19 | 29.9 | 74.2 | +44.2 | 12 | 7 | 0 | 0 |
| homestead | 4 | 60.0 | 99.8 | +39.8 | 4 | 0 | 0 | 0 |
| outdoors | 2 | 34.0 | 66.5 | +32.5 | 2 | 0 | 0 | 0 |

A large negative Δ means the upstream interest score runs well ahead of how well that category's articles actually fit any of the 7 themes — a signal that the upstream score for that category may be inflated relative to its real bucket value (e.g. via the local-priority override, or a permissive `news` baseline).


## Theme Coverage Across the Corpus

Distribution of each theme's fit score across **all** 1684 corpus articles (not just that day's primary categories — theme scoring is run against the whole pool):

| Day | Theme | Avg fit | Max fit | ≥ holdover | ≥ min_score |
|-----|-------|---------|---------|------------|-------------|
| Monday | Arts, Culture & Digital Storytelling | 47.6 | 100 | 1398 | 1189 |
| Tuesday | Working Lands & Industry | 45.2 | 100 | 1362 | 1093 |
| Wednesday | Repair Culture & Practical Tech | 47.5 | 100 | 1470 | 1217 |
| Thursday | Indigenous Lands & Innovation | 44.1 | 100 | 1345 | 994 |
| Friday | Wild Spaces & Outdoor Life | 48.5 | 100 | 1473 | 1213 |
| Saturday | Cariboo Local Affairs | 48.7 | 100 | 1473 | 1370 |
| Sunday | Science, Wonder & the Natural World | 49.1 | 100 | 1437 | 1207 |

## Per-Theme-Day Candidacy

For each day's theme, counts of corpus articles whose **theme-fit score** clears that day's `holdover_threshold`, broken down by how the upstream score would treat them.

| Day | Theme | min_score | holdover | Theme-qualified | Direct (upstream OK) | Rescue-dependent | Unreachable (upstream < min_claude_score) |
|-----|-------|-----------|----------|-----------------|------------------------|------------------|----------------------------------------------|
| Monday | Arts, Culture & Digital Storytelling | 28 | 15 | 1189 | 1332 | 49 | 17 |
| Tuesday | Working Lands & Industry | 30 | 15 | 1093 | 1274 | 65 | 23 |
| Wednesday | Repair Culture & Practical Tech | 28 | 12 | 1217 | 1410 | 46 | 14 |
| Thursday | Indigenous Lands & Innovation | 25 | 12 | 994 | 1295 | 28 | 22 |
| Friday | Wild Spaces & Outdoor Life | 28 | 12 | 1213 | 1419 | 46 | 8 |
| Saturday | Cariboo Local Affairs | 18 | 8 | 1370 | 1460 | 6 | 7 |
| Sunday | Science, Wonder & the Natural World | 28 | 15 | 1207 | 1377 | 51 | 9 |

'Unreachable' articles fit a theme well but score below `min_claude_score` overall, so the rescue mechanism in `route_articles_to_best_themes` / `generate_podcast_feed` never sees them — they're filtered out before theme routing runs at all.


---

## Filler Examples (clears upstream gate, fits no theme)

Top 12 by upstream score — these are the articles most likely to be picked for a bucket on the strength of upstream score alone, despite scoring below 30 on every one of the 7 daily themes:

| Upstream | Best theme fit | Category | Title |
|---|---|---|---|
| 55 | 27 | news | Europe’s Hydrogen Needs Jump 2.7 Times When Cheaper Industrial Options Are Blocked |
| 55 | 26 | news | U.S. rail system will need to adapt as heat waves increase |
| 55 | 23 | news | What Is Fiction For? |
| 52 | 27 | news | PyTorch Profiler Integration with Spyre |
| 51 | 24 | science | Eating roadkill—why wildlife salvage is growing across the U.S. |
| 50 | 28 | climate | A Working Hydrogen Station Drew Zero Bids. Germany’s Hydrogen Truck Exit Has a Disposal Problem |
| 50 | 27 | news | Old concrete becomes low-carbon cement in seconds |
| 50 | 26 | news | AI for UX: Getting Started with 6 Core Proficiencies |
| 50 | 23 | news | A stolen GTA 6 animation has become a flashpoint for hard-to-spot gen AI slop |
| 50 | 21 | wellness | A Doctor’s Crusade to Fix ERs |

## Rescue-Dependent Examples (good fit, conditional inclusion)

Top 12 by theme-fit score — these only make it into a bucket via the holdover-rescue path, not because the upstream score recognised their relevance:

| Best theme fit | Upstream | Category | Title | Best-fit day |
|---|---|---|---|---|
| 99 | 19 | design | John Goodall: Jan van Eyck and the extraordinary art of bringing the dead to life | monday |
| 99 | 16 | design | Lingjiatan Archaeological Site Museum / GAD Architecture | monday |
| 98 | 24 | news | Lundin Gold approves $300M Fruta del Norte expansion | tuesday |
| 98 | 23 | news | European farm groups postpone Brussels protest as EU budget summit shifts | monday |
| 98 | 21 | design | RIBA president calls out London architecture festival for all-male panel | monday |
| 98 | 17 | design | A Former Prison Transformed into a Cathedral and a Pavilion Addressing the Water Crisis: This Week's Review | monday |
| 97 | 26 | news | EU ambassadors agree on 22nd Russia sanctions package, extending curbs for three years | monday |
| 97 | 21 | news | ‘It is not getting better’: Poverty rises again in Milei’s Argentina | monday |
| 96 | 27 | news | European space firms add defense capacity as governments seek control | monday |
| 96 | 20 | news | Inside the Tumult at New York Public Radio | monday |
| 95 | 24 | news | UAE ‘tried to bully’ UN investigator over link to arms smuggled into Sudan | wednesday |
| 95 | 24 | news | How Jensen Huang Avoids Paying Taxes on Billions Worth of Nvidia Shares | wednesday |

## Stranded Examples (good fit, never bankable)

Articles scoring ≥ a day's holdover threshold on theme fit, but below their category's quality floor (`min_score_by_category`, falling back to `min_claude_score`=25) upstream — these are filtered out before theme routing ever considers them:

| Best theme fit | Upstream | Category | Title | Best-fit day |
|---|---|---|---|---|
| 99 | 19 | news | La Monte Young Dies at 91 | friday |
| 98 | 18 | news | Navi Pillay defends Gaza genocide report as she accepts Nobel Peace Prize | thursday |
| 96 | 13 | news | Colombian army kills 20 dissidents in bombing in Antioquia | sunday |
| 95 | 19 | news | Le Pen seeks Meloni backing to delay EU budget deal | wednesday |
| 95 | 17 | news | Ukraine says Russia plans 40,000 troops in Kaliningrad enclave | wednesday |
| 94 | 19 | news | Hezbollah protests block Beirut roads, forcing Lebanese Cabinet postponement | tuesday |
| 93 | 15 | news | American detained by Israel, US Embassy refused to help | monday |
| 93 | 14 | news | Serbian explosives plant blast injures hundreds, forces Baric evacuation | tuesday |
| 93 | 14 | news | Saudi crown prince cancels G20 trip as Houthis threaten key sites | tuesday |
| 92 | 19 | news | German president condemns antisemitism, urges Israel to pursue two-state solution | wednesday |
| 92 | 14 | news | Iran says tanker hit sea mine east of Strait of Hormuz | saturday |
| 92 | 12 | news | Belgrade rallies to help victims of deadly factory explosions | tuesday |

---

## Recommendations

- 🌾 24 article(s) fit a theme well but score below their per-category quality floor (`min_score_by_category` in `config/limits.json`, falling back to `min_claude_score`=25) and are stranded — see the Stranded Examples table. Consider lowering or adding a floor for those categories so they survive into the podcast pool.

---

_Report generated by `corpus_alignment_report.py` · 1684 articles analysed · 2026-12-13 05:27 UTC_
