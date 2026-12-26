# Calibration Log

Weekly log of the calibration agent's analysis, config adjustments, and
human recommendations. See `calibration_agent.py` and
`config/calibration_bounds.json`.

## Earlier runs (one line each)

_Older entries cut to one line. Every applied change, with its rationale, is in `calibration_memory/change_history.json`._

- **2026-06-14** (dry run) — No changes: Claude call or response parsing failed. See logs for details.
- **2026-06-15** — No changes: Claude call or response parsing failed. See logs for details.
- **2026-06-15** — No changes: Claude call or response parsing failed. See logs for details.
- **2026-06-21** — No changes: Claude call or response parsing failed. See logs for details.
- **2026-06-21** — No changes: Claude call or response parsing failed. See logs for details.
- **2026-06-22** — No changes: Claude call or response parsing failed. See logs for details.
- **2026-06-28** — No changes: Claude call or response parsing failed. See logs for details.
- **2026-07-05** — No changes: Claude call or response parsing failed. See logs for details.
- **2026-07-12** — applied `limits.min_claude_score`: 13 → 16; `limits.haiku_scrub_floor`: 10 → 13
- **2026-07-19** — applied `limits.min_claude_score`: 16 → 18
- **2026-07-26** — applied `limits.min_claude_score`: 18 → 20
- **2026-07-26** (manual — scoring rearchitecture) — Pipeline rearchitected to "gated" scoring mode (absolute quality gate + two ranking heads). Semantic changes the calibration agent must account for:
- **2026-07-26** — no changes, 5 human recommendations
- **2026-08-02** — no changes, 4 human recommendations
- **2026-08-09** — no changes, 5 human recommendations
- **2026-08-16** — no changes, 8 human recommendations
- **2026-08-23** — No changes: Claude analysis failed — BadRequestError: Error code: 400 - {'type': 'error', 'error': {'type': 'invalid_request_error', 'message': 'Your credit balance is too low to access the Anthropic API. Please go to Plans & Billing to upgrade or purchase credits.'}, 'request_id': 'req_011CeKmuNAmHdVLFcyLjMTdq'}
- **2026-08-24** — applied `limits.min_claude_score`: 20 → 23
- **2026-08-30** — no changes, 4 human recommendations
- **2026-09-06** — applied `limits.min_claude_score`: 23 → 25; `feed_slots.max_slots.news`: 25 → 22
- **2026-09-13** — applied `source_preferences.kagi_search_result_limit`: 10 → 12
- **2026-09-20** — applied `source_preferences.kagi_search_result_limit`: 10 → 12
- **2026-09-27** — no changes, 4 human recommendations
- **2026-10-04** — no changes, 4 human recommendations
- **2026-10-10** — no changes, 4 human recommendations
- **2026-10-17** — no changes, 5 human recommendations
- **2026-10-24** — no changes, 5 human recommendations

## 2026-10-31

Audit window: 14 runs (2026-10-18T04:01:30.784791+00:00 to 2026-10-31T06:00:48.837686+00:00).


**Analysis**

The 14-day window (Oct 18–31) shows infrastructure stable: weekday theme raw means are healthy (Monday ~10–12 raw, Tuesday ~6, Wednesday ~6, Thursday ~5, Friday ~22–37, Saturday ~26–40, Sunday ~30–40), podcast feeds consistently hit 100–104 articles with large holdover banks, and relative_scaled is active. The weekday-theme collapse issue remains resolved; I see no regression, so I am not touching those levers. Weekday raw means are drifting slightly lower in the last week (Friday 36→22, Saturday 40→26, Sunday 47→30), which is worth watching but does not yet look like collapse, and the Oct 27+ shift coincides with more contenders being exhausted (contenders_confirmed falling), so it likely reflects pool depletion rather than a scoring failure.

User feedback (ground truth through Oct 24) is the binding signal: 59.6% bad overall, stratified weighted_positive_pct 43.0%, and reject false-negative rate 16.4%. Band precision separates well only at the top (80–100: 86.5% positive) and the 0–19 band (13.7% positive); the 40–59 and 60–79 bands are roughly coin-flip (46–50% positive), so composite scoring still lacks discrimination in the middle. The threshold sweep is now clearly at diminishing returns: the current floor of 25 cuts 29.7% of bad at 7.8% positive lost; moving to 30 would cut 46.1% of bad but cost 14.6% of positives, with 'interesting' articles losing 19.7%. Per the standing lesson, I hold min_score here rather than stepping further.

News remains the epicentre (81.8% bad, 17.5% positive in feedback) despite the Sep 23 max_slots.news=10 cap, and the per-category numbers show it is the only category where the cap alone cannot rescue quality — the residual problem is scoring-prompt/relevance, which is forbidden auto-edit. Noise-to-signal is elevated but mostly within the recent range (window mean 2.27, range 0.88–3.16), with no sign the upstream fetch volume is the bottleneck anymore; kagi_search_result_limit has already been proposed upward twice without durably moving, so I do not re-propose it. Theme routing shows an 18.0% correction rate (145 routing bugs vs 141 theme-scoring misses) — the split is nearly even, so there is no single clear lever. Worst sources: Live for the Outdoors (Country Walking) is the only clean block candidate (9/9 bad, 0 positive); the others with high bad rates (Edge/GamesRadar, Ideal Home, NYT Top Stories, Country Life, Domino) have some positive ratings or are not yet block-eligible and are surfaced only as observations. No knob changes are proposed this run: the cost curve for quality floors is steep, the news problem is prompt-level, and the recurring issues are already tracked.


