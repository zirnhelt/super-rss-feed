# Feed Scoring & Scrubbing Report

_Generated: 2026-12-19 17:54 UTC_

## Executive Summary

| Metric | Value |
|--------|-------|
| Feeds reviewed | 11 |
| Total articles | 853 |
| Stale articles (>48h) | 613 |
| Scrub pass | ✅ ran |
| Flagged for removal | 1 |
| Scoring model | dimensional Q/R/L composite |


_Note: content_type filtering (fluff/sponsored hard-drop) runs before publication, so those types are absent from feed JSONs by design. The `_score` field here reflects the composite score (0.25·Q + 0.55·R + 0.20·L)._


## Feed Summary

| Feed | Articles | Avg Score | Score Range | Stale | Top Source |
|------|----------|-----------|-------------|-------|------------|
| 🤖 AI/ML & Tech | 102 | 🟡 46.0 | 32–63 | 82 | TechRadar (9) |
| 🌍 Climate & Energy | 70 | 🔴 42.9 | 8–74 | 59 | The Daily Climate (16) |
| 🏛️ Architecture & Design | 27 | 🔴 37.1 | 20–59 | 23 | ArchDaily (18) |
| 🏠 Homelab & DIY | 53 | 🔴 43.1 | 15–62 | 43 | Bambu Lab Community Forum - Latest posts (7) |
| 🌾 Homestead & Hobby Farm | 15 | 🟡 48.1 | 18–66 | 8 | Hobby Farms (5) |
| 🏔️ Williams Lake Local | 62 | 🟢 70.8 | 0–100 | 35 | Williams Lake Tribune (20) |
| 📰 General News | 402 | 🟡 55.8 | 0–83 | 271 | Al Jazeera English (74) |
| 🥾 Outdoors & Recreation | 6 | 🔴 38.5 | 22–60 | 2 | Outside Online (2) |
| 🔬 Science | 49 | 🟡 47.9 | 22–63 | 39 | ScienceDaily (9) |
| 🚀 Sci-Fi & Culture | 6 | 🔴 24.3 | 15–39 | 5 | Edge (GamesRadar) (2) |
| 🌿 Health & Wellness | 61 | 🔴 42.6 | 25–78 | 46 | ScienceDaily (8) |

---

## Per-Feed Detail

### 🟡 🤖 AI/ML & Tech

- **Articles**: 102 (102 scored)
- **Score**: avg 46.0 | min 32 | max 63
- **Stale** (>48h): 82
- **Avg age**: 82.4h

**Score distribution:**
```
  0–9     │                        0
  10–19   │                        0
  20–29   │                        0
  30–39   │ ████                  13
  40–49   │ ████████████████████  65
  50–59   │ ██████                21
  60–69   │                        3
  70–79   │                        0
  80–89   │                        0
  90–100  │                        0
```

**Sources (top 8):**

| Source | Count | % of feed |
|--------|-------|-----------|
| TechRadar | 9 | 9% |
| NYT Business | 7 | 7% |
| Forbes Innovation | 6 | 6% |
| Fast Company | 6 | 6% |
| Tom's Hardware | 6 | 6% |
| STAT News | 3 | 3% |
| WIRED | 3 | 3% |
| TechCrunch | 3 | 3% |

### 🔴 🌍 Climate & Energy

- **Articles**: 70 (70 scored)
- **Score**: avg 42.9 | min 8 | max 74
- **Stale** (>48h): 59
- **Avg age**: 87.6h

**Score distribution:**
```
  0–9     │ █                      2
  10–19   │                        0
  20–29   │ ██                     5
  30–39   │ ██████████            17
  40–49   │ ████████████████████  34
  50–59   │ ████                   7
  60–69   │ ██                     4
  70–79   │                        1
  80–89   │                        0
  90–100  │                        0
```

**Sources (top 8):**

| Source | Count | % of feed |
|--------|-------|-----------|
| The Daily Climate | 16 | 23% |
| CleanTechnica | 7 | 10% |
| phys.org | 3 | 4% |
| Fast Company | 3 | 4% |
| canarymedia.com | 2 | 3% |
| ScienceDaily | 2 | 3% |
| theguardian.com | 2 | 3% |
| The Tyee | 2 | 3% |

