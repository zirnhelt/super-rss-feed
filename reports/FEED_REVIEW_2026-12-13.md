# Feed Scoring & Scrubbing Report

_Generated: 2026-12-13 05:27 UTC_

## Executive Summary

| Metric | Value |
|--------|-------|
| Feeds reviewed | 11 |
| Total articles | 748 |
| Stale articles (>48h) | 559 |
| Scrub pass | ✅ ran |
| Flagged for removal | 1 |
| Scoring model | dimensional Q/R/L composite |


_Note: content_type filtering (fluff/sponsored hard-drop) runs before publication, so those types are absent from feed JSONs by design. The `_score` field here reflects the composite score (0.25·Q + 0.55·R + 0.20·L)._


## Feed Summary

| Feed | Articles | Avg Score | Score Range | Stale | Top Source |
|------|----------|-----------|-------------|-------|------------|
| 🤖 AI/ML & Tech | 135 | 🔴 44.6 | 33–64 | 96 | Fast Company (12) |
| 🌍 Climate & Energy | 85 | 🔴 43.2 | 12–74 | 63 | CleanTechnica (15) |
| 🏛️ Architecture & Design | 27 | 🔴 29.0 | 16–48 | 19 | ArchDaily (18) |
| 🏠 Homelab & DIY | 46 | 🔴 39.7 | 15–56 | 33 | Bambu Lab Community Forum - Latest posts (7) |
| 🌾 Homestead & Hobby Farm | 10 | 🔴 37.8 | 15–64 | 9 | Hobby Farms (3) |
| 🏔️ Williams Lake Local | 45 | 🟡 68.1 | 11–100 | 32 | Williams Lake Tribune (17) |
| 📰 General News | 237 | 🟡 49.4 | 0–87 | 184 | NYT Business (19) |
| 🥾 Outdoors & Recreation | 12 | 🔴 28.7 | 10–52 | 11 | Outside Online (3) |
| 🔬 Science | 67 | 🟡 47.7 | 32–65 | 51 | ScienceDaily (11) |
| 🚀 Sci-Fi & Culture | 3 | 🔴 30.0 | 12–45 | 3 | Reactor Magazine (2) |
| 🌿 Health & Wellness | 81 | 🔴 36.6 | 10–70 | 58 | ScienceDaily (7) |

---

## Per-Feed Detail

### 🔴 🤖 AI/ML & Tech

- **Articles**: 135 (135 scored)
- **Score**: avg 44.6 | min 33 | max 64
- **Stale** (>48h): 96
- **Avg age**: 65.6h

**Score distribution:**
```
  0–9     │                        0
  10–19   │                        0
  20–29   │                        0
  30–39   │ █████                 23
  40–49   │ ████████████████████  89
  50–59   │ ████                  19
  60–69   │                        4
  70–79   │                        0
  80–89   │                        0
  90–100  │                        0
```

**Sources (top 8):**

| Source | Count | % of feed |
|--------|-------|-----------|
| Fast Company | 12 | 9% |
| WIRED | 8 | 6% |
| Business Insider | 6 | 4% |
| TechRadar | 6 | 4% |
| Scientific American | 5 | 4% |
| TechCrunch | 5 | 4% |
| Engadget | 4 | 3% |
| NYT Business | 4 | 3% |

### 🔴 🌍 Climate & Energy

- **Articles**: 85 (85 scored)
- **Score**: avg 43.2 | min 12 | max 74
- **Stale** (>48h): 63
- **Avg age**: 68.8h

**Score distribution:**
```
  0–9     │                        0
  10–19   │                        1
  20–29   │ █                      2
  30–39   │ ████████████          25
  40–49   │ ████████████████████  40
  50–59   │ ██████                13
  60–69   │ █                      3
  70–79   │                        1
  80–89   │                        0
  90–100  │                        0
```

**Sources (top 8):**

| Source | Count | % of feed |
|--------|-------|-----------|
| CleanTechnica | 15 | 18% |
| The Daily Climate | 8 | 9% |
| TechRadar | 4 | 5% |
| InsideEVs | 3 | 4% |
| Fast Company | 3 | 4% |
| renews.biz | 3 | 4% |
| NYT Business | 2 | 2% |
| ABC News | 2 | 2% |

