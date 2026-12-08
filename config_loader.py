#!/usr/bin/env python3
"""
Configuration loader for Super RSS Feed Curator
Loads all configuration from config/ directory with validation
"""

import json
import os
import re
import sys
from functools import lru_cache
from pathlib import Path
from typing import Dict, List, Optional

BASE_DIR = Path(__file__).parent
CONFIG_DIR = BASE_DIR / "config"

# Reader data (ratings, taste files, audits) lives in the private curator-data repo.
# CI checks it out into _data/ and sets CURATOR_DATA_DIR; unset, paths resolve against
# this repo, so local runs and the tests need no env. The private repo mirrors this
# repo's relative paths.
DATA_DIR_ENV = "CURATOR_DATA_DIR"
# limits.json order the pipeline assumes: (low, high, strict). The podcast floor is the
# gate's own lower floor; the Haiku scrub floor is an exemption below min_claude_score.
# Mirrors evolution/tunables.yaml `pairs:` (tests/test_evolution_policy.py pins both).
PAIRED_LIMITS = (("quality_gate.podcast_floor", "quality_gate.gate_floor", False),
                 ("haiku_scrub_floor", "min_claude_score", True))
_warned_examples: set = set()


def private_path(rel: str) -> Path:
    """`rel` under $CURATOR_DATA_DIR when set, else under this repo.

    A set but missing root raises: a failed checkout must not read as "no ratings".
    """
    root = os.environ.get(DATA_DIR_ENV)
    if not root:
        return BASE_DIR / rel
    root_path = Path(root)
    if not root_path.is_dir():
        raise FileNotFoundError(f"{DATA_DIR_ENV}={root} does not exist (private data checkout failed?)")
    return root_path / rel


def private_config_path(name: str) -> Path:
    """config/<name> from the private data, else the public example config/examples/<stem>.example.<ext>."""
    path = private_path(f"config/{name}")
    if path.exists():
        return path
    stem, _, suffix = name.rpartition(".")
    example = CONFIG_DIR / "examples" / f"{stem}.example.{suffix}"
    if os.environ.get(DATA_DIR_ENV) and name not in _warned_examples:
        _warned_examples.add(name)
        print(f"⚠️  {path} missing: using the example {example.name}", file=sys.stderr)
    return example

def load_system_config() -> Dict:
    """Load system configuration (URLs, cache settings)."""
    with open(CONFIG_DIR / "system.json", 'r') as f:
        return json.load(f)

def load_limits_config() -> Dict:
    """Load limits configuration (feed sizes, retention, scoring thresholds)."""
    with open(CONFIG_DIR / "limits.json", 'r') as f:
        return json.load(f)

def load_filters_config() -> Dict:
    """Load filters configuration (blocked sources and keywords)."""
    with open(CONFIG_DIR / "filters.json", 'r') as f:
        return json.load(f)

def load_categories_config() -> Dict:
    """Load categories configuration (category definitions and keywords)."""
    with open(CONFIG_DIR / "categories.json", 'r') as f:
        return json.load(f)

def load_feeds_config() -> Dict:
    """Load feeds configuration (feed metadata for output)."""
    with open(CONFIG_DIR / "feeds.json", 'r') as f:
        return json.load(f)

def load_source_preferences() -> Dict:
    """Load source preferences (source type classifications and per-type limits)."""
    with open(CONFIG_DIR / "source_preferences.json", 'r') as f:
        return json.load(f)

def load_feed_slots_config() -> Dict:
    """Load feed slot configuration (per-category min/max article counts)."""
    path = CONFIG_DIR / "feed_slots.json"
    return json.loads(path.read_text()) if path.exists() else {}

def load_category_rules_config() -> Dict:
    """Load category rules (include/exclude keyword lists per category)."""
    with open(CONFIG_DIR / "category_rules.json", 'r') as f:
        return json.load(f)

def load_news_interests() -> str:
    """Load the personal interest profile used by the news head only."""
    return private_config_path("news_interests.txt").read_text()

def load_quality_charter() -> str:
    """Load the interest-independent newsworthiness rubric (quality gate + theme prompts)."""
    return (CONFIG_DIR / "quality_charter.txt").read_text()

# A standing-preference line that starts with this tag keeps its subject off the
# podcast only; an untagged line applies everywhere (every feed and the show).
SHOW_SCOPE_TAG = "[show]"


