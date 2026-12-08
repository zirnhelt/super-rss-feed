# Feed Scoring & Scrubbing Report

_Generated: 2026-12-05 21:31 UTC_

## Executive Summary

| Metric | Value |
|--------|-------|
| Feeds reviewed | 11 |
| Total articles | 512 |
| Stale articles (>48h) | 404 |
| Scrub pass | ✅ ran |
| Flagged for removal | 0 |
| Scoring model | dimensional Q/R/L composite |


_Note: content_type filtering (fluff/sponsored hard-drop) runs before publication, so those types are absent from feed JSONs by design. The `_score` field here reflects the composite score (0.25·Q + 0.55·R + 0.20·L)._


## Feed Summary

| Feed | Articles | Avg Score | Score Range | Stale | Top Source |
|------|----------|-----------|-------------|-------|------------|
| 🤖 AI/ML & Tech | 85 | 🟡 49.0 | 42–65 | 65 | WIRED (6) |
| 🌍 Climate & Energy | 57 | 🟡 47.7 | 36–69 | 47 | CleanTechnica (10) |
| 🏛️ Architecture & Design | 21 | 🔴 43.2 | 32–58 | 18 | ArchDaily (9) |
| 🏠 Homelab & DIY | 40 | 🔴 40.7 | 16–62 | 31 | Adafruit Blog (6) |
| 🌾 Homestead & Hobby Farm | 19 | 🟡 49.9 | 18–61 | 18 | Hobby Farms (3) |
| 🏔️ Williams Lake Local | 34 | 🟡 59.8 | 0–100 | 20 | Williams Lake Tribune (12) |
| 📰 General News | 151 | 🟡 47.5 | 0–78 | 118 | NYT Business (11) |
| 🥾 Outdoors & Recreation | 6 | 🔴 35.2 | 18–58 | 4 | Outside Online (3) |
| 🔬 Science | 38 | 🟡 49.0 | 29–69 | 31 | ScienceDaily (10) |
| 🚀 Sci-Fi & Culture | 5 | 🔴 25.0 | 15–34 | 4 | Reactor Magazine (3) |
| 🌿 Health & Wellness | 56 | 🟡 49.4 | 10–68 | 48 | ScienceDaily (14) |

---

## Per-Feed Detail

### 🟡 🤖 AI/ML & Tech

- **Articles**: 85 (85 scored)
- **Score**: avg 49.0 | min 42 | max 65
- **Stale** (>48h): 65
- **Avg age**: 79.4h

**Score distribution:**
```
  0–9     │                        0
  10–19   │                        0
  20–29   │                        0
  30–39   │                        0
  40–49   │ ████████████████████  52
  50–59   │ ██████████            27
  60–69   │ ██                     6
  70–79   │                        0
  80–89   │                        0
  90–100  │                        0
```

**Sources (top 8):**

| Source | Count | % of feed |
|--------|-------|-----------|
| WIRED | 6 | 7% |
| TechCrunch | 4 | 5% |
| NYT Business | 4 | 5% |
| Business Insider | 4 | 5% |
| Fast Company | 4 | 5% |
| MIT Technology Review | 3 | 4% |
| reuters.com | 3 | 4% |
| Adafruit Blog | 2 | 2% |

### 🟡 🌍 Climate & Energy

- **Articles**: 57 (57 scored)
- **Score**: avg 47.7 | min 36 | max 69
- **Stale** (>48h): 47
- **Avg age**: 84.3h

**Score distribution:**
```
  0–9     │                        0
  10–19   │                        0
  20–29   │                        0
  30–39   │ ██                     5
  40–49   │ ████████████████████  34
  50–59   │ ████████              15
  60–69   │ █                      3
  70–79   │                        0
  80–89   │                        0
  90–100  │                        0
```

**Sources (top 8):**

| Source | Count | % of feed |
|--------|-------|-----------|
| CleanTechnica | 10 | 18% |
| ans.org | 3 | 5% |
| energynews.biz | 3 | 5% |
| InsideEVs | 3 | 5% |
| ScienceAlert | 2 | 4% |
| MIT Technology Review | 2 | 4% |
| time.com | 2 | 4% |
| theguardian.com | 2 | 4% |

