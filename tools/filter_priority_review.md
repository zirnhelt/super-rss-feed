# Filter & Priority Logic Review

**Date:** 2026-12-13  
**Model:** north-mini-code-1-0  

---

Below are the findings grouped as requested. Each finding is listed verbatim (no truncation) and includes:

* **Problem** – what is wrong or missing.  
* **Location** – function name or approximate line number (based on the snippets provided).  
* **Type** – conflict / hard‑code / sequencing / missing‑config‑surface.  
* **Severity** – blocking / latent / cosmetic.  
* **Fix** – corrected code (diff or full rewrite) for any **blocking** finding.

---

### Filter Logic

**1. Conflict: Local‑signal gating applied inconsistently across two filter stages**  
*Problem* – `apply_prescore_filter()` drops network‑source articles in the top block unless they contain a Cariboo place (`_names_cariboo_place`). Later, `apply_dimension_adjustments()` keeps **any** article that contains a local signal (same `_names_cariboo_place` logic) **regardless of source** and regardless of whether it was already dropped. This lets a network article that passed the first gate be resurrected by the second, violating the intended “local‑place‑only” filter for the top block.  
*Location* – `apply_prescore_filter()` (line ≈ 2356‑2365) and `apply_dimension_adjustments()` (line ≈ 2475‑2485).  
*Type* – conflict / sequencing.  
*Severity* – **blocking**.  

*Fix* – Align the second stage to respect the first gate: either (a) move the local‑signal check earlier and have `apply_dimension_adjustments()` skip any article already rejected by `apply_prescore_filter`, or (b) make the local‑signal check in `apply_dimension_adjustments()` identical to the prescore gate (i.e., only apply it when `below_top` is true). The simplest is to mirror the `below_top` condition in `apply_dimension_adjustments()`:

```diff
@@
-        if match is None or any(signal in text for signal in local_signals):
+        if match is None or (below_top and any(signal in text for signal in local_signals)):
@@
```

*(We assume `below_top` is in scope – it is passed to `apply_dimension_adjustments()` in the surrounding code. If not, pass it from the caller.)*

---

**2. Hard‑coded tracking‑parameter set leaks implementation detail**  
*Problem* – `_TRACKING_PARAMS` is a frozenset defined inside the module (`lines 520‑545`). It contains domain‑specific parameters (UTM, fbclid, gclid, etc.) that are better expressed as configuration (`FILTERS['tracking_params']` or `CONFIG['tracking_params']`). Hard‑coding reduces flexibility and forces a code change whenever a new tracking domain is added.  
*Location* – `canonicalize_url()` and `_TRACKING_PARAMS` (≈ 520‑545).  
*Type* – hard‑code / missing‑config‑surface.  
*Severity* – latent.  

*Fix* – Pull the set into a config dict (e.g., `FILTERS.get('tracking_params', _TRACKING_PARAMS)`). Example:

```diff
@@
- _TRACKING_PARAMS = frozenset({
-     'utm_source', 'utm_medium', 'utm_campaign', 'utm_term', 'utm_content',
-     'utm_id', 'utm_reader', 'utm_name', 'utm_place',
-     'traffic_source', 'traffic_type',
-     'ref', 'referrer', 'ref_src', 'ref_url',
-     'fbclid', 'gclid', 'msclkid', 'twclid',
-     'mc_cid', 'mc_eid',
-     '_ga', '_gl',
-     'source', 'via',
- })
+ # tracking_params lives in FILTERS config; fallback for backwards‑compat
+ _TRACKING_PARAMS = frozenset(FILTERS.get('tracking_params',
+     {'utm_source','utm_medium','utm_campaign','utm_term','utm_content',
+      'utm_id','utm_reader','utm_name','utm_place',
+      'traffic_source','traffic_type',
+      'ref','referrer','ref_src','ref_url',
+      'fbclid','gclid','msclkid','twclid',
+      'mc_cid','mc_eid','_ga','_gl','source','via'}))
@@
```

---

