# Cache Corpus Alignment Report

_Generated: 2026-12-26 18:23 UTC_

## Executive Summary

| Metric | Value |
|--------|-------|
| Articles analysed | 1504 |
| Articles missing theme-score data (skipped) | 175 |
| Direct-qualify (upstream score gates them in for their best theme) | 1404 |
| Rescue-dependent (good theme fit, upstream below day minimum) | 56 |
| Stranded (good theme fit, upstream below per-category quality floor — never bankable) | 44 |
| Filler (upstream ≥ 50 but best theme fit < 30 for ALL 7 themes) | 8 (1% of corpus) |


**Interpretation:** *Filler* articles clear a quality bar on upstream interest score alone and so are eligible to be picked for whichever day's bucket they happen to score (marginally) highest on — even though that score reflects a poor fit for every theme. *Stranded* and *rescue-dependent* articles are the mirror problem: content that fits a theme well but is filtered out (or only conditionally rescued) because the upstream score underrates it.


**Content type breakdown** (fluff/sponsored are hard-dropped before articles enter this cache; their absence here is expected):

| Content type | Count |
|-------------|-------|
| None | 930 |
| analysis | 326 |
| breaking | 181 |
| feature | 140 |
| opinion | 36 |
| recap | 27 |
| wire | 18 |
| news | 13 |
| fluff | 7 |
| how-to | 1 |


## Per-Category: Upstream Score vs. Best Theme Fit

| Category | n | Avg upstream score | Avg best-theme-fit | Δ (theme − upstream) | Direct | Rescue | Stranded | Filler |
|----------|---|---------------------|---------------------|----------------------|--------|--------|----------|--------|
| news | 1045 | 44.6 | 79.6 | +35.0 | 961 | 41 | 43 | 7 |
| ai-tech | 164 | 39.4 | 62.9 | +23.5 | 156 | 8 | 0 | 0 |
| science | 108 | 41.0 | 76.9 | +35.9 | 106 | 1 | 1 | 1 |
| climate | 56 | 41.9 | 78.5 | +36.6 | 56 | 0 | 0 | 0 |
| wellness | 55 | 38.1 | 71.8 | +33.6 | 50 | 5 | 0 | 0 |
| homelab | 26 | 49.4 | 91.0 | +41.6 | 26 | 0 | 0 | 0 |
| local | 24 | 73.3 | 98.3 | +25.0 | 24 | 0 | 0 | 0 |
| design | 22 | 37.5 | 71.9 | +34.4 | 21 | 1 | 0 | 0 |
| homestead | 2 | 52.0 | 96.5 | +44.5 | 2 | 0 | 0 | 0 |
| outdoors | 1 | 45.0 | 26.0 | -19.0 | 1 | 0 | 0 | 0 |
| scifi | 1 | 43.0 | 98.0 | +55.0 | 1 | 0 | 0 | 0 |

A large negative Δ means the upstream interest score runs well ahead of how well that category's articles actually fit any of the 7 themes — a signal that the upstream score for that category may be inflated relative to its real bucket value (e.g. via the local-priority override, or a permissive `news` baseline).


## Theme Coverage Across the Corpus

Distribution of each theme's fit score across **all** 1504 corpus articles (not just that day's primary categories — theme scoring is run against the whole pool):

| Day | Theme | Avg fit | Max fit | ≥ holdover | ≥ min_score |
|-----|-------|---------|---------|------------|-------------|
| Monday | Arts, Culture & Digital Storytelling | 47.8 | 100 | 1259 | 1061 |
| Tuesday | Working Lands & Industry | 45.5 | 100 | 1173 | 953 |
| Wednesday | Repair Culture & Practical Tech | 47.8 | 100 | 1317 | 1032 |
| Thursday | Indigenous Lands & Innovation | 44.1 | 100 | 1215 | 864 |
| Friday | Wild Spaces & Outdoor Life | 48.8 | 100 | 1330 | 1074 |
| Saturday | Cariboo Local Affairs | 48.7 | 100 | 1307 | 1225 |
| Sunday | Science, Wonder & the Natural World | 49.1 | 100 | 1275 | 1084 |

## Per-Theme-Day Candidacy

For each day's theme, counts of corpus articles whose **theme-fit score** clears that day's `holdover_threshold`, broken down by how the upstream score would treat them.

| Day | Theme | min_score | holdover | Theme-qualified | Direct (upstream OK) | Rescue-dependent | Unreachable (upstream < min_claude_score) |
|-----|-------|-----------|----------|-----------------|------------------------|------------------|----------------------------------------------|
| Monday | Arts, Culture & Digital Storytelling | 28 | 15 | 1061 | 1167 | 63 | 29 |
| Tuesday | Working Lands & Industry | 30 | 15 | 953 | 1061 | 71 | 41 |
| Wednesday | Repair Culture & Practical Tech | 28 | 12 | 1032 | 1221 | 65 | 31 |
| Thursday | Indigenous Lands & Innovation | 25 | 12 | 864 | 1140 | 35 | 40 |
| Friday | Wild Spaces & Outdoor Life | 28 | 12 | 1074 | 1242 | 61 | 27 |
| Saturday | Cariboo Local Affairs | 18 | 8 | 1225 | 1289 | 0 | 18 |
| Sunday | Science, Wonder & the Natural World | 28 | 15 | 1084 | 1199 | 55 | 21 |

