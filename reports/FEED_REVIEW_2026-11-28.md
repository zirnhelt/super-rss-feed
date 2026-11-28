# Feed Scoring & Scrubbing Report

_Generated: 2026-11-28 21:14 UTC_

## Executive Summary

| Metric | Value |
|--------|-------|
| Feeds reviewed | 11 |
| Total articles | 469 |
| Stale articles (>48h) | 372 |
| Scrub pass | ✅ ran |
| Flagged for removal | 0 |
| Scoring model | dimensional Q/R/L composite |


_Note: content_type filtering (fluff/sponsored hard-drop) runs before publication, so those types are absent from feed JSONs by design. The `_score` field here reflects the composite score (0.25·Q + 0.55·R + 0.20·L)._


## Feed Summary

| Feed | Articles | Avg Score | Score Range | Stale | Top Source |
|------|----------|-----------|-------------|-------|------------|
| 🤖 AI/ML & Tech | 85 | 🟡 49.5 | 24–68 | 72 | Tom's Hardware (6) |
| 🌍 Climate & Energy | 57 | 🟡 46.8 | 36–74 | 48 | CleanTechnica (8) |
| 🏛️ Architecture & Design | 25 | 🟡 46.0 | 31–72 | 22 | ArchDaily (17) |
| 🏠 Homelab & DIY | 37 | 🔴 41.8 | 18–66 | 30 | Bambu Lab Community Forum - Latest posts (8) |
| 🌾 Homestead & Hobby Farm | 13 | 🟡 48.5 | 22–64 | 13 | RealAgriculture (6) |
| 🏔️ Williams Lake Local | 52 | 🟡 68.9 | 0–100 | 34 | Williams Lake Tribune (17) |
| 📰 General News | 102 | 🟡 56.9 | 13–82 | 73 | Al Jazeera English (12) |
| 🥾 Outdoors & Recreation | 7 | 🔴 44.7 | 15–75 | 6 | Outside Online (3) |
| 🔬 Science | 38 | 🟡 52.4 | 34–62 | 33 | ScienceDaily (7) |
| 🚀 Sci-Fi & Culture | 3 | 🔴 24.3 | 20–27 | 2 | Android Authority (1) |
| 🌿 Health & Wellness | 50 | 🟡 46.5 | 10–78 | 39 | ScienceDaily (9) |

---

## Per-Feed Detail

### 🟡 🤖 AI/ML & Tech

- **Articles**: 85 (85 scored)
- **Score**: avg 49.5 | min 24 | max 68
- **Stale** (>48h): 72
- **Avg age**: 82.7h

**Score distribution:**
```
  0–9     │                        0
  10–19   │                        0
  20–29   │                        1
  30–39   │                        0
  40–49   │ ████████████████████  46
  50–59   │ █████████████         31
  60–69   │ ███                    7
  70–79   │                        0
  80–89   │                        0
  90–100  │                        0
```

**Sources (top 8):**

| Source | Count | % of feed |
|--------|-------|-----------|
| Tom's Hardware | 6 | 7% |
| Business Insider | 5 | 6% |
| Fast Company | 4 | 5% |
| Gizmodo | 3 | 4% |
| Forbes Innovation | 3 | 4% |
| WIRED | 3 | 4% |
| Neowin | 2 | 2% |
| cybersecuritynews.com | 2 | 2% |

**Low-score articles (≤30):**

- `[ 24]` [TechRadar] 'The path forward is complex': Meta set to rethink its 2030 goal to go net zero as AI data center demands continue to rise  
  <https://www.techradar.com/pro/the-path-forward-is-complex-meta-set-to-rethink-its-2030-goal-to-go-net-zero-as-ai-data-center-demands-continue-to-rise>

### 🟡 🌍 Climate & Energy

- **Articles**: 57 (57 scored)
- **Score**: avg 46.8 | min 36 | max 74
- **Stale** (>48h): 48
- **Avg age**: 83.0h