### 🔴 🏛️ Architecture & Design

- **Articles**: 21 (21 scored)
- **Score**: avg 43.2 | min 32 | max 58
- **Stale** (>48h): 18
- **Avg age**: 95.4h

**Score distribution:**
```
  0–9     │                        0
  10–19   │                        0
  20–29   │                        0
  30–39   │ ████████████████████   9
  40–49   │ █████████████          6
  50–59   │ █████████████          6
  60–69   │                        0
  70–79   │                        0
  80–89   │                        0
  90–100  │                        0
```

**Sources (top 8):**

| Source | Count | % of feed |
|--------|-------|-----------|
| ArchDaily | 9 | 43% ⚠️ |
| Canadian Architect | 6 | 29% |
| Articles - passivehouseplus.co.uk | 3 | 14% |
| Dreaming3D Inc - News | 1 | 5% |
| The Tyee | 1 | 5% |
| Domino | 1 | 5% |

### 🔴 🏠 Homelab & DIY

- **Articles**: 40 (40 scored)
- **Score**: avg 40.7 | min 16 | max 62
- **Stale** (>48h): 31
- **Avg age**: 74.2h

**Score distribution:**
```
  0–9     │                        0
  10–19   │ ███                    3
  20–29   │ ██████                 5
  30–39   │ ██████████             8
  40–49   │ ████████████████████  16
  50–59   │ ███                    3
  60–69   │ ██████                 5
  70–79   │                        0
  80–89   │                        0
  90–100  │                        0
```

**Sources (top 8):**

| Source | Count | % of feed |
|--------|-------|-----------|
| Adafruit Blog | 6 | 15% |
| Bambu Lab Community Forum - Latest posts | 5 | 12% |
| Hackster News | 3 | 8% |
| 3D Printing Industry | 3 | 8% |
| How-To Geek | 2 | 5% |
| Hackaday | 2 | 5% |
| PipeAwk Ai | 1 | 2% |
| NYT Business | 1 | 2% |

**Low-score articles (≤30):**

- `[ 20]` [How-To Geek] 3 festive Home Assistant projects to try this weekend (Dec 4-6)  
  <https://www.howtogeek.com/home-assistant-projects-to-try-this-weekend-dec-4-6/>
- `[ 25]` 🔓 [NYT Business] You’re About to Make Your Last Mortgage Payment. Now What?  
  <https://www.nytimes.com/2026/12/04/your-money/paying-off-mortgage.html>
- `[ 16]` [Bambu Lab Community Forum - Latest posts] Getting support for a bad AMS@ Support Assistance  
  <https://forum.bambulab.com/t/getting-support-for-a-bad-ams-support-assistance/263058#post_11>
- `[ 22]` [stadt-bremerhaven.de] Škoda connects vehicles to smart homes via official Homey app  
  <https://stadt-bremerhaven.de/skoda-veroeffentlicht-eigene-app-fuer-homey/>
- `[ 29]` [heise.de] FRITZ! confirms higher recommended prices starting in January – smart home devices particularly affected  
  <https://www.heise.de/news/Fritzboxen-und-Repeater-werden-ab-Januar-teurer-11547896.html>
- `[ 19]` 🔓 [Popular Woodworking] Working with Purpose  
  <https://www.popularwoodworking.com/editors-blog/working-with-purpose/>
- `[ 18]` [MacRumors] Apple's Battersea Christmas Display Project Returns  
  <https://www.macrumors.com/2026/12/01/apple-battersea-christmas-project-returns/>
- `[ 22]` [Bambu Lab Community Forum - Latest posts] Bug: Cut Tool Fails to Generate Connectors on Oversized Models  
  <https://forum.bambulab.com/t/bug-cut-tool-fails-to-generate-connectors-on-oversized-models/263637#post_1>

### 🟡 🌾 Homestead & Hobby Farm

- **Articles**: 19 (19 scored)
- **Score**: avg 49.9 | min 18 | max 61
- **Stale** (>48h): 18
- **Avg age**: 83.4h

