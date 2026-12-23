"""Campaign inspiration packs are real, individually versioned JSON content files."""
import json
import random
from pathlib import Path
from settings import CATEGORIES

BASE = Path(__file__).resolve().parent / "packs" / "ideas"
_CACHE = {}

def ideas(category, count=3, seed=None):
    if category not in CATEGORIES:
        category="community"
    if category not in _CACHE:
        _CACHE[category] = [
            json.loads(p.read_text(encoding="utf-8"))
            for p in sorted((BASE/category).glob("*.json"))
        ]
    pool = _CACHE[category]
    if not pool:
        return []
    return random.Random(seed).sample(pool,min(count,len(pool)))

def stats():
    return {category:len(list((BASE/category).glob("*.json"))) for category in CATEGORIES}