No changes applied this run.


**Human recommendations**

- Scoring-prompt review for the news category: news is 81.8% bad / 17.5% positive in user feedback even with the Sep 23 max_slots.news=10 cap, and threshold sweeps show further floor raises now cost disproportionate 'interesting' articles. The residual problem is relevance/local scoring, which is forbidden auto-edit territory.
- Consider blocking 'Live for the Outdoors (Country Walking)': 9 of 9 rated articles are bad with 0 positive ratings (block_candidate=true in worst_sources). Source blocking is not auto-tunable.
- Theme-scoring misses are roughly equal to routing bugs (141 vs 145 of 286 corrections, 18.0% correction rate). The scoring-miss share indicates a prompt review of per-theme scoring_prompt/theme_description is warranted, particularly for Monday (Arts & Culture, 37.7% positive) and Tuesday (Working Lands, 34.4% positive), which are the weakest-performing themes by positive rate.
- Watch the late-October weekend raw-mean decline (Friday ~37→22, Saturday ~40→26, Sunday ~47→30) alongside falling contenders_confirmed. Current evidence points to pool depletion rather than scoring failure, but if raw means continue to slide next week without a corresponding pool change, escalate to a scoring-prompt check.

## 2026-11-07

Audit window: 14 runs (2026-10-25T06:00:53.460455+00:00 to 2026-11-07T06:00:49.721641+00:00).


**Analysis**

The 14-day window (Oct 25 – Nov 7) shows infrastructure that is stable and healthy. Weekday theme raw means are within their recent band (Monday ~10–12, Tuesday ~6, Wednesday ~6–8, Thursday ~5, Friday ~20–22, Saturday ~24–25, Sunday ~31–32), podcast feeds consistently hit 100–104 articles with large holdover banks (bank sizes drifting down from ~2,600 to ~1,600 over the window, which is worth watching but reflects the pool being consumed faster than replenished rather than a scoring failure). The weekday-theme collapse from July–August remains resolved; there is no regression, so I am not touching those levers. The downward drift in Friday/Saturday/Sunday raw means since late October coincides with shrinking contender counts, consistent with pool depletion.

User feedback (ground truth through Oct 30) is the binding signal: 57.5% bad overall, stratified weighted_positive_pct 43.0%, reject false-negative rate 17.1%. Band precision separates clearly only at the top (80–100: 84% positive, 10.5% bad) and bottom (0–19: 86% bad). The 40–59 and 60–79 bands remain close to coin-flip (46.7% and 50.3% positive), so composite scoring still lacks middle-range discrimination. The threshold sweep is at clear diminishing returns: the current min_claude_score of 25 cuts 28.5% of bad while losing 7.1% of positives; moving to 30 would cut 43.7% of bad but cost 13.4% of positives, with 'interesting' articles losing 18.8%. Per standing lessons I hold the floor rather than stepping further. The one new data point since last run is that moving from 25→30 now costs proportionally more good articles (8.1% vs earlier estimates), reinforcing the hold.

News remains the epicentre (79.8% bad, 19.2% positive) even with the Sep 23 max_slots.news=10 cap now ~6 weeks old, so the residual problem is relevance/scoring-prompt quality, which is forbidden auto-edit. Noise-to-signal has been stable-to-slightly-improving (window mean 2.34 across these runs, recent runs 2.6–2.8, well inside the historical band), and kagi_search_result_limit has already been raised twice in change history without durably moving the config value, so I do not re-propose it. Theme routing shows an 18.9% correction rate (153 routing bugs vs 140 theme-scoring misses), an essentially even split, so there is no single clear auto-tunable lever. Worst sources: Live for the Outdoors (Country Walking) is the only block candidate (9/9 bad, 0 positive). Edge (GamesRadar), NYT Top Stories, Ideal Home, Country Life, Domino and Country Guide are high-bad but carry some positives or insufficient samples, so they are surfaced as observations only. No knob changes are proposed this run.


No changes applied this run.


**Human recommendations**

