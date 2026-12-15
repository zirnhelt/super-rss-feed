# Private Reader Data Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Move the producer's ratings, everything derived from them, and the podcast's email queue into the private repo `zirnhelt/curator-data`, with both pipelines running unchanged, then rewrite public history.

**Architecture:** Each public repo gets one path helper, `config_loader.private_path(rel)`, which resolves against `$CURATOR_DATA_DIR` when set and against the repo root otherwise. `curator-data` mirrors the public repos' relative paths (`feedback/…`, `config/news_interests.txt`, `podcasts/email_queue.json`), so the helper is a root swap, nothing else. Workflows check `curator-data` out into `_data/`, set `CURATOR_DATA_DIR=_data`, and commit private files there.

**Tech Stack:** Python 3.11, pytest, GitHub Actions (`actions/checkout` pinned SHA already used in each repo), GitHub Contents API (review page).

**Spec:** `docs/superpowers/specs/2026-12-03-private-reader-data-design.md` (super-rss-feed). One deviation, approved with this plan: the private layout mirrors today's paths instead of `email/email_queue.json` and `logs/…`.

## Global Constraints

- Default with `CURATOR_DATA_DIR` unset = today's in-repo path, so the test suites and local runs need no env.
- The three moved config files fall back to `config/examples/<stem>.example.txt` when the private file is absent.
- Every write still goes through `atomic_write_json` / `atomic_write_text`.
- One token: secret `CURATOR_DATA_TOKEN` (fine-grained, contents read/write on `zirnhelt/curator-data` only), in both public repos.
- Stays public on purpose: `proposals/`, `weekly-state-article.json` (aggregates only; checked: no rated titles), `FEED_REVIEW_*` / `CORPUS_ALIGNMENT_*` reports, the weekly report HTML, podcast `config/standing_notes.txt` (checked: no listener names), podcast `config/credits.json` (the show's on-air credits and copyright).
- Cross-repo contracts in both CLAUDE.md files move in the same PRs as the code.
- super-rss work on branch `claude/public-repo-sharing-review-lzhe7v` in super-rss-feed; podcast work on the same branch name in curated-podcast-generator. Never run paid scripts to test.

## Moved paths

| Repo | Relative path (same in `curator-data`) |
|---|---|
| super-rss-feed | `feedback/` (all of it, incl. `clicks/`, `archive/`, ledgers) |
| super-rss-feed | `config/feedback_examples.txt`, `config/standing_preferences.txt`, `config/news_interests.txt` |
| super-rss-feed | `FEEDBACK_TRAINING_LOG.md`, `article_review_audit_summary.json`, `reports/weekly_metrics.jsonl`, `reports/ARTICLE_REVIEW_AUDIT_*.md` |
| curated-podcast-generator | `podcasts/email_queue.json` |

## Review Focus

1. **`CURATOR_DATA_DIR` set but checkout failed or empty** → a reader must not treat it as "no ratings" silently. `private_path` raises `FileNotFoundError` naming the env var when the root itself doesn't exist (test in Task 1).
2. **Private config absent in a fresh clone** → the curator runs on the example files and says so once on stdout, not crash (test in Task 1).
3. **Two writers to `curator-data` in one night** (nightly clicks commit and the review page's save) → `_data` commits rebase-and-retry, same as the public commit step (Task 4 uses the existing retry helper pattern).
4. **Review page saves while the token lacks `curator-data` access** → the page shows the existing `TOKEN_REJECTED` message, not a generic failure (Task 3 keeps the 401/403 branch on the new URL).
5. **A moved path reappears in the public repo** (an old `git add -A`, a script default) → `.gitignore` entries plus a test listing every moved path as ignored (Task 4).

---

### Task 1: `private_path` helper and example configs (super-rss-feed)

**Files:**
- Modify: `config_loader.py` (add helpers near `CONFIG_DIR`, line 13; `load_news_interests` line 55; `load_standing_preferences` line 68)
- Create: `config/examples/news_interests.example.txt`, `config/examples/standing_preferences.example.txt`, `config/examples/feedback_examples.example.txt`
- Test: `tests/test_private_path.py`

**Interfaces:**
- Produces: `private_path(rel: str) -> Path`; `private_config_path(name: str) -> Path` (e.g. `private_config_path('news_interests.txt')`).

- [ ] **Step 1: Write the failing tests**

```python
def test_private_path_defaults_to_repo_root(monkeypatch):
    monkeypatch.delenv('CURATOR_DATA_DIR', raising=False)
    assert config_loader.private_path('feedback') == config_loader.BASE_DIR / 'feedback'

def test_private_path_uses_data_dir(monkeypatch, tmp_path):
    monkeypatch.setenv('CURATOR_DATA_DIR', str(tmp_path))
    assert config_loader.private_path('feedback/x.json') == tmp_path / 'feedback/x.json'

def test_private_path_missing_root_raises(monkeypatch, tmp_path):
    monkeypatch.setenv('CURATOR_DATA_DIR', str(tmp_path / 'nope'))
    with pytest.raises(FileNotFoundError, match='CURATOR_DATA_DIR'):
        config_loader.private_path('feedback')

def test_private_config_falls_back_to_example(monkeypatch, tmp_path):
    monkeypatch.setenv('CURATOR_DATA_DIR', str(tmp_path))
    p = config_loader.private_config_path('news_interests.txt')
    assert p == config_loader.CONFIG_DIR / 'examples' / 'news_interests.example.txt'

def test_private_config_prefers_private(monkeypatch, tmp_path):
    (tmp_path / 'config').mkdir(); (tmp_path / 'config/news_interests.txt').write_text('x')
    monkeypatch.setenv('CURATOR_DATA_DIR', str(tmp_path))
    assert config_loader.load_news_interests() == 'x'

def test_examples_validate():
    # the public fallback must pass the same validation as the real files
    assert not config_loader.validate_config().get('news_interests.txt')
```

- [ ] **Step 2:** `python -m pytest tests/test_private_path.py -q` → FAIL (`private_path` not defined).
- [ ] **Step 3:** Add `BASE_DIR = Path(__file__).parent`, `private_path`, `private_config_path` to `config_loader.py`; point `load_news_interests` and `load_standing_preferences` at `private_config_path(...)`. Write the three example files: generic, structurally identical to the real ones (same section headers, 3–5 neutral example lines each, no personal topics), so the curator's parsers (`cohere_integration.py:45` PRIMARY/SECONDARY sections) still work on them.
- [ ] **Step 4:** `python -m pytest tests/ -q && python config_loader.py` → all pass, config valid.
- [ ] **Step 5:** Commit `config_loader.py config/examples tests/test_private_path.py` — "Add private_path for reader data".

### Task 2: Route every reader and writer through `private_path` (super-rss-feed)

**Files (constant → new value):**
- `super_rss_curator_json.py:3933` `feedback_examples_file` → `private_config_path('feedback_examples.txt')`; `:6817` `CLICKS_DIR` → `private_path('feedback/clicks')`; `:7722`, `:7742`, `:7787`, `:8002` `Path('feedback')` → `private_path('feedback')`
- `article_review_audit.py:45` `FEEDBACK_DIR`, `:53` `METRICS_HISTORY_FILE`, `:2120` default output dir → `private_path(...)`
- `feedback_archive.py:49-53`, `feedback_trainer.py:35-37` (`EXAMPLES_FILE` → `private_path('config/feedback_examples.txt')`), `standing_preferences.py:44-46` (`PREFERENCES_FILE` → `private_path('config/standing_preferences.txt')`)
- `calibration_agent.py:47`, `generate_weekly_report.py:471` and `:696` → `private_path(...)`
- `generate_weekly_report.py:1289` audit link → `https://github.com/zirnhelt/curator-data/blob/main/reports/ARTICLE_REVIEW_AUDIT_{date}.md`
- `cohere_integration.py`, `feed_discovery.py:647`: read interests via `config_loader.load_news_interests()`, not a path
- Test: `tests/test_private_path.py` (extend)

**Interfaces:** Consumes Task 1's helpers. Module-level constants are resolved at import; workflows set the env before the process starts, and existing tests keep monkeypatching the module constants.

- [ ] **Step 1: Failing tests**

```python
MODULES = ['super_rss_curator_json', 'article_review_audit', 'feedback_archive',
           'feedback_trainer', 'standing_preferences', 'calibration_agent',
           'generate_weekly_report', 'feed_discovery', 'cohere_integration']

@pytest.mark.parametrize('mod', MODULES)
def test_no_hardcoded_private_paths(mod):
    src = Path(f'{mod}.py').read_text()
    for needle in ("Path('feedback')", 'Path("feedback")', "'feedback_examples.txt'",
                   "Path('FEEDBACK_TRAINING_LOG.md')", 'Path("article_review_audit_summary.json")',
                   "'reports' / 'weekly_metrics.jsonl'", 'Path("reports/weekly_metrics.jsonl")'):
        assert needle not in src, f'{mod} hardcodes {needle}'

def test_load_ratings_reads_data_dir(monkeypatch, tmp_path):
    (tmp_path / 'feedback').mkdir()
    (tmp_path / 'feedback/2026-12-01.json').write_text(json.dumps(
        {'date': '2026-12-01', 'ratings': [{'url': 'https://a.test/x', 'rating': 'good'}]}))
    assert len(article_review_audit.load_ratings(tmp_path / 'feedback')) == 1
```

- [ ] **Step 2:** Run → `test_no_hardcoded_private_paths` FAILS for each module.
- [ ] **Step 3:** Replace the constants listed above. The `'feedback_examples.txt'` string may stay inside `private_config_path(...)` calls; adjust the needle to `CONFIG_DIR / 'feedback_examples.txt'` if that reads clearer.
- [ ] **Step 4:** `python -m pytest tests/ -q` → all ~450 pass; `git status` clean of caches.
- [ ] **Step 5:** Commit — "Read and write reader data through private_path".

### Task 3: Review page saves ratings to `curator-data` (super-rss-feed)

**Files:** Modify `review.html:546` and `saveFeedbackEntries` (~line 1213). Test: `tests/test_review_page_targets.py`.

- [ ] **Step 1: Failing test**

```python
def test_ratings_go_private_proposals_stay_public():
    src = Path('review.html').read_text()
    assert "FEEDBACK_CONTENTS = 'https://api.github.com/repos/zirnhelt/curator-data/contents/'" in src
    assert '${FEEDBACK_CONTENTS}feedback/${todayKey}.json' in src
    assert "GITHUB_CONTENTS = 'https://api.github.com/repos/zirnhelt/super-rss-feed/contents/'" in src  # proposals
    assert '${GITHUB_CONTENTS}feedback/' not in src
```

- [ ] **Step 2:** Run → FAIL.
- [ ] **Step 3:** Add `const FEEDBACK_CONTENTS` next to `GITHUB_CONTENTS`; use it in `saveFeedbackEntries` only. CSP already allows `https://api.github.com`. Keep the 401/403 → `TOKEN_REJECTED` branch unchanged. Update the comment above the constant: the token needs contents write on both repos.
- [ ] **Step 4:** Run the test and the suite → PASS.
- [ ] **Step 5:** Commit — "Review page saves ratings to curator-data".

### Task 4: Workflows, `.gitignore`, guard hook (super-rss-feed)

**Files:** `.github/workflows/generate-feed.yml`, `.github/workflows/weekly-maintenance.yml` (jobs `feedback-training` 254, `standing-preferences` 315, `quality-review` 376, `calibration` 206, `report` 507), `.gitignore`, `.claude/hooks/guard.py:56`, `.claude/settings.json:23-24`. Test: `tests/test_private_data_workflows.py`.

**Interfaces:** Every job that runs a script from Task 2 gets, right after its existing checkout:

```yaml
      - name: Check out private reader data
        uses: actions/checkout@fbc6f3992d24b796d5a048ff273f7fcc4a7b6c09 # v5.1.0
        with:
          repository: zirnhelt/curator-data
          token: ${{ secrets.CURATOR_DATA_TOKEN }}
          path: _data
```
and job-level `env: CURATOR_DATA_DIR: _data`. Private writes are committed with a `_data` commit step (`git -C _data add -A && git -C _data commit … && git -C _data pull --rebase && git -C _data push`, three attempts, matching the public commit step's retry).

- [ ] **Step 1: Failing tests**

```python
MOVED = ['feedback/', 'config/feedback_examples.txt', 'config/standing_preferences.txt',
         'config/news_interests.txt', 'FEEDBACK_TRAINING_LOG.md', 'article_review_audit_summary.json',
         'reports/weekly_metrics.jsonl', 'reports/ARTICLE_REVIEW_AUDIT_2026-01-01.md', '_data/']

@pytest.mark.parametrize('path', MOVED)
def test_moved_path_is_ignored(path):
    assert subprocess.run(['git', 'check-ignore', '-q', path]).returncode == 0

READERS = ('super_rss_curator_json.py', 'article_review_audit.py', 'feedback_archive.py',
           'feedback_trainer.py', 'standing_preferences.py', 'calibration_agent.py',
           'generate_weekly_report.py')

def test_every_reader_job_has_private_data():
    for wf in ('generate-feed.yml', 'weekly-maintenance.yml'):
        jobs = yaml.safe_load(Path('.github/workflows', wf).read_text())['jobs']
        for name, job in jobs.items():
            runs = ' '.join(s.get('run', '') for s in job.get('steps', []))
            if any(r in runs for r in READERS):
                assert job.get('env', {}).get('CURATOR_DATA_DIR') == '_data', (wf, name)
                assert any(s.get('with', {}).get('repository') == 'zirnhelt/curator-data'
                           for s in job['steps']), (wf, name)

def test_no_public_commit_of_moved_paths():
    for wf in Path('.github/workflows').glob('*.yml'):
        src = wf.read_text()
        for p in ('feedback/clicks', 'add -A feedback', 'config/feedback_examples.txt',
                  'config/standing_preferences.txt', 'FEEDBACK_TRAINING_LOG.md'):
            assert p not in src.replace('_data/', ''), (wf.name, p)
```

- [ ] **Step 2:** Run → FAIL.
- [ ] **Step 3:** Edit the workflows: add the checkout + env to each reader job; drop moved paths from the public `git add` lines (`generate-feed.yml:347`, `weekly-maintenance.yml:305-306, 360, 440-450`); add the `_data` commit step after each writer. `standing-preferences` job: the `create-pull-request` step (line ~369) gets `path: _data`, `token: ${{ secrets.CURATOR_DATA_TOKEN }}`, `add-paths: config/standing_preferences.txt`, so the proposal PR opens on `curator-data`. Add the moved paths and `_data/` to `.gitignore`, then `git rm -r --cached` the moved files (they stay on disk for Task 7's seeding). Point the guard hook pattern and the settings deny rules at `_data/feedback/**` as well as `feedback/**`.
- [ ] **Step 4:** `python -m pytest tests/ -q` → PASS. `git status` shows the moved files as deleted from the index only.
- [ ] **Step 5:** Commit — "Workflows read and write reader data in curator-data".

### Task 5: Identity cleanups and docs (super-rss-feed)

**Files:** `config/feeds.json:3`, `index.html:6`, `feeds.opml:4`, `curated-feeds.opml:4`, `super_rss_curator_json.py:6703`, `generate_weekly_report.py:1653`; `CLAUDE.md` (contracts table, config list, NEVER list), `.claude/rules/scoring.md` and `pipeline.md` where they name `feedback/`; `docs/decisions/scoring.md` (one paragraph: why ratings live in `curator-data`).

- [ ] **Step 1:** Test: `assert "Erich" not in` each of those six files (in `tests/test_private_path.py`). Run → FAIL.
- [ ] **Step 2:** Titles become "Super RSS Feed", "Curated Feeds", author "AI Curator". Add the contract row: "`curator-data` (private): ratings, derived taste files, email queue; `CURATOR_DATA_TOKEN` in both repos | both pipelines, review page, `review_scripts.py` | a missing checkout runs on example configs and no ratings".
- [ ] **Step 3:** Suite → PASS. Commit — "Drop personal name from feed titles; document curator-data".

### Task 6: Podcast repo (curated-podcast-generator)

**Files:** `config_loader.py` (add `private_path`, same contract as Task 1, root `Path(__file__).parent`; `is_producer_sender` at 230), `email_ingest.py:58`, `podcast_generator.py:1540` and comment at `:12681`, `standing_notes.py:49`, `review_scripts.py:47` and `:449`, `config/blocklist.json:128-133`, `tests/test_config_loader.py:203-248`, `tests/test_email_ingest.py` (lines 111, 159, 167, 432, 453, 597), `.github/workflows/ingest-emails.yml:40-60`, `.github/workflows/daily-podcast.yml:341, 549, 586`, `.github/workflows/periodic-review.yml`, `.gitignore`, `CLAUDE.md` contract row. Test: `tests/test_private_path.py` (new, podcast side).

**Interfaces:** `config_loader.private_path(rel: str) -> Path`; producer addresses = `email_producer_senders.addresses` ∪ `os.environ['PRODUCER_EMAILS'].split(',')`.

- [ ] **Step 1: Failing tests**

```python
def test_queue_path_follows_data_dir(): ...  # same three cases as Task 1, on 'podcasts/email_queue.json'

def test_producer_from_env(monkeypatch):
    monkeypatch.setenv('PRODUCER_EMAILS', 'producer@example.test')
    assert is_producer_sender('P <producer@example.test>', 'mx.google.com; dmarc=pass header.from=example.test')

def test_no_personal_address_in_repo():
    # an allowlist of placeholder gmail addresses; never name the real one in a public file
    assert found_gmail_addresses <= ALLOWED_GMAIL

def test_review_scripts_reads_private_repo():
    assert review_scripts.FEEDBACK_REPO == 'zirnhelt/curator-data'
```
Plus a workflow test mirroring Task 4: `email_ingest.py`/`standing_notes.py`/`podcast_generator.py` jobs check out `curator-data` into `_data` with `CURATOR_DATA_DIR: _data`; `podcasts/email_queue.json` appears in no public commit list; `periodic-review.yml` passes `GH_TOKEN: ${{ secrets.CURATOR_DATA_TOKEN }}` to the `review_scripts.py` step.

- [ ] **Step 2:** Run → FAIL.
- [ ] **Step 3:** Implement. Blocklist `addresses` becomes `[]`; `ingest-emails.yml` and `daily-podcast.yml` pass `PRODUCER_EMAILS: ${{ secrets.PRODUCER_EMAILS }}`. Tests swap the Gmail for `producer@example.test` (set via `monkeypatch.setenv`). The gh-pages deploy step gets an explicit `rm -f output/podcasts/email_queue.json` after the copies, with the existing NOTE comment. Queue commits go through a `_data` commit step; `ingest-emails.yml` stops using `commit-push` for the queue.
- [ ] **Step 4:** `python -m pytest tests/ -q` → PASS; `git status` shows no `podcasts/` leakage.
- [ ] **Step 5:** Commit — "Email queue lives in curator-data; producer address from a secret".

### Task 7: Cutover (both repos + curator-data)

Done in order, with the producer, after Tasks 1–6 pass review. Not code; each step has a check.

- [ ] **Step 1 (producer):** Create the fine-grained token (contents R/W on `curator-data`); add it as `CURATOR_DATA_TOKEN` in both public repos; add `PRODUCER_EMAILS` to the podcast repo; give your review-page token access to `curator-data`. Check: `gh api repos/zirnhelt/super-rss-feed/actions/secrets --jq '.secrets[].name'` lists it.
- [ ] **Step 2:** Seed `curator-data` main from current `main` of both repos (every moved path), plus a README stating what the repo is and that it is private. Check: file counts in `curator-data/feedback/` equal `super-rss-feed/feedback/` on main.
- [ ] **Step 3 (producer):** Merge both PRs after green `pytest` on head. Re-copy any `feedback/*.json` and `email_queue.json` changes that landed on public main between Step 2 and the merge. Check: `diff -r` empty.
- [ ] **Step 4:** Watch one nightly, the 08:05 podcast run, one ingest run and one review-page save. Check: each wrote to `curator-data`, none to the public repos; the scheduled roadmap fixer's prompt is updated by the producer to read ratings from `curator-data`.
- [ ] **Step 5:** `rm -rf` nothing yet: the public files are untracked but the history rewrite (Task 8) is what removes them.

### Task 8: History rewrite runbook

**Files:** Create `docs/runbooks/history-rewrite.md` (super-rss-feed).

- [ ] **Step 1:** Write the runbook from the spec's five steps, with exact commands: `git clone --mirror`, `git filter-repo --invert-paths` with one `--path` per moved path (super-rss: every row of the Moved paths table; podcast: `podcasts/email_queue.json`), `--replace-text` file mapping the producer's address (from a shell variable, never written in the repo) to `producer.test@gmail.com`, the same over `gh-pages`, `git push --force --mirror`, re-enabling workflows, and the GitHub Support cache-purge request. Include the pre-flight check (Task 7 Step 4 done, `curator-data` diff empty) and a rollback (keep the mirror clone untouched until a week of green runs).
- [ ] **Step 2:** Dry-run the filter on a fresh mirror clone of super-rss-feed in the session (no push) and check `git log --all -- feedback/ | wc -l` is `0` and the test suite passes on the rewritten `main`.
- [ ] **Step 3:** Commit the runbook — "Add history rewrite runbook".