'Unreachable' articles fit a theme well but score below `min_claude_score` overall, so the rescue mechanism in `route_articles_to_best_themes` / `generate_podcast_feed` never sees them — they're filtered out before theme routing runs at all.


---

## Filler Examples (clears upstream gate, fits no theme)

Top 12 by upstream score — these are the articles most likely to be picked for a bucket on the strength of upstream score alone, despite scoring below 30 on every one of the 7 daily themes:

| Upstream | Best theme fit | Category | Title |
|---|---|---|---|
| 60 | 22 | science | Study of 30,000 People Reveals Which Antidepressants Work Best Long Term |
| 58 | 20 | news | The six worst technologies of 2026 |
| 55 | 21 | news | OpenAI announces Toronto office, plans hiring push for Canadian AI talent |
| 53 | 26 | news | 'They put Apple on the CVE and give me no credits': Researcher says Apple took credit for two iPhone flaws he reported |
| 52 | 29 | news | There can be no peace without ecological justice |
| 50 | 29 | news | What Does AI Really Mean for SaaS Companies? |
| 50 | 29 | news | AI is now moving into the real world of business — but not all pilots are driving success just yet |
| 50 | 26 | news | The Colorful Science Behind a Peacock’s Shimmer |

## Rescue-Dependent Examples (good fit, conditional inclusion)

Top 12 by theme-fit score — these only make it into a bucket via the holdover-rescue path, not because the upstream score recognised their relevance:

| Best theme fit | Upstream | Category | Title | Best-fit day |
|---|---|---|---|---|
| 99 | 26 | news | You can make 6 figures with these skilled blue-collar jobs—and the highest-paying one is sorely needed | wednesday |
| 99 | 22 | news | Harvesting Archives - Forestnet | tuesday |
| 98 | 22 | ai-tech | India’s New Rules Led Meta to Remove 5.4 Million Social Media Posts | friday |
| 98 | 20 | news | SpaceX recovers Super Heavy booster in its second Starship double catch attempt | friday |
| 98 | 20 | news | David Ellison’s Scorched-Earth Campaign to Forge a Media Empire | monday |
| 97 | 27 | wellness | Nutrition Science, How Much We Know, How Little We Know - Gary Taubes | sunday |
| 97 | 21 | news | China’s Huayou eyes $322M Andrada takeover | friday |
| 97 | 20 | news | EU accelerates Black Sea security hub after ship attacks near Romania | sunday |
| 96 | 21 | news | U.K. Police Warn of ‘Global Threat’ of Drug Rape Networks | sunday |
| 96 | 20 | wellness | STAT+: Employers make a ‘deal with the devil,’ and Humana cuts ties with NaviHealth | thursday |
| 95 | 27 | news | King Charles’s Christmas speech calls for compassion in an age of rapid tech advances | monday |
| 95 | 25 | news | FTC and two states sue Roblox over alleged child-safety failures | monday |

## Stranded Examples (good fit, never bankable)

Articles scoring ≥ a day's holdover threshold on theme fit, but below their category's quality floor (`min_score_by_category`, falling back to `min_claude_score`=25) upstream — these are filtered out before theme routing ever considers them:

| Best theme fit | Upstream | Category | Title | Best-fit day |
|---|---|---|---|---|
| 100 | 19 | news | King Charles warns of technology’s potential for harm in Christmas message | friday |
| 100 | 17 | news | Movie mania was so back in 2026. That's good news for theatres | monday |
| 99 | 18 | news | Ukraine charges Russian-born suspect in Kyiv bombing that killed commander | friday |
| 98 | 17 | news | Poland detains four suspected of Russia-linked arson plots | thursday |
| 98 | 15 | news | Ecuador mobilizes international aid after El Niño leaves 74 dead | friday |
| 98 | 12 | news | South African police investigate nine miners’ deaths after Randfontein gunfire | friday |
| 98 | 12 | news | Rwanda receives 175 asylum seekers evacuated from Libya | friday |
| 97 | 16 | news | Zimbabwean anti-sanctions activist Rutendo Matinyarare shot dead in Pretoria, South Africa | saturday |
| 97 | 15 | news | Russian strikes cut Kramatorsk gas as Europe seeks truce extension | monday |
| 96 | 17 | news | European intelligence warns Russian sabotage and cyberattacks will intensify in 2027 | thursday |
| 96 | 16 | news | Why Mahamid Arabs are fleeing Niger for Nigeria | thursday |
| 96 | 12 | news | Landslide in Peru leaves 64 dead and blocks an Amazon corridor | thursday |

---

## Recommendations

- 🌾 44 article(s) fit a theme well but score below their per-category quality floor (`min_score_by_category` in `config/limits.json`, falling back to `min_claude_score`=25) and are stranded — see the Stranded Examples table. Consider lowering or adding a floor for those categories so they survive into the podcast pool.

---

_Report generated by `corpus_alignment_report.py` · 1504 articles analysed · 2026-12-26 18:23 UTC_