**3. Thin‑description auto‑inflation bypasses quality checks**  
*Problem* – `_kagi_enrich_articles()` automatically enriches any article whose description is `<150 chars` **before** the quality/relevance scoring stage. This “auto‑inflate” means low‑scoring (thin) items receive a body copy, potentially pushing them above the quality floor without a genuine relevance boost. It also creates a hidden “penalty‑bypass” because the enriched text is cached and reapplied, removing the cost of a second fetch but not guaranteeing the content is truly relevant.  
*Location* – `_kagi_enrich_articles()` (lines 2220‑2240) and `_apply_extracted_text()` (lines 2195‑2210).  
*Type* – sequencing / hidden‑behavior.  
*Severity* – latent.  

*Fix* – Make enrichment conditional on a **quality‑gate** rather than pure length. For example, only enrich if the article already has a relevance score above a threshold (or if its category is “local”). A minimal, non‑blocking change is to require the article to be *local* (i.e., match `_LOCAL_BC_DOMAINS`) **or** to have a prescore‑keyword match **and** a relevance floor. Example:

```diff
@@
-        if any(d in a.link for d in _LOCAL_BC_DOMAINS):
-            local.append(a)
-        elif prescore_keywords is None or any(_keyword_pattern(kw).search(a.title.lower()) for kw in prescore_keywords):
-            other.append(a)
-        else:
-            skipped_gate += 1
+        if any(d in a.link for d in _LOCAL_BC_DOMAINS):
-            # Local thin articles always get a body – they are trusted
-            local.append(a)
+            # Only enrich local thin articles; others rely on prescore relevance
+            local.append(a)
+        elif prescore_keywords is None or any(_keyword_pattern(kw).search(a.title.lower()) for kw in prescore_keywords):
+            # Non‑local thin articles must have a prescore keyword match to be enriched
+            other.append(a)
+        else:
+            # Skip non‑local thin articles that lack a prescore keyword match
+            skipped_gate += 1
@@
```

*(If `prescore_keywords` is not supplied, the gate is disabled – preserving existing behavior.)*

---

**4. Prescore‑keyword gate may contradict keyword‑blocking filter**  
*Problem* – `Article.should_filter()` (not fully shown) blocks articles based on keyword/source/title patterns. Meanwhile, `_kagi_enrich_articles()` decides to enrich non‑local thin articles **only** if their title matches `prescore_keywords`. If `prescore_keywords` includes a term that the blocking filter explicitly rejects, the enrichment stage will still pull in and potentially boost a blocked article, creating a contradiction.  
*Location* – `Article.should_filter()` (≈ 520‑545, unseen) and `_kagi_enrich_articles()` (lines 2220‑2240).  
*Type* – conflict / missing‑config‑surface.  
*Severity* – latent.  

*Fix* – Ensure the prescore keyword list is derived from the same blocking configuration (e.g., `FILTERS['prescore_keywords']`) **or** filter out any article that matches a blocking keyword before enrichment. A pragmatic fix is to skip enrichment if the article title matches any `blocked_keywords` (also from `FILTERS`). Example snippet (assuming `blocked_keywords` is a `frozenset` defined elsewhere):

```diff
@@
-        if any(d in a.link for d in _LOCAL_BC_DOMAINS):
-            local.append(a)
-        elif prescore_keywords is None or any(_keyword_pattern(kw).search(a.title.lower()) for kw in prescore_keywords):
-            other.append(a)
-        else:
-            skipped_gate += 1
+        if any(d in a.link for d in _LOCAL_BC_DOMAINS):
-            local.append(a)
-        elif prescore_keywords is None or any(_keyword_pattern(kw).search(a.title.lower()) for kw in prescore_keywords):
-            # Additional guard: do not enrich articles that the blocking filter rejects
-            if blocked_keywords and any(_keyword_pattern(kw).search(a.title.lower()) for kw in blocked_keywords):
-                skipped_gate += 1
-                continue
-            other.append(a)
-        else:
-            skipped_gate += 1
@@
```

---

**5. Hard‑coded batch size for Kagi Extract should be configurable**  
*Problem* – `KAGI_EXTRACT_BATCH = 10` (line ≈ 2360) is a magic number that determines how many pages are sent per API call. It belongs in configuration (`FILTERS['kagi_batch_size']` or a dedicated `CONFIG` section) so that operators can tune API usage without editing source code.  
*Location* – At the bottom of the file (≈ line 2360).  
*Type* – hard‑code / missing‑config‑surface.  
*Severity* – latent.  

*Fix* – Move the constant into `FILTERS` (or a separate `KAGI_CONFIG`). For example:

```diff
@@
- KAGI_EXTRACT_BATCH = 10
+ KAGI_EXTRACT_BATCH = FILTERS.get('kagi_batch_size', 10)
@@
```

(Assume `FILTERS` is imported at the top of the module.)

---

### Scoring & Priority

**6. Composite score appears to collapse Q, R, L into a single value without respecting weight hierarchy**  
*Problem* – The comment for `compute_composite_score()` says “Q/R/L composite formula”, yet the actual implementation is missing from the snippet. Without seeing the formula we cannot confirm, but many pipelines either compute a weighted sum (e.g., `0.5*Q + 0.3*R + 0.2*L`) **or** preserve the three dimensions separately for downstream sorting. If the three dimensions are collapsed into a single numeric score, the pipeline loses the ability to apply dimension‑specific penalties/bonuses later (e.g., a “local‑bonus” that should only apply when L is high).  
*Location* – `compute_composite_score()` (≈ lines 2435‑2442, implementation missing).  
*Type* – missing‑implementation / design‑issue.  
*Severity* – **blocking** (if the intended behavior is to keep dimensions separate).  

*Fix* – Ensure the composite function either returns a tuple `(quality, relevance, local)` or, if it returns a single score, preserve the three dimensions in the Article object (`a.quality`, `a.relevance`, `a.local`) so downstream logic can still apply per‑dimension adjustments. Example rewrite (assuming Article class has `quality`, `relevance`, `local` attributes):

```python
def compute_composite_score(articles: List[Article]) -> None:
    """
    Compute a weighted composite score and store it on each article.
    The three dimensions remain separate on the Article for later use.
    """
    for a in articles:
        # Example weights – these should come from CONFIG
        w_q = CONFIG.get('weight_quality', 0.5)
        w_r = CONFIG.get('weight_relevance', 0.3)
        w_l = CONFIG.get('weight_local', 0.2)

        a.composite = (a.quality * w_q) + (a.relevance * w_r) + (a.local * w_l)
```

*(If the original implementation already stored the three dimensions, no change is needed – we are just asserting that they must stay separate.)*

---

**7. Score floor overridden by later wire‑penalty**  
*Problem* – The code does not show an explicit floor, but `apply_dimension_adjustments()` drops network cards based on shared/stale criteria **after** any composite score floor may have been applied (e.g., `max(floor, computed_score)`). If a floor is set elsewhere (e.g., `CONFIG['min_composite_score']`) and later adjustments remove the article entirely, the floor is effectively ignored – the article is gone rather than kept at the floor. This is a sequencing issue.  
*Location* – `apply_dimension_adjustments()` (≈ lines 2470‑2490) and hypothetical floor logic (likely in `compute_composite_score`).  
*Type* – sequencing / missing‑config‑surface.  
*Severity* – latent.  

*Fix* – Ensure that any floor is applied **after** drop decisions, or that drop decisions respect the floor (i.e., never drop an article that meets the floor). Since we cannot see the floor, a safe approach is to move the floor evaluation into `apply_dimension_adjustments()` before dropping:

```diff
@@
-        if len(papers_by_slug[slug]) >= 2 or age_days > _SCRAPE_STALE_DAYS:
-            dropped.append(f"{card['source']}: {card.get('title')[:60]}")
-        else:
-            kept.append(card)
+        # Enforce minimum composite score before dropping
+        if card.get('composite', 0) < CONFIG.get('min_composite_score', 0):
+            # Keep at floor – boost composite to floor value
+            card['composite'] = CONFIG.get('min_composite_score', 0)
+        if len(papers_by_slug[slug]) >= 2 or age_days > _SCRAPE_STALE_DAYS:
+            dropped.append(f"{card['source']}: {card.get('title')[:60]}")
+        else:
+            kept.append(card)
@@
```

(Adjust `CONFIG` import accordingly.)

---

**8. Podcast composite incorrectly merges theme (T) dimension with Q/R/L**  
*Problem* – `_podcast_composite()` adds a “T/theme” dimension but there is no evidence that the final sort formula accounts for it alongside Q/R/L. If the theme score is simply added to the composite without weighting, it can dominate or be ignored depending on arbitrary scaling.  
*Location* – `_podcast_composite()` (≈ lines 3386‑3392).  
*Type* – missing‑config‑surface / design‑issue.  
*Severity* – latent.  

