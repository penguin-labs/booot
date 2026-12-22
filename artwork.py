"""In-memory Pillow artwork for the Discord studio."""

import io
import random
from functools import lru_cache

from PIL import (
    Image,
    ImageChops,
    ImageDraw,
    ImageFilter,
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
FILTERS = {
    "pixel": "Turn an avatar into chunky pixel art",
    "glitch": "Split the colour channels and scramble scan lines",
    "comic": "Print a poster with bold ink outlines",
    "mirror": "Fold an avatar down the middle",
    "thermal": "Make a false-colour heat map",
    "blueprint": "Trace the edges in electric blue",
    "deepfry": "Overcook the colours and contrast",
    "mosaic": "Print a four-colour pop art grid",
}
POSTERS = {
    "wanted": "Issue a ridiculous snack bounty",
    "award": "Hand out a very unofficial trophy",
    "album": "Drop an imaginary debut album",
    "news": "Break a very unserious headline",
    "stats": "Roll a character card with random skills",
    "vibe": "Check the current vibe forecast",
    "fortune": "Get a tiny prophecy for today",
    "quest": "Draw a real-life side quest",
}
LINES = {
    "wanted": [
        "Last seen stealing the last samosa",
        "Suspected of skipping every tutorial",
        "Wanted for hoarding 87 browser tabs",
        "Ate the evidence. It was cake.",
    ],
    "award": [
        "Most likely to reply in 3 business days",
        "Gold medal in competitive napping",
        "Outstanding work in the field of doing nothing",
        "Lifetime achievement in sending memes",
    ],
    "album": [
        "Airplane Mode",
        "Read at 2 AM",
        "No Signal, Full Bars",
        "Chai After Midnight",
        "Offline Again",
    ],
    "news": [
        "Local legend reads terms and conditions",
        "Student finishes homework before opening Discord",
        "One more game lasts four hours",
        "Missing sock found in parallel universe",
    ],
    "vibe": [
        "Main character on low battery",
        "Sleepy but unstoppable",
        "One snack away from greatness",
        "Chaotic good with excellent Wi-Fi",
    ],
    "fortune": [
        "A forgotten pocket holds treasure.",
        "Your next typo becomes a group chat tradition.",
        "Someone will finally get your joke tomorrow.",
        "An unexpected snack changes everything.",
    ],
    "quest": [
        "Describe your day using only movie titles.",
        "Name three things that would confuse a time traveller.",
        "Invent a superhero with a useless power.",
        "Give your keyboard a villain backstory.",
    ],
}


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


def effect(kind, im, rng):
    grey = ImageOps.grayscale(im)
    if kind == "pixel":
        p = rng.choice([24, 36, 48])
        return im.resize((p, p)).resize(im.size, Image.Resampling.NEAREST)
    if kind == "mirror":
        half = im.crop((0, 0, 320, 640))
        out = im.copy()
        out.paste(ImageOps.mirror(half), (320, 0))
        return out
    if kind == "thermal":
        return ImageOps.colorize(grey, "#180053", "#fff996", "#fb285b")
    if kind == "mosaic":
        out = im.copy()
        for i, (a, b) in enumerate(PALETTES):
            tile = ImageOps.colorize(grey.resize((320, 320)), INK, a, b)
            out.paste(tile, (320 * (i % 2), 320 * (i // 2)))
        return out
    if kind == "glitch":
        r, g, b = im.split()
        out = Image.merge(
            "RGB", (ImageChops.offset(r, 12, 0), g, ImageChops.offset(b, -12, 0))
        )
        for _ in range(18):
            y = rng.randrange(615)
            out.paste(
                ImageChops.offset(
                    out.crop((0, y, 640, y + rng.randrange(3, 25))),
                    rng.randrange(-60, 61),
                    0,
                ),
                (0, y),
            )
        return out
    if kind == "deepfry":
        return ImageOps.solarize(ImageOps.autocontrast(im, cutoff=16), 210).filter(
            ImageFilter.SHARPEN
        )
    edges = grey.filter(ImageFilter.SMOOTH_MORE).filter(ImageFilter.FIND_EDGES)
    if kind == "blueprint":
        return ImageOps.colorize(ImageOps.autocontrast(edges), "#173583", "#beffff")
    if kind == "comic":
        return Image.composite(
            Image.new("RGB", im.size, INK),
            ImageOps.posterize(im, 3),
            edges.point(lambda p: 255 if p > 42 else 0),
        )
    raise ValueError(kind)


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


def render(kind, name="", data=None, caption="", seed=None):
    rng = random.Random(seed)
    a, b = rng.choice(PALETTES)
    if kind in FILTERS:
        return effect(kind, portrait(data), rng)
    if kind == "meme":
        im = ImageOps.expand(portrait(data), border=(0, 156, 0, 0), fill=WHITE)
        label(ImageDraw.Draw(im), (22, 16), caption, 48, 596, lines=2)
        return im
    im, d = frame(kind, f"VOL. {rng.randrange(1, 1000):03d}", (a, b))
    face = portrait(data).resize((354, 354))
    mask = Image.new("L", face.size)
    md = ImageDraw.Draw(mask)
    if kind in ("award", "vibe", "fortune"):
        md.ellipse((0, 0, 353, 353), fill=255)
        d.ellipse((50, 140, 428, 518), fill=INK)
    else:
        md.rounded_rectangle((0, 0, 353, 353), 24, fill=255)
        d.rounded_rectangle((60, 150, 424, 514), 26, fill=INK)
    im.paste(face, (56, 146), mask)
    label(d, (458, 142), name, 36, 470)
    if kind == "stats":
        for i, skill in enumerate(["LUCK", "SNACK RADAR", "COMEBACKS", "FOCUS"]):
            y = 211 + i * 75
            value = rng.randint(1, 100)
            label(d, (460, y), skill, 21, 320)
            label(d, (872, y), str(value), 21, 64)
            d.rounded_rectangle((460, y + 34, 930, y + 52), 9, fill=INK)
            d.rounded_rectangle(
                (464, y + 38, 474 + int(4.52 * value), y + 48), 5, fill=b
            )
        return im
    if kind == "album":
        for radius in range(116, 30, -9):
            d.ellipse(
                (777 - radius, 354 - radius, 777 + radius, 354 + radius),
                fill=INK,
                outline=b,
                width=2,
            )
        d.ellipse((742, 319, 812, 389), fill=b)
        d.ellipse((770, 347, 784, 361), fill=a)
        im.paste(face.resize((252, 252)), (460, 228))
        label(d, (460, 485), rng.choice(LINES[kind]), 26, 480)
        return im
    badge = {
        "wanted": f"REWARD   /   {rng.randrange(2, 99)} COOKIES",
        "news": "LIVE   /   PARODY",
        "award": "#1   /   HALL OF FAME",
        "vibe": f"{rng.randrange(101)}%   /   CHAOS",
        "fortune": "LUCKY NUMBER   /   " + str(rng.randrange(100)),
        "quest": "+ 50 IMAGINARY XP",
    }[kind]
    label(d, (456, 217), rng.choice(LINES[kind]), 49, 480, lines=3)
    d.rounded_rectangle((458, 432, 936, 500), 16, fill=b, outline=INK, width=4)
    label(d, (482, 449), badge, 24, 430)
    return im


def menu():
    im, d = frame("Studio", "OPEN 24/7", PALETTES[0])
    label(d, (50, 134), "Remix lab", 78, 560)
    label(d, (55, 245), "Pick a style below or try", 30, 580, bold=False)
    for i, txt in enumerate(
        [
            "/meme   +   your caption",
            "/duel       +   a friend",
            "/reflex    +   fast fingers",
        ]
    ):
        label(d, (56, 310 + 63 * i), txt, 32, 550)
    for i, color in enumerate(["#ff9169", "#ab88ff", WHITE]):
        x = 580 + i * 35
        d.rounded_rectangle(
            (x, 196 - i * 26, x + 289, 510 - i * 26),
            20,
            fill=color,
            outline=INK,
            width=5,
        )
    im.paste(portrait(None).resize((250, 250)), (670, 165))
    return im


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