**Score distribution:**
```
  0–9     │                        0
  10–19   │ ██                     1
  20–29   │ ██                     1
  30–39   │ ██                     1
  40–49   │ ████████               3
  50–59   │ ████████████████████   7
  60–69   │ █████████████████      6
  70–79   │                        0
  80–89   │                        0
  90–100  │                        0
```

**Sources (top 8):**

| Source | Count | % of feed |
|--------|-------|-----------|
| Hobby Farms | 3 | 16% |
| Small Farm Canada | 2 | 11% |
| RealAgriculture | 2 | 11% |
| agricolae.eu | 1 | 5% |
| tygodnik-rolniczy.pl | 1 | 5% |
| gazetadeagricultura.info | 1 | 5% |
| feedstuffs.com | 1 | 5% |
| NYT Business | 1 | 5% |

**Low-score articles (≤30):**

- `[ 20]` [Hobby Farms] Plants Toxic to Chickens: What’s Safe for the Holidays  
  <https://www.hobbyfarms.com/are-christmas-plants-toxic-to-chickens/>
- `[ 18]` [Mother Earth News] Chicken Care in Winter to Beat the Blues  
  <https://www.motherearthnews.com/homesteading-and-livestock/help-chickens-beat-the-winter-blues-zbcz2002/>

### 🟡 🏔️ Williams Lake Local

- **Articles**: 34 (34 scored)
- **Score**: avg 59.8 | min 0 | max 100
- **Stale** (>48h): 20
- **Avg age**: 63.8h
- **Local-flagged**: 34 (1 with score=0 via local override)

**Score distribution:**
```
  0–9     │ █                      1
  10–19   │ ███                    2
  20–29   │                        0
  30–39   │ ███                    2
  40–49   │ █████                  3
  50–59   │ ████████████████████  11
  60–69   │ █                      1
  70–79   │ ██████████             6
  80–89   │ ████████████           7
  90–100  │ █                      1
```

**Sources (top 8):**

| Source | Count | % of feed |
|--------|-------|-----------|
| Williams Lake Tribune | 12 | 35% |
| My Cariboo Now | 7 | 21% |
| Cariboo Signals Reviews | 6 | 18% |
| 100 Mile Free Press | 5 | 15% |
| Quesnel Cariboo Observer | 3 | 9% |
| CFJC Today Kamloops | 1 | 3% |

**Low-score articles (≤30):**

- `[  0]` [Cariboo Signals Reviews] Episode Review — Cariboo Local Affairs, December 5, 2026  
  <https://zirnhelt.github.io/curated-podcast-generator/podcasts/reviews/episode-review-2026-12-05.html>
- `[ 19]` [Cariboo Signals Reviews] Episode Review — Working Lands & Industry, December 1, 2026  
  <https://zirnhelt.github.io/curated-podcast-generator/podcasts/reviews/episode-review-2026-12-01.html>
- `[ 15]` [Cariboo Signals Reviews] Episode Review — Arts, Culture & Digital Storytelling, November 30, 2026  
  <https://zirnhelt.github.io/curated-podcast-generator/podcasts/reviews/episode-review-2026-11-30.html>

### 🟡 📰 General News

- **Articles**: 151 (151 scored)
- **Score**: avg 47.5 | min 0 | max 78
- **Stale** (>48h): 118
- **Avg age**: 80.5h

**Score distribution:**
```
  0–9     │ █                      5
  10–19   │ ██                     7
  20–29   │ █████                 13
  30–39   │ █████                 15
  40–49   │ █████████████         34
  50–59   │ ███████               18
  60–69   │ ████████████████████  51
  70–79   │ ███                    8
  80–89   │                        0
  90–100  │                        0
```

**Sources (top 8):**

| Source | Count | % of feed |
|--------|-------|-----------|
| NYT Business | 11 | 7% |
| Williams Lake Tribune | 11 | 7% |
| Al Jazeera English | 10 | 7% |
| The Tyee | 9 | 6% |
| NYT Top Stories | 8 | 5% |
| The Atlantic | 5 | 3% |
| The Guardian Global Development | 5 | 3% |
| thenationalnews.com | 5 | 3% |