**Low-score articles (≤30):**

- `[ 27]` [oldbrew] The 1,000-Year Flood Fallacy: What The Media And Experts Get Wrong – Pielke Jr.  
  <https://talkshop.blog/2026/12/11/the-1000-year-flood-fallacy-what-the-media-and-experts-get-wrong-pielke-jr/>
- `[ 12]` [Andy Balaam] Major AI lab announces cancellation of Christmas  
  <https://artificialworlds.net/blog/2026/12/11/major-ai-lab-announces-cancellation-of-christmas/>
- `[ 28]` [fuelcellsworks.com] L&T and Torrent Power commit ₹130 crore to Panipat hydrogen plant  
  <https://fuelcellsworks.com/2026/12/08/green-hydrogen/l-and-t-and-torrent-power-form-joint-venture-for-10-000-tonne-green-hydrogen-plant-at-indian-oil-refinery>
- `[ 30]` [renews.biz] Energy developers target 2027 funding, contracts and offshore bids  
  <https://www.renews.biz/other-news/finance/gb-energy-readies-for-big-and-exciting-2027/>

### 🔴 🏛️ Architecture & Design

- **Articles**: 27 (27 scored)
- **Score**: avg 29.0 | min 16 | max 48
- **Stale** (>48h): 19
- **Avg age**: 71.9h

**Score distribution:**
```
  0–9     │                        0
  10–19   │ ███                    2
  20–29   │ ████████████████████  13
  30–39   │ █████████████          9
  40–49   │ ████                   3
  50–59   │                        0
  60–69   │                        0
  70–79   │                        0
  80–89   │                        0
  90–100  │                        0
```

**Sources (top 8):**

| Source | Count | % of feed |
|--------|-------|-----------|
| ArchDaily | 18 | 67% ⚠️ |
| Atlas Obscura | 3 | 11% |
| Homebuilding & Renovating | 1 | 4% |
| Country Life | 1 | 4% |
| Canadian Architect | 1 | 4% |
| Tom's Hardware | 1 | 4% |
| Vox | 1 | 4% |
| The Public Domain Review | 1 | 4% |

**Low-score articles (≤30):**

- `[ 25]` [ArchDaily] The Centre for Combined Health / Sarah Lake Architects  
  <https://www.archdaily.com/1021708/the-centre-for-combined-health-sarah-lake-architects>
- `[ 22]` [ArchDaily] From Moscow’s Plans to Foster’s Renderings: A Century of Outsourced Kazakhstan's Identity  
  <https://www.archdaily.com/1189380/from-moscows-plans-to-fosters-renderings-a-century-of-outsourced-kazakhstans-identity>
- `[ 24]` [Atlas Obscura] Hong Kong Railway Museum in Hong Kong  
  <https://www.atlasobscura.com/places/hong-kong-railway-museum>
- `[ 25]` 🔓 [Homebuilding & Renovating] Don't underestimate the impact a good temporary kitchen can have on stress levels when living on-site – here's how to get it right  
  <https://www.homebuilding.co.uk/renovation/how-to-set-up-a-temporary-kitchen-when-renovating>
- `[ 19]` 🔓 [Country Life] John Goodall: Jan van Eyck and the extraordinary art of bringing the dead to life  
  <https://www.countrylife.co.uk/culture/art-exhibitions/john-goodall-jan-van-eyck-and-the-extraordinary-art-of-bringing-the-dead-to-life>
- `[ 22]` [ArchDaily] Turku Music Centre Fuuga / PES-Architects  
  <https://www.archdaily.com/1190024/turku-music-centre-fuuga-pes-architects>
- `[ 29]` [ArchDaily] Designing Through Dialogue: Inside EVA Studio's Participatory Work  
  <https://www.archdaily.com/1189755/designing-through-dialogue-inside-eva-studios-participatory-work>
- `[ 28]` [ArchDaily] Les Attiques, Student Housing / SAME architectes  
  <https://www.archdaily.com/1190001/les-attiques-student-housing-same-architectes>
- `[ 16]` [ArchDaily] Lingjiatan Archaeological Site Museum / GAD Architecture  
  <https://www.archdaily.com/1189942/lingjiatan-archaeological-site-museum-gad-architecture>