**Low-score articles (≤30):**

- `[ 30]` [CleanTechnica] Are Tesla & Rivian Competing for the Same Pie or Growing the Pie Party?  
  <https://cleantechnica.com/2026/12/15/are-tesla-rivian-competing-for-the-same-pie-or-growing-the-pie-party/>
- `[  8]` 🔓 [Fast Company] High levels of ‘forever chemicals’ filled Los Angeles homes long after the 2025 fires stopped burning  
  <https://www.fastcompany.com/91657977/high-levels-of-forever-chemicals-filled-los-angeles-homes-long-after-the-2025-fires-stopped-burning>
- `[ 27]` [The Tyee] Yes, Carney Predicts Climate Catastrophe  
  <https://thetyee.ca/Analysis/2026/12/15/Carney-Predicts-Climate-Catastrophe/>
- `[ 29]` [theguardian.com] Cross-party MPs urge Burnham to brief public on climate crisis  
  <https://www.theguardian.com/environment/2026/dec/15/calls-for-burnham-covid-style-briefing-climate-crisis>
- `[ 28]` [ogj.com] Serica targets decades of output from BP’s North Sea hubs  
  <https://www.ogj.com/general-interest/companies/news/55424867/serica-energy-to-acquire-bp-north-sea-business-for-up-to-36-billion>
- `[ 24]` 🔓 [Scientific American] Unpacking America’s measles crisis and new evidence of climate’s health toll  
  <https://www.scientificamerican.com/podcast/episode/unpacking-americas-measles-crisis-and-new-evidence-of-climates-health-toll/>
- `[  9]` [ScienceDaily] 45,000-year-old bones reveal we may have had ancient human diets all wrong  
  <https://www.sciencedaily.com/releases/2026/12/261213004658.htm>
- `[ 22]` [ArchDaily] Bee Hive Residence / Wallmakers  
  <https://www.archdaily.com/1190081/bee-hive-residence-wallmakers>

### 🔴 🏛️ Architecture & Design

- **Articles**: 27 (27 scored)
- **Score**: avg 37.1 | min 20 | max 59
- **Stale** (>48h): 23
- **Avg age**: 84.3h

**Score distribution:**
```
  0–9     │                        0
  10–19   │                        0
  20–29   │ █████████              5
  30–39   │ ██████████████████    10
  40–49   │ ████████████████████  11
  50–59   │ █                      1
  60–69   │                        0
  70–79   │                        0
  80–89   │                        0
  90–100  │                        0
```

**Sources (top 8):**

| Source | Count | % of feed |
|--------|-------|-----------|
| ArchDaily | 18 | 67% ⚠️ |
| 3D Printing Industry | 1 | 4% |
| Adafruit Blog | 1 | 4% |
| Small Wooden House Plans | Micro Cabin Plans | Garden Shed Plans | Cottage Blueprints | 1 | 4% |
| Articles - passivehouseplus.co.uk | 1 | 4% |
| CleanTechnica | 1 | 4% |
| enfilade.guide | 1 | 4% |
| AFAR | 1 | 4% |

**Low-score articles (≤30):**

- `[ 27]` [enfilade.guide] Sir John Soane’s Museum  
  <https://enfilade.guide/en/london/sir-john-soanes-museum>
- `[ 27]` 🔓 [AFAR] Stay at These Art-Focused Hotels Across the U.S.  
  <https://www.afar.com/magazine/stay-at-these-art-focused-hotels-across-the-u-s>
- `[ 20]` [ArchDaily] NUHAUS Pavilion / Cazorla :: Minali  
  <https://www.archdaily.com/1190201/nuhaus-pavilion-cazorla-minali>
- `[ 20]` [ArchDaily] The Albatross House / MU Architecture  
  <https://www.archdaily.com/1189921/the-albatross-house-mu-architecture>
- `[ 23]` [ArchDaily] Grounded Dreams: Inside SO? Architecture and Ideas, Mentors of the ArchDaily Student Project Awards  
  <https://www.archdaily.com/1189541/grounded-dreams-inside-so-architecture-and-ideas-mentors-of-the-archdaily-student-project-awards>

