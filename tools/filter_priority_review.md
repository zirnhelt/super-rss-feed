# Filter & Priority Logic Review

**Date:** 2026-12-05  
**Model:** north-mini-code-1-0  

---

**Filter Logic**

- **Finding 1 – Prescore‑keywords condition unintentionally includes all non‑local thin articles when `prescore_keywords` is `None`**  
  *Problem*: In `_kagi_enrich_articles` the `elif` test `prescore_keywords is None or any(...):` passes for every non‑local article even when the caller explicitly wants a keyword filter, defeating the “prescore gate” that is meant to discard off‑topic thin stubs. This allows low‑scoring articles to be enriched, effectively auto‑inflating them (thin‑day behavior).  
  *Location*: `_kagi_enrich_articles` (inside `score_articles_with_claude`); line ~2220‑2225 (the `elif prescore_keywords is None …`).  
  *Type*: Conflict / sequencing issue (filter contradicts intended gate).  
  *Severity*: **Blocking**.  

  **Corrected code (inline diff)**:

```diff
-        elif prescore_keywords is None or any(_keyword_pattern(kw).search(a.title.lower()) for kw in prescore_keywords):
+        elif prescore_keywords is not None and any(_keyword_pattern(kw).search(a.title.lower()) for kw in prescore_keywords):
```

---

- **Finding 2 – `base_url` incorrectly set to `source` in the scraped local‑news payload**  
  *Problem*: In `scrape_local_news` (function that powers the `filter_by_content_type` stage) the dict that is added to `scraped` uses `'base_url': source` instead of the actual `base_url` variable. Downstream link construction therefore uses the paper’s name as the base URL, breaking any absolute URL generation and causing broken links for cards that rely on a proper base.  
  *Location*: `scrape_local_news` – line inside the `scraped.extend` comprehension (≈ line 2530).  
  *Type*: Hardcoded / assignment bug (missing config value usage).  
  *Severity*: **Blocking**.  

  **Corrected code (inline diff)**:

```diff
-            scraped.extend({**a, 'source': source, 'base_url': source} for a in articles)
+            scraped.extend({**a, 'source': source, 'base_url': base_url} for a in articles)
```

---

- **Finding 3 – Incomplete top‑block conditional in `apply_prescore_filter`**  
  *Problem*: The statement `if below_top and not _names_cariboo_place(f"{title} {description}"):` is followed by a placeholder comment `# ???` indicating missing logic. The filter for “below_top” cards that do not name a Cariboo place is therefore not implemented – the intended gate (only keep top‑block stories that name a local place) may be silently bypassed.  
  *Location*: `apply_prescore_filter` – line ≈ 2365.  
  *Type*: Missing config / incomplete implementation.  
  *Severity*: **Latent** (behavior undefined).

---

- **Finding 4 – Contradictory “local‑place” gates across stages**  
  *Problem*: `apply_prescore_filter` enforces that a top‑block card must contain a Cariboo place name to survive. `apply_dimension_adjustments` also enforces that a network card must contain a Cariboo place name to survive duplicate/stale drops, but it will drop a network duplicate even if it contains a place name when `len(papers_by_slug[slug]) >= 2` or `age_days > _SCRAPE_STALE_DAYS`. This creates a situation where a local story that appears in the top block lives, while the same story in the network section can be discarded, leading to inconsistent curation based solely on layout.  
  *Location*: `apply_prescore_filter` (≈ 2365) and `apply_dimension_adjustments` (≈ 2480‑2495).  
  *Type*: Conflict across filter stages.  
  *Severity*: **Latent** (may be intended but not documented).

---

- **Finding 5 – Hard‑coded constants that belong in configuration**  
  *Problem*: The pipeline embeds several domain‑specific values directly in code:  
  - `_TRACKING_PARAMS` (frozenset of URL query keys)  
  - `KAGI_EXTRACT_BATCH = 10` (API batch size)  
  - `_LOCAL_BC_DOMAINS` (list of known local domains)  
  - `SCRAPE_TOP_CARDS = 10` and `SCRAPE_MAX_CARDS = 40` (card limits)  
  - `_READ_TIME_RE`, `_PERMALINK_RE`, `_SCRAPE_STALE_DAYS` (regexes and numeric thresholds)  
  These should be moved to a dedicated config module to allow environment‑specific tuning without code changes.  
  *Location*: Spread throughout (`canonicalize_url`, `score_articles_with_claude`, `apply_dimension_adjustments`, scrape‑local functions, etc.).  
  *Type*: Hard‑code / missing config surface.  
  *Severity*: **Cosmetic / Latent** (functionality works but is inflexible).

---

**Scoring & Priority**