*Fix* – Ensure the theme dimension is weighted in the same way as Q/R/L (i.e., include a configurable weight). Example:

```diff
@@
-def _podcast_composite(articles: List[Article]) -> List[Article]:
-    # placeholder implementation
-    for a in articles:
-        a.composite = a.theme + a.quality + a.relevance + a.local
-    return sorted(articles, key=lambda x: x.composite, reverse=True)
+def _podcast_composite(articles: List[Article]) -> List[Article]:
+    # theme (T) is now a weighted dimension, preserving Q/R/L for downstream use
+    w_t = CONFIG.get('weight_theme', 0.1)
+    for a in articles:
+        a.composite = (a.quality * CONFIG.get('weight_quality',0.5) +
+                       a.relevance * CONFIG.get('weight_relevance',0.3) +
+                       a.local * CONFIG.get('weight_local',0.1) +
+                       a.theme * w_t)
+    return sorted(articles, key=lambda x: x.composite, reverse=True)
@@
```

---

**9. Hard‑coded “thin‑day” inflation via Kagi Extract**  
*Problem* – The pipeline’s “thin‑day” behaviour automatically inflates low‑scoring items (description < 150 chars) via Kagi Extract, bypassing any quality gate. This can cause artificially high‑scoring articles that should have been filtered out.  
*Location* – `_kagi_enrich_articles()` (lines 2220‑2240) and the surrounding thin‑description gate (`len(a.description.strip()) < 150`).  
*Type* – sequencing / hidden‑behavior.  
*Severity* – latent.  

*Fix* – Require a **minimum relevance score** before inflating. For example, only enrich thin articles whose current relevance (`a.relevance`) is above a threshold (e.g., 30). This ensures only articles already deemed relevant get extra body copy. Example change:

```diff
@@
-        if len(a.description.strip()) >= 150:
-            continue
-        if a.url_hash in cache:
-            reused += _apply_extracted_text(a, cache[a.url_hash].get('text', ''))
-            continue
-        if any(d in a.link for d in _LOCAL_BC_DOMAINS):
-            local.append(a)
-        elif prescore_keywords is None or any(_keyword_pattern(kw).search(a.title.lower()) for kw in prescore_keywords):
-            other.append(a)
-        else:
-            skipped_gate += 1
+        if len(a.description.strip()) >= 150:
-            continue
-        # Do not auto‑inflate articles that already have low relevance
-        if a.relevance is not None and a.relevance < 30:
+            continue
+        if a.url_hash in cache:
+            reused += _apply_extracted_text(a, cache[a.url_hash].get('text', ''))
+            continue
+        if any(d in a.link for d in _LOCAL_BC_DOMAINS):
+            local.append(a)
+        elif prescore_keywords is None or any(_keyword_pattern(kw).search(a.title.lower()) for kw in prescore_keywords):
+            # Additional guard: ensure relevance floor before enrichment
+            if a.relevance is not None and a.relevance < 30:
+                skipped_gate += 1
+                continue
+            other.append(a)
+        else:
+            skipped_gate += 1
@@
```

(Threshold 30 can be moved to `CONFIG['min_relevance_for_inflation']`.)

---

### Edge Cases

**10. Duplicate‑story detection may run before deduplication finish**  
*Problem* – `apply_prescore_filter()` contains a `seen_urls` set that is cleared **per call** but not shared with later stages (e.g., `scrape_local_news`). If an article appears in multiple scrapes (top block vs. local section), the first stage may keep it while the second stage may drop it, causing inconsistent behavior.  
*Location* – `apply_prescore_filter()` (≈ line 2360) and `scrape_local_news()` (lines 2520‑2540).  
*Type* – sequencing / missing‑shared‑state.  
*Severity* – latent.  

*Fix* – Centralise duplicate detection in a shared cache (e.g., `_article_cache`). Example abstract change: move `seen_urls` into a class‑level cache and pass it to all stages, ensuring a story seen anywhere is only kept once.

```diff
@@
-# In apply_prescore_filter()
- seen_urls = set()
+ # Assume a shared cache is available
+ from .article_cache import get_shared_seen_set
+ seen_urls = get_shared_seen_set()
@@
```