**Low-score articles (≤30):**

- `[ 14]` [Al Jazeera English] Four children among 23 migrants found dead after boat sinks off Tunisia  
  <https://www.aljazeera.com/news/2026/12/4/four-children-among-23-migrants-found-dead-after-boat-sinks-off-tunisia?traffic_source=rss>
- `[ 20]` [Al Jazeera English] Zelenskyy pushes for interceptors as Russian attacks intensify  
  <https://www.aljazeera.com/news/2026/12/3/zelenskyy-pushes-for-interceptors-as-russian-attacks-intensify?traffic_source=rss>
- `[ 22]` [franceinfo.fr] France summons Russian envoy over disputed call transcript  
  <https://www.franceinfo.fr/monde/europe/manifestations-en-ukraine/moscou-convoque-les-ambassadeurs-francais-et-britannique-apres-la-fuite-d-un-faux-document-selon-paris-et-londres_8313240.html#xtor=RSS-3-%5Bpolitique%5D>
- `[ 16]` [lalibre.be] Salvadoran prosecutor's office raises charges against 563 gang members to 19,423  
  <https://www.lalibre.be/international/amerique/2026/12/03/proces-de-masse-563-membres-dun-gang-juges-simultanement-au-salvador-C5UO7YQ5A5DD3OYNSVSGYE5UMM/>
- `[ 21]` [al-monitor.com] Houthis claim attacks on Saudi airport, oil pipeline and camps  
  <https://www.al-monitor.com/originals/2026/12/attack-hits-centre-saudi-capital-first-time-houthi-war>
- `[ 25]` [The Guardian Global Development] They endured Bosnia’s worst atrocities. Three decades on, justice has yet to come  
  <https://www.theguardian.com/global-development/2026/dec/03/bosnia-survivors-war-crimes-justice>
- `[ 21]` [Al Jazeera English] Ressa recounts ‘hog tied’ drug-war victims at Duterte trial  
  <https://www.aljazeera.com/video/newsfeed/2026/12/3/ressa-recounts-hog-tied-drug-war-victims-at-duterte-trial?traffic_source=rss>
- `[  0]` [scmp.com] Houthi missile debris injures four after interception over Riyadh  
  <https://www.scmp.com/news/world/middle-east/article/3376649/riyadh-office-tower-damaged-4-injured-latest-houthi-missile-attack>
- `[ 16]` [Al Jazeera English] Moment missile hits central Kyiv  
  <https://www.aljazeera.com/video/newsfeed/2026/12/3/moment-missile-hits-central-kyiv?traffic_source=rss>
- `[ 12]` [newarab.com] Israel dismantles six West Bank settler outposts, arrests 13  
  <https://www.newarab.com/news/christians-get-out-why-israeli-settlers-are-burning-churches>
- `[ 28]` [The Guardian Global Development] Trapped, duped, coerced: the 50m people living in modern slavery  
  <https://www.theguardian.com/global-development/2026/dec/02/50m-people-still-living-in-slavery-convention-100-years>
- `[  0]` [thecitizen.co.tz] Warren Buffett, investor who built $1.2 trillion Berkshire Hathaway, dies at 96  
  <https://www.thecitizen.co.tz/tanzania/news/international/us-billionaire-investor-warren-buffett-dies-at-96-5691594>
- `[  0]` [rfi.fr] Paraguay arrests former first lady on suspicion of money laundering linked to Ueno  
  <https://www.rfi.fr/en/international-news/20261201-paraguayan-former-first-lady-held-over-banking-scandal>
- `[ 30]` [abcnews.com] Florence court orders Netflix and producers to pay €420,000  
  <https://abcnews.com/Business/wireStory/netflix-fined-italian-court-movie-joke-michelangelos-david-138571567>
- `[ 26]` [middleeastmonitor.com] UN report says Israeli campaign razed 60 Lebanese villages  
  <https://www.middleeastmonitor.com/20261201-un-report-finds-reasonable-grounds-to-believe-israel-committed-war-crimes-in-lebanon-since-march-2026/>

