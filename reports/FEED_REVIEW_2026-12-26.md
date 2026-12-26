# Feed Scoring & Scrubbing Report

_Generated: 2026-12-26 18:23 UTC_

## Executive Summary

| Metric | Value |
|--------|-------|
| Feeds reviewed | 11 |
| Total articles | 731 |
| Stale articles (>48h) | 574 |
| Scrub pass | ✅ ran |
| Flagged for removal | 0 |
| Scoring model | dimensional Q/R/L composite |


_Note: content_type filtering (fluff/sponsored hard-drop) runs before publication, so those types are absent from feed JSONs by design. The `_score` field here reflects the composite score (0.25·Q + 0.55·R + 0.20·L)._


## Feed Summary

| Feed | Articles | Avg Score | Score Range | Stale | Top Source |
|------|----------|-----------|-------------|-------|------------|
| 🤖 AI/ML & Tech | 91 | 🔴 44.8 | 35–63 | 81 | Business Insider (8) |
| 🌍 Climate & Energy | 53 | 🔴 42.6 | 13–72 | 48 | The Daily Climate (6) |
| 🏛️ Architecture & Design | 25 | 🔴 42.2 | 30–51 | 21 | ArchDaily (18) |
| 🏠 Homelab & DIY | 31 | 🔴 40.0 | 15–62 | 24 | Bambu Lab Community Forum - Latest posts (8) |
| 🌾 Homestead & Hobby Farm | 11 | 🟡 46.8 | 12–60 | 10 | The Western Producer (2) |
| 🏔️ Williams Lake Local | 35 | 🟡 65.0 | 0–100 | 29 | Williams Lake Tribune (11) |
| 📰 General News | 384 | 🟡 54.9 | 0–87 | 273 | Al Jazeera English (92) |
| 🥾 Outdoors & Recreation | 6 | 🔴 24.2 | 12–45 | 6 | New Atlas (2) |
| 🔬 Science | 41 | 🟡 47.0 | 33–61 | 37 | Scientific American (6) |
| 🚀 Sci-Fi & Culture | 4 | 🔴 22.2 | 15–43 | 3 | Needles (1) |
| 🌿 Health & Wellness | 50 | 🔴 42.4 | 16–77 | 42 | ScienceDaily (6) |

---

## Per-Feed Detail

### 🔴 🤖 AI/ML & Tech

- **Articles**: 91 (91 scored)
- **Score**: avg 44.8 | min 35 | max 63
- **Stale** (>48h): 81
- **Avg age**: 82.9h

**Score distribution:**
```
  0–9     │                        0
  10–19   │                        0
  20–29   │                        0
  30–39   │ █████                 15
  40–49   │ ████████████████████  57
  50–59   │ █████                 17
  60–69   │                        2
  70–79   │                        0
  80–89   │                        0
  90–100  │                        0
```

**Sources (top 8):**

| Source | Count | % of feed |
|--------|-------|-----------|
| Business Insider | 8 | 9% |
| TechRadar | 7 | 8% |
| Tom's Hardware | 6 | 7% |
| NYT Business | 4 | 4% |
| TechCrunch | 4 | 4% |
| The Verge | 4 | 4% |
| The Atlantic | 3 | 3% |
| Fast Company | 3 | 3% |

### 🔴 🌍 Climate & Energy

- **Articles**: 53 (53 scored)
- **Score**: avg 42.6 | min 13 | max 72
- **Stale** (>48h): 48
- **Avg age**: 88.2h

**Score distribution:**
```
  0–9     │                        0
  10–19   │                        1
  20–29   │ █                      2
  30–39   │ █████████████         16
  40–49   │ ████████████████████  23
  50–59   │ ██████                 8
  60–69   │ █                      2
  70–79   │                        1
  80–89   │                        0
  90–100  │                        0
```

**Sources (top 8):**

| Source | Count | % of feed |
|--------|-------|-----------|
| The Daily Climate | 6 | 11% |
| New Atlas | 4 | 8% |
| renews.biz | 4 | 8% |
| CleanTechnica | 3 | 6% |
| energynews.biz | 3 | 6% |
| InsideEVs | 3 | 6% |
| Al Jazeera English | 2 | 4% |
| TechRadar | 2 | 4% |

**Low-score articles (≤30):**

- `[ 13]` [Al Jazeera English] Families in DR Congo grieve over Christmas after deadly floods  
  <https://www.aljazeera.com/video/newsfeed/2026/12/26/families-in-dr-congo-grieve-over-christmas-after-deadly-floods?traffic_source=rss>