### 🔴 🏠 Homelab & DIY

- **Articles**: 53 (53 scored)
- **Score**: avg 43.1 | min 15 | max 62
- **Stale** (>48h): 43
- **Avg age**: 80.5h

**Score distribution:**
```
  0–9     │                        0
  10–19   │ ██                     2
  20–29   │ ███                    3
  30–39   │ █████████████         13
  40–49   │ ████████████████████  20
  50–59   │ ████████████          12
  60–69   │ ███                    3
  70–79   │                        0
  80–89   │                        0
  90–100  │                        0
```

**Sources (top 8):**

| Source | Count | % of feed |
|--------|-------|-----------|
| Bambu Lab Community Forum - Latest posts | 7 | 13% |
| XDA Developers | 4 | 8% |
| Adafruit Blog | 4 | 8% |
| Hackaday | 3 | 6% |
| How-To Geek | 2 | 4% |
| Popular Woodworking | 2 | 4% |
| Hackster News | 2 | 4% |
| simon42.com | 2 | 4% |

**Low-score articles (≤30):**

- `[ 30]` [3D Printing Industry] Arcessio Buys Castor Technologies’ Patent and Engineering IP  
  <https://3dprintingindustry.com/news/arcessio-buys-castor-technologies-patent-and-engineering-ip-290293/>
- `[ 16]` [Bambu Lab Community Forum - Latest posts] Is the AMS P3 a scam?  
  <https://forum.bambulab.com/t/is-the-ams-p3-a-scam/263337?page=17#post_334>
- `[ 22]` [Bambu Lab Community Forum - Latest posts] TPU assist - my solution  
  <https://forum.bambulab.com/t/tpu-assist-my-solution/264549#post_9>
- `[ 23]` 🔓 [Popular Woodworking] A Fabulous Brush-On / Wipe-On Finish  
  <https://www.popularwoodworking.com/finishing/a-fabulous-brush-on-wipe-on-finish/>
- `[ 15]` [MacRumors] iPhone 20 Pro Could Feature Titanium Camera Plateau  
  <https://www.macrumors.com/2026/12/15/iphone-20-pro-titanium-camera-plateau/>
- `[ 20]` [shapeways.com] Shapeways promotes repeat production as coverage revisits SLS book project  
  <https://www.shapeways.com/blog/scaling-polymer-manufacturing>

### 🟡 🌾 Homestead & Hobby Farm

- **Articles**: 15 (15 scored)
- **Score**: avg 48.1 | min 18 | max 66
- **Stale** (>48h): 8
- **Avg age**: 71.6h

**Score distribution:**
```
  0–9     │                        0
  10–19   │ ███                    1
  20–29   │ ██████                 2
  30–39   │                        0
  40–49   │ ██████████             3
  50–59   │ ████████████████████   6
  60–69   │ ██████████             3
  70–79   │                        0
  80–89   │                        0
  90–100  │                        0
```

**Sources (top 8):**

| Source | Count | % of feed |
|--------|-------|-----------|
| Hobby Farms | 5 | 33% |
| Small Farm Canada | 2 | 13% |
| The Daily Climate | 2 | 13% |
| newsday.com | 1 | 7% |
| New Atlas | 1 | 7% |
| RealAgriculture | 1 | 7% |
| Modern Farmer | 1 | 7% |
| Larry Coble | 1 | 7% |

**Low-score articles (≤30):**

- `[ 20]` [Hobby Farms] The Parsley Worm: A Love-Hate Relationship  
  <https://www.hobbyfarms.com/the-parsley-worm-a-love-hate-relationship/>
- `[ 18]` [Hobby Farms] What to Do With Poinsettias After Christmas  
  <https://www.hobbyfarms.com/how-to-keep-growing-poinsettias-after-christmas/>
- `[ 27]` [The Daily Climate] Climate change and government policies threaten nomadic life in Western Sahara and Morocco  
  <https://wtop.com/national/2026/12/climate-change-and-government-policies-threaten-nomadic-life-in-western-sahara-and-morocco/>

### 🟢 🏔️ Williams Lake Local