- Scoring-prompt review for the news category: news is 79.8% bad in user feedback even with the max_slots.news=10 cap in place for ~6 weeks, and the sweep shows threshold tuning has reached diminishing returns. The residual problem appears to be relevance/local scoring for generic national and international news; a prompt-level review of the news scoring criteria is the most likely real fix.
- Composite-weighting review: band precision shows the 40–59 and 60–79 composite bands are close to coin-flip (46.7% and 50.3% positive). The composite (0.25Q + 0.55R + 0.20L) appears to lack middle-range discrimination when R and L collapse for most non-regional content. Consider whether relevance weighting or the R-dimension prompt needs rework.
- Source blocking candidate: Live for the Outdoors (Country Walking) is 9/9 bad with zero positive ratings and is flagged block_candidate=true. Recommend blocking in feeds.opml or the source blocklist; source blocking is not auto-tunable.
- Sources to monitor (not yet block-eligible): Edge (GamesRadar) 51/53 bad with 2 interesting; NYT Top Stories 44/49 bad with 4 positive; Ideal Home 30/33 bad with 3 interesting; Country Life 21/24 bad; Domino 18/21 bad; Country Guide 6/6 bad with small sample. Revisit if the positive rate stays at or near zero with more samples. Do not block any source with a positive rating.
- Theme-scoring misses (~140 of 293 corrections in the window) point to theme_description/scoring_prompt review for Monday, Tuesday, Wednesday and Thursday (Tuesday in particular has 34.6% positive and the lowest good_pct at 21.3%). Routing bugs (~153) are a separate selection-logic issue worth a code-level check.
- Podcast holdover bank has shrunk from ~2,600 to ~1,600 across this window; if the pool continues to deplete, the source mix or feed breadth may need attention. This is a sourcing question for the human rather than a threshold question.

## 2026-11-14

Audit window: 14 runs (2026-11-01T06:00:54.201534+00:00 to 2026-11-14T06:00:54.175280+00:00).


**Analysis**

The 14-day window (Nov 1–14) is the first full fortnight since the late-October observations, and the pipeline's infrastructure looks stable. Weekday theme raw means sit in their recent band (Monday ~10–11, Tuesday ~6, Wednesday ~10, Thursday ~5, Friday ~20–25, Saturday ~26–28, Sunday ~33–36), and podcast feeds consistently hit 100–104 articles per theme with large holdover banks. The weekday-theme collapse issue from July–August remains resolved; there is no regression, so I am not touching those levers. Bank sizes have drifted down steadily (roughly 2,050 to 1,000 across the window), consistent with the pool being consumed faster than it is replenished. That is worth watching but reads as pool depletion, not a scoring failure. Noise-to-signal is elevated but in range (window mean 2.46, min 1.04, max 3.37), with the upward drift in the last week tracking the recent rise in fetched volume rather than any change in final feed size.

User feedback (ground truth through Nov 7) is the binding signal and is unchanged in character: 56.5% bad overall, stratified weighted_positive_pct 41.5%, and a reject false-negative rate of 16.0%. Band precision separates clearly only at the top (80–100: 83.7% positive, 11.2% bad) and bottom (0–19: 86.4% bad). The 40–59 and 60–79 bands are close to coin-flip (45.5% and 49.2% positive), so composite scoring still lacks middle-range discrimination. The threshold sweep is at clear diminishing returns: the current min_claude_score of 25 cuts 26.4% of bad at 5.9% positive lost; moving to 30 would cut 41.3% of bad but cost 10.8% of positives, with 'interesting' articles losing 16.0%. Per standing lessons I hold the floor rather than stepping again. Given the cost curve and that the 25 floor was set only in September, I am not proposing a change this run.

News remains the epicentre (78.9% bad, 19.2% positive) even with the Sep 23 max_slots.news=10 cap now about seven weeks old, so the residual problem is relevance/scoring-prompt quality, which is forbidden auto-edit. Theme routing shows a 20.2% correction rate, split 168 routing bugs versus 142 theme-scoring misses, close to even, so no single auto-tunable lever stands out. Worst sources: Live for the Outdoors (Country Walking) is the only clean block candidate (8/8 bad, 0 positive). Edge (GamesRadar), NYT Top Stories, Ideal Home, Country Life, Boing Boing and Domino are high-bad but carry some positives or are below the sample threshold, so they are surfaced as observations only. kagi_search_result_limit has already been proposed upward twice without durably moving the config value, so I do not re-propose it. No knob changes are proposed this run.


No changes applied this run.


**Human recommendations**

- Scoring-prompt review for the news category. It is the epicentre of user-rated bad articles (78.9% bad, 19.2% positive over 90 days) and the Sep 23 max_slots.news=10 cap has not closed the gap. The residual problem appears to be relevance and local-fit scoring in the prompt, which threshold tuning cannot fix without unacceptable positive losses.
- Composite-weighting review. Band precision shows the 40–59 and 60–79 bands are near coin-flip (45–49% positive), so the composite does not separate good from bad in the middle range. Reweighting or prompt-level changes to relevance/quality discrimination are needed before further floor increases are worthwhile.
- Consider blocking Live for the Outdoors (Country Walking). It is the only clean block candidate (8/8 bad, 0 positive, block_candidate=true). Source blocking is not auto-tunable, so this is for the maintainer to decide.
- Observe, but do not yet block: Edge (GamesRadar), NYT Top Stories, Ideal Home (Country Homes & Interiors), Country Life, Boing Boing, Domino. All have high bad rates but either carry some positive ratings or sit below a sufficient sample threshold. Revisit if the bad rate persists after the next audit window.
- Upstream sourcing: bank sizes have fallen steadily across the window (≈2,050 → ≈1,000) and contender counts are shrinking, which suggests the pool is being depleted faster than it refills. If feed volume becomes a constraint, the lever is feeds.opml / source mix, which the agent cannot reach. kagi_search_result_limit has already been raised twice without durably changing the config value, so that path needs a human check of why the value is not sticking.
- Theme routing correction rate is about 20% (168 routing bugs versus 142 theme-scoring misses). The routing-bug share is worth a code-side look at selection logic, since that half is not a prompt issue; the scoring-miss share needs prompt review.