### 🔴 🥾 Outdoors & Recreation

- **Articles**: 6 (6 scored)
- **Score**: avg 35.2 | min 18 | max 58
- **Stale** (>48h): 4
- **Avg age**: 78.4h

**Score distribution:**
```
  0–9     │                        0
  10–19   │ ██████████             1
  20–29   │ ████████████████████   2
  30–39   │                        0
  40–49   │ ████████████████████   2
  50–59   │ ██████████             1
  60–69   │                        0
  70–79   │                        0
  80–89   │                        0
  90–100  │                        0
```

**Sources (top 8):**

| Source | Count | % of feed |
|--------|-------|-----------|
| Outside Online | 3 | 50% |
| thisvictorianlife.com | 1 | 17% |
| BC Gov News | 1 | 17% |
| turbodb | 1 | 17% |

**Low-score articles (≤30):**

- `[ 18]` [thisvictorianlife.com] Book Talk: The Rob Roy Canoe Athletic Travel Books by John MacGregor — 19th-century, Victorian  
  <https://www.thisvictorianlife.com/blog/book-talk-the-rob-roy-canoe-athletic-travel-books-by-john-macgregor-19th-century-victorian>
- `[ 27]` [BC Gov News] Reservations opening soon for Berg Lake Trail, Bowron Lake Canoe Circuit  
  <https://news.gov.bc.ca/releases/2026ENV0041-001155>
- `[ 25]` [turbodb] Second Impressions: Black Diamond Distance Z Carbon Fiber Hiking Poles  
  <https://adventuretaco.com/second-impressions-black-diamond-distance-z-carbon-fiber-hiking-poles/>

### 🟡 🔬 Science

- **Articles**: 38 (38 scored)
- **Score**: avg 49.0 | min 29 | max 69
- **Stale** (>48h): 31
- **Avg age**: 77.7h

**Score distribution:**
```
  0–9     │                        0
  10–19   │                        0
  20–29   │                        1
  30–39   │                        0
  40–49   │ ████████████████████  21
  50–59   │ █████████████         14
  60–69   │ █                      2
  70–79   │                        0
  80–89   │                        0
  90–100  │                        0
```

**Sources (top 8):**

| Source | Count | % of feed |
|--------|-------|-----------|
| ScienceDaily | 10 | 26% |
| Scientific American | 4 | 11% |
| Quanta Magazine | 2 | 5% |
| science.org | 2 | 5% |
| EarthSky | 2 | 5% |
| MIT News | 2 | 5% |
| Jakub Nowosad | 1 | 3% |
| Forbes Innovation | 1 | 3% |

**Low-score articles (≤30):**

- `[ 29]` [Jakub Nowosad] A prediction-domain adaptive approach to spatial machine learning model evaluation  
  <https://jakubnowosad.com/posts/2026-12-06-predictiondomain-bp1/>

### 🔴 🚀 Sci-Fi & Culture

- **Articles**: 5 (5 scored)
- **Score**: avg 25.0 | min 15 | max 34
- **Stale** (>48h): 4
- **Avg age**: 72.5h

**Score distribution:**
```
  0–9     │                        0
  10–19   │ ██████████             1
  20–29   │ ████████████████████   2
  30–39   │ ████████████████████   2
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
| Reactor Magazine | 3 | 60% |
| Psychology Headlines Around the World | 1 | 20% |
| WIRED | 1 | 20% |

**Low-score articles (≤30):**

- `[ 15]` [Psychology Headlines Around the World] Fully AI Movie Hits Theaters As Hollywood Grapples With Its Use  
  <http://www.socialpsychology.org/client/redirect.php?from=rss_feed&id=193077&url=https://www.cbsnews.com/news/gods-dont-give-gifts-first-fully-ai-movie-theaters/>
- `[ 23]` 🔓 [WIRED] That Dystopian AI Breakup Service Is Actually a Marketing Stunt  
  <https://www.wired.com/story/that-dystopian-ai-breakup-service-is-actually-a-marketing-stunt/>
- `[ 21]` [Reactor Magazine] Roshar, Race, and the “Habit of Whiteness”: How Brandon Sanderson’s Stormlight Archive Deconstructs Fantasy’s Default Settings  
  <https://reactormag.com/rhow-brandon-sandersons-stormlight-archive-deconstructs-fantasy-default-settings/>

### 🟡 🌿 Health & Wellness

- **Articles**: 56 (56 scored)
- **Score**: avg 49.4 | min 10 | max 68
- **Stale** (>48h): 48
- **Avg age**: 85.1h

**Score distribution:**
```
  0–9     │                        0
  10–19   │ █                      2
  20–29   │                        1
  30–39   │                        0
  40–49   │ ████████████████████  24
  50–59   │ ███████████████████   23
  60–69   │ █████                  6
  70–79   │                        0
  80–89   │                        0
  90–100  │                        0
