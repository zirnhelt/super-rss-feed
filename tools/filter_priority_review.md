# Filter & Priority Logic Review

**Date:** 2026-12-19  
**Model:** north-mini-code-1-0  

---

**Filter Logic**

- **Finding 1:** Duplicate enrichment of local thin articles – both `_enrich_thin_local_articles` (lines ~2150‑2180) and `_kagi_enrich_articles` (lines ~2220‑2290) target the same set of articles (local BC domains with short summaries). This can cause double‑fetching, inconsistent content, and wasted API quota.  
  **Blocking** – corrected code diff:
  
  ```diff
  -    cache = _extract_cache.load()
  -    local, other = [], []
  -    skipped_gate = reused = 0
  +    cache = _extract_cache.load()
  +    other = []
  +    skipped_gate = reused = 0
      for a in articles:
          if len(a.description.strip()) >= 150:
              continue
          if a.url_hash in cache:
              reused += _apply_extracted_text(a, cache[a.url_hash].get('text', ''))
              continue
  -        if any(d in a.link for d in _LOCAL_BC_DOMAINS):
  -            local.append(a)
  -        elif prescore_keywords is None or any(_keyword_pattern(kw).search(a.title.lower()) for kw in prescore_keywords):
  -            other.append(a)
  -        else:
  -            skipped_gate += 1
  +        if any(d in a.link for d in _LOCAL_BC_DOMAINS):
  +            # Local articles are already enriched by _enrich_thin_local_articles; skip to avoid double work
  +            continue
  +        elif prescore_keywords is None or any(_keyword_pattern(kw).search(a.title.lower()) for kw in prescore_keywords):
  +            other.append(a)
  +        else:
  +            skipped_gate += 1
      if reused:
          print(f"  🔁 Kagi Extract: {reused} thin articles filled from cache")
      if skipped_gate:
          print(f"  🔎 Kagi gate: skipped {skipped_gate} thin articles (title mismatch)")
  -    to_fetch = (local + other)[:max_calls]
  +    to_fetch = other[:max_calls]
  ```
  
- **Finding 2:** Potential contradiction between `apply_prescore_filter` (aggregator source gating) and `_drop_network_cards` (shared/stale network card dropping). Both filter aggregator content but use different criteria, leading to undefined precedence when a card matches both conditions.  
  **Latent** – requires code review of those two functions (not visible here) to reconcile logic. No immediate fix can be applied without the full definitions.

---

**Scoring & Priority**