def load_standing_preferences(scope: Optional[str] = None) -> List[str]:
    """The reader's standing reject rules, one per non-comment line, scope tag removed.

    ``scope`` None returns every line; "everywhere" the untagged lines; "show" the
    lines tagged ``[show]``. Missing file means no preferences, never a failed run:
    the gate still applies its built-in subjects.
    """
    path = private_config_path("standing_preferences.txt")
    if not path.exists():
        return []
    lines: List[str] = []
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        is_show = line.lower().startswith(SHOW_SCOPE_TAG)
        if is_show:
            line = line[len(SHOW_SCOPE_TAG):].strip()
        if scope is None or (scope == "show") == is_show:
            lines.append(line)
    return lines

def load_podcast_schedule_config() -> Dict:
    """Load podcast schedule configuration (themed feed routing/scoring)."""
    with open(CONFIG_DIR / "podcast_schedule.json", 'r') as f:
        return json.load(f)

def load_calibration_bounds() -> Dict:
    """Load calibration agent's whitelist of auto-tunable knobs and safety bounds."""
    with open(CONFIG_DIR / "calibration_bounds.json", 'r') as f:
        return json.load(f)

def load_scoring_modifiers() -> Dict:
    """Load scoring modifier values (local_keyword_bonus, wire_quality_penalty, etc.)."""
    path = CONFIG_DIR / "scoring_modifiers.json"
    return json.loads(path.read_text()) if path.exists() else {}

def load_scoring_weights() -> Dict:
    """Load dimensional scoring weights (general and podcast composites)."""
    path = CONFIG_DIR / "scoring_weights.json"
    return json.loads(path.read_text()) if path.exists() else {}

def get_category_keywords(category: str) -> List[str]:
    """Get keywords for a specific category."""
    categories = load_categories_config()
    return categories.get(category, {}).get('keywords', [])

def get_all_categories() -> List[str]:
    """Get list of all category keys."""
    categories = load_categories_config()
    return list(categories.keys())

def get_feed_title(category: str) -> str:
    """Get feed title for a category."""
    feeds = load_feeds_config()
    return feeds['feeds'].get(category, {}).get('title', category.title())

def get_feed_description(category: str) -> str:
    """Get feed description for a category."""
    feeds = load_feeds_config()
    return feeds['feeds'].get(category, {}).get('description', f'AI-curated {category} articles')

def get_blocked_sources() -> List[str]:
    """Get list of blocked sources."""
    filters = load_filters_config()
    return filters.get('blocked_sources', [])

def get_blocked_keywords() -> List[str]:
    """Get list of blocked keywords."""
    filters = load_filters_config()
    return filters.get('blocked_keywords', [])

def get_cache_file(cache_type: str) -> str:
    """Get cache filename for a specific type (scored_articles, wlt, shown_articles)."""
    system = load_system_config()
    return system['cache_files'].get(cache_type, f'{cache_type}_cache.json')

def get_source_type(source_name: str) -> Optional[str]:
    """Get the source type (print, broadcast, etc.) for a given source name."""
    prefs = load_source_preferences()
    return prefs.get('source_map', {}).get(source_name)

def get_source_type_config(source_type: str) -> Dict:
    """Get configuration for a source type (score_adjustment, max_per_source)."""
    prefs = load_source_preferences()
    return prefs.get('source_types', {}).get(source_type, {})

def get_all_config() -> Dict:
    """Load all configuration at once."""
    return {
        'system': load_system_config(),
        'limits': load_limits_config(),
        'filters': load_filters_config(),
        'categories': load_categories_config(),
        'feeds': load_feeds_config(),
        'news_interests': load_news_interests(),
        'quality_charter': load_quality_charter(),
        'source_preferences': load_source_preferences()
    }

def _dotted(doc: Dict, key: str) -> object:
    """doc['a']['b'] for 'a.b'; None when any part is missing."""
    for part in key.split('.'):
        doc = doc.get(part) if isinstance(doc, dict) else None
    return doc


