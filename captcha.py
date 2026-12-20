"""CAPTCHA generator: 19 randomized challenge types, 3 difficulty levels (0 easy, 1 medium, 2 hard)."""
from __future__ import annotations

import hashlib
import io
import math
import random
import uuid
from dataclasses import dataclass, field
from functools import lru_cache
from typing import Callable

from PIL import Image, ImageDraw, ImageFont

from config import CAPTCHA_TYPES, THEMES


@dataclass
class Opt:
    """One button / dropdown choice."""
    value: str
    label: str = ""
    emoji: str | None = None
    style: str = "secondary"  # primary | secondary | success | danger


@dataclass
class Challenge:
    type: str
    prompt: str
    kind: str                       # modal | buttons | select | multiselect | sequence
    answer: str | list[str]
    options: list[Opt] = field(default_factory=list)
    image: bytes | None = None
    hide_after: float = 0.0         # memory: seconds before the prompt is hidden
    hidden_prompt: str = ""
    placeholder: str = "Type your answer"
    token: str = field(default_factory=lambda: uuid.uuid4().hex[:10])

    @property
    def fingerprint(self) -> str:
        raw = (self.image or b"") + self.prompt.encode() + str(self.answer).encode()
        return hashlib.blake2s(raw, digest_size=8).hexdigest()


# ------------------------------------------------------------------ constants
COLORS = {"red": (220, 50, 47), "blue": (38, 139, 210), "green": (40, 167, 69),
          "yellow": (230, 180, 0), "purple": (130, 80, 200), "orange": (240, 120, 30)}
SHAPES = ["circle", "square", "triangle", "diamond", "star", "cross"]
PLURAL = {s: s + "s" for s in SHAPES} | {"cross": "crosses"}
CHARS = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # no 0/O/1/I/L lookalikes
ORDINAL = ["1st", "2nd", "3rd", "4th", "5th", "6th"]
EMOJI = ["🍎", "🍌", "🍇", "🍒", "🐶", "🐱", "🚗", "🚀", "⭐", "🌙", "🔥", "💧", "🌳", "⚽", "🎲", "🔔", "🎈", "🍕"]
STYLE_NAMES = {"primary": "blurple", "secondary": "grey", "success": "green", "danger": "red"}
ARROWS = ["⬆️", "↗️", "➡️", "↘️", "⬇️", "↙️", "⬅️", "↖️"]
PAT_SYMS = ["🔴", "🔵", "🟢", "🟡", "🟣", "🔺", "🔷", "⭐"]
NAMES = ["Alice", "Bob", "Carla", "Dev", "Eli", "Fay", "Gus", "Hana", "Ivan", "Jade"]
DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
CODES = ["ZEN", "KOR", "LUX", "MIV", "TAP", "RIO", "DEX", "FUN", "JAX", "VEX", "NOVA", "ORB"]
WORDS = ["PYTHON", "DRAGON", "ROCKET", "GALAXY", "JUNGLE", "MARKET", "PLANET", "SHADOW", "WINTER", "BRIDGE",
         "CASTLE", "FOREST", "ISLAND", "SILVER", "TUNNEL", "VOYAGE", "WIZARD", "ORANGE", "GUITAR", "COFFEE",
         "PUZZLE", "CIRCUIT", "LANTERN", "MONSTER", "HARBOR", "FALCON", "BEACON", "COMPASS", "DIAMOND", "ECLIPSE"]
CATS = {
    "animals": [("🐶", "Dog"), ("🐱", "Cat"), ("🐭", "Mouse"), ("🐰", "Rabbit"), ("🦊", "Fox"), ("🐻", "Bear"),
                ("🐼", "Panda"), ("🐸", "Frog")],
    "fruits": [("🍎", "Apple"), ("🍌", "Banana"), ("🍇", "Grapes"), ("🍉", "Watermelon"), ("🍓", "Strawberry"),
               ("🍒", "Cherries"), ("🍑", "Peach"), ("🍍", "Pineapple")],
    "vehicles": [("🚗", "Car"), ("🚌", "Bus"), ("🚲", "Bicycle"), ("✈️", "Airplane"), ("🚂", "Train"),
                 ("🚀", "Rocket"), ("⛵", "Sailboat"), ("🚁", "Helicopter")],
    "sports balls": [("⚽", "Soccer ball"), ("🏀", "Basketball"), ("🏈", "Football"), ("🎾", "Tennis ball"),
                     ("🏐", "Volleyball"), ("⚾", "Baseball"), ("🏉", "Rugby ball"), ("🎱", "Billiard ball")],
}


