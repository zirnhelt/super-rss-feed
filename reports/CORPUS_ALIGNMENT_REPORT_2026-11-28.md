# Cache Corpus Alignment Report

_Generated: 2026-11-28 21:14 UTC_

## Executive Summary

| Metric | Value |
|--------|-------|
| Articles analysed | 1370 |
| Articles missing theme-score data (skipped) | 139 |
| Direct-qualify (upstream score gates them in for their best theme) | 1319 |
| Rescue-dependent (good theme fit, upstream below day minimum) | 32 |
| Stranded (good theme fit, upstream below per-category quality floor — never bankable) | 19 |
| Filler (upstream ≥ 50 but best theme fit < 30 for ALL 7 themes) | 12 (1% of corpus) |


**Interpretation:** *Filler* articles clear a quality bar on upstream interest score alone and so are eligible to be picked for whichever day's bucket they happen to score (marginally) highest on — even though that score reflects a poor fit for every theme. *Stranded* and *rescue-dependent* articles are the mirror problem: content that fits a theme well but is filtered out (or only conditionally rescued) because the upstream score underrates it.


**Content type breakdown** (fluff/sponsored are hard-dropped before articles enter this cache; their absence here is expected):

| Content type | Count |
|-------------|-------|
| None | 722 |
| analysis | 387 |
| breaking | 180 |
| feature | 135 |
| opinion | 37 |
| recap | 27 |
| wire | 9 |
| fluff | 9 |
| news | 3 |


## Per-Category: Upstream Score vs. Best Theme Fit

| Category | n | Avg upstream score | Avg best-theme-fit | Δ (theme − upstream) | Direct | Rescue | Stranded | Filler |
|----------|---|---------------------|---------------------|----------------------|--------|--------|----------|--------|
| news | 851 | 46.0 | 78.2 | +32.2 | 809 | 23 | 19 | 8 |
| ai-tech | 172 | 43.7 | 65.3 | +21.5 | 170 | 2 | 0 | 2 |
| science | 98 | 47.3 | 78.1 | +30.8 | 97 | 1 | 0 | 0 |
| climate | 79 | 45.8 | 78.4 | +32.6 | 79 | 0 | 0 | 1 |
| wellness | 71 | 43.9 | 70.3 | +26.4 | 69 | 2 | 0 | 1 |
| local | 36 | 69.9 | 98.7 | +28.7 | 36 | 0 | 0 | 0 |
| homelab | 27 | 45.8 | 80.6 | +34.8 | 25 | 2 | 0 | 0 |
| design | 26 | 41.2 | 65.7 | +24.5 | 24 | 2 | 0 | 0 |
| homestead | 8 | 56.6 | 98.8 | +42.1 | 8 | 0 | 0 | 0 |
| outdoors | 2 | 61.5 | 99.5 | +38.0 | 2 | 0 | 0 | 0 |

A large negative Δ means the upstream interest score runs well ahead of how well that category's articles actually fit any of the 7 themes — a signal that the upstream score for that category may be inflated relative to its real bucket value (e.g. via the local-priority override, or a permissive `news` baseline).


## Theme Coverage Across the Corpus

Distribution of each theme's fit score across **all** 1370 corpus articles (not just that day's primary categories — theme scoring is run against the whole pool):

| Day | Theme | Avg fit | Max fit | ≥ holdover | ≥ min_score |
|-----|-------|---------|---------|------------|-------------|
| Monday | Arts, Culture & Digital Storytelling | 47.5 | 100 | 1148 | 927 |
| Tuesday | Working Lands & Industry | 44.4 | 100 | 996 | 746 |
| Wednesday | Repair Culture & Practical Tech | 47.2 | 100 | 1165 | 935 |
| Thursday | Indigenous Lands & Innovation | 44.4 | 100 | 1094 | 834 |
| Friday | Wild Spaces & Outdoor Life | 48.7 | 100 | 1209 | 992 |
| Saturday | Cariboo Local Affairs | 48.9 | 100 | 1231 | 1127 |
| Sunday | Science, Wonder & the Natural World | 49.1 | 100 | 1169 | 990 |

## Per-Theme-Day Candidacy

For each day's theme, counts of corpus articles whose **theme-fit score** clears that day's `holdover_threshold`, broken down by how the upstream score would treat them.

| Day | Theme | min_score | holdover | Theme-qualified | Direct (upstream OK) | Rescue-dependent | Unreachable (upstream < min_claude_score) |
|-----|-------|-----------|----------|-----------------|------------------------|------------------|----------------------------------------------|
| Monday | Arts, Culture & Digital Storytelling | 28 | 15 | 927 | 1118 | 21 | 9 |
| Tuesday | Working Lands & Industry | 30 | 15 | 746 | 940 | 38 | 18 |
| Wednesday | Repair Culture & Practical Tech | 28 | 12 | 935 | 1132 | 23 | 10 |
| Thursday | Indigenous Lands & Innovation | 25 | 12 | 834 | 1053 | 21 | 20 |
| Friday | Wild Spaces & Outdoor Life | 28 | 12 | 992 | 1180 | 22 | 7 |
| Saturday | Cariboo Local Affairs | 18 | 8 | 1127 | 1226 | 0 | 5 |
| Sunday | Science, Wonder & the Natural World | 28 | 15 | 990 | 1145 | 19 | 5 |