- **Articles**: 62 (62 scored)
- **Score**: avg 70.8 | min 0 | max 100
- **Stale** (>48h): 35
- **Avg age**: 60.3h
- **Local-flagged**: 62 (1 with score=0 via local override)

**Score distribution:**
```
  0–9     │ █                      1
  10–19   │ ██                     2
  20–29   │ █                      1
  30–39   │                        0
  40–49   │ ███████████            8
  50–59   │ ███████                5
  60–69   │ ██████████████        10
  70–79   │ ██████████████████    13
  80–89   │ ███████████            8
  90–100  │ ████████████████████  14
```

**Sources (top 8):**

| Source | Count | % of feed |
|--------|-------|-----------|
| Williams Lake Tribune | 20 | 32% |
| My Cariboo Now | 17 | 27% |
| 100 Mile Free Press | 9 | 15% |
| Quesnel Cariboo Observer | 7 | 11% |
| Cariboo Signals Reviews | 6 | 10% |
| CFJC Today Kamloops | 1 | 2% |
| CKPG Today | 1 | 2% |
| Regional News Archives - Williams Lake Tribune | 1 | 2% |

**Low-score articles (≤30):**

- `[  0]` [Cariboo Signals Reviews] Episode Review — Cariboo Local Affairs, December 19, 2026  
  <https://zirnhelt.github.io/curated-podcast-generator/podcasts/reviews/episode-review-2026-12-19.html>
- `[ 25]` [Cariboo Signals Reviews] Episode Review — Indigenous Lands & Innovation, December 17, 2026  
  <https://zirnhelt.github.io/curated-podcast-generator/podcasts/reviews/episode-review-2026-12-17.html>
- `[ 10]` [Cariboo Signals Reviews] Episode Review — Working Lands & Industry, December 15, 2026  
  <https://zirnhelt.github.io/curated-podcast-generator/podcasts/reviews/episode-review-2026-12-15.html>
- `[ 15]` [Cariboo Signals Reviews] Episode Review — Arts, Culture & Digital Storytelling, December 14, 2026  
  <https://zirnhelt.github.io/curated-podcast-generator/podcasts/reviews/episode-review-2026-12-14.html>

### 🟡 📰 General News

- **Articles**: 402 (402 scored)
- **Score**: avg 55.8 | min 0 | max 83
- **Stale** (>48h): 271
- **Avg age**: 67.0h

**Score distribution:**
```
  0–9     │                        1
  10–19   │ ██                    19
  20–29   │ ██                    20
  30–39   │ ███                   23
  40–49   │ █████████             62
  50–59   │ ███████               50
  60–69   │ ████████████████████ 134
  70–79   │ █████████████         89
  80–89   │                        4
  90–100  │                        0
```

**Sources (top 8):**

| Source | Count | % of feed |
|--------|-------|-----------|
| Al Jazeera English | 74 | 18% |
| NYT Top Stories | 41 | 10% |
| NYT Business | 28 | 7% |
| Pique Newsmagazine | 14 | 3% |
| WIRED | 10 | 2% |
| TechRadar | 9 | 2% |
| ScienceDaily | 8 | 2% |
| Quartz | 8 | 2% |

**Low-score articles (≤30):**

- `[ 30]` [Al Jazeera English] Israel’s Defence Minister Lieberman to meet Board of Peace: How will it go?  
  <https://www.aljazeera.com/news/2026/12/18/israels-defence-minister-lieberman-to-meet-board-of-peace-how-will-it-go?traffic_source=rss>
- `[ 15]` [egyptindependent.com] Egypt deal advances Gaza police training, but recruit access remains unresolved  
  <https://www.egyptindependent.com/egypt-and-board-of-peace-agree-to-train-new-gaza-police/>
- `[ 30]` [Al Jazeera English] Rescue teams search for survivors after deadly landslide in Peru  
  <https://www.aljazeera.com/video/newsfeed/2026/12/18/rescue-teams-search-for-survivors-after-deadly-landslide-in-peru?traffic_source=rss>
- `[ 16]` [france24.com] Zelensky accuses Trump of siding with Russia as EU backs Ukraine  
  <https://www.france24.com/en/europe/20261218-zelensky-accuses-trump-of-taking-russia-side-after-meeting-eu-chiefs>