# -------------------------------------------------------------- drawing utils
@lru_cache(maxsize=64)
def _font(size: int):
    for name in ("DejaVuSans-Bold.ttf", "LiberationSans-Bold.ttf", "arialbd.ttf", "Arial Bold.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default(size)  # scalable built-in font (Pillow >= 10.1)


def _png(img: Image.Image) -> bytes:
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return buf.getvalue()


def _noise(d: ImageDraw.ImageDraw, w: int, h: int, pal: dict, level: int) -> None:
    for _ in range(4 + level * 4):
        d.line([(random.randint(0, w), random.randint(0, h)), (random.randint(0, w), random.randint(0, h))],
               fill=random.choice(pal["noise"]), width=random.randint(1, 3))
    for _ in range(150 + level * 150):
        d.point((random.randint(0, w - 1), random.randint(0, h - 1)), fill=random.choice(pal["noise"]))


def _wave(img: Image.Image, amp: float, period: float) -> Image.Image:
    w, h = img.size
    out = Image.new("RGB", (w, h), img.getpixel((0, 0)))
    phase = random.random() * 6.28
    for x in range(w):
        out.paste(img.crop((x, 0, x + 1, h)), (x, int(amp * math.sin(2 * math.pi * x / period + phase))))
    return out


def _text_image(text: str, level: int, pal: dict, colors: list[tuple[int, int, int]] | None = None) -> bytes:
    n, cw, h = len(text), 52, 130
    img = Image.new("RGB", (cw * n + 70, h), pal["bg"])
    _noise(ImageDraw.Draw(img), img.width, h, pal, level)
    for i, ch in enumerate(text):
        size = random.randint(46, 58)
        tile = Image.new("RGBA", (size + 24, size + 34), (0, 0, 0, 0))
        color = colors[i] if colors else random.choice(pal["fg"])
        ImageDraw.Draw(tile).text((12, 6), ch, font=_font(size), fill=tuple(color) + (255,))
        spread = 20 + 10 * level
        tile = tile.rotate(random.randint(-spread, spread), expand=True, resample=Image.Resampling.BICUBIC)
        img.paste(tile, (20 + i * cw + random.randint(-3, 3), random.randint(0, max(0, h - tile.height))), tile)
    if level:
        img = _wave(img, 3 + 2 * level, random.randint(60, 90))
    d = ImageDraw.Draw(img)
    for _ in range(level + 1):  # strike-through lines on top of the text
        d.line([(0, random.randint(30, h - 30)), (img.width, random.randint(30, h - 30))],
               fill=random.choice(pal["fg"]), width=2)
    return _png(img)


def _shape(d: ImageDraw.ImageDraw, shape: str, cx: float, cy: float, r: float, fill) -> None:
    if shape == "circle":
        d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=fill)
    elif shape == "square":
        d.rectangle([cx - r, cy - r, cx + r, cy + r], fill=fill)
    elif shape == "triangle":
        d.polygon([(cx, cy - r), (cx - r, cy + r), (cx + r, cy + r)], fill=fill)
    elif shape == "diamond":
        d.polygon([(cx, cy - r), (cx + r, cy), (cx, cy + r), (cx - r, cy)], fill=fill)
    elif shape == "star":
        pts = []
        for i in range(10):
            rad = r if i % 2 == 0 else r * 0.45
            ang = math.pi / 5 * i - math.pi / 2
            pts.append((cx + rad * math.cos(ang), cy + rad * math.sin(ang)))
        d.polygon(pts, fill=fill)
    else:  # cross
        t = r * 0.38
        d.rectangle([cx - t, cy - r, cx + t, cy + r], fill=fill)
        d.rectangle([cx - r, cy - t, cx + r, cy + t], fill=fill)


def _scatter(d: ImageDraw.ImageDraw, items: list[tuple[str, str]], x0: int, y0: int, w: int, h: int,
             rmin: int = 14, rmax: int = 20) -> None:
    """Draw (shape, colour-name) items at random, mostly non-overlapping positions."""
    placed: list[tuple[int, int, int]] = []
    for shape, color in items:
        r = random.randint(rmin, rmax)
        x = y = 0
        for _ in range(300):
            x, y = random.randint(x0 + r + 4, x0 + w - r - 4), random.randint(y0 + r + 4, y0 + h - r - 4)
            if all((x - px) ** 2 + (y - py) ** 2 > (r + pr + 4) ** 2 for px, py, pr in placed):
                break
        placed.append((x, y, r))
        _shape(d, shape, x, y, r, COLORS[color])