- `[ 28]` [aljazeera.com] El Niño rains lift Peru landslide toll to 64, sever highway  
  <https://www.aljazeera.com/news/2026/12/25/peru-landslide-death-toll-climbs-to-64-as-rescue-operations-continue>
- `[ 25]` [dagenslantbruk.se] Growers revive heritage grains for local food and climate resilience  
  <https://www.dagenslantbruk.se/ha-r-ska-rdas-kulturspannmajpyl-igen-ska-bli-pasta-bra-d-och-a-l-frajpyn-norrbotten>

### 🔴 🏛️ Architecture & Design

- **Articles**: 25 (25 scored)
- **Score**: avg 42.2 | min 30 | max 51
- **Stale** (>48h): 21
- **Avg age**: 83.7h

**Score distribution:**
```
  0–9     │                        0
  10–19   │                        0
  20–29   │                        0
  30–39   │ ███████████████        9
  40–49   │ ████████████████████  12
  50–59   │ ██████                 4
  60–69   │                        0
  70–79   │                        0
  80–89   │                        0
  90–100  │                        0
```

**Sources (top 8):**

| Source | Count | % of feed |
|--------|-------|-----------|
| ArchDaily | 18 | 72% ⚠️ |
| My Property Life | 1 | 4% |
| Business Insider | 1 | 4% |
| Fast Company | 1 | 4% |
| Popular Mechanics | 1 | 4% |
| Homebuilding & Renovating | 1 | 4% |
| Kottke.org | 1 | 4% |
| Canadian Architect | 1 | 4% |

**Low-score articles (≤30):**

- `[ 30]` [ArchDaily] Populus / Studio Gang  
  <https://www.archdaily.com/1031563/populus-hotel-and-social-hub-studio-gang>
- `[ 30]` [ArchDaily] Alvisi Kirimoto and Perkins&Will Design First Phase of ABF African SOUP School in Uganda  
  <https://www.archdaily.com/1190616/alvisi-kirimoto-and-perkins-and-will-design-first-phase-of-abf-african-soup-school-in-uganda>

### 🔴 🏠 Homelab & DIY

- **Articles**: 31 (31 scored)
- **Score**: avg 40.0 | min 15 | max 62
- **Stale** (>48h): 24
- **Avg age**: 80.7h

**Score distribution:**
```
  0–9     │                        0
  10–19   │ ████████               4
  20–29   │ ██████                 3
  30–39   │ ███████████████        7
  40–49   │ ████████████████████   9
  50–59   │ █████████████          6
  60–69   │ ████                   2
  70–79   │                        0
  80–89   │                        0
  90–100  │                        0
```

**Sources (top 8):**

| Source | Count | % of feed |
|--------|-------|-----------|
| Bambu Lab Community Forum - Latest posts | 8 | 26% |
| Hackaday | 5 | 16% |
| Adafruit Blog | 3 | 10% |
| Tom's Hardware | 2 | 6% |
| XDA Developers | 1 | 3% |
| hackaday.com | 1 | 3% |
| simon42.com | 1 | 3% |
| 3D Printing Industry | 1 | 3% |

**Low-score articles (≤30):**

- `[ 15]` [Bambu Lab Community Forum - Latest posts] Spacemouse support for bambu scan  
  <https://forum.bambulab.com/t/spacemouse-support-for-bambu-scan/264497#post_9>