## 2026-11-21

Audit window: 14 runs (2026-11-08T06:00:50.865217+00:00 to 2026-11-21T06:00:50.447630+00:00).


**Analysis**

The 14-day window (Nov 8–21) shows infrastructure that is stable. Weekday theme raw means sit in their healthy band (Monday ~10–11, Tuesday ~6, Wednesday ~10, Thursday ~5, Friday ~20–24, Saturday ~27–28, Sunday ~35), and podcast feeds consistently hit ~100–104 articles per theme. The July–August weekday-theme collapse remains resolved with no regression, so those levers stay untouched. Bank sizes have continued to drift down (roughly 1,500 to 700), which reads as pool depletion rather than a scoring failure, since contender counts are still substantial on most days.

User feedback (ground truth through Nov 14) remains the binding signal: 54.4% bad overall, stratified weighted_positive_pct 41.5%, reject false-negative rate 14.9%. Band precision separates well only at the top (80–100: 81.7% positive, 10.6% bad) and bottom (0–19: 87.3% bad). The 40–59 and 60–79 bands are roughly coin-flip (45.9% and 49.1% positive), so composite scoring still lacks middle-range discrimination. The threshold sweep is at clear diminishing returns: the current min_claude_score of 25 cuts 25.2% of bad at 4.9% positive lost; moving to 30 would cut 39.1% of bad but cost 8.8% of positives, with 'interesting' articles losing 12.6%. Given that the 25 floor was set in September and the sweep is now flattening, I am holding rather than stepping again, consistent with standing lessons.

News is still the epicentre (77.0% bad, 20.4% positive) even with the Sep 23 max_slots.news=10 cap now about seven weeks old and news shipping at its cap. The residual problem is relevance/scoring-prompt quality, which is forbidden auto-edit and is re-surfaced as a human recommendation. Noise-to-signal is elevated but within its recent range (window mean 2.57, min 1.15, max 3.37); kagi_search_result_limit has been proposed upward twice in change history without durably moving the config value, so I do not re-propose it. Theme routing shows a 22.3% correction rate (185 routing bugs vs 152 theme-scoring misses), a near-even split, so no single auto-tunable lever dominates. Worst sources: Live for the Outdoors (Country Walking) remains the only clean block candidate (6/6 bad, 0 positive; sample is small, so surfaced for the operator rather than acted on). Edge (GamesRadar), Ideal Home, NYT Top Stories, Domino, Boing Boing, and Country Life carry high bad rates but have positives or are near the sample threshold, so they are observations only. No knob changes are proposed this run.


No changes applied this run.


**Human recommendations**

- News scoring-prompt review: news is 77% bad / 20% positive in user feedback even with max_slots.news=10 in place. The residual problem is relevance and local-fit scoring, which is prompt-level and outside the auto-tunable whitelist. Recommend rewriting the news scoring rubric to weight Cariboo/BC/rural relevance more heavily and to penalize generic national/international wire content.
- Theme-scoring prompt review: about 152 of the 337 theme-day corrections (~45%) are scoring misses rather than routing bugs, concentrated in Tuesday (Working Lands) and Thursday (Indigenous Lands). Recommend a human pass on the theme_description and scoring_prompt for these two days.
- Composite-weight reassessment: band precision shows the 40–59 and 60–79 composite bands are roughly coin-flip (46% and 49% positive), so the composite does little to separate positives from bad in the middle range. Threshold tuning cannot fix this; recommend a human review of the w_quality/w_relevance/w_local weighting and whether the relevance dimension is over- or under-weighted.
- Block-candidate for operator consideration: Live for the Outdoors (Country Walking) is 6/6 bad with 0 positive ratings. Sample is small, so not auto-acted on; operator may wish to block it if the pattern holds.
- Watch: pool depletion. Holdover bank has drifted from ~1,500 to ~700 over the window while contender counts remain high on most days. If bank size keeps falling, podcast themes may start to thin and the holdover_threshold / source mix will need human attention rather than further floor raises.

## 2026-11-28

Audit window: 14 runs (2026-11-15T06:01:15.252773+00:00 to 2026-11-28T06:00:47.727722+00:00).


**Analysis**

The 14-day window (Nov 15–28, 14 runs) shows infrastructure that is stable. Weekday theme raw means remain in their healthy bands (Monday ~10–11, Tuesday ~6, Wednesday ~10, Thursday ~5, Friday ~20–24, Saturday ~27–28, Sunday ~35–36), with no sign of the July–August collapse returning, so the resolved weekday-theme issue stays untouched. Podcast feeds consistently fill 100–109 articles per theme, and the relative_scaled flag remains active. Bank sizes have continued to drift down (roughly 1,000 to 600), which reads as the pool being consumed faster than replenished, not a scoring failure, since contender counts stay substantial on most days.