- `[ 27]` [ArchDaily] From One Exhibition to the Next: Rethinking Display Systems  
  <https://www.archdaily.com/1189869/from-one-exhibition-to-the-next-rethinking-display-systems>
- `[ 22]` [ArchDaily] The Pritzker Architecture Prize Releases Ceremony Video Honoring 2026 Laureate Smiljan Radić  
  <https://www.archdaily.com/1189999/the-pritzker-architecture-prize-releases-ceremony-video-honoring-2026-laureate-smiljan-radic>
- `[ 24]` [ArchDaily] Nanjing Taogu Hub Plaza Renovation / Modum Atelier  
  <https://www.archdaily.com/1188991/nanjing-taogu-hub-plaza-renovation-modum-atelier>
- `[ 20]` [Atlas Obscura] Chapel of St. Dismas in Zagreb, Croatia  
  <https://www.atlasobscura.com/places/chapel-of-st-dismas>
- `[ 29]` [Atlas Obscura] Domus Municipalis in Bragança, Portugal  
  <https://www.atlasobscura.com/places/domus-municipalis>
- `[ 20]` [ArchDaily] Bløm Meadworks / Synecdoche Design Studio  
  <https://www.archdaily.com/902044/blom-meadworks-synecdoche-design-studio>

### 🔴 🏠 Homelab & DIY

- **Articles**: 46 (46 scored)
- **Score**: avg 39.7 | min 15 | max 56
- **Stale** (>48h): 33
- **Avg age**: 64.1h

**Score distribution:**
```
  0–9     │                        0
  10–19   │ ██                     2
  20–29   │ ██████                 5
  30–39   │ ██████████████████    15
  40–49   │ ████████████████████  16
  50–59   │ ██████████             8
  60–69   │                        0
  70–79   │                        0
  80–89   │                        0
  90–100  │                        0
```

**Sources (top 8):**

| Source | Count | % of feed |
|--------|-------|-----------|
| Bambu Lab Community Forum - Latest posts | 7 | 15% |
| 3D Printing Industry | 3 | 7% |
| Hackaday | 3 | 7% |
| Hackster News | 2 | 4% |
| community.home-assistant.io | 2 | 4% |
| blog.lmorchard.com.s3-website-us-east-1.amazonaws.com | 2 | 4% |
| Tom's Hardware | 2 | 4% |
| MacRumors | 2 | 4% |

**Low-score articles (≤30):**

- `[ 15]` [Bambu Lab Community Forum - Latest posts] Weatherproof outdoor cat cottage for the H2D: 6 kg of ASA, supports built in  
  <https://forum.bambulab.com/t/weatherproof-outdoor-cat-cottage-for-the-h2d-6-kg-of-asa-supports-built-in/264295#post_1>
- `[ 22]` [ArchDaily] KNM House / Ken Workshop  
  <https://www.archdaily.com/1190048/knm-house-ken-workshop>
- `[ 29]` [androidauthority.com] Google announces a fix for temperature alerts on older Nest doorbells  
  <https://www.androidauthority.com/google-nest-doorbell-extreme-temperature-fix-3745103/>
- `[ 22]` [Adafruit Blog] Menorah & LED Candles #3DThursday #3DPrinting  
  <https://blog.adafruit.com/2026/12/10/menorah-led-candles-3dthursday-3dprinting/>
- `[ 22]` [Bambu Lab Community Forum - Latest posts] P1S Failed to start print job & mystery HMS code  
  <https://forum.bambulab.com/t/p1s-failed-to-start-print-job-mystery-hms-code/264141#post_1>
- `[ 27]` [9to5linux.com] Ubuntu opens 26.10 upgrades for 26.04 LTS users  
  <https://9to5linux.com/you-can-now-upgrade-ubuntu-26-04-lts-to-ubuntu-26-10-heres-how>
- `[ 30]` 🔓 [Macworld] A Linux MacBook Pro with an Nvidia GPU running GTA? Now I’ve seen everything  
  <https://www.macworld.com/article/3309156/a-linux-macbook-pro-with-an-nvidia-gpu-running-gta-now-ive-seen-everything.html>
- `[ 18]` Meet the 2027 EBSCO Digital Humanities Fellow: Dr. Heba Abd El Salam  
  <https://about.ebsco.com/blogs/ebscopost/meet-2027-ebsco-digital-humanities-fellow-dr-heba-abd-el-salam>