- `[ 18]` [jta.org] Israel orders West Bank outpost evacuations while advancing 3,000 homes  
  <https://www.jta.org/2026/12/17/israel/israel-to-evacuate-illegal-settler-outposts-in-palestinian-administered-west-bank-areas>
- `[ 22]` [euronews.com] EU pledges €60 million to Serbia after deadly explosives plant blast  
  <https://www.euronews.com/2026/12/17/eu-offers-serbia-60-million-in-emergency-support-after-explosives-factory-disaster>
- `[ 17]` [al-monitor.com] Iran strikes at least eight oil tankers in record 24-hour wave  
  <https://www.al-monitor.com/originals/2026/12/iran-hits-least-eight-oil-tankers-day-sources-say>
- `[ 16]` [haaretz.com] Arab citizens, journalists attacked again as Israeli protesters block roads  
  <https://www.haaretz.com/israel-news/2026-12-17/ty-article/.premium/pro-netanyahu-protesters-plan-nationwide-roadblocks-across-israel/000001a2-8476-d91a-a1ff-b47659a50000>
- `[ 14]` [elpais.com] EU prosecutors search Spain’s Vox headquarters in EU funds probe  
  <https://elpais.com/espana/2026-12-17/vox-carga-contra-la-fiscalia-que-sanchez-puso-en-bruselas-tras-la-entrada-de-la-udef-en-su-sede-central.html>
- `[ 15]` [cbsnews.com] Congress overrides Trump veto, enacts law compelling more Epstein file disclosures  
  <https://www.cbsnews.com/video/trump-vetoes-epstein-files-bill/>
- `[ 16]` [france24.com] ICC issues arrest warrants for two Venezuelan commanders  
  <https://www.france24.com/es/am%C3%A9rica-latina/20261217-la-cpi-publica-sus-primeras-%C3%B3rdenes-de-arresto-contra-militares-venezolanos-por-cr%C3%ADmenes-de-lesa-humanidad>
- `[ 24]` [The Guardian Global Development] Museveni’s son calls for repeal of Uganda’s draconian anti-gay laws  
  <https://www.theguardian.com/global-development/2026/dec/17/musevenis-son-calls-for-repeal-of-ugandas-draconian-anti-gay-laws>
- `[ 30]` [Al Jazeera English] Gaza live: Severe storms continue to batter Gaza amid Israeli blockade  
  <https://www.aljazeera.com/news/liveblog/2026/12/17/gaza-live-severe-storms-continue-to-batter-gaza-amid-israeli-blockade?traffic_source=rss>
- `[ 12]` [straitstimes.com] Thai king gathers Queen Sirikit’s relics as funeral rites continue  
  <https://www.straitstimes.com/asia/se-asia/thai-king-removes-relics-from-late-queen-mothers-ashes>
- `[ 19]` [arabtimesonline.com] Hong Kong-flagged tanker hit as Iran expands shipping attacks amid blockade standoff  
  <https://www.arabtimesonline.com/news/iran-expands-attacks-on-gulf-shipping-as-falling-oil-prices-and-us-blockade-bite/>

### 🔴 🥾 Outdoors & Recreation

- **Articles**: 6 (6 scored)
- **Score**: avg 38.5 | min 22 | max 60
- **Stale** (>48h): 2
- **Avg age**: 41.8h

**Score distribution:**
```
  0–9     │                        0
  10–19   │                        0
  20–29   │ ████████████████████   2
  30–39   │ ██████████             1
  40–49   │ ████████████████████   2
  50–59   │                        0
  60–69   │ ██████████             1
  70–79   │                        0
  80–89   │                        0
  90–100  │                        0
```

**Sources (top 8):**

| Source | Count | % of feed |
|--------|-------|-----------|
| Outside Online | 2 | 33% |
| Trip Reports | 1 | 17% |
| Fast Company | 1 | 17% |
| Live for the Outdoors (Country Walking) | 1 | 17% |
| Global News | 1 | 17% |

**Low-score articles (≤30):**

- `[ 22]` [Trip Reports] Upper Neon Canyon - Late April 2026  
  <https://backcountrypost.com/threads/upper-neon-canyon-late-april-2026.12633/>