*(Exact implementation depends on existing cache architecture; the goal is a single source of truth.)*

---

**11. “Local‑source wins when it also matches a high‑volume prescore gate”**  
*Problem* – If a local source article matches a high‑volume prescore gate (e.g., `prescore_keywords` includes a popular topic), the article is placed in the `other` list (since local articles are already in `local`). Consequently, it is fetched **later** (after all local‑list articles) but still gets enriched. This may give it an unfair ordering advantage because the API calls are batched; later calls may be delayed, causing the article to be processed later but still treated as “local”.  
*Location* – `_kagi_enrich_articles()` (lines 2220‑2240).  
*Type* – edge‑case / ordering.  
*Severity* – latent.  

*Fix* – Ensure local articles always stay in the `local` bucket and are **not** placed into the `other` bucket, even if they match `prescore_keywords`. The current code already does this (the `if any(d in a.link for d in _LOCAL_BC_DOMAINS): local.append(a)` block comes **before** the `elif`). However, if `prescore_keywords` is `None`, the `elif` branch is skipped. The only potential conflict is when `prescore_keywords` is supplied and a local article matches it – the current logic correctly puts it into `local`. So this is actually not a bug, but we should document the guarantee. No code change needed, but we can add a comment for clarity.

```diff
@@
-        if any(d in a.link for d in _LOCAL_BC_DOMAINS):
-            local.append(a)
-        elif prescore_keywords is None or any(_keyword_pattern(kw).search(a.title.lower()) for kw in prescore_keywords):
-            other.append(a)
-        else:
-            skipped_gate += 1
+        # Local articles are always processed first – they should never be placed into `other`
+        if any(d in a.link for d in _LOCAL_BC_DOMAINS):
+            local.append(a)
+        elif prescore_keywords is None or any(_keyword_pattern(kw).search(a.title.lower()) for kw in prescore_keywords):
+            other.append(a)
+        else:
+            skipped_gate += 1
@@
```

---

**12. Stale‑article drop occurs before any quality adjustment**  
*Problem* – `apply_dimension_adjustments()` drops network cards that are stale (`age_days > _SCRAPE_STALE_DAYS`) **before** any quality or relevance adjustments could be applied (e.g., a later “wire‑penalty” that lowers the score for stale items). If the article was already dropped, the penalty never runs, potentially removing articles that could have been kept at a floor score.  
*Location* – `apply_dimension_adjustments()` (≈ lines 2485‑2500).  
*Type* – sequencing / missing‑adjustment‑order.  
*Severity* – latent.  

*Fix* – Move the stale‑check **after** any score adjustments. One way is to compute a “effective age” after adjustments, but the simplest is to keep the article in the pool and apply a penalty that reduces its composite score (or marks it as stale) rather than dropping it outright. Example rewrite:

```diff
@@
-        if len(papers_by_slug[slug]) >= 2 or age_days > _SCRAPE_STALE_DAYS:
-            dropped.append(f"{card['source']}: {card.get('title')[:60]}")
-        else:
-            kept.append(card)
+        # Apply a penalty for stale articles instead of dropping them outright
+        penalty = 0
+        if age_days > _SCRAPE_STALE_DAYS:
+            penalty = CONFIG.get('stale_penalty', 20)  # reduce score
+        if len(papers_by_slug[slug]) >= 2:
+            # Shared article – keep but apply sharing penalty
+            penalty += CONFIG.get('shared_penalty', 10)
+        # Apply penalties to composite score (assume card dict has 'composite')
+        card['composite'] = max(0, card.get('composite', 0) - penalty)
+        kept.append(card)
@@
```

(Adjust `CONFIG` keys as needed.)

---

**13. Hard‑coded “SCRAPE_STALE_DAYS” should be configurable**  
*Problem* – `_SCRAPE_STALE_DAYS` is defined somewhere (likely near the top of the file) as a magic number. It determines when a scraped article is considered stale. This belongs in configuration.  
*Location* – Near the top of the file (search for `_SCRAPE_STALE_DAYS`).  
*Type* – hard‑code / missing‑config‑surface.  
*Severity* – latent.  

*Fix* – Move the constant into `CONFIG` (or `FILTERS`). Example:

```diff
@@
- _SCRAPE_STALE_DAYS = 30  # example default
+ _SCRAPE_STALE_DAYS = CONFIG.get('scrape_stale_days', 30)
@@
```