'Unreachable' articles fit a theme well but score below `min_claude_score` overall, so the rescue mechanism in `route_articles_to_best_themes` / `generate_podcast_feed` never sees them — they're filtered out before theme routing runs at all.


---

## Filler Examples (clears upstream gate, fits no theme)

Top 12 by upstream score — these are the articles most likely to be picked for a bucket on the strength of upstream score alone, despite scoring below 30 on every one of the 7 daily themes:

| Upstream | Best theme fit | Category | Title |
|---|---|---|---|
| 55 | 25 | news | Seabed Mining Has a Refinery Problem Worth Billions |
| 55 | 25 | news | Claude can ship code for you now – how to try it (if you dare) |
| 55 | 22 | news | Does Child Safety Need to Cost Everyone&#8217;s Privacy? |
| 55 | 20 | climate | Europe’s Solar Problem Is No Longer Solar |
| 55 | 16 | news | Build Canada Homes selects builders for Naawi-Oodena Direct Build project, advancing housing delivery on public lands |
| 53 | 27 | news | The word ‘kokum’ has entered the dictionary — but it’s deeper than a simple definition |
| 52 | 28 | ai-tech | Can Anthropic afford to put safety first? |
| 52 | 22 | news | Think your PayByPhone parking reminder is free? Think again |
| 52 | 22 | news | RMI’s Hydrogen Research Is Getting Better. Its Investment Advice Still Falls Short. |
| 51 | 14 | ai-tech | Are AI companies ‘glosslighting’ you with misleading jargon? This report says yes |
| 50 | 28 | wellness | One Type of Exercise Could Be an Overlooked Treatment For Knee Osteoarthritis, Clinical Trial Finds |
| 50 | 25 | news | Carbon Competition: Farmers compete with carbon project developers |

## Rescue-Dependent Examples (good fit, conditional inclusion)

Top 12 by theme-fit score — these only make it into a bucket via the holdover-rescue path, not because the upstream score recognised their relevance:

| Best theme fit | Upstream | Category | Title | Best-fit day |
|---|---|---|---|---|
| 99 | 26 | homelab | Nano Truer by Nano Hone Review | wednesday |
| 97 | 22 | news | EU budget talks collapse after seven net contributors skip sessions | sunday |
| 97 | 20 | news | Attorney general’s statement on Supreme Court of Canada decision in English Montreal School Board case | thursday |
| 96 | 22 | news | Black Sea attacks threaten grain routes as shipping costs rise | tuesday |
| 96 | 22 | news | Santos and Londoño defend peace agreement amid presidential criticism | thursday |
| 95 | 23 | news | Iran war live: Tankers set ablaze in Hormuz as IRGC warns of unrest threat | friday |
| 95 | 18 | homelab | Windows Phone 7 – Emulator Automation | wednesday |
| 94 | 24 | ai-tech | Figma engineer says in a lawsuit that CEO Dylan Field’s direct-feedback culture forced her to confront sexual harassers | wednesday |
| 90 | 23 | news | Israeli Political Leaders Denounce ‘Jewish Terrorism’ After West Bank Attacks | tuesday |
| 87 | 25 | science | Scientists Figured Out How to Rewire Your Brain—Literally | wednesday |
| 87 | 22 | news | South African opposition parties weigh appeals after Ramaphosa impeachment ruling | sunday |
| 87 | 20 | news | Estonia closing land borders with Russia to keep out spies | tuesday |

## Stranded Examples (good fit, never bankable)

Articles scoring ≥ a day's holdover threshold on theme fit, but below their category's quality floor (`min_score_by_category`, falling back to `min_claude_score`=25) upstream — these are filtered out before theme routing ever considers them:

| Best theme fit | Upstream | Category | Title | Best-fit day |
|---|---|---|---|---|
| 96 | 19 | news | Why are families going hungry in northern Yemen even where food is on sale? | thursday |
| 96 | 17 | news | Venezuela to repeal law that bans opposition figures from office | sunday |
| 96 | 17 | news | Constitutional Chamber halts deportation of UN rapporteur and demands report | thursday |
| 95 | 19 | news | French far-right chief Bardella denies newly published antisemitic messages | wednesday |
| 94 | 19 | news | Deadly Protests Erupt in Bangladesh Over Exiled Former Leader. What to Know. | wednesday |
| 94 | 17 | news | Alberta judge finds corn maze killer not criminally responsible | tuesday |
| 93 | 13 | news | Hamas chief’s last surviving son escapes Israeli strike in Gaza | tuesday |
| 92 | 13 | news | Zelenskyy warns of major Russian attack as Trump urges Putin to ‘pull back’ | tuesday |
| 90 | 18 | news | Montrealers could face nearly 10% property tax hike in 2027 | friday |
| 90 | 12 | news | Samsung Odyssey G8 G80SH 32-inch 4K OLED gaming monitor review: Color, performance and style | friday |
| 89 | 17 | news | Comedian Leanne Morgan Gets Candid About Her Weight And Health | saturday |
| 87 | 13 | news | South Korea says several Russian aircraft flew into its air defense zone | tuesday |

---

## Recommendations

- 🌾 19 article(s) fit a theme well but score below their per-category quality floor (`min_score_by_category` in `config/limits.json`, falling back to `min_claude_score`=25) and are stranded — see the Stranded Examples table. Consider lowering or adding a floor for those categories so they survive into the podcast pool.

---

_Report generated by `corpus_alignment_report.py` · 1370 articles analysed · 2026-11-28 21:14 UTC_