User feedback (ground truth through Nov 21) is the binding signal and is essentially unchanged: 52.1% bad overall, stratified weighted_positive_pct 41.5%, reject false-negative rate 14.7%. Band precision separates clearly only at the top (80–100: 81.7% positive, 10.1% bad) and bottom (0–19: 86.5% bad). The 40–59 and 60–79 bands remain close to coin-flip (46.0% and 48.8% positive), so composite scoring still lacks middle-range discrimination. The threshold sweep is at clear diminishing returns: the current min_claude_score of 25 cuts 23.9% of bad at 5.0% positive lost; moving to 30 would cut 36.6% of bad but cost 8.5% of positives, with 'interesting' articles losing 12.3%. Per standing lessons and the flattening curve, I hold the floor rather than stepping again.

News remains the epicentre (74.8% bad, 22.1% positive) even with the Sep 23 max_slots.news=10 cap now about nine weeks old, so the residual problem is relevance/scoring-prompt quality, which is forbidden auto-edit and is re-surfaced as a human recommendation. Noise-to-signal is in range (window mean 2.45, min 1.06, max 3.35), and kagi_search_result_limit has already been proposed upward twice without durably moving the config value, so I do not re-propose it. Theme routing shows a 24.1% correction rate, split 197 routing bugs versus 162 theme-scoring misses, a near-even split with no single auto-tunable lever. Worst sources: Live for the Outdoors (Country Walking) and My East Kootenay Now are 100% bad but have small samples (6 and 5); Edge (GamesRadar) at 44 items with 1 positive is the strongest observation but has positives, so it is not a block candidate. No knob changes are proposed this run.


No changes applied this run.


**Human recommendations**

- News quality (highest-priority human item): news is 74.8% bad and 22.1% positive in user feedback even with the Sep 23 max_slots.news=10 cap. The residual failure is relevance/local scoring, not volume. Recommend reviewing the scoring_prompt for the news category to tighten relevance judgments on general-news items that have no Cariboo/rural/resource angle, since threshold tuning now costs too many interesting items.
- Composite-score discrimination in the middle bands is weak: the 40–59 and 60–79 bands are roughly coin-flip (46% and 49% positive). Composite weighting/normalisation (scoring_weights, dimensional definitions) needs human review; this is outside the auto-tunable whitelist.
- Theme routing correction rate is 24.1% (197 routing bugs vs 162 theme-scoring misses). The scoring-miss share indicates theme_description/scoring_prompt review for the affected days, which is forbidden auto-edit territory.
- Source-level review (operator decision, not auto-tunable): Live for the Outdoors (Country Walking) is 6/6 bad with zero positives and My East Kootenay Now is 5/5 bad, but both samples are small. Consider blocking Live for the Outdoors if the pattern holds next window; do not block sources with any positive rating (Edge/GamesRadar, NYT Top Stories, Ideal Home, Country Life, Boing Boing, Country Guide all carry some positives and are not block candidates).
- Upstream volume: noise-to-signal is in range (window mean 2.45), but bank sizes have fallen steadily (~1,000 to ~600). If pool depletion becomes a feed-scarcity problem, the operator may want to review feeds.opml sourcing; no knob reaches this, so it is a sourcing question for the human.
- Standing context for the operator: the feedback signal indicates the ~25 min_claude_score floor is at the flat part of its curve. Further quality gains will likely need prompt- or composite-level changes rather than threshold steps.

## 2026-12-05

Audit window: 14 runs (2026-11-22T06:00:52.515796+00:00 to 2026-12-05T06:00:58.399028+00:00).


**Analysis**

The 14-day window (Nov 22 – Dec 5) shows infrastructure that is stable. Weekday theme raw means remain in their healthy bands (Monday ~10–11, Tuesday ~6–7, Wednesday ~10, Thursday ~5–6, Friday ~24–25, Saturday ~27–28, Sunday ~34–36), so the July–August weekday-theme collapse stays resolved with no regression; those levers are untouched. Podcast feeds consistently fill 100–110 articles per theme, and bank sizes have settled in the 600–700 range rather than continuing their downward drift, which suggests pool consumption is now roughly balanced by replenishment. Noise-to-signal is in range (window mean 2.38, min 1.06, max 3.29) with the recent upward movement tracking fetched volume rather than any change in final feed size.

User feedback is the binding signal and is essentially unchanged in character: 50.6% bad overall, stratified weighted_positive_pct 41.2%, reject false-negative rate 15.2%. Band precision separates well only at the top (80–100: 79.1% positive, 10.4% bad) and bottom (0–19: 85.0% bad). The 40–59 and 60–79 bands are close to coin-flip (44.8% and 48.5% positive), so composite scoring still lacks middle-range discrimination. The threshold sweep remains at diminishing returns: the current min_score of 25 cuts 22.6% of bad at 5.3% positive lost; moving to 30 would cut 34.7% of bad but cost 8.2% of positives, with 'interesting' articles losing 12.0%. Per standing lessons I hold the floor rather than stepping again.

