# History rewrite: remove reader data and listener mail from public history

Run by the producer, on a desktop (the podcast repo is ~5.9 GB), **after** cutover: both PRs merged, `curator-data` seeded, and one green nightly, one 08:05 podcast run and one review-page save have landed in `curator-data`. Design: `docs/superpowers/specs/2026-12-03-private-reader-data-design.md`.

A rewrite changes every commit hash from the first touched commit on. Open PRs, local clones and the bots' checkouts all go stale; that is why the bots are paused and every clone is re-made afterwards.

Dry run, 2026-12-03, on a bare clone of super-rss-feed (no push): 2,924 → 2,579 commits in 3 s, zero matches left for any moved path, and the test suite passed on the rewritten branch (617). The podcast repo was not dry-run (size); step 4 checks it before pushing.

## 0. Tools

```bash
pip install git-filter-repo      # or: brew install git-filter-repo
git filter-repo --version
```

## 0b. Before you `git pull` the merged PR (any local clone)

The PR untracks the taste files (`config/news_interests.txt`, `standing_preferences.txt`, `feedback_examples.txt`) and `feedback/`; pulling it deletes them from your working tree. Copy them aside first, then into your curator-data clone:

```bash
mkdir -p ../taste-backup && cp -r config/news_interests.txt config/standing_preferences.txt \
  config/feedback_examples.txt feedback ../taste-backup/
```

## 1. Pre-flight (stop if any fails)

```bash
# curator-data holds every rating file the public repo does
gh api repos/zirnhelt/curator-data/contents/feedback --jq 'length'
gh api repos/zirnhelt/super-rss-feed/contents/feedback --jq 'length' 2>/dev/null || echo "already gone from main"
# and the latest email queue
gh api repos/zirnhelt/curator-data/contents/podcasts/email_queue.json --jq '.size'
```

The two counts must match (or main's copy is already gone).

Copy the podcast's past review reports into curator-data before step 4 removes them (from 2026-10-18 they open with the verdict table and the producer's quoted notes):

```bash
git clone --depth 1 https://github.com/zirnhelt/curated-podcast-generator cpg-reviews
cp cpg-reviews/reviews/review_*.md <your curator-data clone>/reviews/   # commit and push there
```

Delete the "Script Review" issues (32 on 2026-12-03; they carried the same table and notes). Deleting an issue is permanent and needs the repo owner:

```bash
gh issue list -R zirnhelt/curated-podcast-generator --label script-review --state all --limit 200 \
  --json number --jq '.[].number' | xargs -n1 gh issue delete -R zirnhelt/curated-podcast-generator --yes
``` The stale copy of the queue on the podcast's gh-pages must already be deleted (cutover step); check:

```bash
curl -sI https://zirnhelt.github.io/curated-podcast-generator/podcasts/email_queue.json | head -1   # expect 404
```

## 2. Pause every writer

```bash
for wf in generate-feed.yml refresh-hot.yml refresh-editorial.yml weekly-maintenance.yml; do
  gh workflow disable "$wf" -R zirnhelt/super-rss-feed; done
for wf in daily-podcast.yml ingest-emails.yml periodic-review.yml; do
  gh workflow disable "$wf" -R zirnhelt/curated-podcast-generator; done
```

Pause the scheduled Claude tasks that push here (the roadmap fixer) for the window. Don't rate articles until step 6.

## 3. Rewrite super-rss-feed

```bash
git clone --mirror https://github.com/zirnhelt/super-rss-feed srf.git
cp -r srf.git srf-backup.git            # rollback copy: keep it a week
cd srf.git
cat > ../srf-paths.txt <<'EOF'
feedback/
config/feedback_examples.txt
config/standing_preferences.txt
config/news_interests.txt
config/scoring_interests.txt
FEEDBACK_TRAINING_LOG.md
article_review_audit_summary.json
reports/weekly_metrics.jsonl
glob:reports/ARTICLE_REVIEW_AUDIT_*.md
glob:ARTICLE_REVIEW_AUDIT_*.md
feed-review.json
EOF
# The address also appears in this repo's docs of 2026-12-03.
read -r -p "Producer Gmail address: " PRODUCER_EMAIL   # never written into either repo
printf '%s==>producer.test@gmail.com\n' "$PRODUCER_EMAIL" > ../producer-text.txt
git filter-repo --invert-paths --paths-from-file ../srf-paths.txt --replace-text ../producer-text.txt
```

`config/scoring_interests.txt` and the root-level audits are the files' older paths. `feed-review.json` lives only on gh-pages, where every copy before this change carried `_review_stats` (rating counts and the reader's frequent notes); the review page is empty until the next nightly writes it again.

**Optional, before the push:** the interest profile was inline in code and docs before it moved to `config/` (commits up to `Refactor: Extract configuration to config/ directory`), and two tests named three preference lines for a few commits. Paths can't reach those; text replacement can. List the lines to blank in a file kept outside the repo, one `literal==>` per line, and run `git filter-repo --replace-text ../srf-text.txt`. Skip it if that era doesn't matter for the showcase.

## 4. Rewrite curated-podcast-generator

```bash
git clone --mirror https://github.com/zirnhelt/curated-podcast-generator cpg.git
cp -r cpg.git cpg-backup.git
cd cpg.git
# The queue's every path in history: filter all of them.
git log --all --format= --name-only | grep -i email_queue | sort -u
# ../producer-text.txt is the file step 3 wrote.
git filter-repo --invert-paths --path podcasts/email_queue.json --path-glob 'reviews/review_*.md' \
  --replace-text ../producer-text.txt
```

Add a `--path` for any other path the `grep` lists. The review reports go whole: the model's part also answered the producer's notes.

## 5. Verify, then push (both repos)

```bash
git log --all --format= --name-only | grep -cE '^feedback/|ARTICLE_REVIEW_AUDIT_|news_interests|scoring_interests|standing_preferences.txt$|feedback_examples.txt$|TRAINING_LOG|audit_summary|weekly_metrics|feed-review.json'   # super-rss: 0
git log --all --format= --name-only | grep -cE 'email_queue|reviews/review_'                # podcast: 0
git log --all -p | grep -c "$PRODUCER_EMAIL"                                              # both: 0
```

`filter-repo` drops the `origin` remote; re-add it and push branches and tags only. A `--mirror` push would also try `refs/pull/*`, which GitHub refuses.

```bash
git remote add origin https://github.com/zirnhelt/<repo>
git push --force --all origin
git push --force --tags origin
```

## 6. Resume

```bash
# re-enable everything disabled in step 2
gh workflow enable generate-feed.yml -R zirnhelt/super-rss-feed   # … and the rest
```

Delete and re-clone every local checkout of both repos (desktop, any cloud session). An old clone pushed back would restore the history. Watch one nightly and one 08:05 podcast run.

## 7. What a rewrite can't reach

- **Pull-request refs.** GitHub keeps `refs/pull/<n>/head` for every PR (417+ in super-rss-feed); old PR pages and their commits still show the removed files. Ask GitHub Support to "remove cached views and dereference unreferenced commits" for both repos after the push (support.github.com → "Remove sensitive data"), naming the files.
- **Forks and copies.** No forks existed on 2026-12-03. Anything already cloned or cached elsewhere stays as it was.
- **Workflow artifacts** older than this change carried the audit (30-day retention): they expire by themselves.

## Rollback

Until the first green nightly after the push, `git push --force --all origin` from the `-backup.git` copies restores the old history exactly.
