# Cache Corpus Alignment Report

_Generated: 2026-12-05 21:31 UTC_

## Executive Summary

| Metric | Value |
|--------|-------|
| Articles analysed | 1355 |
| Articles missing theme-score data (skipped) | 156 |
| Direct-qualify (upstream score gates them in for their best theme) | 1303 |
| Rescue-dependent (good theme fit, upstream below day minimum) | 34 |
| Stranded (good theme fit, upstream below per-category quality floor — never bankable) | 18 |
| Filler (upstream ≥ 50 but best theme fit < 30 for ALL 7 themes) | 8 (1% of corpus) |


**Interpretation:** *Filler* articles clear a quality bar on upstream interest score alone and so are eligible to be picked for whichever day's bucket they happen to score (marginally) highest on — even though that score reflects a poor fit for every theme. *Stranded* and *rescue-dependent* articles are the mirror problem: content that fits a theme well but is filtered out (or only conditionally rescued) because the upstream score underrates it.


**Content type breakdown** (fluff/sponsored are hard-dropped before articles enter this cache; their absence here is expected):

| Content type | Count |
|-------------|-------|
| None | 771 |
| analysis | 377 |
| breaking | 169 |
| feature | 115 |
| opinion | 46 |
| recap | 19 |
| wire | 7 |
| fluff | 4 |
| news | 3 |


## Per-Category: Upstream Score vs. Best Theme Fit

| Category | n | Avg upstream score | Avg best-theme-fit | Δ (theme − upstream) | Direct | Rescue | Stranded | Filler |
|----------|---|---------------------|---------------------|----------------------|--------|--------|----------|--------|
| news | 867 | 47.9 | 79.0 | +31.1 | 827 | 24 | 16 | 7 |
| ai-tech | 154 | 43.7 | 67.7 | +24.0 | 149 | 4 | 1 | 0 |
| science | 103 | 44.0 | 78.7 | +34.7 | 102 | 0 | 1 | 0 |
| wellness | 79 | 46.0 | 72.8 | +26.8 | 79 | 0 | 0 | 1 |
| climate | 73 | 44.0 | 80.8 | +36.7 | 70 | 3 | 0 | 0 |
| local | 28 | 69.1 | 98.7 | +29.6 | 28 | 0 | 0 | 0 |
| homelab | 24 | 47.1 | 77.8 | +30.7 | 24 | 0 | 0 | 0 |
| design | 13 | 41.1 | 74.1 | +33.0 | 11 | 2 | 0 | 0 |
| homestead | 11 | 58.4 | 96.0 | +37.6 | 11 | 0 | 0 | 0 |
| outdoors | 3 | 37.3 | 72.3 | +35.0 | 2 | 1 | 0 | 0 |

A large negative Δ means the upstream interest score runs well ahead of how well that category's articles actually fit any of the 7 themes — a signal that the upstream score for that category may be inflated relative to its real bucket value (e.g. via the local-priority override, or a permissive `news` baseline).


## Theme Coverage Across the Corpus

Distribution of each theme's fit score across **all** 1355 corpus articles (not just that day's primary categories — theme scoring is run against the whole pool):

| Day | Theme | Avg fit | Max fit | ≥ holdover | ≥ min_score |
|-----|-------|---------|---------|------------|-------------|
| Monday | Arts, Culture & Digital Storytelling | 47.5 | 100 | 1121 | 894 |
| Tuesday | Working Lands & Industry | 45.1 | 100 | 1008 | 813 |
| Wednesday | Repair Culture & Practical Tech | 47.5 | 100 | 1158 | 961 |
| Thursday | Indigenous Lands & Innovation | 44.6 | 100 | 1103 | 840 |
| Friday | Wild Spaces & Outdoor Life | 48.7 | 100 | 1177 | 983 |
| Saturday | Cariboo Local Affairs | 48.9 | 100 | 1216 | 1094 |
| Sunday | Science, Wonder & the Natural World | 49.1 | 100 | 1139 | 979 |

## Per-Theme-Day Candidacy

For each day's theme, counts of corpus articles whose **theme-fit score** clears that day's `holdover_threshold`, broken down by how the upstream score would treat them.

| Day | Theme | min_score | holdover | Theme-qualified | Direct (upstream OK) | Rescue-dependent | Unreachable (upstream < min_claude_score) |
|-----|-------|-----------|----------|-----------------|------------------------|------------------|----------------------------------------------|
| Monday | Arts, Culture & Digital Storytelling | 28 | 15 | 894 | 1083 | 26 | 12 |
| Tuesday | Working Lands & Industry | 30 | 15 | 813 | 953 | 38 | 17 |
| Wednesday | Repair Culture & Practical Tech | 28 | 12 | 961 | 1119 | 28 | 11 |
| Thursday | Indigenous Lands & Innovation | 25 | 12 | 840 | 1066 | 21 | 16 |
| Friday | Wild Spaces & Outdoor Life | 28 | 12 | 983 | 1143 | 27 | 7 |
| Saturday | Cariboo Local Affairs | 18 | 8 | 1094 | 1207 | 1 | 8 |
| Sunday | Science, Wonder & the Natural World | 28 | 15 | 979 | 1108 | 24 | 7 |