- `[ 29]` [Tom's Hardware] Buyer opens used MSI GTX 1650 to find double-sided tape ‘cooling’ the VRAM chips  
  <https://www.tomshardware.com/pc-components/gpus/used-msi-geforce-gtx-1650-teardown-uncovers-double-sided-tape-cooling-the-vram-uneven-strips-sit-atop-worn-thermal-pads>
- `[ 27]` [linuxiac.com] KDE terminal adds split panes as Linux desktop tools update  
  <https://linuxiac.com/kdes-kwi-terminal-emulator-gets-its-most-requested-feature/>
- `[ 15]` [Bambu Lab Community Forum - Latest posts] Commission a Designer (Megathread)  
  <https://forum.bambulab.com/t/commission-a-designer-megathread/147510?page=4#post_74>
- `[ 18]` [Bambu Lab Community Forum - Latest posts] X2D cannot fit right hotend after extruder repair  
  <https://forum.bambulab.com/t/x2d-cannot-fit-right-hotend-after-extruder-repair/264913#post_2>
- `[ 24]` [Bambu Lab Community Forum - Latest posts] Smooth building plate?  
  <https://forum.bambulab.com/t/smooth-building-plate/264888#post_4>
- `[ 18]` [Adafruit Blog] Santa’s workshop: a 3D-printed diorama that moves on its own  
  <https://blog.adafruit.com/2026/12/21/santas-workshop-a-3d-printed-diorama-that-moves-on-its-own/>

### 🟡 🌾 Homestead & Hobby Farm

- **Articles**: 11 (11 scored)
- **Score**: avg 46.8 | min 12 | max 60
- **Stale** (>48h): 10
- **Avg age**: 91.6h

**Score distribution:**
```
  0–9     │                        0
  10–19   │ ████                   1
  20–29   │                        0
  30–39   │ ████                   1
  40–49   │ ████████████           3
  50–59   │ ████████████████████   5
  60–69   │ ████                   1
  70–79   │                        0
  80–89   │                        0
  90–100  │                        0
```

**Sources (top 8):**

| Source | Count | % of feed |
|--------|-------|-----------|
| The Western Producer | 2 | 18% |
| The Daily Climate | 2 | 18% |
| elert | 1 | 9% |
| Modern Farmer | 1 | 9% |
| Small Farm Canada | 1 | 9% |
| topagrar.pl | 1 | 9% |
| rosng.ru | 1 | 9% |
| Hobby Farms | 1 | 9% |

**Low-score articles (≤30):**

- `[ 12]` [elert] Merry Newtonmas Everyone!  
  <https://glennelert.us/news/?p=4429>

### 🟡 🏔️ Williams Lake Local

- **Articles**: 35 (35 scored)
- **Score**: avg 65.0 | min 0 | max 100
- **Stale** (>48h): 29
- **Avg age**: 76.0h
- **Local-flagged**: 35 (1 with score=0 via local override)

**Score distribution:**
```
  0–9     │ █                      1
  10–19   │ ███████                4
  20–29   │ ███                    2
  30–39   │                        0
  40–49   │ ███████                4
  50–59   │ █████                  3
  60–69   │ ███                    2
  70–79   │ █                      1
  80–89   │ ████████████████████  11
  90–100  │ ████████████           7
```

**Sources (top 8):**

| Source | Count | % of feed |
|--------|-------|-----------|
| Williams Lake Tribune | 11 | 31% |
| My Cariboo Now | 10 | 29% |
| Cariboo Signals Reviews | 6 | 17% |
| Quesnel Cariboo Observer | 6 | 17% |
| 100 Mile Free Press | 1 | 3% |
| The Tyee | 1 | 3% |

**Low-score articles (≤30):**

- `[  0]` [Cariboo Signals Reviews] Episode Review — Cariboo Local Affairs, December 26, 2026  
  <https://zirnhelt.github.io/curated-podcast-generator/podcasts/reviews/episode-review-2026-12-26.html>
- `[ 18]` [Cariboo Signals Reviews] Episode Review — Wild Spaces & Outdoor Life, December 25, 2026  
  <https://zirnhelt.github.io/curated-podcast-generator/podcasts/reviews/episode-review-2026-12-25.html>
- `[ 20]` [Cariboo Signals Reviews] Episode Review — Indigenous Lands & Innovation, December 24, 2026  
  <https://zirnhelt.github.io/curated-podcast-generator/podcasts/reviews/episode-review-2026-12-24.html>
- `[ 13]` [Cariboo Signals Reviews] Episode Review — Repair Culture & Practical Tech, December 23, 2026  
  <https://zirnhelt.github.io/curated-podcast-generator/podcasts/reviews/episode-review-2026-12-23.html>
- `[ 21]` [My Cariboo Now] Santa Claus is coming to town: NORAD continues tradition of tracking Santa  
  <https://www.mycariboonow.com/318272/news/communty/santa-claus-is-coming-to-town-norad-continues-tradition-of-tracking-santa/>
- `[ 10]` [Cariboo Signals Reviews] Episode Review — Working Lands & Industry, December 22, 2026  
  <https://zirnhelt.github.io/curated-podcast-generator/podcasts/reviews/episode-review-2026-12-22.html>
- `[ 19]` [Cariboo Signals Reviews] Episode Review — Arts, Culture & Digital Storytelling, December 21, 2026  
  <https://zirnhelt.github.io/curated-podcast-generator/podcasts/reviews/episode-review-2026-12-21.html>

### 🟡 📰 General News

- **Articles**: 384 (384 scored)
- **Score**: avg 54.9 | min 0 | max 87
- **Stale** (>48h): 273
- **Avg age**: 72.3h

**Score distribution:**
```
  0–9     │                        3
  10–19   │ ██                    14
  20–29   │ ██                    12
  30–39   │ ███████               45
  40–49   │ ██████████            59
  50–59   │ ████████              48
  60–69   │ ████████████████████ 116
  70–79   │ █████████████         78
  80–89   │ █                      9
  90–100  │                        0
```

**Sources (top 8):**

| Source | Count | % of feed |
|--------|-------|-----------|
| Al Jazeera English | 92 | 24% |
| NYT Top Stories | 51 | 13% |
| NYT Business | 21 | 5% |
| Pique Newsmagazine | 17 | 4% |
| Hackaday | 10 | 3% |
| The Verge | 10 | 3% |
| Scientific American | 8 | 2% |
| WIRED | 8 | 2% |

**Low-score articles (≤30):**

- `[ 30]` [Pique Newsmagazine] An attack by Boko Haram killed 56 Chadian soldiers and some 200 militia members  
  <https://www.piquenewsmagazine.com/world-news/an-attack-by-boko-haram-killed-56-chadian-soldiers-and-some-200-militia-members-13172198>
- `[ 24]` 🔓 [NYT Business] Russian Threats in Europe Are Rising. Companies Want to Defend Themselves.  
  <https://www.nytimes.com/2026/12/25/business/russia-drones-europe-companies-defense.html>
- `[ 30]` [3news.com] Sydney storm disrupts Christmas with 117 km/h gusts and outages  
  <https://3news.com/news/world/australia-christmas-snow-sydney-storm>
- `[ 17]` [Al Jazeera English] Iran war live: US says Iran ‘lying’ about tankers hitting mines in Hormuz  
  <https://www.aljazeera.com/news/liveblog/2026/12/25/iran-war-live-us-says-iran-lying-about-tankers-hitting-mines-in-hormuz?traffic_source=rss>
- `[ 15]` [scmp.com] Russian strikes cut Kramatorsk gas as Europe seeks truce extension  
  <https://www.scmp.com/news/world/russia-central-asia/article/3379294/ukraine-and-russia-trade-blame-over-violations-christmas-truce-begins>
- `[ 12]` [infomoney.com.br] Landslide in Peru leaves 64 dead and blocks an Amazon corridor  
  <https://www.infomoney.com.br/mundo/numero-de-mortos-em-deslizamento-de-terra-no-sul-do-peru-sobe-para-64/>
- `[ 26]` [Al Jazeera English] Explosion hits vehicles in former Kataib Hezbollah stronghold in Iraq  
  <https://www.aljazeera.com/news/2026/12/24/drone-strikes-hit-vehicles-in-former-kataib-hezbollah-stronghold-in-iraq?traffic_source=rss>
- `[ 14]` [africanews.com] Lightning strike kills six at South African football tournament  
  <http://www.africanews.com/2026/12/24/six-dead-after-lightning-strikes-south-africa-football-tournament/>
- `[ 15]` [english.enabbaladi.net] Taxi bombing kills three near Damascus checkpoint  
  <https://english.enabbaladi.net/archives/2026/12/3-killed-7-injured-in-taxi-blast-in-damascuss-mezzeh/>
- `[ 21]` [The Guardian Global Development] ‘We had to put three babies in one incubator’: life, death and hope on a Gaza neonatal ward  
  <https://www.theguardian.com/global-development/2026/dec/24/life-death-hope-on-gaza-neonatal-ward>
- `[ 30]` [straitstimes.com] Singapore police detail 90-minute effort to stop bus before it began ramming vehicles  
  <https://www.straitstimes.com/singapore/courts-crime/fatal-shooting-that-stopped-bus-rampage-came-after-2-hours-of-efforts-to-stop-vehicle>
- `[ 30]` [Al Jazeera English] Saudi forces down missile, drones as Houthis claim hits on energy sites  
  <https://www.aljazeera.com/news/2026/12/24/saudi-forces-down-missile-drones-as-houthis-claim-hits-on-energy-sites?traffic_source=rss>
- `[ 30]` [Al Jazeera English] Finland shoots down flying object, probes suspected airspace violation  
  <https://www.aljazeera.com/news/2026/12/24/finland-shoots-down-flying-object-probes-suspected-airspace-violation?traffic_source=rss>
- `[ 13]` [abc.com.py] Bolivia rescues 26 miners after a flood; one worker died  
  <https://www.abc.com.py/internacionales/2026/12/24/gobierno-confirma-26-mineros-rescatados-y-un-muerto-en-un-yacimiento-inundado-en-bolivia/>
- `[ 20]` [theguardian.com] Russian strike hits Kyiv Red Cross offices as EU condemns attacks  
  <https://www.theguardian.com/world/2026/dec/24/ukraine-war-briefing-russian-strikes-condemned-as-christmas-truce-takes-effect>

### 🔴 🥾 Outdoors & Recreation

- **Articles**: 6 (6 scored)
- **Score**: avg 24.2 | min 12 | max 45
- **Stale** (>48h): 6
- **Avg age**: 85.6h

**Score distribution:**
```
  0–9     │                        0
  10–19   │ ████████████████████   3
  20–29   │ ██████                 1
  30–39   │ ██████                 1
  40–49   │ ██████                 1
  50–59   │                        0
  60–69   │                        0
  70–79   │                        0
  80–89   │                        0
  90–100  │                        0
```

**Sources (top 8):**

| Source | Count | % of feed |
|--------|-------|-----------|
| New Atlas | 2 | 33% |
| Outside Online | 1 | 17% |
| atmtx | 1 | 17% |
| Universe Discovery | 1 | 17% |
| Kottke.org | 1 | 17% |

**Low-score articles (≤30):**

- `[ 12]` [atmtx] Looking Forward, Snake River  
  <https://blog.atmtxphoto.com/2026/12/23/looking-forward-snake-river/>
- `[ 15]` [Universe Discovery] Do Nothing Camping: 2027’s Hottest Trip Has No Plan, No Schedule and No Guilt  
  <https://www.universediscovery.com/do-nothing-camping-trend-2027/>
- `[ 15]` [New Atlas] Zero-pop composite trailer scales teardrop camping to tiny lodge size  
  <https://newatlas.com/camping-trailers/cedar-ridge-altair-large-squaredrop/>
- `[ 20]` [Kottke.org] “Data Is Plural is a newsletter of useful/curious...  
  <https://kottke.org/26/12/0050193-data-is-plural>

### 🟡 🔬 Science

- **Articles**: 41 (41 scored)
- **Score**: avg 47.0 | min 33 | max 61
- **Stale** (>48h): 37
- **Avg age**: 82.4h

**Score distribution:**
```
  0–9     │                        0
  10–19   │                        0
  20–29   │                        0
  30–39   │ ██                     3
  40–49   │ ████████████████████  29
  50–59   │ █████                  8
  60–69   │                        1
  70–79   │                        0
  80–89   │                        0
  90–100  │                        0
```

**Sources (top 8):**

| Source | Count | % of feed |
|--------|-------|-----------|
| Scientific American | 6 | 15% |
| ScienceAlert | 3 | 7% |
| ScienceDaily | 3 | 7% |
| Popular Mechanics | 3 | 7% |
| The Daily Climate | 3 | 7% |
| MIT Technology Review | 2 | 5% |
| MIT News | 2 | 5% |
| Hackaday | 1 | 2% |

### 🔴 🚀 Sci-Fi & Culture

- **Articles**: 4 (4 scored)
- **Score**: avg 22.2 | min 15 | max 43
- **Stale** (>48h): 3
- **Avg age**: 81.8h

**Score distribution:**
```
  0–9     │                        0
  10–19   │ ████████████████████   3
  20–29   │                        0
  30–39   │                        0
  40–49   │ ██████                 1
  50–59   │                        0
  60–69   │                        0
  70–79   │                        0
  80–89   │                        0
  90–100  │                        0
```

**Sources (top 8):**

| Source | Count | % of feed |
|--------|-------|-----------|
| Needles | 1 | 25% |
| The Atlantic | 1 | 25% |
| Adafruit Blog | 1 | 25% |
| Reactor Magazine | 1 | 25% |

**Low-score articles (≤30):**

- `[ 16]` [Needles] OSR Commentary - What Judges Guild Modules Work With Blending City State of the Invincible Overlord into Hyperborea Rpg Campaign & A D200 Random Sword & Sorcery Encounter Table  
  <https://swordsandstitchery.blogspot.com/2026/12/osr-commentary-what-judges-guild.html>
- `[ 15]` [Adafruit Blog] A very 70s Sci-Fi Art Christmas  #ArtTuesday  
  <https://blog.adafruit.com/2026/12/22/a-very-70s-sci-fi-art-christmas-arttuesday/>
- `[ 15]` [Reactor Magazine] Notable Young Adult Science Fiction, Fantasy, and Horror of 2026  
  <https://reactormag.com/notable-young-adult-science-fiction-fantasy-and-horror-of-2026/>

### 🔴 🌿 Health & Wellness

- **Articles**: 50 (50 scored)
- **Score**: avg 42.4 | min 16 | max 77
- **Stale** (>48h): 42
- **Avg age**: 81.1h

**Score distribution:**
```
  0–9     │                        0
  10–19   │                        1
  20–29   │ █                      2
  30–39   │ ███████████           15
  40–49   │ ████████████████████  26
  50–59   │ ███                    4
  60–69   │                        1
  70–79   │                        1
  80–89   │                        0
  90–100  │                        0
```

**Sources (top 8):**

| Source | Count | % of feed |
|--------|-------|-----------|
| ScienceDaily | 6 | 12% |
| medicalxpress.com | 4 | 8% |
| STAT News | 4 | 8% |
| Being Patient | 3 | 6% |
| NYT Well | 3 | 6% |
| ScienceAlert | 3 | 6% |
| NPR Health News | 3 | 6% |
| Psychology Headlines Around the World | 2 | 4% |

**Low-score articles (≤30):**

- `[ 22]` [How-To Geek] I changed a setting and now my Raspberry Pi has a proper sleep mode  
  <https://www.howtogeek.com/changed-setting-raspberry-pi-proper-sleep-mode/>
- `[ 25]` [Cool Tools] Reader Recomendo: Body and Health  
  <https://kk.org/cooltools/reader-recomendo-body-and-health/>
- `[ 16]` 🔓 [Fast Company] Cat food recalled across 17 states over FDA Salmonella contamination fears: Avoid this impacted product  
  <https://www.fastcompany.com/91663595/cat-food-recall-2026-fda-salmonella-chicken-eats-product-list-states>

---

## Scrub Pass Findings

### ⚠️ Borderline but Acceptable (1)

- **[🌍 Climate & Energy]** `score 39` — Tarique Niazi – Why It's So Hard for COPs to Quit Fossil Fuels  
  Note: `clickbait`

---

## Recommendations

- 🕐 **🤖 AI/ML & Tech** has 81 articles older than 48h — verify `feed_retention_days` in `config/limits.json` and that the workflow ran recently.
- 🕐 **🌍 Climate & Energy** has 48 articles older than 48h — verify `feed_retention_days` in `config/limits.json` and that the workflow ran recently.
- 🕐 **🏛️ Architecture & Design** has 21 articles older than 48h — verify `feed_retention_days` in `config/limits.json` and that the workflow ran recently.
- 📊 **🏛️ Architecture & Design** is dominated by **ArchDaily** (18 articles, 72%) — consider lowering `max_per_source` or adding a per-type cap in `config/source_preferences.json`.
- 🕐 **🏠 Homelab & DIY** has 24 articles older than 48h — verify `feed_retention_days` in `config/limits.json` and that the workflow ran recently.
- 🕐 **🌾 Homestead & Hobby Farm** has 10 articles older than 48h — verify `feed_retention_days` in `config/limits.json` and that the workflow ran recently.
- 🕐 **🏔️ Williams Lake Local** has 29 articles older than 48h — verify `feed_retention_days` in `config/limits.json` and that the workflow ran recently.
- 🕐 **📰 General News** has 273 articles older than 48h — verify `feed_retention_days` in `config/limits.json` and that the workflow ran recently.
- ⚠️ **🥾 Outdoors & Recreation** has a low average score (24.2) — consider tightening category rules or raising `min_claude_score` in `config/limits.json`.
- 🕐 **🥾 Outdoors & Recreation** has 6 articles older than 48h — verify `feed_retention_days` in `config/limits.json` and that the workflow ran recently.
- 🕐 **🔬 Science** has 37 articles older than 48h — verify `feed_retention_days` in `config/limits.json` and that the workflow ran recently.
- 🕐 **🌿 Health & Wellness** has 42 articles older than 48h — verify `feed_retention_days` in `config/limits.json` and that the workflow ran recently.

---

_Report generated by `score_scrub_report.py` · 11 feeds · 731 articles · 2026-12-26 18:23 UTC_