News is still the epicentre (73.6% bad, 22.9% positive) even with the Sep 23 max_slots.news=10 cap, which has now been in place about ten weeks. The residual problem is relevance/scoring-prompt quality, a forbidden auto-edit, so it is re-surfaced as a human recommendation. Theme routing shows a 25.2% correction rate, split 213 routing bugs versus 166 theme-scoring misses, a near-even split with no single auto-tunable lever. kagi_search_result_limit has already been raised twice without durably moving the config value, so I do not re-propose it. Worst sources: Live for the Outdoors (Country Walking) is the only clean block candidate (6/6 bad, 0 positive), but the sample is small, so it is surfaced for the operator rather than acted on. Edge (GamesRadar, 43 items, 1 positive), Ideal Home, NYT Top Stories, Country Life, Country Living UK, and Boing Boing carry high bad rates but have some positives, so they are observations only and not block candidates. No knob changes are proposed this run.


No changes applied this run.


**Human recommendations**

- News scoring-prompt review (recurring, recommendation_pending): news is 73.6% bad / 22.9% positive in feedback even after the Sep 23 max_slots.news=10 cap has been in place about ten weeks. Threshold tuning has reached diminishing returns, and the residual problem is relevance/local scoring in the news prompt. Please review the news scoring prompt and category definition for over-generous relevance on general national/international items.
- Theme routing / theme-scoring review: 25.2% of day-level ratings were corrected (213 routing bugs vs 166 theme-scoring misses). The routing-bug share suggests the routing step itself needs inspection, and the scoring-miss share suggests theme_description/scoring_prompt review for Monday, Tuesday, Wednesday and Thursday. Both are forbidden auto-edit.
- Composite scoring discrimination in the middle bands: the 40–59 (44.8% positive) and 60–79 (48.5% positive) bands are close to coin-flip, so the composite weighting itself lacks middle-range discrimination. Threshold changes cannot fix this; a human review of the dimension weighting or the relevance prompt is needed.
- Source review (human-only, not auto-tunable): Live for the Outdoors (Country Walking) is 6/6 bad with 0 positive and is the only clean block candidate, though the sample is small. Edge (GamesRadar, 43 items, 1 positive), Ideal Home (Country Homes & Interiors), NYT Top Stories, Country Life, Country Living UK, and Boing Boing show very high bad rates but carry some positives, so they are observations only and should not be blocked on this evidence. My East Kootenay Now (5/5 bad) has too small a sample to act on.
- Upstream volume: noise-to-signal is in range but elevated (window mean 2.38). kagi_search_result_limit was raised 10→12 twice in change history without durably moving the config value. Verify whether that change is actually persisting in config before any further upstream adjustment is considered.

## 2026-12-13

Audit window: 18 runs (2026-11-29T06:00:49.679208+00:00 to 2026-12-13T01:46:17.180248+00:00).


**Analysis**

The 14-day window (Nov 29 – Dec 13, 18 runs) shows stable infrastructure. Weekday theme raw means sit in their healthy bands (Monday ~10–11, Tuesday ~7–8, Wednesday ~10, Thursday ~5, Friday ~23–24, Saturday ~26–28, Sunday ~35–37). The July–August weekday-theme collapse remains resolved with no regression, so those levers stay untouched. Podcast feeds consistently fill 100–110 articles per theme, bank sizes have held roughly steady in the 470–700 range over the window, and noise-to-signal is in range (window mean 2.1, min 0.85, max 3.3) with the most recent runs at the lower end, which tracks the upstream fetch volume dropping in the last few days rather than any change in final feed size.

User feedback, the binding ground truth, is in line with prior weeks: 47.7% bad overall, stratified weighted_positive_pct 41.9%, reject false-negative rate 17.3%. Band precision separates well only at the top (80–100: 79.0% positive, 10.1% bad) and bottom (0–19: 82.5% bad). The 40–59 and 60–79 bands remain close to coin-flip (45.8% and 48.7% positive), so composite scoring still lacks middle-range discrimination. The threshold sweep is still at diminishing returns: the current min_score of 25 cuts 20.4% of bad at 5.5% positive lost, and moving to 30 would cut 31.7% of bad but cost 8.5% of positives, with interesting articles losing 12.5%. Per standing lessons I hold the floor rather than stepping again.

News remains the epicentre (70.3% bad, 25.7% positive), and the Sep 23 max_slots.news=10 cap is now about eleven weeks old. The residual problem is relevance/scoring-prompt quality, a forbidden auto-edit, so it stays a human recommendation. Theme routing shows a 26.5% correction rate, split 220 routing bugs versus 170 theme-scoring misses, close to even, so no single auto-tunable lever stands out. Friday and Saturday have the best day-fit (good_pct ~36% and ~31%) while Thursday has the weakest positive rate (35.2%) and the highest corrected_away count (70), which is worth watching but does not yet justify a knob change. Worst sources: Edge (GamesRadar) is the largest high-bad source (38/39 bad) but has one positive rating, so it is not a block candidate; Country Life, Ideal Home, The Atlantic Culture, NYT Top Stories, Boing Boing, KFF Health News and Country Living UK all carry high bad rates but also positives or small samples, so they are surfaced as observations only. No source is a clean block candidate this run. kagi_search_result_limit has already been raised twice without durably moving the config value, so I do not re-propose it. No knob changes are proposed this run.