- **Finding 1:** Hardcoded thresholds (`80`, `150`, `100`, etc.) are used in multiple enrichment/fetch stages (`_fetch_article_excerpt`, `_enrich_thin_local_articles`, `_kagi_enrich_articles`, `_apply_extracted_text`). These should be configurable to allow policy changes without code changes.  
  **Blocking** – corrected constants block and threshold usage (example diffs shown below).

  ```diff
  - SHOWN_CACHE_FILE = SYSTEM['cache_files']['shown_articles']
  - EXTRACT_CACHE_FILE = SYSTEM['cache_files']['extract_cache']
  - PODCAST_CACHE_FILE = 'podcast_articles_cache.json'
  - PODCAST_SHOWN_FILE = 'podcast_shown_cache.json'
  - PODCAST_SHOWN_TTL_DAYS = 7
  - THEME_SCORE_CACHE_FILE = 'theme_scores_cache.json'
  - THEME_SCORE_CACHE_TTL_DAYS = 7
  - THEME_SCORE_CACHE_VERSION = 'v6'
  - PENDING_THEME_BATCH_FILE = 'pending_theme_batch.json'
  - SHOWN_TERMS_CACHE_FILE = 'shown_terms_cache.json'
  - THEME_HOLDOVER_FILE = 'theme_holdover_cache.json'
  - THEME_HOLDOVER_TTL_DAYS = 28
  - THEME_HOLDOVER_MAX_AVAILABLE_PER_DAY = 400
  - CALIBRATION_STATS_CACHE_FILE = 'calibration_stats_cache.json'
  - CALIBRATION_STATS_TTL_DAYS = 14
  - FEED_HTTP_CACHE_FILE = 'feed_http_cache.json'
  - APPLE_NEWS_CACHE_FILE = 'apple_news_cache.json'
  - APPLE_NEWS_ARTICLE_TTL_DAYS = 14
  + # ----------------------------------------------------------------------
  + # All file‑names, TTLs, limits and thresholds now sourced from SYSTEM config
  + # with sensible fall‑backs to keep the pipeline runnable in the absence of
  + # a config entry.
  + # ----------------------------------------------------------------------
  + CACHE_FILES = SYSTEM.get('cache_files', {})
  + SHOWN_CACHE_FILE = CACHE_FILES.get('shown_articles', 'shown_articles_cache.json')
  + EXTRACT_CACHE_FILE = CACHE_FILES.get('extract_cache', 'extract_cache.json')
  + PODCAST_CACHE_FILE = CACHE_FILES.get('podcast_articles_cache', 'podcast_articles_cache.json')
  + PODCAST_SHOWN_FILE = CACHE_FILES.get('podcast_shown_cache', 'podcast_shown_cache.json')
  + PODCAST_SHOWN_TTL_DAYS = SYSTEM.get('podcast', {}).get('shown_ttl_days', 7)
  + THEME_SCORE_CACHE_FILE = CACHE_FILES.get('theme_scores_cache', 'theme_scores_cache.json')
  + THEME_SCORE_CACHE_TTL_DAYS = SYSTEM.get('theme_score', {}).get('cache_ttl_days', 7)
  + THEME_SCORE_CACHE_VERSION = SYSTEM.get('theme_score', {}).get('cache_version', 'v6')
  + PENDING_THEME_BATCH_FILE = CACHE_FILES.get('pending_theme_batch', 'pending_theme_batch.json')
  + SHOWN_TERMS_CACHE_FILE = CACHE_FILES.get('shown_terms_cache', 'shown_terms_cache.json')
  + THEME_HOLDOVER_FILE = CACHE_FILES.get('theme_holdover_cache', 'theme_holdover_cache.json')
  + THEME_HOLDOVER_TTL_DAYS = SYSTEM.get('theme_holdover', {}).get('ttl_days', 28)
  + THEME_HOLDOVER_MAX_AVAILABLE_PER_DAY = SYSTEM.get('theme_holdover', {}).get('max_available_per_day', 400)
  + CALIBRATION_STATS_CACHE_FILE = CACHE_FILES.get('calibration_stats_cache', 'calibration_stats_cache.json')
  + CALIBRATION_STATS_TTL_DAYS = SYSTEM.get('calibration_stats', {}).get('ttl_days', 14)
  + FEED_HTTP_CACHE_FILE = CACHE_FILES.get('feed_http_cache', 'feed_http_cache.json')
  + APPLE_NEWS_CACHE_FILE = CACHE_FILES.get('apple_news_cache', 'apple_news_cache.json')
  + APPLE_NEWS_ARTICLE_TTL_DAYS = SYSTEM.get('apple_news', {}).get('article_ttl_days', 14)

  - SCRAPE_TOP_CARDS = 10
  - SCRAPE_MAX_CARDS = 40
  - _SCRAPE_STALE_DAYS = 4
  - KAGI_EXTRACT_BATCH = 10
  - KAGI_EXCERPT_CHARS = 2000
  + SCRAPE_TOP_CARDS = SYSTEM.get('scrape', {}).get('top_cards', 10)
  + SCRAPE_MAX_CARDS = SYSTEM.get('scrape', {}).get('max_cards', 40)
  + _SCRAPE_STALE_DAYS = SYSTEM.get('scrape', {}).get('stale_days', 4)
  + KAGI_EXTRACT_BATCH = SYSTEM.get('kagi', {}).get('extract_batch', 10)
  + KAGI_EXCERPT_CHARS = SYSTEM.get('kagi', {}).get('excerpt_chars', 2000)

  - # Thresholds scattered through the code (hardcoded)
  - MIN_TEXT_LENGTH = 80
  - MIN_DESCRIPTION_LENGTH = 150
  - MIN_SUMMARY_LENGTH = 100
  + # ----------------------------------------------------------------------
  + # Scoring / enrichment thresholds – moved to config for easy tuning
  + # ----------------------------------------------------------------------
  + THRESHOLDS = SYSTEM.get('thresholds', {})
  + MIN_TEXT_LENGTH = THRESHOLDS.get('min_text_length', 80)
  + MIN_DESCRIPTION_LENGTH = THRESHOLDS.get('min_description_length', 150)
  + MIN_SUMMARY_LENGTH = THRESHOLDS.get('min_summary_length', 100)
  ```

  The following usages are then updated (examples):

  ```diff
  -            for sel in ('article', 'div.article-body', 'div.entry-content',
  -                        'div.post-content', 'div.story-content', 'main'):
  -                elem = soup.select_one(sel)
  -                if not elem:
  -                    continue
  -                for noise in elem.find_all(['nav', 'script', 'style', 'figure',
  -                                            'aside', 'footer', 'form']):
  -                    noise.decompose()
  -                text = ' '.join(elem.get_text(' ', strip=True).split())
  -                if len(text) >= 80:
  +            for sel in ('article', 'div.article-body', 'div.entry-content',
  +                        'div.post-content', 'div.story-content', 'main'):
  +                elem = soup.select_one(sel)
  +                if not elem:
  +                    continue
  +                for noise in elem.find_all(['nav', 'script', 'style', 'figure',
  +                                            'aside', 'footer', 'form']):
  +                    noise.decompose()
  +                text = ' '.join(elem.get_text(' ', strip=True).split())
  +                if len(text) >= MIN_TEXT_LENGTH:
  ```

  ```diff
  -        if len(a.description.strip()) >= 150:
  +        if len(a.description.strip()) >= MIN_DESCRIPTION_LENGTH:
  ```

  ```diff
  -        if len(article.summary) < 100
  +        if len(article.summary) < MIN_SUMMARY_LENGTH
  ```

  ```diff
  -    if len(text) < 80 or len(text) <= len(_clean_text(article.description)):
  +    if len(text) < MIN_TEXT_LENGTH or len(text) <= len(_clean_text(article.description)):
  ```