### 🔴 🌾 Homestead & Hobby Farm

- **Articles**: 10 (10 scored)
- **Score**: avg 37.8 | min 15 | max 64
- **Stale** (>48h): 9
- **Avg age**: 87.4h

**Score distribution:**
```
  0–9     │                        0
  10–19   │ ██████                 1
  20–29   │ ████████████████████   3
  30–39   │ ██████                 1
  40–49   │ ████████████████████   3
  50–59   │ ██████                 1
  60–69   │ ██████                 1
  70–79   │                        0
  80–89   │                        0
  90–100  │                        0
```

**Sources (top 8):**

| Source | Count | % of feed |
|--------|-------|-----------|
| Hobby Farms | 3 | 30% |
| poultrynews.co.uk | 1 | 10% |
| thefencepost.com | 1 | 10% |
| RealAgriculture | 1 | 10% |
| westernagreporter.com | 1 | 10% |
| Small Farm Canada | 1 | 10% |
| agri-mutuel.com | 1 | 10% |
| thehindu.com | 1 | 10% |

**Low-score articles (≤30):**

- `[ 27]` [thehindu.com] Dairy reports link feed access, breeding and welfare to yields  
  <https://www.thehindu.com/news/national/kerala/kvasus-frieswal-project-records-gains-in-milk-yield-elite-male-calves-sent-to-national-breeding-programme/article71790950.ece>
- `[ 22]` [Hobby Farms] How to Make a Grapevine Wreath: A Simple DIY Guide  
  <https://www.hobbyfarms.com/wreath-forage-grapevine-diy-project/>
- `[ 15]` [Hobby Farms] Gifts for Foodies: Locavore-Friendly Holiday Ideas  
  <https://www.hobbyfarms.com/10-gifts-for-your-favorite-locavore/>
- `[ 20]` [Hobby Farms] Christmas Cactus Care: How to Keep It Healthy and Blooming  
  <https://www.hobbyfarms.com/cacti-for-christmas/>

### 🟡 🏔️ Williams Lake Local

- **Articles**: 45 (45 scored)
- **Score**: avg 68.1 | min 11 | max 100
- **Stale** (>48h): 32
- **Avg age**: 71.2h
- **Local-flagged**: 45

**Score distribution:**
```
  0–9     │                        0
  10–19   │ ██████                 3
  20–29   │ ██                     1
  30–39   │ ████                   2
  40–49   │ ███████████            5
  50–59   │ ██████                 3
  60–69   │ █████████████          6
  70–79   │ ████████████████████   9
  80–89   │ ███████████████        7
  90–100  │ ████████████████████   9
```

**Sources (top 8):**

| Source | Count | % of feed |
|--------|-------|-----------|
| Williams Lake Tribune | 17 | 38% |
| 100 Mile Free Press | 8 | 18% |
| My Cariboo Now | 8 | 18% |
| Quesnel Cariboo Observer | 6 | 13% |
| Cariboo Signals Reviews | 5 | 11% |
| Pique Newsmagazine | 1 | 2% |

**Low-score articles (≤30):**

- `[ 16]` [Cariboo Signals Reviews] Episode Review — Cariboo Local Affairs, December 12, 2026  
  <https://zirnhelt.github.io/curated-podcast-generator/podcasts/reviews/episode-review-2026-12-12.html>
- `[ 11]` [Cariboo Signals Reviews] Episode Review — Wild Spaces & Outdoor Life, December 11, 2026  
  <https://zirnhelt.github.io/curated-podcast-generator/podcasts/reviews/episode-review-2026-12-11.html>
- `[ 14]` [Cariboo Signals Reviews] Episode Review — Repair Culture & Practical Tech, December 9, 2026  
  <https://zirnhelt.github.io/curated-podcast-generator/podcasts/reviews/episode-review-2026-12-09.html>
- `[ 24]` [Cariboo Signals Reviews] Episode Review — Cariboo Signals, December 8, 2026  
  <https://zirnhelt.github.io/curated-podcast-generator/podcasts/reviews/episode-review-2026-12-08.html>

### 🟡 📰 General News