- `[ 27]` 🔓 [Fast Company] Need to find a new client? Reach back out to people you’ve talked to before  
  <https://www.fastcompany.com/91655511/need-find-new-client-reach-back-out-people-youve-talked-before>

### 🟡 🔬 Science

- **Articles**: 49 (49 scored)
- **Score**: avg 47.9 | min 22 | max 63
- **Stale** (>48h): 39
- **Avg age**: 84.9h

**Score distribution:**
```
  0–9     │                        0
  10–19   │                        0
  20–29   │ █                      2
  30–39   │ █                      2
  40–49   │ ████████████████████  24
  50–59   │ ████████████████      20
  60–69   │                        1
  70–79   │                        0
  80–89   │                        0
  90–100  │                        0
```

**Sources (top 8):**

| Source | Count | % of feed |
|--------|-------|-----------|
| ScienceDaily | 9 | 18% |
| Nautilus | 3 | 6% |
| Scientific American | 3 | 6% |
| Popular Mechanics | 3 | 6% |
| Quanta Magazine | 2 | 4% |
| WIRED | 2 | 4% |
| STAT News | 2 | 4% |
| ScienceAlert | 2 | 4% |

**Low-score articles (≤30):**

- `[ 22]` [Nautilus] This Time-Lapse Video Captures 30 Years of Tycho’s Supernova Remnant in Just 30 Seconds  
  <https://nautil.us/this-time-lapse-video-captures-30-years-of-tychos-supernova-remnant-in-just-30-seconds-1287631/>
- `[ 25]` 🔓 [Scientific American] Can we slow down women’s biological clock?  
  <https://www.scientificamerican.com/article/can-we-slow-down-womens-biological-clock/>

### 🔴 🚀 Sci-Fi & Culture

- **Articles**: 6 (6 scored)
- **Score**: avg 24.3 | min 15 | max 39
- **Stale** (>48h): 5
- **Avg age**: 88.6h

**Score distribution:**
```
  0–9     │                        0
  10–19   │ █████████████          2
  20–29   │ ████████████████████   3
  30–39   │ ██████                 1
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
| Edge (GamesRadar) | 2 | 33% |
| Reactor Magazine | 2 | 33% |
| Open Culture | 1 | 17% |
| Adafruit Blog | 1 | 17% |

**Low-score articles (≤30):**

- `[ 25]` 🔓 [Edge (GamesRadar)] Night City Stories creator wants viewers to get similar experience to Cyberpunk 2077 while watching  
  <https://www.gamesradar.com/entertainment/animation-shows/cyberpunk-night-city-stories-creator-wants-audiences-to-get-a-similar-experience-to-playing-cyberpunk-2077-while-watching-the-anthology/>
- `[ 15]` [Reactor Magazine] Karōshi Trailer: Corporate Cyberpunk Corruption… With Samurai  
  <https://reactormag.com/karoshi-trailer-corporate-cyberpunk-samurai/>
- `[ 29]` [Open Culture] The Glossary Universal Studios Gave Out to the First Audiences of David Lynch’s Dune (1984)  
  <https://www.openculture.com/2026/12/dune-glossary-1984.html>
- `[ 23]` 🔓 [Edge (GamesRadar)] GTA 6 and Cyberpunk 2077 inspired The Witcher 4 devs to "up their game" for their next RPG  
  <https://www.gamesradar.com/games/the-witcher/gta-6-and-cyberpunk-2077-inspired-the-witcher-4-devs-to-up-their-game-for-their-next-rpg-were-exploring-doing-better-on-every-front/>
- `[ 15]` [Adafruit Blog] Goodreads Readers’ Favorite Science Fiction of 2026 #SciFiSunday  
  <https://blog.adafruit.com/2026/12/14/goodreads-readers-favorite-science-fiction-of-2026-scifisunday/>

### 🔴 🌿 Health & Wellness

- **Articles**: 61 (61 scored)
- **Score**: avg 42.6 | min 25 | max 78
- **Stale** (>48h): 46
- **Avg age**: 84.1h

**Score distribution:**
```
  0–9     │                        0
  10–19   │                        0
  20–29   │ ██                     3
  30–39   │ ██████████████        21
  40–49   │ ████████████████████  29
  50–59   │ ████                   6
  60–69   │                        1
  70–79   │                        1
  80–89   │                        0
  90–100  │                        0
