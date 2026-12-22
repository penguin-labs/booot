"""Poster layouts and image studio landing page."""

import random

from PIL import Image, ImageDraw, ImageOps

from canvas import INK, PALETTES, WHITE, frame, label, portrait
from effects import effect
from library import CARDS, FILTERS


def render(kind, name="", data=None, caption="", seed=None):
    rng = random.Random(seed)
    face = portrait(data)
    if kind in FILTERS:
        return effect(kind, face, rng)
    if kind == "meme":
        im = ImageOps.expand(face, border=(0, 156, 0, 0), fill=WHITE)
        label(ImageDraw.Draw(im), (22, 16), caption, 48, 596, lines=2)
        return im
    card = CARDS[kind]
    style = card["layout"]
    a, b = rng.choice(PALETTES)
    im, d = frame(card["title"], f"NO. {rng.randrange(1000):03d}", (a, b))
    line = rng.choice(card["lines"])
    badge = card["badge"].upper() + "   /   " + str(rng.randint(1, 100))
    face = face.resize((354, 354))
    if style == "disc":
        for radius in range(175, 33, -10):
            d.ellipse(
                (342 - radius, 328 - radius, 342 + radius, 328 + radius),
                fill=INK,
                outline=b,
                width=2,
            )
        d.ellipse((300, 286, 384, 370), fill=b)
        d.ellipse((334, 320, 350, 336), fill=INK)
        im.paste(face.resize((288, 288)), (48, 182))
        label(d, (542, 173), name, 29, 390)
        label(d, (540, 234), line, 48, 398, lines=3)
        for i in range(52):
            h = rng.randint(3, 24)
            d.line((545 + i * 7, 417 - h, 545 + i * 7, 417 + h), fill=INK, width=4)
        label(d, (542, 465), badge, 23, 390)
        return im
    if style == "press":
        im.paste(face, (590, 148))
        d.rectangle((44, 148, 550, 202), fill=INK)
        label(d, (61, 158), "LIVE    /    PARODY", 26, 465, WHITE)
        label(d, (44, 219), line, 45, 505, lines=3)
        d.line((44, 401, 550, 401), fill=INK, width=4)
        label(d, (44, 413), name, 32, 490)
        label(d, (45, 469), badge, 21, 490)
        return im
    if style == "ticket":
        for y in range(120, 527, 31):
            d.line((420, y, 420, y + 16), fill=INK, width=4)
        im.paste(face.resize((320, 320)), (60, 165))
        for x in range(460, 937, 6):
            d.line((x, 468, x, 502), fill=INK, width=rng.randrange(1, 6))
    elif style == "seal":
        mask = Image.new("L", face.size)
        ImageDraw.Draw(mask).ellipse((0, 0, 353, 353), fill=255)
        d.ellipse((43, 134, 423, 514), fill=b, outline=INK, width=6)
        im.paste(face, (56, 147), mask)
    else:
        d.rectangle((44, 134, 422, 512), fill=INK)
        im.paste(ImageOps.grayscale(face) if style == "bill" else face, (56, 146))
    label(d, (456, 141), name, 36, 480)
    if style == "meter":
        for i, skill in enumerate(card["lines"]):
            y = 209 + i * 77
            value = rng.randint(1, 100)
            label(d, (460, y), skill.upper(), 21, 390)
            label(d, (877, y), str(value), 21, 65)
            d.rounded_rectangle((460, y + 34, 930, y + 52), 9, fill=INK)
            d.rounded_rectangle(
                (464, y + 38, 474 + int(4.52 * value), y + 48), 5, fill=b
            )
        label(d, (460, 448), badge, 25, 470)
    else:
        label(d, (456, 205), line, 47, 476, lines=3)
        y = 389 if style == "ticket" else 425
        d.rounded_rectangle((456, y, 937, y + 66), 17, fill=b, outline=INK, width=4)
        label(d, (478, y + 16), badge, 24, 435)
    return im


def menu():
    im, d = frame("Studio", "OPEN 24/7", PALETTES[0])
    label(d, (50, 132), "Remix lab", 76, 525)
    label(d, (55, 234), "Choose a style below", 30, 515, bold=False)
    for i, txt in enumerate(
        [
            "/meme    Caption a face",
            "/duel       Take on a friend",
            "/puzzle   Crack a clue",
            "/hunt       Spot the odd tile",
        ]
    ):
        label(d, (55, 307 + 51 * i), txt, 29, 520)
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