def validate_config() -> Dict[str, List[str]]:
    """
    Validate all configuration files.
    Returns dict with any errors found, empty dict if all valid.
    """
    errors = {}
    
    try:
        system = load_system_config()
        
        # Check required keys
        required_system_keys = ['cache_files', 'cache_expiry', 'urls', 'lookback_hours']
        missing = [k for k in required_system_keys if k not in system]
        if missing:
            errors['system.json'] = [f"Missing required keys: {', '.join(missing)}"]
            
        # Check URLs are strings
        for url_key, url_value in system.get('urls', {}).items():
            if not isinstance(url_value, str):
                errors.setdefault('system.json', []).append(f"URL {url_key} must be string")
        for i, paper in enumerate(system.get('local_scrapes', [])):
            if not all(isinstance(paper.get(k), str) and paper.get(k)
                       for k in ('source', 'base_url', 'news_url')):
                errors.setdefault('system.json', []).append(
                    f"local_scrapes[{i}] needs source, base_url and news_url strings")
        hot = system.get('hot_refresh', {})
        if not (isinstance(hot.get('categories', []), list)
                and all(isinstance(c, str) for c in hot.get('categories', []))):
            errors.setdefault('system.json', []).append("hot_refresh.categories must be a list of strings")
        for key in ('lookback_hours', 'min_score'):
            if not isinstance(hot.get(key, 0), (int, float)) or hot.get(key, 0) < 0:
                errors.setdefault('system.json', []).append(f"hot_refresh.{key} must be a non-negative number")
        caps = hot.get('max_new_per_run', {})
        if not (isinstance(caps, dict) and all(isinstance(v, int) and v >= 0 for v in caps.values())):
            errors.setdefault('system.json', []).append(
                "hot_refresh.max_new_per_run must map categories to non-negative integers")
                
    except Exception as e:
        errors['system.json'] = [f"Failed to load: {str(e)}"]
    
    try:
        limits = load_limits_config()

        # Scalar limits must be non-negative numbers; per-category maps must be
        # dicts of non-negative numbers (min_score_by_category, quality_gate, ...).
        for key, value in limits.items():
            if isinstance(value, dict):
                for sub_key, sub_value in value.items():
                    if not isinstance(sub_value, (int, float)) or sub_value < 0:
                        errors.setdefault('limits.json', []).append(
                            f"{key}.{sub_key} must be a non-negative number"
                        )
            elif not isinstance(value, (int, float)) or value < 0:
                errors.setdefault('limits.json', []).append(f"{key} must be a non-negative number")
        for low, high, strict in PAIRED_LIMITS:
            lo, hi = (_dotted(limits, k) for k in (low, high))
            if isinstance(lo, (int, float)) and isinstance(hi, (int, float)) and (lo > hi or (strict and lo == hi)):
                errors.setdefault('limits.json', []).append(f"{low} {lo} must be {'<' if strict else '<='} {high} {hi}")
                
    except Exception as e:
        errors['limits.json'] = [f"Failed to load: {str(e)}"]
    
    try:
        filters = load_filters_config()
        
        # Check lists exist and contain strings
        for key in ['blocked_sources', 'blocked_keywords']:
            if key not in filters:
                errors.setdefault('filters.json', []).append(f"Missing {key}")
            elif not isinstance(filters[key], list):
                errors.setdefault('filters.json', []).append(f"{key} must be list")
            elif not all(isinstance(x, str) for x in filters[key]):
                errors.setdefault('filters.json', []).append(f"{key} must contain only strings")
        # Optional lists: blocked_keywords_unless_local, local_signals, blocked_title_patterns,
        # blocked_url_path_patterns, us_policy_signals, canadian_context_signals
        for key in ['blocked_keywords_unless_local', 'local_signals', 'blocked_title_patterns',
                    'blocked_url_path_patterns', 'us_policy_signals', 'canadian_context_signals',
                    'wildcard_excluded_sources', 'wildcard_bad_news_terms']:
            if key in filters:
                if not isinstance(filters[key], list):
                    errors.setdefault('filters.json', []).append(f"{key} must be list")
                elif not all(isinstance(x, str) for x in filters[key]):
                    errors.setdefault('filters.json', []).append(f"{key} must contain only strings")
        # Pattern lists must be valid regexes — fail here rather than mid-pipeline
        for key in ('blocked_title_patterns', 'blocked_url_path_patterns'):
            for pattern in filters.get(key, []):
                if isinstance(pattern, str):
                    try:
                        re.compile(pattern)
                    except re.error as e:
                        errors.setdefault('filters.json', []).append(f"Invalid regex in {key}: {pattern!r} ({e})")
                
    except Exception as e:
        errors['filters.json'] = [f"Failed to load: {str(e)}"]
    
    try:
        categories = load_categories_config()
        
        # Check each category has required fields
        for cat_name, cat_data in categories.items():
            required = ['name', 'description', 'emoji']
            missing = [k for k in required if k not in cat_data]
            if missing:
                errors.setdefault('categories.json', []).append(
                    f"Category {cat_name} missing: {', '.join(missing)}"
                )
            
            # Check keywords is a list
            if 'keywords' in cat_data and not isinstance(cat_data['keywords'], list):
                errors.setdefault('categories.json', []).append(
                    f"Category {cat_name} keywords must be list"
                )
                
    except Exception as e:
        errors['categories.json'] = [f"Failed to load: {str(e)}"]
    
    try:
        feeds = load_feeds_config()
        
        # Check feeds structure
        if 'feeds' not in feeds:
            errors['feeds.json'] = ["Missing 'feeds' key"]
        elif not isinstance(feeds['feeds'], dict):
            errors['feeds.json'] = ["'feeds' must be dict"]
            
    except Exception as e:
        errors['feeds.json'] = [f"Failed to load: {str(e)}"]
    
    standing = load_standing_preferences()
    if len(standing) != len(set(standing)):
        errors['standing_preferences.txt'] = ["Duplicate lines"]

    for name, loader in [('news_interests.txt', load_news_interests),
                         ('quality_charter.txt', load_quality_charter)]:
        try:
            if not loader().strip():
                errors[name] = ["File is empty"]
        except Exception as e:
            errors[name] = [f"Failed to load: {str(e)}"]

    try:
        prefs = load_source_preferences()

        # Check structure
        if 'source_types' not in prefs:
            errors.setdefault('source_preferences.json', []).append("Missing 'source_types' key")
        elif not isinstance(prefs['source_types'], dict):
            errors.setdefault('source_preferences.json', []).append("'source_types' must be dict")
        else:
            for type_name, type_config in prefs['source_types'].items():
                if 'score_adjustment' in type_config and not isinstance(type_config['score_adjustment'], (int, float)):
                    errors.setdefault('source_preferences.json', []).append(
                        f"source_types.{type_name}.score_adjustment must be a number"
                    )
                if 'max_per_source' in type_config and (not isinstance(type_config['max_per_source'], int) or type_config['max_per_source'] < 1):
                    errors.setdefault('source_preferences.json', []).append(
                        f"source_types.{type_name}.max_per_source must be a positive integer"
                    )

        if 'source_map' not in prefs:
            errors.setdefault('source_preferences.json', []).append("Missing 'source_map' key")
        elif not isinstance(prefs['source_map'], dict):
            errors.setdefault('source_preferences.json', []).append("'source_map' must be dict")
        else:
            valid_types = set(prefs.get('source_types', {}).keys())
            for source_name, source_type in prefs['source_map'].items():
                if source_type not in valid_types:
                    errors.setdefault('source_preferences.json', []).append(
                        f"Source '{source_name}' has unknown type '{source_type}'"
                    )

    except Exception as e:
        errors['source_preferences.json'] = [f"Failed to load: {str(e)}"]

    return errors