```

**Sources (top 8):**

| Source | Count | % of feed |
|--------|-------|-----------|
| ScienceDaily | 8 | 13% |
| Being Patient | 4 | 7% |
| news-medical.net | 4 | 7% |
| Gizmodo | 3 | 5% |
| MIT Technology Review | 2 | 3% |
| STAT News | 2 | 3% |
| healio.com | 2 | 3% |
| The Daily Climate | 2 | 3% |

**Low-score articles (≤30):**

- `[ 30]` [The Daily Climate] Dermatologist warns of climate change's effects on skin health  
  <https://yaleclimateconnections.org/2026/12/dermatologist-warns-of-climate-changes-effects-on-skin-health/>
- `[ 30]` [Science-Based Medicine] The New Boogeyman: Processed Food  
  <https://sciencebasedmedicine.org/the-new-boogeyman-processed-food/?utm_source=rss&utm_medium=rss&utm_campaign=the-new-boogeyman-processed-food>
- `[ 29]` 🔓 [Fast Company] I have ADHD. How it affects my sleep—and career  
  <https://www.fastcompany.com/91655655/i-have-adhd-how-it-affects-my-sleep-and-career>
- `[ 25]` 🔓 [Fast Company] Take it from a former Marine: Your company needs this type of leader  
  <https://www.fastcompany.com/91640182/your-company-needs-a-lion-leadership-anger-work>
- `[ 28]` [arynews.tv] UK regulator sets approval pathway for personalized mRNA cancer therapies  
  <https://arynews.tv/uk-sets-out-plan-for-approving-personalised-cancer-therapies>

---

## Scrub Pass Findings

### 🗑️ Recommended for Removal (1)

- **[🏠 Homelab & DIY]** `score 16` — Is the AMS P3 a scam?  
  Issue: `clickbait`  
  <https://forum.bambulab.com/t/is-the-ams-p3-a-scam/263337?page=17#post_334>

---

## Recommendations

- 🕐 **🤖 AI/ML & Tech** has 82 articles older than 48h — verify `feed_retention_days` in `config/limits.json` and that the workflow ran recently.
- 🕐 **🌍 Climate & Energy** has 59 articles older than 48h — verify `feed_retention_days` in `config/limits.json` and that the workflow ran recently.
- 🕐 **🏛️ Architecture & Design** has 23 articles older than 48h — verify `feed_retention_days` in `config/limits.json` and that the workflow ran recently.
- 📊 **🏛️ Architecture & Design** is dominated by **ArchDaily** (18 articles, 67%) — consider lowering `max_per_source` or adding a per-type cap in `config/source_preferences.json`.
- 🕐 **🏠 Homelab & DIY** has 43 articles older than 48h — verify `feed_retention_days` in `config/limits.json` and that the workflow ran recently.
- 🕐 **🌾 Homestead & Hobby Farm** has 8 articles older than 48h — verify `feed_retention_days` in `config/limits.json` and that the workflow ran recently.
- 🕐 **🏔️ Williams Lake Local** has 35 articles older than 48h — verify `feed_retention_days` in `config/limits.json` and that the workflow ran recently.
- 🕐 **📰 General News** has 271 articles older than 48h — verify `feed_retention_days` in `config/limits.json` and that the workflow ran recently.
- 🕐 **🔬 Science** has 39 articles older than 48h — verify `feed_retention_days` in `config/limits.json` and that the workflow ran recently.
- ⚠️ **🚀 Sci-Fi & Culture** has a low average score (24.3) — consider tightening category rules or raising `min_claude_score` in `config/limits.json`.
- 🕐 **🌿 Health & Wellness** has 46 articles older than 48h — verify `feed_retention_days` in `config/limits.json` and that the workflow ran recently.
- 🗑️ 1 article(s) should be removed (`clickbait` ×1) — add matching keywords to `config/filters.json` blocked_keywords to prevent recurrence.

---

_Report generated by `score_scrub_report.py` · 11 feeds · 853 articles · 2026-12-19 17:54 UTC_