'Unreachable' articles fit a theme well but score below `min_claude_score` overall, so the rescue mechanism in `route_articles_to_best_themes` / `generate_podcast_feed` never sees them — they're filtered out before theme routing runs at all.


---

## Filler Examples (clears upstream gate, fits no theme)

Top 12 by upstream score — these are the articles most likely to be picked for a bucket on the strength of upstream score alone, despite scoring below 30 on every one of the 7 daily themes:

| Upstream | Best theme fit | Category | Title |
|---|---|---|---|
| 57 | 29 | wellness | The Competencies That Will Define Healthcare’s Episode-Based Payment Era |
| 55 | 10 | news | TorchCodec 1.0: The Media Layer of PyTorch |
| 53 | 28 | news | Women behind the lens: ‘It shows what it means to be young in Nigeria, striving despite the odds’ |
| 52 | 29 | news | The Molecular Secrets of the Water Bear’s Remarkable Resilience |
| 52 | 23 | news | Turmeric supplements may not relieve arthritis pain after all |
| 50 | 28 | news | The keys to the good life, with GDP in neutral |
| 50 | 27 | news | When Smells Cross Language Barriers |
| 50 | 24 | news | The Shape of Production: 6 Unbuilt Projects for Food and Energy |

## Rescue-Dependent Examples (good fit, conditional inclusion)

Top 12 by theme-fit score — these only make it into a bucket via the holdover-rescue path, not because the upstream score recognised their relevance:

| Best theme fit | Upstream | Category | Title | Best-fit day |
|---|---|---|---|---|
| 99 | 22 | design | Electric Studio by Sony Music / Ewa Latoszek Architecture | monday |
| 99 | 19 | climate | GWPF challenges BBC over distressing children’s climate film | friday |
| 97 | 25 | news | Israel approves pilot entry of foreign forces into Gaza to disarm Hamas | friday |
| 97 | 22 | news | Before the UN selects Lana Nusseibeh as secretary general, it should hear from Sudanese survivors | Niemat Ahmadi | thursday |
| 96 | 26 | news | UN report says Israeli campaign razed 60 Lebanese villages | tuesday |
| 95 | 28 | news | Hamburg tribunal rejects Argentine bid to freeze UK-backed Falklands oil project | tuesday |
| 92 | 21 | news | The Nolan Wells Blackout | wednesday |
| 91 | 24 | news | Pedro Sánchez Loses Re-Election in Spain to Conservatives | monday |
| 91 | 22 | news | Documents implicate two Costa Rican officials in migration ban on Albanese | tuesday |
| 91 | 21 | news | Iraqi Kurdish security forces abduct, torture journalist in Erbil | monday |
| 91 | 20 | news | Iran says three tankers struck mines in Strait of Hormuz | tuesday |
| 90 | 26 | news | Israel has destroyed or damaged 98% of schools in Gaza, says Israeli rights group | wednesday |

## Stranded Examples (good fit, never bankable)

Articles scoring ≥ a day's holdover threshold on theme fit, but below their category's quality floor (`min_score_by_category`, falling back to `min_claude_score`=25) upstream — these are filtered out before theme routing ever considers them:

| Best theme fit | Upstream | Category | Title | Best-fit day |
|---|---|---|---|---|
| 100 | 16 | news | Conservation chief arrested after elephant tusks and lion pelt found in armory | friday |
| 98 | 19 | news | ICC prosecutors name eight alleged drug-war co-perpetrators before Duterte trial | friday |
| 96 | 19 | news | Spain’s far-right Vox leader celebrates Sanchez defeat | thursday |
| 96 | 12 | news | Israel dismantles six West Bank settler outposts, arrests 13 | monday |
| 94 | 19 | news | France strike puts wages and students’ futures in the spotlight | monday |
| 93 | 14 | news | Four children among 23 migrants found dead after boat sinks off Tunisia | tuesday |
| 92 | 17 | news | Police disrupt, make arrests at Toronto event allegedly organized by terrorist entity | wednesday |
| 92 | 16 | news | Lebanon weighs extradition to France after detaining Assad-era general | friday |
| 89 | 17 | news | Netanyahu offers Eisenkot first term as prime minister in unity government bid | tuesday |
| 89 | 16 | news | Salvadoran prosecutor's office raises charges against 563 gang members to 19,423 | friday |
| 89 | 16 | news | Iraqi and Kurdish leaders agree to resolve three of four disputes | friday |
| 87 | 23 | science | Falcon 9 launches 11,000 pounds of cargo to International Space Station | tuesday |

---

## Recommendations

- 🌾 18 article(s) fit a theme well but score below their per-category quality floor (`min_score_by_category` in `config/limits.json`, falling back to `min_claude_score`=25) and are stranded — see the Stranded Examples table. Consider lowering or adding a floor for those categories so they survive into the podcast pool.

---

_Report generated by `corpus_alignment_report.py` · 1355 articles analysed · 2026-12-05 21:31 UTC_