if __name__ == "__main__":
    # Test the config loader
    print("Testing configuration loader...")
    print("=" * 60)
    
    try:
        config = get_all_config()
        
        print(f"\n✅ System config loaded:")
        print(f"   Cache files: {len(config['system']['cache_files'])}")
        print(f"   Lookback hours: {config['system']['lookback_hours']}")
        
        print(f"\n✅ Limits config loaded:")
        print(f"   Max feed size: {config['limits']['max_feed_size']}")
        print(f"   Min Claude score: {config['limits']['min_claude_score']}")
        
        print(f"\n✅ Filters config loaded:")
        print(f"   Blocked sources: {len(config['filters']['blocked_sources'])}")
        print(f"   Blocked keywords: {len(config['filters']['blocked_keywords'])}")
        
        print(f"\n✅ Categories config loaded:")
        print(f"   Categories: {', '.join(config['categories'].keys())}")
        
        print(f"\n✅ Feeds config loaded:")
        print(f"   Feeds defined: {len(config['feeds']['feeds'])}")
        
        print(f"\n✅ Interest profile and quality charter loaded:")
        print(f"   news_interests.txt: {len(config['news_interests'])} characters")
        print(f"   quality_charter.txt: {len(config['quality_charter'])} characters")
        
        print(f"\n🔍 Running validation...")
        errors = validate_config()
        
        if errors:
            print("\n❌ Validation errors found:")
            for file, error_list in errors.items():
                print(f"\n  {file}:")
                for error in error_list:
                    print(f"    - {error}")
            # Non-zero so CI can fail on it; it printed and exited 0 until 2026-09-23.
            raise SystemExit(1)
        else:
            print("\n✅ All configuration files valid!")
        
        print("\n" + "=" * 60)
        print("Configuration loader test complete!")
        
    except Exception as e:
        print(f"\n❌ Error during testing: {e}")
        import traceback
        traceback.print_exc()
        raise SystemExit(1)


@lru_cache(maxsize=None)
def keyword_pattern(keyword: str) -> 're.Pattern[str]':
    """Whole words, plural allowed; a trailing '*' matches any word ending.

    A bare substring test let "nation" hit "international", "mill" hit
    "million", "zine" hit "magazine" and "park" hit "spark". A keyword whose
    inflections matter says so with '*' ("flood*" for flooding); the stem
    still has to start a word, so "evolution*" never matches "revolution".
    """
    kw = keyword.lower()
    if kw.endswith('*'):
        return re.compile(r'(?<!\w)' + re.escape(kw[:-1]))
    return re.compile(r'(?<!\w)' + re.escape(kw) + r'(?:s|es)?(?!\w)')