- **Articles**: 237 (237 scored)
- **Score**: avg 49.4 | min 0 | max 87
- **Stale** (>48h): 184
- **Avg age**: 70.4h

**Score distribution:**
```
  0–9     │ █                      4
  10–19   │ ██                    10
  20–29   │ ████                  18
  30–39   │ ██████                23
  40–49   │ █████████████         49
  50–59   │ ███████████           43
  60–69   │ ████████████████████  73
  70–79   │ ███                   14
  80–89   │                        3
  90–100  │                        0
```

**Sources (top 8):**

| Source | Count | % of feed |
|--------|-------|-----------|
| NYT Business | 19 | 8% |
| NYT Top Stories | 14 | 6% |
| WIRED | 8 | 3% |
| Williams Lake Tribune | 7 | 3% |
| Al Jazeera English | 7 | 3% |
| al-monitor.com | 7 | 3% |
| My Cariboo Now | 6 | 3% |
| The Tyee | 6 | 3% |

**Low-score articles (≤30):**

- `[ 12]` [Al Jazeera English] Belgrade rallies to help victims of deadly factory explosions  
  <https://www.aljazeera.com/video/newsfeed/2026/12/12/belgrade-rallies-to-help-victims-of-deadly-factory-explosions?traffic_source=rss>
- `[ 21]` [Al Jazeera English] Why is Trump ramping up pressure on Cuba – and where does Turkiye fit in?  
  <https://www.aljazeera.com/news/2026/12/12/why-is-trump-ramping-up-pressure-on-cuba-and-where-does-turkiye-fit?traffic_source=rss>
- `[ 14]` [globalnation.inquirer.net] Japan’s viral macaque Punch dies after illness at 16 months  
  <https://globalnation.inquirer.net/352446/punch-japans-baby-monkey-who-won-hearts-worldwide-dies>
- `[ 23]` [japantoday.com] EU agrees on new Russia sanctions after deadly attacks in Ukraine  
  <https://japantoday.com/category/world/kyiv-car-bomb-kills-general-25-people-dead-in-%27insane%27-bus-strikes1>
- `[ 22]` [thehindu.com] Escaped Vandalur tiger seen again as eighth-day search continues  
  <https://www.thehindu.com/news/cities/chennai/escaped-vandalur-tiger-spotted-on-camera-traps-on-eighth-day-of-search-capture-efforts-continue/article71806859.ece>
- `[ 23]` [boston.com] Appeals court blocks Pentagon punishment of Arizona Sen. Mark Kelly over troop video  
  <https://www.boston.com/news/politics/2026/12/11/appeals-court-rules-pentagon-cant-punish-mark-kelly-for-urging-troops-to-refuse-illegal-orders/>
- `[ 13]` [pbs.org] Trump announces Ukraine holiday ceasefires and 3,404-prisoner exchange  
  <https://www.pbs.org/newshour/world/putin-says-trump-informed-him-of-the-decision-to-free-russian-journalist-arrested-in-the-u-s-earlier-this-month>
- `[ 26]` [lemonde.fr] EU ambassadors agree on 22nd Russia sanctions package, extending curbs for three years  
  <https://www.lemonde.fr/en/international/article/2026/12/11/eu-targets-russian-athletes-in-latest-sanctions-over-ukraine-conflict_6801478_4.html>
- `[ 13]` [theguardian.com] Colombian army kills 20 dissidents in bombing in Antioquia  
  <https://www.theguardian.com/world/2026/dec/11/colombia-20-farc-dissidents-killed-airstrike-camp>
- `[ 19]` 🔓 [NYT Top Stories] Israel’s Eisenkot Plans a Sharp Course Change. He’ll Need to Work Fast.  
  <https://www.nytimes.com/2026/12/11/world/middleeast/israel-new-prime-minister-gadi-eisenkot.html>
- `[ 15]` 🔓 [NYT Top Stories] Gadi Eisenkot Replaces Benjamin Netanyahu as Israel’s Prime Minister  
  <https://www.nytimes.com/2026/12/10/world/middleeast/israel-eisenkot-new-prime-minister-netanyahu.html>
- `[ 30]` [myjoyonline.com] South Africans cast Pillay’s Nobel as victory over Trump  
  <https://www.myjoyonline.com/south-africans-see-nobel-peace-prize-as-a-win-over-trump-laureate-pillay-says/>