**Score distribution:**
```
  0–9     │                        0
  10–19   │                        0
  20–29   │                        0
  30–39   │ ███                    7
  40–49   │ ████████████████████  39
  50–59   │ ████                   8
  60–69   │                        1
  70–79   │ █                      2
  80–89   │                        0
  90–100  │                        0
```

**Sources (top 8):**

| Source | Count | % of feed |
|--------|-------|-----------|
| CleanTechnica | 8 | 14% |
| The Tyee | 5 | 9% |
| list.solar | 3 | 5% |
| ABC News | 3 | 5% |
| Resilience.org | 2 | 4% |
| ft.com | 2 | 4% |
| pv-magazine-india.com | 2 | 4% |
| mercomindia.com | 2 | 4% |

### 🟡 🏛️ Architecture & Design

- **Articles**: 25 (25 scored)
- **Score**: avg 46.0 | min 31 | max 72
- **Stale** (>48h): 22
- **Avg age**: 84.3h

**Score distribution:**
```
  0–9     │                        0
  10–19   │                        0
  20–29   │                        0
  30–39   │ █████████              6
  40–49   │ ████████████████████  13
  50–59   │ ███████                5
  60–69   │                        0
  70–79   │ █                      1
  80–89   │                        0
  90–100  │                        0
```

**Sources (top 8):**

| Source | Count | % of feed |
|--------|-------|-----------|
| ArchDaily | 17 | 68% ⚠️ |
| Articles - passivehouseplus.co.uk | 3 | 12% |
| Country Life | 1 | 4% |
| Low-tech Magazine | 1 | 4% |
| Popular Woodworking | 1 | 4% |
| The Tyee | 1 | 4% |
| The Passive House Network | 1 | 4% |

### 🔴 🏠 Homelab & DIY

- **Articles**: 37 (37 scored)
- **Score**: avg 41.8 | min 18 | max 66
- **Stale** (>48h): 30
- **Avg age**: 83.4h

**Score distribution:**
```
  0–9     │                        0
  10–19   │ █                      1
  20–29   │ ██████████             6
  30–39   │ ███████████            7
  40–49   │ ████████████████████  12
  50–59   │ █████████████          8
  60–69   │ █████                  3
  70–79   │                        0
  80–89   │                        0
  90–100  │                        0
```

**Sources (top 8):**

| Source | Count | % of feed |
|--------|-------|-----------|
| Bambu Lab Community Forum - Latest posts | 8 | 22% |
| Hackaday | 6 | 16% |
| Popular Woodworking | 3 | 8% |
| XDA Developers | 2 | 5% |
| 9M2PJU | 2 | 5% |
| Automated Home | 2 | 5% |
| All3DP | 1 | 3% |
| 3D Printing Industry | 1 | 3% |

**Low-score articles (≤30):**

- `[ 24]` [Bambu Lab Community Forum - Latest posts] I ordered a minute after release…  
  <https://forum.bambulab.com/t/i-ordered-a-minute-after-release/263420#post_13>
- `[ 22]` [Bambu Lab Community Forum - Latest posts] Bambu Lab Shipping Delay - December 20th Update  
  <https://forum.bambulab.com/t/bambu-lab-shipping-delay-december-20th-update/122145?page=62#post_1311>
- `[ 18]` [heise.de] TP-Link launches Tapo indoor camera with touchscreen and video calling for $150  
  <https://www.heise.de/bestenlisten/testbericht/ueberwachungskamera-tapo-c660-im-test-rundumblick-ohne-steckdose-und-abo/bfnx6q4>
- `[ 22]` [smarthomeassistent.de] FRITZ! expands FRITZ!OS 8.54 beta testing to four more DSL routers  
  <https://www.smarthomeassistent.de/fritzbox-7690-7590-fritzos-8-54-labor/>
- `[ 22]` [Bambu Lab Community Forum - Latest posts] P3C Toolbox  
  <https://forum.bambulab.com/t/p3c-toolbox/263309#post_13>
- `[ 30]` [pablo.fail] Note VI: Thirty-six snippets for life on runv  
  <https://pablo.fail/note-vi-runv-snippets>