No changes applied this run.


**Human recommendations**

- News relevance/scoring prompt review: news is still 70% bad in user feedback and 26% positive, and the Sep 23 max_slots.news cap has not closed the gap after ~11 weeks. Threshold tuning has reached diminishing returns (min_score 25→30 costs ~8.5% of positives). The residual problem looks like relevance scoring for news items that are general-interest rather than rural/BC/resource-relevant. A scoring_prompt review for the news category is the most likely lever.
- Composite scoring discriminates weakly in the 40–79 band (roughly 46–49% positive in feedback). Reweighting the composite or adding a dimension that separates 'good' from 'interesting' in the middle range would likely recover more than further threshold moves. This is a forbidden-territory change to scoring weights/prompts and needs human judgement.
- Theme routing and scoring misses are now at a 26.5% correction rate, split almost evenly (220 routing bugs vs 170 theme-scoring misses). The routing bugs are the more tractable half and may point to specific keyword or anti-keyword gaps in the schedule that a human could audit. Thursday in particular has the highest corrected_away count (70) and the lowest positive rate among the weekdays (35.2%).
- Source review (human only): Edge (GamesRadar) is 38/39 bad with one positive — a near-certain removal candidate if the operator is willing to accept losing the one positive. Country Life, Ideal Home and Country Living UK are high-bad home/interiors sources whose content is largely decor filler; the operator may wish to review or block them. None meet the block-candidate threshold (any positive rating disqualifies), so these are surfaced only for manual judgement.
- Upstream volume: noise-to-signal is in range this window, but kagi_search_result_limit has been proposed upward twice in change history without the config value durably moving. If the config still reads 10 and noise-to-signal rises again, the operator should check whether that proposal path is being overwritten or reverted elsewhere.

## 2026-12-19

Audit window: 20 runs (2026-12-06T06:00:50.693587+00:00 to 2026-12-19T06:01:39.569827+00:00).


**Analysis**

The 14-day window (Dec 6–19, 20 runs) shows stable infrastructure. Weekday theme raw means are within healthy bands (Monday ~10–12, Tuesday ~7–8, Wednesday ~10–11, Thursday ~5, Friday ~22–25, Saturday ~26–27, Sunday ~35–36). The July–August weekday-theme collapse remains resolved with no regression, so those levers are untouched. Podcast feeds consistently fill 100–110 articles per theme, and bank sizes have held roughly steady in the 500–700 range rather than continuing to drift down, which suggests pool consumption is balanced by replenishment. Noise-to-signal is in range (window mean 1.51, min −0.03, max 3.3), with the most recent runs trending lower as fetch volume eased; final feed sizes have grown to 700–840, which reflects the larger news lane rather than any change in the gate.

User feedback, the binding ground truth, is essentially unchanged: 44.1% bad overall, stratified weighted_positive_pct 41.9%, reject false-negative rate 18.1%. Band precision separates well at the top (80–100: 79.3% positive, 8.6% bad) and bottom (0–19: 78.6% bad), but the 40–59 and 60–79 bands remain close to coin-flip (46.5% and 49.5% positive), so composite scoring still lacks middle-range discrimination. The threshold sweep is at clear diminishing returns: the current min_score of 25 cuts 19.3% of bad at 5.7% positive lost; moving to 30 would cut 30.4% of bad but cost 8.4% of positives, with interesting articles losing 11.7%. Per standing lessons and the flattening cost curve, I hold the floor rather than stepping again.

News remains the weakest category (66.1% bad, 29.2% positive) even with the Sep 23 max_slots.news=10 cap now about twelve weeks old. The residual problem is relevance/scoring-prompt quality, a forbidden auto-edit, so it is re-surfaced as a human recommendation. Theme routing shows a 28.0% correction rate, split 221 routing bugs versus 164 theme-scoring misses, close to even, so no single auto-tunable lever dominates. Source-level: Boing Boing (11/11 bad) and Ideal Home (9/9 bad) are block candidates by the calibration definition, but both are small-sample; per standing directive I surface them to the operator rather than act. Edge (GamesRadar, 35 items, 2 positives) is high-bad but not a block candidate. kagi_search_result_limit has already been raised twice without durably moving the config value, so I do not re-propose it. No knob changes are proposed this run.


No changes applied this run.


**Human recommendations**