- `[ 22]` [eldiario.com] Shallow earthquake in Venezuela prompts evacuations and transport congestion in Caracas  
  <https://eldiario.com/2026/12/10/sismo-en-caracas/>
- `[ 12]` [newarab.com] Israeli attacks kill child and police officer despite Gaza ceasefire  
  <https://www.newarab.com/news/israeli-forces-kill-three-year-old-child-police-officer-gaza>
- `[ 17]` [slobodna-bosna.ba] Ukraine says Russia plans 40,000 troops in Kaliningrad enclave  
  <https://www.slobodna-bosna.ba/vijest/519959/dramatichno_upozorenje_zelenskog_putin_sprema_40_000_vojnika_u_kalinjingradu_evropa_bi_se_mogla_suochiti_s_novom_krizom.html>

### 🔴 🥾 Outdoors & Recreation

- **Articles**: 12 (12 scored)
- **Score**: avg 28.7 | min 10 | max 52
- **Stale** (>48h): 11
- **Avg age**: 77.5h

**Score distribution:**
```
  0–9     │                        0
  10–19   │ ████████████████████   4
  20–29   │ ██████████             2
  30–39   │ ████████████████████   4
  40–49   │ █████                  1
  50–59   │ █████                  1
  60–69   │                        0
  70–79   │                        0
  80–89   │                        0
  90–100  │                        0
```

**Sources (top 8):**

| Source | Count | % of feed |
|--------|-------|-----------|
| Outside Online | 3 | 25% |
| PaddlingLight.com | 3 | 25% |
| Business Insider | 1 | 8% |
| news releases | 1 | 8% |
| Trip Reports | 1 | 8% |
| Jub | 1 | 8% |
| jamesbaker.uk | 1 | 8% |
| CleanTechnica | 1 | 8% |

**Low-score articles (≤30):**

- `[ 10]` [Business Insider] Costco’s CEO says recent tech outages sent shoppers scrambling for toilet paper, water — and $1,300 massage chairs  
  <https://www.businessinsider.com/costco-shoppers-essentials-massage-chairs-tech-outages-2026-12>
- `[ 20]` [news releases] The Government of Canada invests in infrastructure and heritage asset improvements in Prince Edward Island National Park  
  <https://www.canada.ca/en/parks-canada/news/2026/12/the-government-of-canada-invests-115-million-in-infrastructure-and-heritage-asset-improvements-in-prince-edward-island-national-park.html>
- `[ 30]` [Trip Reports] Featured content | Backcountry Post  
  <https://backcountrypost.com/featured/>
- `[ 15]` [PaddlingLight.com] About  
  <https://www.paddlinglight.com/about/>
- `[ 27]` 🔓 [Outside Online] Harry Mack Freestyles in Yellowstone National Park  
  <https://www.outsideonline.com/adventure-travel/national-parks/harry-mack-freestyles-in-yellowstone-national-park/>
- `[ 15]` [jamesbaker.uk] 🏃‍♂️‍➡️ Running In Bangkok  
  <https://jamesbaker.uk/running-in-bangkok/>
- `[ 15]` The Urander CyberCamp Stargazer for the Tesla Cybertruck — CleanTechnica Tested  
  <https://cleantechnica.com/2026/12/07/the-urander-cybercamp-stargazer-for-the-tesla-cybertruck-cleantechnica-tested/>

### 🟡 🔬 Science

- **Articles**: 67 (67 scored)
- **Score**: avg 47.7 | min 32 | max 65
- **Stale** (>48h): 51
- **Avg age**: 70.4h

**Score distribution:**
```
  0–9     │                        0
  10–19   │                        0
  20–29   │                        0
  30–39   │ ██                     6
  40–49   │ ████████████████████  41
  50–59   │ ██████                13
  60–69   │ ███                    7
  70–79   │                        0
  80–89   │                        0
  90–100  │                        0
```

**Sources (top 8):**

| Source | Count | % of feed |
|--------|-------|-----------|
| ScienceDaily | 11 | 16% |
| Scientific American | 8 | 12% |
| Popular Mechanics | 6 | 9% |
| phys.org | 4 | 6% |
| ScienceAlert | 3 | 4% |
| New Atlas | 3 | 4% |
| sci.news | 3 | 4% |
| Universe Discovery | 2 | 3% |