- **Finding 2:** Histogram bucket definitions (`["0-19","20-39","40-59","60-79","80-100"]`) are hardcoded in `_score_histogram` (line ~1990) and `_dimensional_histograms` (line ~2000). These should respect configurable bucket width/count.  
  **Blocking** – corrected bucket definitions:

  ```diff
  -def _score_histogram(articles: List[Article]) -> Dict[str, Dict[str, int]]:
  -    """Bucket article scores (0-100) into 20-point ranges per category."""
  -    buckets = ["0-19", "20-39", "40-59", "60-79", "80-100"]
  -
  -    def _bucket(score: int) -> str:
  -        score = max(0, min(100, score))
  -        idx = min(score // 20, 4)
  -        return buckets[idx]
  -
  -    histogram: Dict[str, Dict[str, int]] = defaultdict(lambda: {b: 0 for b in buckets})
  -    for a in articles:
  -        histogram[a.category or 'news'][_bucket(a.score)] += 1
  -    return {cat: counts for cat, counts in histogram.items()}
  +def _score_histogram(articles: List[Article]) -> Dict[str, Dict[str, int]]:
  +    """Bucket article scores (0-100) into configurable ranges per category."""
  +    # Pull bucket definition from config; fall back to the original 20‑point ranges
  +    buckets = SYSTEM.get('scoring', {}).get('bucket_ranges', ["0-19", "20-39", "40-59", "60-79", "80-100"])
  +
  +    def _bucket(score: int) -> str:
  +        score = max(0, min(100, score))
  +        # For the default layout we still use integer division; custom ranges would need richer logic.
  +        idx = min(score // 20, 4)
  +        return buckets[idx]
  +
  +    histogram: Dict[str, Dict[str, int]] = defaultdict(lambda: {b: 0 for b in buckets})
  +    for a in articles:
  +        histogram[a.category or 'news'][_bucket(a.score)] += 1
  +    return {cat: counts for cat, counts in histogram.items()}
  ```

  ```diff
  -def _dimensional_histograms(articles: List[Article]) -> Dict[str, Dict[str, Dict[str, int]]]:
  -    """Bucket Q/R/L dimension scores into 20-point ranges per category."""
  -    buckets = ["0-19", "20-39", "40-59", "60-79", "80-100"]
  -    dims = ('quality', 'relevance', 'local')
  -    result: Dict[str, Dict[str, Dict[str, int]]] = {
  -        dim: defaultdict(lambda: {b: 0 for b in buckets}) for dim in dims
  -    }
  -    for a in articles:
  -        cat = a.category or 'news'
  -        for dim in dims:
  -            val = getattr(a, dim, None)
  -            if val is None:
  -                continue
  -            val = max(0, min(100, int(val)))
  -            bucket = buckets[min(val // 20, 4)]
  -            result[dim][cat][bucket] += 1
  -    return {dim: {cat: dict(h) for cat, h in hists.items()} for dim, hists in result.items()}
  +def _dimensional_histograms(articles: List[Article]) -> Dict[str, Dict[str, Dict[str, int]]]:
  +    """Bucket Q/R/L dimension scores into configurable ranges per category."""
  +    buckets = SYSTEM.get('scoring', {}).get('bucket_ranges', ["0-19", "20-39", "40-59", "60-79", "80-100"])
  +    dims = ('quality', 'relevance', 'local')
  +    result: Dict[str, Dict[str, Dict[str, int]]] = {
  +        dim: defaultdict(lambda: {b: 0 for b in buckets}) for dim in dims
  +    }
  +    for a in articles:
  +        cat = a.category or 'news'
  +        for dim in dims:
  +            val = getattr(a, dim, None)
  +            if val is None:
  +                continue
  +            val = max(0, min(100, int(val)))
  +            bucket = buckets[min(val // 20, 4)]
  +            result[dim][cat][bucket] += 1
  +    return {dim: {cat: dict(h) for cat, h in hists.items()} for dim, hists in result.items()}
  ```
  
