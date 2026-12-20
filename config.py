"""Static configuration: environment variables, themes and the CAPTCHA type catalogue."""
from __future__ import annotations

import logging
import os

from dotenv import load_dotenv

load_dotenv()

TOKEN = os.getenv("DISCORD_TOKEN", "").strip()
DB_PATH = os.getenv("DB_PATH", "/data/verification.db")
DEV_GUILD_ID = int(os.getenv("DEV_GUILD_ID") or 0)  # optional: instant command sync to one server
LOG_LEVEL = getattr(logging, os.getenv("LOG_LEVEL", "INFO").upper(), logging.INFO)

LEVELS = {"easy": 0, "medium": 1, "hard": 2}

# id -> (label, category)
CAPTCHA_TYPES: dict[str, tuple[str, str]] = {
    "text_captcha": ("Distorted Text", "Visual"),
    "char_identify": ("Character Identification", "Visual"),
    "missing_char": ("Missing Character", "Visual"),
    "find_symbol": ("Find the Symbol", "Visual"),
    "count_objects": ("Count Objects", "Visual"),
    "odd_image": ("Odd One Out (Image)", "Visual"),
    "arithmetic": ("Arithmetic", "Math"),
    "missing_number": ("Missing Number", "Math"),
    "number_sequence": ("Number Sequence", "Math"),
    "button_click": ("Button Click", "Interactive"),
    "dropdown_select": ("Dropdown Selection", "Interactive"),
    "symbol_match": ("Symbol Matching", "Interactive"),
    "memory": ("Memory Challenge", "Interactive"),
    "button_sequence": ("Button Sequence", "Interactive"),
    "choose_image": ("Choose the Right Image", "Interactive"),
    "pattern": ("Pattern Recognition", "Logic"),
    "odd_text": ("Odd One Out", "Logic"),
    "symbol_sequence": ("Symbol Sequence", "Logic"),
    "reasoning": ("Reasoning Puzzle", "Logic"),
}

# What each failure / timeout action does (shared by the config UI and slash commands)
ACTIONS = {
    "kick": "kick the member (never a ban)",
    "cooldown": "put the member on cooldown, then let them retry",
    "review": "send the case to moderators for review",
    "retry": "retry with a fresh challenge (counts as a failed attempt)",
    "none": "do nothing (the member can use /retry)",
}

THEMES: dict[str, dict] = {
    "cyberpunk": {
        "label": "Cyberpunk", "desc": "Neon pink & cyan on deep purple",
        "color": 0xFF2A6D, "header": "⟦ NEON//GATE ⟧ Identity check",
        "footer": "◢ netrunner verification protocol ◣", "answer": "⌁ Jack in",
        "ok": "ACCESS GRANTED", "bad": "ACCESS DENIED", "wrap": "quote",
        "bg": (13, 2, 33), "fg": [(255, 42, 109), (5, 217, 232), (209, 247, 255), (249, 200, 14)],
        "noise": [(70, 30, 110), (120, 40, 160), (5, 100, 120)],
    },
    "hacker": {
        "label": "Hacker Terminal", "desc": "Green phosphor on black, shell prompt style",
        "color": 0x00FF41, "header": "root@verify:~$ ./captcha --human",
        "footer": "[ secure shell · session encrypted ]", "answer": "$ enter",
        "ok": "root access granted", "bad": "permission denied", "wrap": "code",
        "bg": (0, 12, 0), "fg": [(0, 255, 65), (0, 200, 50), (120, 255, 120)],
        "noise": [(0, 60, 0), (0, 90, 20), (0, 40, 0)],
    },
    "retro": {
        "label": "Retro Gaming", "desc": "Arcade colours, insert-coin vibes",
        "color": 0xFFD400, "header": "🕹️ PLAYER 1 — INSERT COIN",
        "footer": "HIGH SCORE: YOUR FREEDOM", "answer": "▶ START",
        "ok": "STAGE CLEAR!", "bad": "GAME OVER", "wrap": "fix",
        "bg": (30, 20, 60), "fg": [(255, 212, 0), (255, 80, 180), (80, 220, 255), (120, 255, 120)],
        "noise": [(70, 50, 120), (100, 60, 150), (50, 40, 90)],
    },
    "minimalist": {
        "label": "Minimalist", "desc": "Clean, light and quiet",
        "color": 0x99AAB5, "header": "Verification",
        "footer": "Complete the challenge to continue", "answer": "Answer",
        "ok": "Verified", "bad": "Verification failed", "wrap": "plain",
        "bg": (245, 245, 245), "fg": [(30, 30, 30), (70, 70, 70), (20, 40, 90)],
        "noise": [(200, 200, 200), (180, 180, 180), (215, 215, 215)],
    },
    "scifi": {
        "label": "Sci-Fi", "desc": "Starship bridge computer in cool blues",
        "color": 0x3DA5FF, "header": "🛰️ IDENTITY CHECK — BRIDGE COMPUTER",
        "footer": "authentication layer 7 · all crew must verify", "answer": "◈ Transmit",
        "ok": "Identity confirmed", "bad": "Identity rejected", "wrap": "arrow",
        "bg": (5, 15, 40), "fg": [(120, 200, 255), (180, 240, 255), (100, 255, 220), (255, 255, 255)],
        "noise": [(20, 60, 110), (30, 90, 140), (15, 40, 80)],
    },
}


def themed(theme: str, text: str) -> str:
    """Wrap a challenge prompt in the visual style of a theme."""
    wrap = THEMES.get(theme, THEMES["minimalist"])["wrap"]
    if wrap in ("code", "fix"):
        body = text.replace("**", "").replace("`", "'")
        return f"```{'fix' if wrap == 'fix' else ''}\n{'> ' if wrap == 'code' else ''}{body}\n```"
    if wrap == "quote":
        return "> " + text.replace("\n", "\n> ")
    if wrap == "arrow":
        return "▸ " + text
    return text