- News relevance/scoring-prompt review (recurring, now ~12 weeks): news is 66.1% bad and 70% of its rated articles are below the good/interesting bar. Threshold tuning is exhausted — the composite score barely separates positives from negatives in the 40–79 band (46–49% positive). Recommend a rewrite of the news scoring_prompt to weight relevance to the curator's interests more sharply and penalise generic national/international wire content.
- Composite-score middle-band discrimination: 40–59 and 60–79 composite bands are near coin-flip (46.5% and 49.5% positive). This is a weighting/prompt issue (human-only) and is the main ceiling on further quality-gate gains.
- Theme routing and scoring correction rate is 28% (221 routing bugs vs 164 theme-scoring misses). Routing bugs are the larger share and may be addressable via routing logic review; theme-scoring misses need prompt review. Thursday (Indigenous Lands) has the highest corrected_away count (68) and the weakest positive rate (36.7%); worth a focused look at its scoring_prompt and keyword set.
- Source block candidates for operator decision (not acted on by calibration, small samples): Boing Boing (11 rated, 0 positive, 100% bad) and Ideal Home (Country Homes & Interiors) (9 rated, 0 positive, 100% bad). Live for the Outdoors (Country Walking) is 5/5 bad but below sample threshold. Edge (GamesRadar) is 33/35 bad but has 2 positives, so it is not a block candidate.
- Bank/pool depletion watch: holdover bank sizes have stabilised in the 500–700 range after drifting down through November. If they fall further, consider whether upstream source volume (feeds.opml, human-only) needs review.

## 2026-12-26

Audit window: 17 runs (2026-12-13T01:46:17.180248+00:00 to 2026-12-26T06:01:31.561896+00:00).


**Analysis**

The 14-day window (Dec 13 onward, 17 runs) shows stable pipeline infrastructure. Weekday theme raw means sit in their healthy bands (Monday ~11–12, Tuesday ~7–9, Wednesday ~10–11, Thursday ~5, Friday ~22–25, Saturday ~26–28, Sunday ~33–36), and the July–August weekday-theme collapse remains resolved with no regression, so those levers stay untouched. Podcast feeds consistently fill 100–110 articles per theme. Bank sizes have held roughly steady in the 470–700 range over recent runs after drifting down earlier, which reads as pool consumption now roughly balanced by replenishment. Noise-to-signal is in range (window mean ~1.5 across the most recent benchmark week, with the latest runs trending lower as fetch volume eased), and final feeds have grown to 700–840, driven by the news lane rather than any change in the gate.

User feedback, the binding ground truth, is essentially unchanged: roughly 44–48% bad overall, stratified weighted_positive_pct ~42%, reject false-negative rate ~18%. Band precision separates well at the top (80–100: ~79% positive, ~9% bad) and bottom (0–19: ~79% bad), but the 40–59 and 60–79 bands remain close to coin-flip (~46% and ~49% positive), so composite scoring still lacks middle-range discrimination. The threshold sweep is at clear diminishing returns: the current min_claude_score of 25 cuts ~19% of bad at ~5.7% positive lost, and moving to 30 would cut ~30% of bad but cost ~8.4% of positives, with 'interesting' articles losing ~12%. Per standing lessons and the flattening cost curve, I hold the floor rather than stepping again.

News remains the weakest category (~66% bad, ~29% positive) even with the Sep 23 max_slots.news=10 cap now about twelve weeks old. The residual problem is relevance/scoring-prompt quality, a forbidden auto-edit, so it is re-surfaced as a human recommendation. Theme routing shows a ~28% correction rate split almost evenly between routing bugs (~221) and theme-scoring misses (~164), so no single auto-tunable lever dominates. Source-level: Boing Boing (11/11 bad) and Ideal Home (9/9 bad) meet the block-candidate definition but both are small-sample, so I surface them to the operator rather than act. Edge (GamesRadar) is high-bad but has positives and is not a block candidate. kagi_search_result_limit has already been raised twice without durably moving the config value, so I do not re-propose it. No knob changes are proposed this run.


No changes applied this run.


**Human recommendations**

- News scoring prompt review: news is still ~66% user-rated bad (~29% positive) roughly twelve weeks after the max_slots.news=10 cap. Threshold tuning has hit diminishing returns (min_claude_score 25→30 would cut ~30% of bad but lose ~8% of positives and ~12% of 'interesting' items). The residual problem looks like relevance in the scoring prompt for news, which is outside auto-tunable knobs.
- Composite scoring discrimination in the 40–79 range is near coin-flip (~46% and ~49% positive in the 40–59 and 60–79 bands). Threshold tuning has a ceiling until composite weighting (w_quality/w_relevance/w_local) or the per-dimension scoring prompts are reviewed.
- Theme routing and scoring misses remain ~28% of day-level corrections, split roughly evenly between routing bugs (~221) and theme-scoring misses (~164). The routing-bug share in particular looks like a code/logic issue worth inspecting by a human; the scoring-miss share needs prompt review.
- Source blocking candidates for operator review (not acted on; small samples): Boing Boing (11/11 bad, 0 positive) and Ideal Home (9/9 bad, 0 positive). Edge (GamesRadar) is high-bad (~38/39 bad historically) but has at least one positive, so it is an observation only. Confirm whether to add either to the blocklist; neither is currently listed in the already-blocked set.
- Thursday (Indigenous Lands & Innovation) has the weakest positive rate of the weekday themes (~35%) and the highest corrected_away count (~61–70), which may warrant a human look at Thursday's theme description and keywords alongside the routing-bug investigation.