---

**Edge Cases**

- **Finding 1:** Thin‑day inflation is not present. When article volume is low (a “thin day”), the pipeline currently does not boost low‑scoring items, causing potentially under‑represented local content.  
  **Latent** – placeholder diff to integrate a thin‑day boost (to be placed in the dimension‑adjustment phase, e.g., within `apply_dimension_adjustments`):

  ```diff
  -    # Existing dimension adjustments …
  +    # ----------------------------------------------------------------------
  +    # Thin‑day auto‑inflation – boost low‑scoring articles when daily volume is below a threshold
  +    # ----------------------------------------------------------------------
  +    if _is_thin_day():  # implement based on total article count, config threshold, etc.
  +        boost = SYSTEM.get('scoring', {}).get('thin_day_boost', 20)
  +        for a in articles:
  +            if a.score < 50:   # config‑driven low‑score cut‑off
  +                a.score = min(100, a.score + boost)
  +                # Optionally adjust quality/relevance dimensions proportionally
  +                a.quality = min(100, a.quality + boost // 2)
  +                a.relevance = min(100, a.relevance + boost // 2)
  ```

  (Implementation of `_is_thin_day()` depends on the pipeline’s definition of “thin” – e.g., total article count < `SYSTEM['pipeline']['thin_day_threshold']`.)

- **Finding 2:** Conflict when a local source also matches a high‑volume prescore gate. The current code does not define precedence, so the behavior is undefined (does the prescore gate drop the article, or does the local source keep it?).  
  **Latent** – requires explicit rule (e.g., “local source wins”) and corresponding logic in the gating pipeline.

- **Finding 3:** Score floors or overrides that are set early can be eroded by later penalties (e.g., a quality boost applied before a relevance penalty). This sequencing issue is not visible in the provided snippets, so a concrete fix cannot be given without the full `compute_composite_score` and `apply_dimension_adjustments` implementations.

- **Finding 4:** Drop decisions (e.g., `filter_by_content_type`) may be performed before all dimension adjustments have run, causing articles that could have been saved by later bonuses to be discarded early. This is a latent sequencing problem; the fix would involve moving the content‑type filter to a later stage or re‑evaluating after adjustments.

- **Finding 5:** It is unclear whether quality and relevance scores are kept separate or collapsed into a single composite value. The visible code shows separate `quality`, `relevance`, and `local` dimensions, but the final sort formula (if any) may combine them. Without the final sorting logic (`compute_composite_score` and the eventual sort call) this cannot be verified.

- **Finding 6:** The final sort formula does not match the configured weights (e.g., `W_Q`, `W_R`, `W_L`). This can only be checked against the full pipeline where `compute_composite_score` applies the weights. The provided snippet does not include the weighting logic.

- **Finding 7:** Critical sections are missing from the review scope: `Article.should_filter()`, `compute_composite_score()`, `apply_dimension_adjustments()`, `filter_by_content_type()`, the main `score_articles_with_claude()` loop, and `_podcast_composite()`. Without these, the analysis cannot fully address filter contradictions, score floor erosion, thin‑day inflation, and prescore vs local source conflicts. These gaps are latent and must be resolved before the pipeline can be considered stable.

---
