# Cache Corpus Alignment Report

_Generated: 2026-12-19 17:54 UTC_

## Executive Summary

| Metric | Value |
|--------|-------|
| Articles analysed | 1783 |
| Articles missing theme-score data (skipped) | 219 |
| Direct-qualify (upstream score gates them in for their best theme) | 1654 |
| Rescue-dependent (good theme fit, upstream below day minimum) | 80 |
| Stranded (good theme fit, upstream below per-category quality floor — never bankable) | 49 |
| Filler (upstream ≥ 50 but best theme fit < 30 for ALL 7 themes) | 19 (1% of corpus) |


**Interpretation:** *Filler* articles clear a quality bar on upstream interest score alone and so are eligible to be picked for whichever day's bucket they happen to score (marginally) highest on — even though that score reflects a poor fit for every theme. *Stranded* and *rescue-dependent* articles are the mirror problem: content that fits a theme well but is filtered out (or only conditionally rescued) because the upstream score underrates it.


**Content type breakdown** (fluff/sponsored are hard-dropped before articles enter this cache; their absence here is expected):

| Content type | Count |
|-------------|-------|
| None | 1092 |
| analysis | 417 |
| breaking | 237 |
| feature | 139 |
| opinion | 44 |
| recap | 26 |
| wire | 20 |
| fluff | 18 |
| news | 9 |


## Per-Category: Upstream Score vs. Best Theme Fit

| Category | n | Avg upstream score | Avg best-theme-fit | Δ (theme − upstream) | Direct | Rescue | Stranded | Filler |
|----------|---|---------------------|---------------------|----------------------|--------|--------|----------|--------|
| news | 1217 | 45.0 | 79.4 | +34.4 | 1110 | 62 | 45 | 16 |
| ai-tech | 201 | 39.4 | 67.8 | +28.4 | 189 | 11 | 1 | 3 |
| science | 122 | 41.9 | 79.5 | +37.6 | 118 | 1 | 3 | 0 |
| climate | 69 | 43.3 | 81.0 | +37.7 | 69 | 0 | 0 | 0 |
| wellness | 66 | 39.9 | 73.4 | +33.5 | 61 | 5 | 0 | 0 |
| local | 43 | 69.6 | 95.9 | +26.3 | 43 | 0 | 0 | 0 |
| homelab | 37 | 45.1 | 79.2 | +34.1 | 37 | 0 | 0 | 0 |
| design | 17 | 35.2 | 71.6 | +36.4 | 16 | 1 | 0 | 0 |
| homestead | 8 | 52.9 | 95.4 | +42.5 | 8 | 0 | 0 | 0 |
| outdoors | 2 | 54.0 | 99.5 | +45.5 | 2 | 0 | 0 | 0 |
| scifi | 1 | 33.0 | 24.0 | -9.0 | 1 | 0 | 0 | 0 |

A large negative Δ means the upstream interest score runs well ahead of how well that category's articles actually fit any of the 7 themes — a signal that the upstream score for that category may be inflated relative to its real bucket value (e.g. via the local-priority override, or a permissive `news` baseline).


## Theme Coverage Across the Corpus

Distribution of each theme's fit score across **all** 1783 corpus articles (not just that day's primary categories — theme scoring is run against the whole pool):

| Day | Theme | Avg fit | Max fit | ≥ holdover | ≥ min_score |
|-----|-------|---------|---------|------------|-------------|
| Monday | Arts, Culture & Digital Storytelling | 47.8 | 100 | 1509 | 1180 |
| Tuesday | Working Lands & Industry | 45.6 | 100 | 1430 | 1148 |
| Wednesday | Repair Culture & Practical Tech | 47.8 | 100 | 1545 | 1202 |
| Thursday | Indigenous Lands & Innovation | 44.3 | 100 | 1454 | 1067 |
| Friday | Wild Spaces & Outdoor Life | 48.7 | 100 | 1554 | 1280 |
| Saturday | Cariboo Local Affairs | 48.8 | 100 | 1571 | 1470 |
| Sunday | Science, Wonder & the Natural World | 49.1 | 100 | 1502 | 1287 |

## Per-Theme-Day Candidacy

For each day's theme, counts of corpus articles whose **theme-fit score** clears that day's `holdover_threshold`, broken down by how the upstream score would treat them.

| Day | Theme | min_score | holdover | Theme-qualified | Direct (upstream OK) | Rescue-dependent | Unreachable (upstream < min_claude_score) |
|-----|-------|-----------|----------|-----------------|------------------------|------------------|----------------------------------------------|
| Monday | Arts, Culture & Digital Storytelling | 28 | 15 | 1180 | 1410 | 66 | 33 |
| Tuesday | Working Lands & Industry | 30 | 15 | 1148 | 1276 | 110 | 44 |
| Wednesday | Repair Culture & Practical Tech | 28 | 12 | 1202 | 1432 | 79 | 34 |
| Thursday | Indigenous Lands & Innovation | 25 | 12 | 1067 | 1370 | 39 | 45 |
| Friday | Wild Spaces & Outdoor Life | 28 | 12 | 1280 | 1462 | 60 | 32 |
| Saturday | Cariboo Local Affairs | 18 | 8 | 1470 | 1543 | 1 | 27 |
| Sunday | Science, Wonder & the Natural World | 28 | 15 | 1287 | 1423 | 54 | 25 |

'Unreachable' articles fit a theme well but score below `min_claude_score` overall, so the rescue mechanism in `route_articles_to_best_themes` / `generate_podcast_feed` never sees them — they're filtered out before theme routing runs at all.