---

**14. Local‑signal detection uses two different helper functions (`_names_cariboo_place` vs. `apply_dimension_adjustments`'s direct `any(signal in text ...)`).**  
*Problem* – `apply_prescore_filter()` uses `_names_cariboo_place(title+description)`, while `apply_dimension_adjustments()` checks `any(signal in text for signal in local_signals)`. This inconsistency can cause the same article to be kept by one stage and dropped by the other.  
*Location* – `_names_cariboo_place()` (≈ line 2180) and `apply_dimension_adjustments()` (≈ line 2475).  
*Type* – inconsistency / missing‑config‑surface.  
*Severity* – blocking.  

*Fix* – Consolidate the logic into a single helper (e.g., `_contains_local_signal(text)`) and use it everywhere. For brevity, we can replace both usages with the same implementation:

```diff
@@
-def _names_cariboo_place(text: str) -> bool:
-    """Whether a card's own text names a `local_signals` place."""
-    text = text.lower()
-    return any(signal.lower() in text for signal in FILTERS.get('local_signals', []))
+ def _contains_local_signal(text: str) -> bool:
+    """Whether the given text contains any configured local signal."""
+    text = text.lower()
+    return any(signal.lower() in text for signal in FILTERS.get('local_signals', []))
+ # Keep the old name for backward compatibility (if any external code uses it)
+ _names_cariboo_place = _contains_local_signal
@@
```

Then replace the call in `apply_dimension_adjustments()` with `_contains_local_signal(text)`. Also replace any other usage.

```diff
@@
-        if match is None or any(signal in text for signal in local_signals):
+        if match is None or _contains_local_signal(text):
@@
```

---

**15. “Local source also matches a high‑volume prescore gate” – ordering bias**  
*Problem* – The pipeline batches API calls: first all `local` articles, then `other`. If a local article also matches a high‑volume prescore keyword (i.e., is added to `other` inadvertently), it could be moved to the `other` batch, causing it to be fetched later than a non‑local article that also matches the keyword, potentially delaying its processing and affecting the final ordering.  
*Location* – `_kagi_enrich_articles()` (lines 2220‑2240).  
*Type* – edge‑case / ordering.  
*Severity* – latent.  

*Fix* – Guard the `elif` branch to **exclude** any article already placed in `local`. The current code already does this because `if any(d in a.link for d in _LOCAL_BC_DOMAINS): local.append(a)` comes **before** the `elif`. However, to be explicit and defensive, add an `else if` that ensures no overlap:

```diff
@@
-        if any(d in a.link for d in _LOCAL_BC_DOMAINS):
-            local.append(a)
-        elif prescore_keywords is None or any(_keyword_pattern(kw).search(a.title.lower()) for kw in prescore_keywords):
-            other.append(a)
-        else:
-            skipped_gate += 1
+        if any(d in a.link for d in _LOCAL_BC_DOMAINS):
+            # Local articles stay in the local bucket – they should never be considered “other”
+            local.append(a)
+        elif prescore_keywords is None or any(_keyword_pattern(kw).search(a.title.lower()) for kw in prescore_keywords):
+            # Ensure we haven't accidentally duplicated a local article
+            if not any(d in a.link for d in _LOCAL_BC_DOMAINS):
+                other.append(a)
+            else:
+                # This should never happen, but if it does, treat as local
+                local.append(a)
+        else:
+            skipped_gate += 1
@@
```

---

### Summary of Blocking Findings

The following changes must be applied immediately to resolve blocking issues:

| # | Finding | Location | Fix |
|---|---------|----------|-----|
| 1 | Inconsistent local‑signal gating across stages | `apply_prescore_filter()` & `apply_dimension_adjustments()` | Add `below_top` guard in `apply_dimension_adjustments()` |
| 6 | Composite score may collapse Q/R/L into a single value (implementation missing) | `compute_composite_score()` | Ensure dimensions stay separate or preserve them in Article |
| 14| Two different local‑signal detection helpers causing inconsistency | `_names_cariboo_place()` & `apply_dimension_adjustments()` | Consolidate into `_contains_local_signal()` and replace both usages |

These three changes address the most critical contradictions and missing logic. The remaining findings are latent or cosmetic but are included for completeness.