```

**Sources (top 8):**

| Source | Count | % of feed |
|--------|-------|-----------|
| ScienceDaily | 14 | 25% |
| ScienceAlert | 4 | 7% |
| medicalxpress.com | 3 | 5% |
| Forbes Innovation | 3 | 5% |
| NYT Well | 3 | 5% |
| Being Patient | 2 | 4% |
| Outside Online | 2 | 4% |
| CleanTechnica | 2 | 4% |

**Low-score articles (≤30):**

- `[ 29]` [CleanTechnica] Important Win in Federal Case to Defend Wisconsin’s Air Pollution Safeguards  
  <https://cleantechnica.com/2026/12/01/important-win-in-federal-case-to-defend-wisconsins-air-pollution-safeguards/>
- `[ 10]` [InsideEVs] EV And Energy Storage Battery Prices Shot Up For The First Time In Years. Here’s Why That’s Good News  
  <https://insideevs.com/news/817428/ev-battery-prices-increase-bnef-report/>
- `[ 11]` 🔓 [Outside Online] Planning Your First Long Backpacking Trip: Adventure with Intention  
  <https://www.outsideonline.com/health/nutrition/planning-your-first-long-backpacking-trip-adventure-with-intention/>

---

## Scrub Pass Findings

### ⚠️ Borderline but Acceptable (1)

- **[🌍 Climate & Energy]** `score 40` — Want to fight climate change effectively? Here's where to donate your money.  
  Note: `deals`

---

## Recommendations

- 🕐 **🤖 AI/ML & Tech** has 65 articles older than 48h — verify `feed_retention_days` in `config/limits.json` and that the workflow ran recently.
- 🕐 **🌍 Climate & Energy** has 47 articles older than 48h — verify `feed_retention_days` in `config/limits.json` and that the workflow ran recently.
- 🕐 **🏛️ Architecture & Design** has 18 articles older than 48h — verify `feed_retention_days` in `config/limits.json` and that the workflow ran recently.
- 📊 **🏛️ Architecture & Design** is dominated by **ArchDaily** (9 articles, 43%) — consider lowering `max_per_source` or adding a per-type cap in `config/source_preferences.json`.
- 🕐 **🏠 Homelab & DIY** has 31 articles older than 48h — verify `feed_retention_days` in `config/limits.json` and that the workflow ran recently.
- 🕐 **🌾 Homestead & Hobby Farm** has 18 articles older than 48h — verify `feed_retention_days` in `config/limits.json` and that the workflow ran recently.
- 🕐 **🏔️ Williams Lake Local** has 20 articles older than 48h — verify `feed_retention_days` in `config/limits.json` and that the workflow ran recently.
- 🕐 **📰 General News** has 118 articles older than 48h — verify `feed_retention_days` in `config/limits.json` and that the workflow ran recently.
- 🕐 **🔬 Science** has 31 articles older than 48h — verify `feed_retention_days` in `config/limits.json` and that the workflow ran recently.
- 🕐 **🌿 Health & Wellness** has 48 articles older than 48h — verify `feed_retention_days` in `config/limits.json` and that the workflow ran recently.

---

_Report generated by `score_scrub_report.py` · 11 feeds · 512 articles · 2026-12-05 21:31 UTC_