- `[ 28]` [kolee@kolee.kr Kolee] How to Run a Script When Your Mac Wakes from Sleep  
  <https://kolee.kr/blog/run-script-when-mac-wakes-from-sleep>
- `[ 25]` [linuxtoday.com] Ubuntu 27.04 daily builds available ahead of April 2027 release  
  <https://www.linuxtoday.com/blog/ubuntu-27-04-tenacious-t-rex-daily-builds-are-now-available-for-download/>

### 🟡 🌾 Homestead & Hobby Farm

- **Articles**: 13 (13 scored)
- **Score**: avg 48.5 | min 22 | max 64
- **Stale** (>48h): 13
- **Avg age**: 89.2h

**Score distribution:**
```
  0–9     │                        0
  10–19   │                        0
  20–29   │ █████                  1
  30–39   │ ███████████████        3
  40–49   │ ██████████             2
  50–59   │ ███████████████        3
  60–69   │ ████████████████████   4
  70–79   │                        0
  80–89   │                        0
  90–100  │                        0
```

**Sources (top 8):**

| Source | Count | % of feed |
|--------|-------|-----------|
| RealAgriculture | 6 | 46% ⚠️ |
| tygodnik-rolniczy.pl | 1 | 8% |
| agri-mutuel.com | 1 | 8% |
| Small Farm Canada | 1 | 8% |
| AgWeb | 1 | 8% |
| gazetadeagricultura.info | 1 | 8% |
| Larry Coble | 1 | 8% |
| Civil Eats | 1 | 8% |

**Low-score articles (≤30):**

- `[ 22]` [gazetadeagricultura.info] Romania signs sheep export certificates, but restrictions still block trade  
  <https://gazetadeagricultura.info/ansvsa/romania-semneaza-certificatele-sanitar-veterinare-cu-iordania>

### 🟡 🏔️ Williams Lake Local

- **Articles**: 52 (52 scored)
- **Score**: avg 68.9 | min 0 | max 100
- **Stale** (>48h): 34
- **Avg age**: 66.4h
- **Local-flagged**: 52 (1 with score=0 via local override)

**Score distribution:**
```
  0–9     │ █                      1
  10–19   │ ██████                 4
  20–29   │ █                      1
  30–39   │ ███                    2
  40–49   │                        0
  50–59   │ ███████████            7
  60–69   │ ███████████            7
  70–79   │ ████████████████████  12
  80–89   │ ███████████            7
  90–100  │ ██████████████████    11
```

**Sources (top 8):**

| Source | Count | % of feed |
|--------|-------|-----------|
| Williams Lake Tribune | 17 | 33% |
| 100 Mile Free Press | 11 | 21% |
| My Cariboo Now | 10 | 19% |
| Quesnel Cariboo Observer | 7 | 13% |
| Cariboo Signals Reviews | 6 | 12% |
| BC Wildfire Service | 1 | 2% |

**Low-score articles (≤30):**

- `[  0]` [Cariboo Signals Reviews] Episode Review — Cariboo Local Affairs, November 28, 2026  
  <https://zirnhelt.github.io/curated-podcast-generator/podcasts/reviews/episode-review-2026-11-28.html>
- `[ 15]` [Cariboo Signals Reviews] Episode Review — Wild Spaces & Outdoor Life, November 27, 2026  
  <https://zirnhelt.github.io/curated-podcast-generator/podcasts/reviews/episode-review-2026-11-27.html>
- `[ 18]` [Cariboo Signals Reviews] Episode Review — Indigenous Lands & Innovation, November 26, 2026  
  <https://zirnhelt.github.io/curated-podcast-generator/podcasts/reviews/episode-review-2026-11-26.html>
- `[ 15]` [Cariboo Signals Reviews] Episode Review — Repair Culture & Practical Tech, November 25, 2026  
  <https://zirnhelt.github.io/curated-podcast-generator/podcasts/reviews/episode-review-2026-11-25.html>