def _grid(cells: list[tuple[str, tuple[int, int, int]]], cols: int, pal: dict) -> bytes:
    rows, cs = math.ceil(len(cells) / cols), 120
    img = Image.new("RGB", (cols * cs, rows * cs), pal["bg"])
    d = ImageDraw.Draw(img)
    for i, (shape, color) in enumerate(cells):
        x, y = (i % cols) * cs, (i // cols) * cs
        d.rectangle([x + 3, y + 3, x + cs - 3, y + cs - 3], outline=pal["noise"][0], width=2)
        d.text((x + 10, y + 6), str(i + 1), font=_font(22), fill=pal["fg"][0])
        _shape(d, shape, x + cs / 2 + random.randint(-6, 6), y + cs / 2 + 8 + random.randint(-6, 6),
               random.randint(28, 34), color)
    return _png(img)


def _near(ans: int, n: int = 5, positive: bool = False) -> list[int]:
    """n distinct numbers close to ans (including ans), sorted."""
    pool, span = {ans}, max(3, abs(ans) // 5 + 2)
    while len(pool) < n:
        v = ans + random.choice((-1, 1)) * random.randint(1, span)
        if not positive or v >= 0:
            pool.add(v)
    return sorted(pool)


# ------------------------------------------------------------------- VISUAL
def text_captcha(level: int, theme: str) -> Challenge:
    text = "".join(random.choices(CHARS, k=5 + level))
    return Challenge("text_captcha", "Type the characters shown in the image (not case-sensitive).", "modal", text,
                     image=_text_image(text, level, THEMES[theme]), placeholder="e.g. A7K9P")


def char_identify(level: int, theme: str) -> Challenge:
    n = 4 + level
    chars, names = random.sample(CHARS, n), random.sample(list(COLORS), n)
    img = _text_image("".join(chars), level, THEMES[theme], colors=[COLORS[c] for c in names])
    i = random.randrange(n)
    if level == 0 or random.random() < 0.5:
        prompt = f"Which character is written in **{names[i]}**?"
    else:
        prompt = f"Which is the **{ORDINAL[i]}** character from the left?"
    return Challenge("char_identify", prompt, "buttons", chars[i], [Opt(c, c) for c in random.sample(chars, n)], img)


def missing_char(level: int, theme: str) -> Challenge:
    word, k = random.choice(WORDS), 2 if level == 2 else 1
    idx = sorted(random.sample(range(len(word)), k))
    shown = "".join("?" if i in idx else c for i, c in enumerate(word))
    prompt = "Which letters are missing (the **?** marks)? Type them in order." if k > 1 else \
        "Which letter is missing (the **?** mark)?"
    return Challenge("missing_char", prompt, "modal", "".join(word[i] for i in idx),
                     image=_text_image(shown, level, THEMES[theme]), placeholder="Missing letter(s)")


def find_symbol(level: int, theme: str) -> Challenge:
    cols, count = [(3, 6), (3, 9), (4, 12)][level]
    shape, color = random.choice(SHAPES), random.choice(list(COLORS))
    cells: list[tuple[str, str]] = []
    while len(cells) < count - 1:
        s = random.choice([x for x in SHAPES if x != shape]) if level == 0 else random.choice(SHAPES)
        c = random.choice(list(COLORS))
        if (s, c) != (shape, color):
            cells.append((s, c))
    pos = random.randrange(count)
    cells.insert(pos, (shape, color))
    name = f"{color} {shape}" if level else shape
    img = _grid([(s, COLORS[c]) for s, c in cells], cols, THEMES[theme])
    return Challenge("find_symbol", f"Which numbered cell contains the **{name}**?", "buttons", str(pos + 1),
                     [Opt(str(i + 1), str(i + 1)) for i in range(count)], img)


def count_objects(level: int, theme: str) -> Challenge:
    pal, w, h = THEMES[theme], 560, 340
    shapes, colors = random.sample(SHAPES, 3 + level), random.sample(list(COLORS), 3 + level)
    target = (random.choice(shapes), random.choice(colors))
    k = random.randint(2, 5 + level * 2)
    items = [target] * k
    while len(items) < k + random.randint(8 + level * 4, 12 + level * 5):
        it = (random.choice(shapes), random.choice(colors))
        if it != target:
            items.append(it)
    random.shuffle(items)
    img = Image.new("RGB", (w, h), pal["bg"])
    d = ImageDraw.Draw(img)
    _noise(d, w, h, pal, level)
    _scatter(d, items, 0, 0, w, h, 16, 24)
    return Challenge("count_objects", f"How many **{target[1]} {PLURAL[target[0]]}** are in the image?", "buttons",
                     str(k), [Opt(str(v), str(v)) for v in _near(k, 5, positive=True)], _png(img))


def odd_image(level: int, theme: str) -> Challenge:
    cols, count = [(3, 6), (3, 9), (4, 12)][level]
    shape, color = random.choice(SHAPES), random.choice(list(COLORS))
    base = COLORS[color]
    other_shape = random.choice([s for s in SHAPES if s != shape])
    if level == 0:
        odd = (other_shape, COLORS[random.choice([c for c in COLORS if c != color])])
    elif level == 1:
        odd = (other_shape, base)
    else:  # same shape, noticeably different shade
        odd = (shape, tuple(v + 60 if v < 128 else v - 60 for v in base))
    cells = [(shape, base)] * count
    pos = random.randrange(count)
    cells[pos] = odd
    return Challenge("odd_image", "One cell is different from the rest. Which one is the **odd one out**?", "buttons",
                     str(pos + 1), [Opt(str(i + 1), str(i + 1)) for i in range(count)], _grid(cells, cols, THEMES[theme]))


# ---------------------------------------------------------------------- MATH
def arithmetic(level: int, theme: str) -> Challenge:
    if level == 0:
        a, b, op = random.randint(5, 40), random.randint(2, 30), random.choice(["+", "−"])
        if op == "−" and b > a:
            a, b = b, a
        expr = f"{a} {op} {b}"
    elif level == 1:
        op = random.choice(["+", "−", "×"])
        a, b = (random.randint(3, 12), random.randint(3, 12)) if op == "×" else (random.randint(20, 99), random.randint(10, 60))
        if op == "−" and b > a:
            a, b = b, a
        expr = f"{a} {op} {b}" + (f" + {random.randint(2, 20)}" if random.random() < 0.5 else "")
    else:
        expr = f"({random.randint(5, 30)} + {random.randint(5, 30)}) × {random.randint(2, 9)} − {random.randint(1, 20)}"
    ans = int(eval(expr.replace("×", "*").replace("−", "-"), {"__builtins__": {}}))  # generated string, never user input
    return Challenge("arithmetic", f"Solve:\n\n**{expr} = ?**", "modal", str(ans), placeholder="Type the result")


def missing_number(level: int, theme: str) -> Challenge:
    hi = 20 + level * 40
    t = random.choice(["add", "sub", "mul"] if level else ["add", "sub"])
    flip = random.random() < 0.5
    if t == "add":
        a, b = random.randint(3, hi), random.randint(3, hi)
        eq, ans = (f"❓ + {b} = {a + b}", a) if flip else (f"{a} + ❓ = {a + b}", b)
    elif t == "sub":
        b = random.randint(3, hi)
        a = b + random.randint(3, hi)
        eq, ans = (f"❓ − {b} = {a - b}", a) if flip else (f"{a} − ❓ = {a - b}", b)
    else:
        a, b = random.randint(2, 9 + level * 3), random.randint(2, 9 + level * 3)
        eq, ans = (f"❓ × {b} = {a * b}", a) if flip else (f"{a} × ❓ = {a * b}", b)
    return Challenge("missing_number", f"Find the missing number:\n\n**{eq}**", "modal", str(ans),
                     placeholder="Type the missing number")


def number_sequence(level: int, theme: str) -> Challenge:
    k = random.choice(["arith", "geo"] + (["square", "fib"] if level else []) + (["alt"] if level > 1 else []))
    if k == "arith":
        a, s = random.randint(1, 30), random.randint(2, 9 + level * 5)
        seq = [a + s * i for i in range(6)]
    elif k == "geo":
        a, r = random.randint(1, 5), random.choice([2, 3])
        seq = [a * r ** i for i in range(6)]
    elif k == "square":
        o = random.randint(1, 6)
        seq = [(o + i) ** 2 for i in range(6)]
    elif k == "fib":
        seq = [random.randint(1, 5), random.randint(1, 6)]
        while len(seq) < 6:
            seq.append(seq[-1] + seq[-2])
    else:
        seq, x, y = [random.randint(5, 30)], random.randint(2, 9), random.randint(1, 6)
        for i in range(5):
            seq.append(seq[-1] + (x if i % 2 == 0 else -y))
    ans = seq[-1]
    return Challenge("number_sequence", f"What number comes next?\n\n**{', '.join(map(str, seq[:-1]))}, ❓**",
                     "select", str(ans), [Opt(str(v), str(v)) for v in _near(ans)])


# --------------------------------------------------------------- INTERACTIVE
def button_click(level: int, theme: str) -> Challenge:
    emojis = random.sample(EMOJI, [4, 6, 9][level])
    styles = random.sample(list(STYLE_NAMES), 4) if level == 0 else [random.choice(list(STYLE_NAMES)) for _ in emojis]
    i = random.randrange(len(emojis))
    prompt = f"Press the **{STYLE_NAMES[styles[i]]}** button." if level == 0 else \
        f"Press the **{STYLE_NAMES[styles[i]]}** button that shows {emojis[i]}"
    return Challenge("button_click", prompt, "buttons", emojis[i], [Opt(e, "", e, s) for e, s in zip(emojis, styles)])


def dropdown_select(level: int, theme: str) -> Challenge:
    cat = random.choice(list(CATS))
    good = random.sample(CATS[cat], random.randint(2, 3 + level))
    bad = random.sample([x for c, v in CATS.items() if c != cat for x in v], 3 + level * 2)
    items = good + bad
    random.shuffle(items)
    return Challenge("dropdown_select", f"Open the dropdown and select **all {cat}**, then confirm.", "multiselect",
                     [n for _, n in good], [Opt(n, n, e) for e, n in items])


def symbol_match(level: int, theme: str) -> Challenge:
    n = [3, 4, 5][level]
    emojis, codes = random.sample(EMOJI, n), random.sample(CODES, n)
    key = "\n".join(f"{e}  =  `{c}`" for e, c in zip(emojis, codes))
    i = random.randrange(n)
    if level < 2 or random.random() < 0.5:
        prompt, ans, opts = f"Use this key:\n{key}\n\nWhich symbol stands for **{codes[i]}**?", emojis[i], [Opt(e, "", e) for e in emojis]
    else:
        prompt, ans, opts = f"Use this key:\n{key}\n\nWhich code belongs to {emojis[i]}?", codes[i], [Opt(c, c) for c in codes]
    random.shuffle(opts)
    return Challenge("symbol_match", prompt, "buttons", ans, opts)


def memory(level: int, theme: str) -> Challenge:
    n, pool = [3, 4, 5][level], random.sample(EMOJI, [6, 8, 9][level])
    seq = random.sample(pool, n)
    return Challenge("memory", "Memorize this sequence — it disappears soon!\n\n" + "   ".join(seq), "sequence", seq,
                     [Opt(e, "", e) for e in pool], hide_after=[6, 6, 5][level],
                     hidden_prompt=f"Now press the **{n} symbols in the same order** you saw them.")


def button_sequence(level: int, theme: str) -> Challenge:
    n, variant = [4, 5, 6][level], random.choice(["asc", "desc", "follow"] if level else ["asc", "follow"])
    if variant == "follow":
        syms = random.sample(EMOJI, n)
        order = random.sample(syms, 3 + level)
        return Challenge("button_sequence", f"Press these symbols **in this order**:\n\n{'  →  '.join(order)}",
                         "sequence", order, [Opt(e, "", e) for e in syms])
    nums = random.sample(range(1, 60 + level * 40), n)
    ans = [str(x) for x in sorted(nums, reverse=variant == "desc")]
    way = "largest to smallest" if variant == "desc" else "smallest to largest"
    return Challenge("button_sequence", f"Press every number from **{way}**, one by one.", "sequence", ans,
                     [Opt(str(x), str(x)) for x in nums])


def choose_image(level: int, theme: str) -> Challenge:
    pal, shape = THEMES[theme], random.choice(SHAPES)
    n = random.randint(1, 3 + level * 2)
    counts = random.sample([c for c in range(1, 7 + level) if c != n], 3) + [n]
    random.shuffle(counts)
    pw, ph, gap = 280, 200, 16
    img = Image.new("RGB", (pw * 2 + gap, ph * 2 + gap), pal["bg"])
    d = ImageDraw.Draw(img)
    for i, c in enumerate(counts):
        ox, oy = (i % 2) * (pw + gap), (i // 2) * (ph + gap)
        d.rectangle([ox, oy, ox + pw - 1, oy + ph - 1], outline=pal["noise"][0], width=2)
        items = [(shape, random.choice(list(COLORS))) for _ in range(c)]
        items += [(random.choice([s for s in SHAPES if s != shape]), random.choice(list(COLORS)))
                  for _ in range(random.randint(2, 4 + level))]
        random.shuffle(items)
        _scatter(d, items, ox, oy + 26, pw, ph - 26, 12, 17)
        d.text((ox + 10, oy + 4), "ABCD"[i], font=_font(22), fill=pal["fg"][0])
    return Challenge("choose_image", f"Which picture contains **exactly {n} {PLURAL[shape] if n > 1 else shape}**?",
                     "buttons", "ABCD"[counts.index(n)], [Opt(x, x) for x in "ABCD"], _png(img))


# --------------------------------------------------------------------- LOGIC
def pattern(level: int, theme: str) -> Challenge:
    unit = random.choice([["AB", "AAB", "ABB"], ["ABC", "AABB", "ABAC"], ["ABCD", "AABAC", "ABBCC"]][level])
    syms = dict(zip(sorted(set(unit)), random.sample(PAT_SYMS, len(set(unit)))))
    shown = len(unit) * 2 + random.randint(1, len(unit) - 1)
    seq = [syms[unit[i % len(unit)]] for i in range(shown)]
    ans = syms[unit[shown % len(unit)]]
    opts = list(syms.values())
    extras = [s for s in PAT_SYMS if s not in opts]
    random.shuffle(extras)
    opts = opts + extras[: max(0, 4 - len(opts))]
    random.shuffle(opts)
    return Challenge("pattern", f"What comes next in the pattern?\n\n{'  '.join(seq)}  ❓", "buttons", ans,
                     [Opt(o, "", o) for o in opts])


def odd_text(level: int, theme: str) -> Challenge:
    n = [4, 5, 6][level]
    if random.random() < 0.35:  # numeric variant
        k = random.choice([2, 3, 4, 5])
        good = random.sample(range(1, 15), n - 1)
        odd = random.choice([x for x in range(1, 70) if x % k])
        items = [k * g for g in good] + [odd]
        random.shuffle(items)
        return Challenge("odd_text", f"All of these numbers except one are multiples of **{k}**. Which one is **not**?",
                         "buttons", str(odd), [Opt(str(x), str(x)) for x in items])
    a, b = random.sample(list(CATS), 2)
    same, odd = random.sample(CATS[a], n - 1), random.choice(CATS[b])
    items = same + [odd]
    random.shuffle(items)
    return Challenge("odd_text", "Which one **doesn't belong** with the others?", "buttons", odd[1],
                     [Opt(nm, nm, em) for em, nm in items])


def symbol_sequence(level: int, theme: str) -> Challenge:
    if random.random() < 0.65:
        step = random.choice([2, -2] if level == 0 else [1, -1, 2, -2, 3, -3])
        start, length = random.randrange(8), 4 + level
        seq = [ARROWS[(start + step * i) % 8] for i in range(length)]
        ans = ARROWS[(start + step * length) % 8]
        opts = [ans] + random.sample([a for a in ARROWS if a != ans], 3)
        random.shuffle(opts)
        return Challenge("symbol_sequence", f"The arrows keep rotating by the same amount. What comes next?\n\n"
                                            f"{'  '.join(seq)}  ❓", "buttons", ans, [Opt(o, "", o) for o in opts])
    start, step, sym = random.randint(1, 3), random.randint(1, 2 + level), random.choice(EMOJI)
    rows = "\n".join(sym * (start + step * i) for i in range(3))
    ans = start + step * 3
    return Challenge("symbol_sequence", f"Each row grows by the same amount. How many symbols are in the **next** row?\n\n{rows}",
                     "buttons", str(ans), [Opt(str(v), str(v)) for v in _near(ans, 4, positive=True)])


def reasoning(level: int, theme: str) -> Challenge:
    t = random.choice(["order", "days", "marbles", "sum"])
    if t == "order":
        n, ppl = 3 + level, random.sample(NAMES, 3 + level)
        adj, hi, lo = random.choice([("taller", "tallest", "shortest"), ("older", "oldest", "youngest"),
                                     ("faster", "fastest", "slowest")])
        facts = [f"{ppl[i]} is {adj} than {ppl[i + 1]}." for i in range(n - 1)]
        random.shuffle(facts)
        top = random.random() < 0.5
        return Challenge("reasoning", f"{' '.join(facts)}\n\nWho is the **{hi if top else lo}**?", "buttons",
                         ppl[0] if top else ppl[-1], [Opt(p, p) for p in random.sample(ppl, n)])
    if t == "days":
        d, k = random.randrange(7), random.randint(2, 6 + level * 4)
        return Challenge("reasoning", f"Today is **{DAYS[d]}**. What day will it be in **{k} days**?", "select",
                         DAYS[(d + k) % 7], [Opt(x, x) for x in DAYS])
    if t == "marbles":
        r, b = random.randint(4, 12), random.randint(3, 12)
        k = random.randint(1, r - 1)
        extra = random.randint(2, 6) if level == 2 else 0
        text = f"A bag holds **{r} red** and **{b} blue** marbles. You take out **{k} red** marbles"
        text += f" and then add **{extra} green** ones. " if extra else ". "
        return Challenge("reasoning", text + "How many marbles are in the bag now?", "modal", str(r + b - k + extra),
                         placeholder="Type a number")
    a, more = random.randint(3, 9), random.randint(2, 6)
    n1, n2 = random.sample(NAMES, 2)
    return Challenge("reasoning", f"{n1} has {a + more} apples. That is {more} more than {n2} has. "
                                  f"How many apples do they have **together**?", "modal", str(a + more + a),
                     placeholder="Type a number")


GENERATORS: dict[str, Callable[[int, str], Challenge]] = {
    "text_captcha": text_captcha, "char_identify": char_identify, "missing_char": missing_char,
    "find_symbol": find_symbol, "count_objects": count_objects, "odd_image": odd_image,
    "arithmetic": arithmetic, "missing_number": missing_number, "number_sequence": number_sequence,
    "button_click": button_click, "dropdown_select": dropdown_select, "symbol_match": symbol_match,
    "memory": memory, "button_sequence": button_sequence, "choose_image": choose_image,
    "pattern": pattern, "odd_text": odd_text, "symbol_sequence": symbol_sequence, "reasoning": reasoning,
}


def generate(ctype: str, level: int, theme: str) -> Challenge:
    """Build one randomized challenge. CPU-bound (Pillow) - call via asyncio.to_thread."""
    return GENERATORS[ctype](max(0, min(2, level)), theme if theme in THEMES else "minimalist")


def norm(value: object) -> str:
    return "".join(str(value).split()).upper()


def check(ch: Challenge, value: str | list[str]) -> bool:
    if ch.kind == "modal":
        return norm(value) == norm(ch.answer)
    if ch.kind == "multiselect":
        return set(value) == set(ch.answer)
    return value == ch.answer


# ------------------------------------------------------------------ rotation
def pick_types(pool: list[str], n: int, recent: list[str]) -> list[str]:
    """Rotation: prefer types the member has not seen recently, and spread across categories."""
    cand = sorted(pool, key=lambda t: ((recent.index(t) + 1) if t in recent else 0, random.random()))
    chosen: list[str] = []
    cats: set[str] = set()
    for t in cand:
        if len(chosen) < n and CAPTCHA_TYPES[t][1] not in cats:
            chosen.append(t)
            cats.add(CAPTCHA_TYPES[t][1])
    for t in cand:
        if len(chosen) < n and t not in chosen:
            chosen.append(t)
    while len(chosen) < n:
        chosen.append(random.choice(pool))
    random.shuffle(chosen)
    return chosen


def plan(cfg: dict, recent: list[str]) -> list[str]:
    """Decide the ordered list of stages for one verification."""
    if cfg["flow_mode"] == "custom":
        flow = [t for t in cfg["flow"] if t in CAPTCHA_TYPES]
        if flow:
            return flow[:6]
    pool = [t for t in cfg["enabled_types"] if t in CAPTCHA_TYPES] or list(CAPTCHA_TYPES)
    return pick_types(pool, max(1, min(5, cfg["stages"])), recent)