---

## Filler Examples (clears upstream gate, fits no theme)

Top 12 by upstream score — these are the articles most likely to be picked for a bucket on the strength of upstream score alone, despite scoring below 30 on every one of the 7 daily themes:

| Upstream | Best theme fit | Category | Title |
|---|---|---|---|
| 63 | 22 | news | Germany Is Set to Give Vast New Powers to Intelligence Agencies |
| 62 | 20 | ai-tech | Anthropic flags Model 7’s covert abilities as safety risks rise |
| 60 | 26 | news | A Common Virus Helps Trigger Multiple Sclerosis – And We May Finally Know How |
| 58 | 29 | news | This Ancient Tomb Was Looted Thousands of Years Ago—But They Left Behind a Mysterious Gold Treasure |
| 57 | 28 | news | SpaceX's $50 billion Arizona AI data center clears its first hurdle, but the 6GW power question is still wide open |
| 57 | 23 | news | Aaron Swartz faced 35 years in prison, Anthropic's CEO only faces a civil suit: inside the double standard behind this week's viral post |
| 55 | 29 | news | What does it mean to be ‘cured’ of a cancer? |
| 55 | 28 | news | What Looked Like Neanderthal Cannibalism May Have Been Something Entirely Different |
| 55 | 26 | news | Anthropic Wants to Solve Biology. It Needs Scientists’ Help |
| 55 | 25 | news | Who Is Looking Out for the Sharks? Inside Florida’s Heated Battle Over Baited Shark Dives. |
| 52 | 23 | news | EU–UK TCA Rules of Origin: Europe Cannot Build a Battery Industry While Weakening the Rules Designed to Support It |
| 52 | 15 | news | Norway Stopped Funding Hydrogen Truck Stations. It Is Still Backing Hydrogen Ships. |

## Rescue-Dependent Examples (good fit, conditional inclusion)

Top 12 by theme-fit score — these only make it into a bucket via the holdover-rescue path, not because the upstream score recognised their relevance:

| Best theme fit | Upstream | Category | Title | Best-fit day |
|---|---|---|---|---|
| 99 | 25 | news | New horse-sized dinosaur had silly short arms like ‘T. rex’ | sunday |
| 99 | 20 | news | 3 free Windows tools I use to revive sluggish PCs | wednesday |
| 98 | 25 | news | Some files not showing on SD card | wednesday |
| 98 | 23 | news | Number of jailed journalists climbs to 341 in 2026, the majority on anti-state charges | friday |
| 98 | 22 | news | Philippine Senate set to issue verdict in Sara Duterte’s impeachment trial | friday |
| 98 | 22 | news | Make Room exhibition stresses "scale and realities of youth homelessness" in London | monday |
| 98 | 22 | news | Kristina Dam unveils "refined and distinctive" chicken shop in Copenhagen | monday |
| 97 | 25 | news | Registration opens for Business Bootcamp for New Farmers | tuesday |
| 97 | 25 | news | P3C Pause mid print | wednesday |
| 97 | 25 | news | Dad turns Raspberry Pi into 3D-printed vinyl-themed retro gaming console; games load via NFC | wednesday |
| 97 | 24 | news | Chile charges Teck over Quebrada Blanca dam safety | tuesday |
| 97 | 18 | ai-tech | GPT-6.3 Astra just digitally recreated shredded documents from Epstein's island | monday |

## Stranded Examples (good fit, never bankable)

Articles scoring ≥ a day's holdover threshold on theme fit, but below their category's quality floor (`min_score_by_category`, falling back to `min_claude_score`=25) upstream — these are filtered out before theme routing ever considers them:

| Best theme fit | Upstream | Category | Title | Best-fit day |
|---|---|---|---|---|
| 99 | 16 | news | ICC issues arrest warrants for two Venezuelan commanders | friday |
| 99 | 14 | news | Quebec police investigate suspected arson after Rivière-du-Loup fire kills tenant | friday |
| 99 | 13 | news | Colombia processes extradition to the U.S. of four suspects in attack against the president | friday |
| 98 | 15 | news | My CPU wasn't hitting its advertised boost clock, and the fix didn't cost me a dime | wednesday |
| 97 | 19 | news | Manslaughter charges filed over 2010 New Zealand mine explosion that killed 29 | thursday |
| 97 | 17 | news | Iran strikes at least eight oil tankers in record 24-hour wave | monday |
| 97 | 14 | news | EU prosecutors search Spain’s Vox headquarters in EU funds probe | monday |
| 96 | 19 | news | Santacruz lifts Bolivian reserve tonnage by 65% | tuesday |
| 95 | 18 | news | Israel orders West Bank outpost evacuations while advancing 3,000 homes | friday |
| 94 | 12 | news | Gunmen kill 13 people at rural gathering in Cauca | tuesday |
| 93 | 19 | news | Supreme Court broadens video privacy law to cover newsletter subscribers | friday |
| 93 | 18 | news | Forty Indian coal miners feared trapped after mine explosion | tuesday |

---

## Recommendations

- 🌾 49 article(s) fit a theme well but score below their per-category quality floor (`min_score_by_category` in `config/limits.json`, falling back to `min_claude_score`=25) and are stranded — see the Stranded Examples table. Consider lowering or adding a floor for those categories so they survive into the podcast pool.

---

_Report generated by `corpus_alignment_report.py` · 1783 articles analysed · 2026-12-19 17:54 UTC_
