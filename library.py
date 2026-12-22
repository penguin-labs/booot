"""Load the editable content packs once at startup."""

import json
from pathlib import Path


def pack(folder):
    return {
        p.stem: json.loads(p.read_text(encoding="utf-8"))
        for p in sorted(Path(__file__).with_name(folder).glob("*.json"))
    }


CARDS = pack("cards")
FILTERS = pack("filters")
PUZZLES = list(pack("puzzles").values())
STYLES = {k: "Create a " + v["title"].lower() + " card" for k, v in CARDS.items()}
STYLES.update({k: v["description"] for k, v in FILTERS.items()})
