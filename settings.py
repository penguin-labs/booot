"""Static categories, safety boundaries and campaign input validation."""
import re
from pathlib import Path

CATEGORIES = (
    "gaming","art","music","coding","study","science","books","sports",
    "photography","anime","language","technology","creative","fitness",
    "community","other",
)
THEMES = (
    "neon","paper","cosmic","pixel","bento","terminal",
    "sunset","glass","ink","bloom","brutal","retro",
)
INVITE = re.compile(
    r"^https?://(?:www\.)?(?:discord\.gg/|discord(?:app)?\.com/invite/)"
    r"([A-Za-z0-9-]{2,64})/?(?:\?.*)?$", re.I
)

def clean(value, limit=250):
    text = "".join(c for c in str(value) if c.isprintable() and c not in "\r\n\t")
    return " ".join(text.split())[:limit]

def tags(value):
    values = [clean(t.lower(), 18).strip() for t in value.split(",")]
    return ",".join(dict.fromkeys(t for t in values if t and t.replace("-", "").replace(" ", "").isalnum()))[:100]

def invite_code(value):
    m = INVITE.fullmatch(value.strip())
    return m.group(1) if m else None

def db_path():
    import os
    value = os.getenv("DB_PATH")
    return value or ("/data/verification.db" if Path("/data").is_dir() else "./orbit.sqlite3")