- `[ 18]` [Cariboo Signals Reviews] Episode Review — Working Lands & Industry, November 24, 2026  
  <https://zirnhelt.github.io/curated-podcast-generator/podcasts/reviews/episode-review-2026-11-24.html>
- `[ 20]` [Cariboo Signals Reviews] Episode Review — Arts, Culture & Digital Storytelling, November 23, 2026  
  <https://zirnhelt.github.io/curated-podcast-generator/podcasts/reviews/episode-review-2026-11-23.html>

### 🟡 📰 General News

- **Articles**: 102 (101 scored)
- **Score**: avg 56.9 | min 13 | max 82
- **Stale** (>48h): 73
- **Avg age**: 74.8h

**Score distribution:**
```
  0–9     │                        0
  10–19   │ █                      4
  20–29   │ ██                     7
  30–39   │ ██                     5
  40–49   │ █                      4
  50–59   │ █████                 13
  60–69   │ ████████████████████  49
  70–79   │ ██████                17
  80–89   │                        2
  90–100  │                        0
```

**Sources (top 8):**

| Source | Count | % of feed |
|--------|-------|-----------|
| Al Jazeera English | 12 | 12% |
| NYT Top Stories | 9 | 9% |
| My Cariboo Now | 7 | 7% |
| NYT Business | 6 | 6% |
| WIRED | 6 | 6% |
| The Tyee | 5 | 5% |
| Hackaday | 4 | 4% |
| Williams Lake Tribune | 4 | 4% |

**Low-score articles (≤30):**

- `[ 18]` [Pique Newsmagazine] Taiwan holds elections to choose mayors and other local leaders as China looks on  
  <https://www.piquenewsmagazine.com/world-news/taiwan-holds-elections-to-choose-mayors-and-other-local-leaders-as-china-looks-on-13070161>
- `[ 19]` [Al Jazeera English] Why are families going hungry in northern Yemen even where food is on sale?  
  <https://www.aljazeera.com/economy/2026/11/27/why-are-families-going-hungry-in-northern-yemen-even-where-food-is-on-sale?traffic_source=rss>
- `[ 20]` [The Guardian Global Development] Thousands of girls and women report bleeding and miscarriages after French police use of teargas  
  <https://www.theguardian.com/global-development/2026/nov/27/thousands-of-girls-and-women-report-bleeding-and-miscarriages-after-french-police-use-of-teargas>
- `[ 22]` [politico.eu] EU budget talks collapse after seven net contributors skip sessions  
  <https://www.politico.eu/article/eu-budget-summit-walkout-antonio-costa-leaves-one-month-negotiations-drama/>
- `[ 13]` [Al Jazeera English] Israeli settlers damage Palestinian family’s homes in West Bank attack  
  <https://www.aljazeera.com/news/2026/11/26/israeli-settlers-damage-palestinian-familys-homes-in-west-bank-attack?traffic_source=rss>
- `[ 21]` [Al Jazeera English] The Gambia election: Can the next president deliver on a decade of promise  
  <https://www.aljazeera.com/news/2026/11/25/the-gambia-election-can-the-next-president-deliver-on-a-decade-of-promise?traffic_source=rss>
- `[ 23]` [allafrica.com] Somalia orders UAE ambassador out within 72 hours in diplomatic rift  
  <https://allafrica.com/stories/202611250057.html>
- `[ 25]` [Al Jazeera English] UK warns companies of potential Russian sabotage threat  
  <https://www.aljazeera.com/news/2026/11/25/uk-warns-companies-of-potential-russian-sabotage-threat?traffic_source=rss>
- `[ 18]` [eldia.com.do] Car bomb in Villavicencio leaves more than 20 injured on anniversary of peace deal  
  <https://eldia.com.do/al-cumplir-diez-anos-de-acuerdos-de-paz-colombia-sufre-fuerte-atentado/>
- `[ 25]` [arynews.tv] China and India set Russian oil import records as demand shifts  
  <https://arynews.tv/china-india-set-for-record-russian-oil-imports-in-2026>
