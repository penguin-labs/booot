"""In-memory Pillow artwork for the Discord studio."""

import io
import random
from functools import lru_cache

from PIL import (
    Image,
    ImageDraw,
    ImageFont,
    ImageOps,
    UnidentifiedImageError,
)

INK = "#15142b"
WHITE = "#fff9eb"
PALETTES = [
    ("#c4ff63", "#aa89ff"),
    ("#ffb9db", "#ff734c"),
    ("#7df3eb", "#669aff"),
    ("#ffda53", "#ff8eb2"),
]


@lru_cache(maxsize=80)
def font(size, bold=True):
    try:
        return ImageFont.truetype(
            "DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf", size
        )
    except OSError:
        return ImageFont.load_default(size=size)


def label(d, xy, text, size, width, color=INK, lines=1, bold=True):
    """Fit by measured pixel width, including unbroken display names."""
    text = " ".join(text.split())[:160] or "Player"
    for n in range(size, 13, -2):
        f = font(n, bold)
        rows = [""]
        for word in text.split():
            trial = (rows[-1] + " " + word).strip()
            if rows[-1] and f.getlength(trial) > width:
                rows.append(word)
            else:
                rows[-1] = trial
        if len(rows) <= lines and all(f.getlength(row) <= width for row in rows):
            break
    rows = rows[:lines]
    for i, row in enumerate(rows):
        if f.getlength(row) > width or (i == len(rows) - 1 and " ".join(rows) != text):
            while row and f.getlength(row + "...") > width:
                row = row[:-1]
            rows[i] = row + "..."
    d.multiline_text(xy, "\n".join(rows), font=f, fill=color, spacing=4)


def portrait(data):
    if data:
        try:
            with Image.open(io.BytesIO(data)) as source:
                if max(source.size) <= 1024:
                    return ImageOps.fit(source.convert("RGB"), (640, 640))
        except (
            UnidentifiedImageError,
            OSError,
            ValueError,
            Image.DecompressionBombError,
        ):
            pass
    im = Image.new("RGB", (640, 640), "#af93ff")
    d = ImageDraw.Draw(im)
    d.ellipse((68, 68, 572, 572), fill="#ceff66", outline=INK, width=14)
    for x in (226, 414):
        d.ellipse((x - 22, 204, x + 22, 310), fill=INK)
    d.arc((184, 220, 456, 446), 10, 170, fill=INK, width=20)
    return im


def frame(title, tag, palette):
    a, _ = palette
    im = Image.new("RGB", (1000, 560), INK)
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((16, 16, 983, 543), 32, fill=a)
    d.rounded_rectangle((42, 42, 233, 88), 23, fill=INK)
    label(d, (61, 50), "BOOOT   /   LAB", 21, 160, WHITE)
    label(d, (256, 49), title.upper(), 23, 470)
    label(d, (764, 49), tag, 22, 180)
    d.line((44, 108, 956, 108), fill=INK, width=4)
    return im, d


def duel(first, second, seed=None):
    rng = random.Random(seed)
    game = rng.choice(
        ["PILLOW FIGHT", "MEME BATTLE", "DANCE OFF", "KARAOKE", "PUN CONTEST"]
    )
    im, d = frame(game, "FINAL", rng.choice(PALETTES))
    scores = rng.sample(range(1, 100), 2)
    for i, (name, data) in enumerate([first, second]):
        x = 63 + i * 500
        d.rounded_rectangle((x, 145, x + 374, 508), 24, fill=INK)
        im.paste(portrait(data).resize((200, 200)), (x + 87, 167))
        label(d, (x + 26, 380), name, 28, 320, WHITE)
        label(
            d,
            (x + 26, 426),
            f"{scores[i]} PTS" + ("   /   WINNER" if scores[i] == max(scores) else ""),
            31,
            320,
            "#c4ff63",
        )
    label(d, (465, 292), "VS", 44, 74)
    return im


def encode(fn, *args):
    buf = io.BytesIO()
    fn(*args).save(buf, "PNG")
    buf.seek(0)
    return buf