### 🔴 🚀 Sci-Fi & Culture

- **Articles**: 3 (3 scored)
- **Score**: avg 30.0 | min 12 | max 45
- **Stale** (>48h): 3
- **Avg age**: 87.7h

**Score distribution:**
```
  0–9     │                        0
  10–19   │ ████████████████████   1
  20–29   │                        0
  30–39   │ ████████████████████   1
  40–49   │ ████████████████████   1
  50–59   │                        0
  60–69   │                        0
  70–79   │                        0
  80–89   │                        0
  90–100  │                        0
```

**Sources (top 8):**

| Source | Count | % of feed |
|--------|-------|-----------|
| Reactor Magazine | 2 | 67% |
| Mark Baker | 1 | 33% |

**Low-score articles (≤30):**

- `[ 12]` [Mark Baker] Book Review: A Crime of Fashion by Julie Mulhern (Freddie Archer #2)  
  <https://carstairsconsiders.blogspot.com/2026/12/book-review-crime-of-fashion-by-julie.html>

### 🔴 🌿 Health & Wellness

- **Articles**: 81 (81 scored)
- **Score**: avg 36.6 | min 10 | max 70
- **Stale** (>48h): 58
- **Avg age**: 66.7h

**Score distribution:**
```
  0–9     │                        0
  10–19   │ ███                    5
  20–29   │ ██████████            15
  30–39   │ ████████████████████  30
  40–49   │ █████████████         20
  50–59   │ ██████                10
  60–69   │                        0
  70–79   │                        1
  80–89   │                        0
  90–100  │                        0
```

**Sources (top 8):**

| Source | Count | % of feed |
|--------|-------|-----------|
| ScienceDaily | 7 | 9% |
| STAT News | 7 | 9% |
| news-medical.net | 5 | 6% |
| NYT Well | 4 | 5% |
| Being Patient | 4 | 5% |
| NPR Health News | 4 | 5% |
| Forbes Innovation | 3 | 4% |
| Science-Based Medicine | 2 | 2% |

**Low-score articles (≤30):**

- `[ 29]` 🔓 [Forbes Innovation] Hyperbaric Oxygen Therapy: What Are The Benefits And Is It Worth It?  
  <https://www.forbes.com/sites/meggenharris/2026/12/12/hyperbaric-oxygen-therapy-what-are-the-benefits-and-is-it-worth-it/>
- `[ 29]` [ScienceDaily] Popular weight-loss drug Mounjaro linked to a stunning 60% lower risk of death from infections  
  <https://www.sciencedaily.com/releases/2026/12/261210215149.htm>
- `[ 20]` [Pique Newsmagazine] Candy canes and eggnog get kosher certified as consumers put faith in Jewish dietary rules  
  <https://www.piquenewsmagazine.com/the-mix/candy-canes-and-eggnog-get-kosher-certified-as-consumers-put-faith-in-jewish-dietary-rules-13124504>
- `[ 25]` [news-medical.net] Korean and Spanish hospitals expand robotic surgery options  
  <https://www.news-medical.net/news/20261211/GOSTA-technique-advances-scar-minimizing-robotic-thyroid-cancer-surgery.aspx>
- `[ 27]` 🔓 [Forbes Innovation] Centene Unit Expands Health Insurer’s Foster Care Partnership  
  <https://www.forbes.com/sites/brucejapsen/2026/12/11/centene-unit-expands-health-insurers-foster-care-partnership/>
- `[ 15]` The MacRumors Show: Looking Back on 5 Years of the Podcast  
  <https://www.macrumors.com/2026/12/11/the-macrumors-show-looking-back-on-5-years/>
- `[ 29]` [ScienceDaily] Intermittent fasting completely reverses diabetes in mice, even on a high-fat diet  
  <https://www.sciencedaily.com/releases/2026/12/261209060235.htm>
- `[ 15]` [an-ruraiocht.tumblr.com] &ldquo;Both are 55-Key layout, which just misses an extra lower C on the right hand- it isn&rsquo;t essential by&hellip;  
  <https://an-ruraiocht.tumblr.com/post/835701382995705857>
- `[ 22]` [ArchDaily] Sąvaržėlė Office Building / RSHP  
  <https://www.archdaily.com/1189659/savarzele-office-building-rshp>
- `[ 15]` [medical-tribune.co.jp] Drug updates cover sarilumab, brain tumor therapy and multiple sclerosis biosimilar  
  <https://medical-tribune.co.jp/rensai/articles/>
- `[ 22]` [MakeUseOf] Samsung's older Galaxy Ultra phones are aging better than anyone expected  
  <https://www.makeuseof.com/samsung-galaxy-ultra-aging-better/>
- `[ 20]` [Android Authority] Gemini adds support for new Connected Apps and will soon integrate Apple Health  
  <https://www.androidauthority.com/gemini-connected-apps-december-rollout-3745334/>
- `[ 29]` 🔓 [Men's Health] ‘Klotho Proteins’ May Benjamin Button Your Health. But Scientists Still Have Major Hurdles to Clear.  
  <https://www.menshealth.com/health/a74577313/klotho-proteins-peptides-levels/>
- `[ 22]` [dagensmedicin.se] Sweden's public health agency urges vaccines as flu cases nearly double  
  <https://www.dagensmedicin.se/specialistomraden/infektion/fhm-kraftig-okning-av-influensa-och-covid/>
- `[ 22]` [paxmedicalnews.com] Korean hospitals report neurology training gains, research awards and MRI upgrade  
  <https://www.paxmedicalnews.com/news/articleView.html>

---

## Scrub Pass Findings

### 🗑️ Recommended for Removal (1)

- **[🏛️ Architecture & Design]** `score 25` — The Centre for Combined Health / Sarah Lake Architects  
  Issue: `clickbait`  
  <https://www.archdaily.com/1021708/the-centre-for-combined-health-sarah-lake-architects>

---

## Recommendations

- 🕐 **🤖 AI/ML & Tech** has 96 articles older than 48h — verify `feed_retention_days` in `config/limits.json` and that the workflow ran recently.
- 🕐 **🌍 Climate & Energy** has 63 articles older than 48h — verify `feed_retention_days` in `config/limits.json` and that the workflow ran recently.
- ⚠️ **🏛️ Architecture & Design** has a low average score (29.0) — consider tightening category rules or raising `min_claude_score` in `config/limits.json`.
- 🕐 **🏛️ Architecture & Design** has 19 articles older than 48h — verify `feed_retention_days` in `config/limits.json` and that the workflow ran recently.
- 📊 **🏛️ Architecture & Design** is dominated by **ArchDaily** (18 articles, 67%) — consider lowering `max_per_source` or adding a per-type cap in `config/source_preferences.json`.
- 🕐 **🏠 Homelab & DIY** has 33 articles older than 48h — verify `feed_retention_days` in `config/limits.json` and that the workflow ran recently.
- 🕐 **🌾 Homestead & Hobby Farm** has 9 articles older than 48h — verify `feed_retention_days` in `config/limits.json` and that the workflow ran recently.
- 🕐 **🏔️ Williams Lake Local** has 32 articles older than 48h — verify `feed_retention_days` in `config/limits.json` and that the workflow ran recently.
- 🕐 **📰 General News** has 184 articles older than 48h — verify `feed_retention_days` in `config/limits.json` and that the workflow ran recently.
- ⚠️ **🥾 Outdoors & Recreation** has a low average score (28.7) — consider tightening category rules or raising `min_claude_score` in `config/limits.json`.
- 🕐 **🥾 Outdoors & Recreation** has 11 articles older than 48h — verify `feed_retention_days` in `config/limits.json` and that the workflow ran recently.
- 🕐 **🔬 Science** has 51 articles older than 48h — verify `feed_retention_days` in `config/limits.json` and that the workflow ran recently.
- 🕐 **🌿 Health & Wellness** has 58 articles older than 48h — verify `feed_retention_days` in `config/limits.json` and that the workflow ran recently.
- 🗑️ 1 article(s) should be removed (`clickbait` ×1) — add matching keywords to `config/filters.json` blocked_keywords to prevent recurrence.

---

_Report generated by `score_scrub_report.py` · 11 feeds · 748 articles · 2026-12-13 05:27 UTC_