- `[ 22]` [thenationalnews.com] Black Sea attacks threaten grain routes as shipping costs rise  
  <https://www.thenationalnews.com/news/2026/11/23/un-warns-black-sea-drone-attacks-threaten-food-exports-as-russia-ukraine-war-widens/>

### 🔴 🥾 Outdoors & Recreation

- **Articles**: 7 (7 scored)
- **Score**: avg 44.7 | min 15 | max 75
- **Stale** (>48h): 6
- **Avg age**: 80.0h

**Score distribution:**
```
  0–9     │                        0
  10–19   │ ██████                 1
  20–29   │                        0
  30–39   │ ██████                 1
  40–49   │ ████████████████████   3
  50–59   │ ██████                 1
  60–69   │                        0
  70–79   │ ██████                 1
  80–89   │                        0
  90–100  │                        0
```

**Sources (top 8):**

| Source | Count | % of feed |
|--------|-------|-----------|
| Outside Online | 3 | 43% |
| New Atlas | 1 | 14% |
| My Cariboo Now | 1 | 14% |
| Live for the Outdoors (Country Walking) | 1 | 14% |
| pv-magazine.com | 1 | 14% |

**Low-score articles (≤30):**

- `[ 15]` [New Atlas] Futuristic camper pod tows as a blissfully cozy home theater lounge  
  <https://newatlas.com/camping-trailers/karoo-adventure-camping-trailer-prelaunch/>
- `[ 30]` [pv-magazine.com] Chinese maker brings foldable off-grid solar EV charger to Australia  
  <https://www.pv-magazine.com/2026/11/24/gaotu-unveils-foldable-off-grid-solar-ev-charger/>

### 🟡 🔬 Science

- **Articles**: 38 (38 scored)
- **Score**: avg 52.4 | min 34 | max 62
- **Stale** (>48h): 33
- **Avg age**: 84.8h

**Score distribution:**
```
  0–9     │                        0
  10–19   │                        0
  20–29   │                        0
  30–39   │ █                      1
  40–49   │ ███████████           11
  50–59   │ ████████████████████  20
  60–69   │ ██████                 6
  70–79   │                        0
  80–89   │                        0
  90–100  │                        0
```

**Sources (top 8):**

| Source | Count | % of feed |
|--------|-------|-----------|
| ScienceDaily | 7 | 18% |
| science.org | 3 | 8% |
| WIRED | 3 | 8% |
| Nautilus | 2 | 5% |
| FOSSIL HUNTRESS | 1 | 3% |
| Scientific American | 1 | 3% |
| MIT News | 1 | 3% |
| STAT News | 1 | 3% |

### 🔴 🚀 Sci-Fi & Culture

- **Articles**: 3 (3 scored)
- **Score**: avg 24.3 | min 20 | max 27
- **Stale** (>48h): 2
- **Avg age**: 77.6h

**Score distribution:**
```
  0–9     │                        0
  10–19   │                        0
  20–29   │ ████████████████████   3
  30–39   │                        0
  40–49   │                        0
  50–59   │                        0
  60–69   │                        0
  70–79   │                        0
  80–89   │                        0
  90–100  │                        0
```

**Sources (top 8):**

| Source | Count | % of feed |
|--------|-------|-----------|
| Android Authority | 1 | 33% |
| Toms Guide | 1 | 33% |
| Dave Hook | 1 | 33% |

**Low-score articles (≤30):**

- `[ 20]` [Android Authority] Gemini ran my errands on the Pixel 10 like I was in a sci-fi movie  
  <https://www.androidauthority.com/gemini-screen-automation-pixel-10-test-3740565/>
- `[ 27]` [Toms Guide] ‘Blade Runner 2099’ brings one of my favorite sci-fi universes to Prime Video — so why am I feeling frustrated?  
  <https://www.tomsguide.com/entertainment/prime-video/blade-runner-2099-brings-one-of-my-favorite-sci-fi-universes-to-prime-video-so-why-am-i-feeling-frustrated>