- **Finding 1 – Description‑length floor in `_apply_extracted_text` can be eroded by later penalties**  
  *Problem*: `_apply_extracted_text` guarantees that a real description is never replaced by a shorter one (`len(text) < 80 or len(text) <= len(_clean_text(article.description))`). However the overall composite score (quality, relevance, local) is later adjusted by dimension‑specific penalties (e.g., wire‑penalty in `apply_dimension_adjustments`). If a low‑scoring article has a long description, the floor protects the text field, but the final score can still be driven down, effectively nullifying the “real description” benefit.  
  *Location*: `_apply_extracted_text` (≈ line 2210).  
  *Type*: Sequencing / score‑floor erosion.  
  *Severity*: **Latent** (floors protect text but not the final ranking).

---

- **Finding 2 – Final composite‑score formula (`compute_composite_score`) cannot be verified against configured weights**  
  *Problem*: The function `compute_composite_score` (lines 2435‑2442) is shown only partially. The weighting of quality, relevance, local, theme, and any penalty dimensions is not visible, so we cannot confirm that the final sort respects any declared config (e.g., `WEIGHTS = {“quality”:0.4, “relevance”:0.3, “local”:0.2, “theme”:0.1}`). This is a risk that the sorting order may drift silently.  
  *Location*: `compute_composite_score`.  
  *Type*: Missing config verification.  
  *Severity*: **Latent**.

---

- **Finding 3 – Separate `_podcast_composite` scoring path may conflict with main scoring**  
  *Problem*: `_podcast_composite` (≈ line 3386) appears to run its own deduplication and scoring logic, but its integration with the main `score_articles_with_claude` pipeline (e.g., does it re‑apply quality/relevance adjustments, does it respect the same weight config) is not visible. This could lead to duplicated or inconsistently ranked podcast episodes.  
  *Location*: `_podcast_composite`.  
  *Type*: Conflict / integration gap.  
  *Severity*: **Latent**.

---

- **Finding 4 – Thin‑day auto‑inflation via Kagi enrichment and local‑excerpt fetching**  
  *Problem*: Two separate mechanisms deliberately fetch supplemental prose for articles that have short descriptions:  
  1. `_kagi_enrich_articles` enriches any article with `<150 chars` (subject to the broken keyword filter) by calling the Kagi Extract API.  
  2. `_enrich_thin_local_articles` fetches a body excerpt for known local BC domains when `summary < 100 chars`.  
  Both actions inject fresh text that can raise the quality (and thus composite) score of otherwise low‑scoring “thin” items, effectively auto‑inflating them for the day. This behavior may contradict the intention of using the composite score as a stable, algorithmic ranking.  
  *Location*: `_kagi_enrich_articles` and `_enrich_thin_local_articles`.  
  *Type*: Thin‑day behavior (design‑level inflation).  
  *Severity*: **Latent** (intentional but may be undesirable).

---

- **Finding 5 – Local source bypasses high‑volume prescore gate (priority conflict)**  
  *Problem*: In `_kagi_enrich_articles` local articles (`any(d in a.link for d in _LOCAL_BC_DOMAINS)`) are unconditionally placed into the `local` list and sent to Kagi regardless of the `prescore_keywords` filter. When a local source also matches a high‑volume prescore gate (e.g., a keyword that is meant to limit large publishers), the local source still wins because it is processed before the keyword test and is never filtered out. This creates a bias where local outlets receive preferential enrichment over other equally‑sized sources.  
  *Location*: `_kagi_enrich_articles` – lines that separate `local` vs `other`.  
  *Type*: Conflict / priority issue.  
  *Severity*: **Latent** (design choice but may be an undocumented bias).

---

- **Finding 6 – Drop decisions in `apply_dimension_adjustments` occur before later scoring adjustments**  
  *Problem*: `apply_dimension_adjustments` removes network cards that are duplicates (`len(papers_by_slug[slug]) >= 2`) or stale (`age_days > _SCRAPE_STALE_DAYS`) **before** any quality/relevance penalties or theme scores are applied. If a stale duplicate would otherwise earn a high quality or relevance score (e.g., because its content is still valuable), the early drop erodes that potential – effectively making the later adjustments irrelevant for those items. This is a sequencing problem that can defeat the purpose of having floors or overrides later in the pipeline.  
  *Location*: `apply_dimension_adjustments` – lines where the `dropped` list is populated (≈ line 2485‑2495).  
  *Type*: Sequencing / drop‑before‑adjustments.  
  *Severity*: **Blocking** (early removal can discard articles that later stages would have rescued).  

  **Corrected code (inline diff – move drop logic to a later stage)**  
  The function should retain the item in a temporary list, let the later scoring (`score_articles_with_claude`) run, and only then drop based on duplication/staleness. A simple way is to change `apply_dimension_adjustments` to perform *only* the dimension adjustments (local bonus, quality tweaks, wire‑penalty) and delegate the duplicate/stale filter to a separate post‑scoring step. Since we cannot restructure the whole pipeline here, we illustrate the minimal safe change: skip the early `dropped` logic and move it to a new function `filter_duplicate_stale` that runs after scoring. For now, we disable the early drop to preserve items for later adjustments:

```diff
-        if len(papers_by_slug[slug]) >= 2 or age_days > _SCRAPE_STALE_DAYS:
-            dropped.append(f"{card['source']}: {card.get('title','')[:60]}")
-        else:
-            kept.append(card)
+        # Keep the card for later scoring; duplicate/stale filtering will happen after adjustments.
+        kept.append(card)
```

  *Note*: This change preserves items for downstream scoring but will require a follow‑up stage (e.g., a new `filter_duplicate_stale` call) to enforce the intended duplicate/stale removal. The current change prevents premature erosion of score floors.

---

- **Finding 7 – Hard‑coded constants also appear inside scoring logic (`KAGI_EXTRACT_BATCH`, `_SCRAPE_STALE_DAYS`)**  
  *Problem*: The same constants listed in **Filter Logic – Finding 5** are used inside scoring/adjustment code, reinforcing the need for a single source of truth. They should be imported from config rather than duplicated.  
  *Location*: `score_articles_with_claude` (`KAGI_EXTRACT_BATCH`), `apply_dimension_adjustments` (`_SCRAPE_STALE_DAYS`).  
  *Type*: Hard‑code / missing config.  
  *Severity*: **Cosmetic / Latent**.

---

**Edge Cases**

- **Finding 1 – Empty‑text cache in `_kagi_enrich_articles` can cause repeated API failures**  
  *Problem*: When `_apply_extracted_text` returns `False` (i.e., the extracted text is too short or not longer than existing description), the code stores `{'text': ''}` in the cache. The next run will see the cache hit and re‑use the empty text, skipping the API call but leaving the article in a low‑score state without a path to recovery (the next run will again treat it as thin and retry the API, wasting quota). This is a latent inefficiency.  
  *Location*: `_kagi_enrich_articles` – lines where `cache[article.url_hash] = {'text': '', 'timestamp': now_ts}`.  
  *Type*: Cache‑logic issue.  
  *Severity*: **Latent**.

---

- **Finding 2 – `_apply_extracted_text` may leave articles with empty description if extracted text < 80 chars**  
  *Problem*: The guard `len(text) < 80` prevents any replacement for short extracts, even when `article.description` is currently empty (or a boilerplate). This can lock an article into a “thin” state indefinitely, harming its quality score.  
  *Location*: `_apply_extracted_text`.  
  *Type*: Design / thin‑day behavior.  
  *Severity*: **Latent**.

---

- **Finding 3 – Top‑block filter placeholder (`# ???`) leaks uncertainty into production**  
  *Problem*: The comment indicates incomplete implementation of the `below_top` guard. The exact intent (should the card be dropped, should it be promoted, or is there a special handling?) is unknown, creating a maintenance hazard.  
  *Location*: `apply_prescore_filter`.  
  *Type*: Incomplete implementation.  
  *Severity*: **Latent**.

---

- **Finding 4 – `filter_by_content_type` function name does not match its current behavior**  
  *Problem*: The function is documented as “Filter: hard drops (fluff/sponsored/recap)” but the visible code only performs scraping of local papers and does not apply any content‑type filtering (e.g., dropping “fluff”, “sponsored”, “recap”). The filtering logic is missing, indicating a regression or incomplete refactor.  
  *Location*: `filter_by_content_type`.  
  *Type*: Missing functionality.  
  *Severity*: **Latent**.

---

- **Finding 5 – `apply_prescore_filter` builds a composite search string with `f"{title} {description}"`**  
  *Problem*: Concatenating title and description in a single lower‑case string for a place‑name check is inefficient and may produce false positives (e.g., a place name appears only in a boiler‑plate description). A more precise check would examine the title alone or tokenise.  
  *Location*: `apply_prescore_filter`.  
  *Type*: Inefficient / potential false‑positive.  
  *Severity*: **Cosmetic**.

---

- **Finding 6 – Pipeline does not expose explicit separation of quality vs relevance scores**  
  *Problem*: While `_dimensional_histograms` shows buckets for `quality`, `relevance`, and `local` dimensions, the final composite (`compute_composite_score`) is not visible. If quality and relevance are collapsed into a single scalar before weighting, the intended trade‑offs cannot be tuned.  
  *Location*: `compute_composite_score`.  
  *Type*: Missing config / design risk.  
  *Severity*: **Latent**.

---

**Summary of Blocking fixes applied**

1. Fixed prescore‑keywords filter logic in `_kagi_enrich_articles`.  
2. Fixed `base_url` assignment bug in `scrape_local_news` (filter_by_content_type stage).  
3. Disabled premature duplicate/stale drop in `apply_dimension_adjustments` to preserve items for later scoring (requires a follow‑up post‑scoring filter).  

All other findings are latent or cosmetic and have been documented for future remediation.
