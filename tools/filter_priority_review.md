# Filter & Priority Logic Review

**Date:** 2026-12-26  
**Model:** north-mini-code-1-0  

---

**Filter Logic**

- **Hardcoded filter constants** – `SCRAPE_TOP_CARDS = 10` and `SCRAPE_MAX_CARDS = 40` (lines ~2350‑2355) are module‑level constants that should be pulled from the system configuration.  
  *Issue*: Hard‑coded / missing‑config surface. *Severity*: latent.

- **Potential filter contradiction** – `Article.should_filter()` blocks articles by keyword / source / title‑pattern, but `apply_prescore_filter()` later gates aggregator sources.  If an article is dropped by the keyword gate yet passes the aggregator gate (or vice‑versa), the final outcome is ambiguous because the order of these stages is not explicit.  
  *Issue*: Conflict across stages. *Severity*: latent.

- **Late hard‑drop** – `filter_by_content_type()` removes “fluff / sponsored / recap” articles **after** earlier keyword and source filters have already run.  This can cause an article that should have been excluded early (e.g., a sponsored story with a high‑value keyword) to survive the first gates only to be dropped later, creating a sequencing issue.  
  *Issue*: Sequencing issue. *Severity*: latent.

**Scoring & Priority**

- **Syntax bug in `_kagi_enrich_articles` print** – At line ~2150 the `print` statement uses an undefined placeholder (`{thin articles (title mismatch)}`).  The code will raise a `KeyError` / `RuntimeError` when the `skipped_gate` branch is taken.  
  *Issue*: Bug. *Severity*: **blocking**.  

  **Corrected snippet**

  ```diff
  -        if skipped_gate:
  -            print(f"  🔎 Kagi gate: skipped {thin articles (title mismatch}")
  +        if skipped_gate:
  +            print(f"  🔎 Kagi gate: skipped {skipped_gate} thin articles (title mismatch)")
  ```

- **Hardcoded scoring constants** – `KAGI_EXTRACT_BATCH = 10`, `KAGI_EXCERPT_CHARS = 2000`, `_SCRAPE_STALE_DAYS = 4`, `THEME_HOLDOVER_MAX_AVAILABLE_PER_DAY = 400`, `CALIBRATION_STATS_TTL_DAYS = 14`, `PODCAST_SHOWN_TTL_DAYS = 7`, `THEME_HOLDOVER_TTL_DAYS = 28`, `APPLE_NEWS_ARTICLE_TTL_DAYS = 14` (lines ~2100‑2500) should be configuration values.  
  *Issue*: Hard‑coded / missing‑config surface. *Severity*: latent.

- **_drop_network_cards sequencing** – This routine (`def _drop_network_cards(... )`, lines ~2480‑2520) discards network‑syndicated cards **before** later dimension adjustments (L‑bonus, Q‑adjustments, wire‑penalty) are applied.  A card that lacks a local signal may be dropped early even though a subsequent L‑bonus could have elevated it based on source location or other signals.  
  *Issue*: Sequencing issue. *Severity*: latent.

- **Quality/relevance collapse (suspected)** – `compute_composite_score()` (lines ~2435‑2445) appears to combine the three dimensional scores (`quality`, `relevance`, `local`) into a single composite value, erasing the separate dimensions that the weighting system expects.  The final sort (outside the visible snippet) may therefore not reflect the configured weight vector.  
  *Issue*: Missing‑separability audit. *Severity*: latent.

- **Sort‑formula weight mismatch (suspected)** – The final sort that orders articles (not shown in the provided snippets) uses a formula that may not apply the same weights as defined in the pipeline configuration (e.g., `weights = {'quality':0.4,'relevance':0.4,'local':0.2}`).  No verification is present in the visible code.  
  *Issue*: Missing‑weight‑match audit. *Severity*: latent.

**Edge Cases**

- **No thin‑day inflation** – There is no logic that detects a “thin day” (few candidate articles) and auto‑inflates low‑scoring items to maintain episode diversity.  The pipeline simply respects the existing score floor, leaving days with very few articles under‑represented.  
  *Issue*: Missing feature. *Severity*: latent.

- **Local‑source vs prescore‑gate win** – In `_kagi_enrich_articles` (`prescore_keywords` branch) local articles are placed in the `local` list **before** the `other` list, so a local article that also matches a high‑volume prescore keyword will be processed first and thus wins the enrichment slot.  This deterministic ordering is not documented or configurable.  
  *Issue*: Behaviour‑uncertainty. *Severity*: latent.

- **Hard‑coded TTL / cache constants** – `PODCAST_SHOWN_TTL_DAYS = 7`, `THEME_HOLDOVER_TTL_DAYS = 28`, `THEME_SCORE_CACHE_TTL_DAYS = 7`, `CALIBRATION_STATS_TTL_DAYS = 14`, `APPLE_NEWS_ARTICLE_TTL_DAYS = 14` (lines ~540‑560) should be drawn from the system config rather than being baked into the module.  
  *Issue*: Hard‑coded / missing‑config surface. *Severity*: latent.

- **Hard‑coded cache file names** – `_extract_cache`, `_wlt_cache`, `_theme_score_cache`, etc., use literal file names (`extract_cache.json`, `wlt_cache.json`, `theme_scores_cache.json`).  These should be configurable to allow different environments.  
  *Issue*: Hard‑coded / missing‑config surface. *Severity*: latent.

---

**Summary of Immediate Action Required**

The only **blocking** defect that will halt execution is the malformed `print` statement in `_kagi_enrich_articles`.  Applying the diff above will resolve the runtime error and allow the pipeline to continue.

All other items are **latent** – they do not cause immediate failures but represent architectural fragilities (hard‑coded configuration, sequencing dependencies, missing feature coverage) that should be addressed in a follow‑up refactoring.