- `[ 26]` [Dave Hook] “River of Bones and Other Stories”, a collection by Rebecca Roanhorse, 2026 Saga Press  
  <https://adeeplookbydavehook.wordpress.com/2026/11/23/river-of-bones-and-other-stories-a-collection-by-rebecca-roanhorse-2026-saga-press/>

### 🟡 🌿 Health & Wellness

- **Articles**: 50 (50 scored)
- **Score**: avg 46.5 | min 10 | max 78
- **Stale** (>48h): 39
- **Avg age**: 80.6h

**Score distribution:**
```
  0–9     │                        0
  10–19   │ █                      2
  20–29   │                        0
  30–39   │ ███                    5
  40–49   │ ████████████████████  27
  50–59   │ ████████              11
  60–69   │ █                      2
  70–79   │ ██                     3
  80–89   │                        0
  90–100  │                        0
```

**Sources (top 8):**

| Source | Count | % of feed |
|--------|-------|-----------|
| ScienceDaily | 9 | 18% |
| Being Patient | 4 | 8% |
| Global News | 3 | 6% |
| STAT News | 3 | 6% |
| ScienceAlert | 3 | 6% |
| KFF Health News | 3 | 6% |
| Williams Lake Tribune | 2 | 4% |
| Fast Company | 2 | 4% |

**Low-score articles (≤30):**

- `[ 10]` [RealAgriculture] Keeping safety up to speed with evolving tech | Farm Safety Roundup, Ep 22  
  <https://www.realagriculture.com/2026/11/keeping-safety-up-to-speed-with-evolving-tech-farm-safety-roundup-ep-22/>
- `[ 10]` [ScienceDaily] New gum disease treatment kills bad bacteria while sparing the good  
  <https://www.sciencedaily.com/releases/2026/11/261123005356.htm>

---

## Scrub Pass Findings

✅ **Nothing flagged.** All borderline articles reviewed by Claude Haiku — no sports, celebrity, deal, or advice-column content detected.

---

## Recommendations

- 🕐 **🤖 AI/ML & Tech** has 72 articles older than 48h — verify `feed_retention_days` in `config/limits.json` and that the workflow ran recently.
- 🕐 **🌍 Climate & Energy** has 48 articles older than 48h — verify `feed_retention_days` in `config/limits.json` and that the workflow ran recently.
- 🕐 **🏛️ Architecture & Design** has 22 articles older than 48h — verify `feed_retention_days` in `config/limits.json` and that the workflow ran recently.
- 📊 **🏛️ Architecture & Design** is dominated by **ArchDaily** (17 articles, 68%) — consider lowering `max_per_source` or adding a per-type cap in `config/source_preferences.json`.
- 🕐 **🏠 Homelab & DIY** has 30 articles older than 48h — verify `feed_retention_days` in `config/limits.json` and that the workflow ran recently.
- 🕐 **🌾 Homestead & Hobby Farm** has 13 articles older than 48h — verify `feed_retention_days` in `config/limits.json` and that the workflow ran recently.
- 📊 **🌾 Homestead & Hobby Farm** is dominated by **RealAgriculture** (6 articles, 46%) — consider lowering `max_per_source` or adding a per-type cap in `config/source_preferences.json`.
- 🕐 **🏔️ Williams Lake Local** has 34 articles older than 48h — verify `feed_retention_days` in `config/limits.json` and that the workflow ran recently.
- 🕐 **📰 General News** has 73 articles older than 48h — verify `feed_retention_days` in `config/limits.json` and that the workflow ran recently.
- 🕐 **🥾 Outdoors & Recreation** has 6 articles older than 48h — verify `feed_retention_days` in `config/limits.json` and that the workflow ran recently.
- 🕐 **🔬 Science** has 33 articles older than 48h — verify `feed_retention_days` in `config/limits.json` and that the workflow ran recently.
- 🕐 **🌿 Health & Wellness** has 39 articles older than 48h — verify `feed_retention_days` in `config/limits.json` and that the workflow ran recently.

---

_Report generated by `score_scrub_report.py` · 11 feeds · 469 articles · 2026-11-28 21:14 UTC_
