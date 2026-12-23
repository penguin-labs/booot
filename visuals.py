"""Distinct visual systems for utility results."""

from PIL import Image, ImageDraw

from canvas import label, portrait


def surface(w, h, c):
    im = Image.new("RGB", (w, h), c)
    return im, ImageDraw.Draw(im)


def circle(im, data, x, y, size):
    mask, d = surface(size, size, "black")
    d.ellipse((0, 0, size - 1, size - 1), fill="white")
    im.paste(portrait(data).resize((size, size)), (x, y), mask.convert("L"))


def dashboard(name, members, channels, roles, boosts, created):
    im, d = surface(1080, 530, "#071b24")
    mint = "#73f6d3"
    for x in range(0, 1080, 36):
        for y in range(0, 530, 36):
            d.point((x, y), "#507076")
    label(d, (53, 39), "SERVER   /   OVERVIEW", 22, 700, mint)
    label(d, (50, 84), name, 50, 970, "white")
    for i, (val, key) in enumerate(
        [
            (members, "MEMBERS"),
            (channels, "CHANNELS"),
            (roles, "ROLES"),
            (boosts, "BOOSTS"),
        ]
    ):
        x = 50 + 250 * i
        d.rounded_rectangle((x, 195, x + 228, 373), 22, fill="#10333f")
        d.rounded_rectangle(
            (x + 23, 222, x + 66, 230),
            4,
            fill=[mint, "#fdc477", "#b99afd", "#f98da8"][i],
        )
        label(d, (x + 21, 248), str(val), 48, 185, "white")
        label(d, (x + 24, 320), key, 19, 185, "#b9d6de")
    d.line((55, 421, 1025, 421), fill="#2c5261", width=2)
    label(d, (55, 450), "ESTABLISHED    " + created, 22, 810, mint)
    return im


def rank(name, data, xp, place):
    im, d = surface(1050, 370, "#160f31")
    for x in range(1050):
        d.line((x, 0, x, 370), (38 + x // 11, 19 + x // 48, 79 + x // 10))
    for x in range(14):
        d.arc(
            (-170 - x * 12, -100 - x * 15, 540 + x * 12, 480 + x * 15),
            255,
            470,
            fill="#7553aa",
            width=2,
        )
    d.ellipse((44, 54, 306, 316), fill="#ffda63")
    circle(im, data, 52, 62, 246)
    label(
        d,
        (356, 54),
        f"RANK  #{place}       /       LEVEL  {xp // 500 + 1}",
        25,
        645,
        "#ffdb6e",
    )
    label(d, (352, 106), name, 54, 640, "white")
    d.rounded_rectangle((355, 214, 970, 238), 12, fill="#251644")
    if xp % 500:
        d.rounded_rectangle(
            (355, 214, 355 + max(4, int(615 * (xp % 500) / 500)), 238),
            10,
            fill="#ffda63",
        )
    label(
        d,
        (355, 264),
        f"{xp:,} XP    •    {500 - xp % 500} to next level",
        25,
        630,
        "#f2eafa",
    )
    return im


def receipt(number, action, actor, target, reason):
    im, d = surface(900, 520, "#f9f4e5")
    red = "#ba3026"
    d.rectangle((0, 0, 20, 520), fill=red)
    label(d, (57, 38), "MODERATION RECORD", 22, 515, red)
    label(d, (653, 38), f"#{number:05d}", 25, 205, red)
    label(d, (54, 87), action.upper(), 56, 800, "#292724")
    for y in (177, 326):
        for x in range(60, 851, 19):
            d.line((x, y, x + 9, y), fill="#928873", width=2)
    for y, key, value in [(203, "MEMBER", target), (257, "STAFF", actor)]:
        label(d, (61, y), key, 22, 166, red)
        label(d, (243, y - 4), value, 28, 600, "#292724")
    label(d, (60, 355), reason, 28, 780, "#292724", lines=4, bold=False)
    return im


def profile(name, data, joined, created, roles):
    im, d = surface(950, 460, "#f7efd8")
    d.rectangle((0, 0, 386, 459), fill="#ff7758")
    for i in range(9):
        d.arc((-220 + i * 28, 80, 470 + i * 28, 760), 180, 350, fill="#ffb98f", width=5)
    d.rectangle((387, 0, 949, 459), fill="#f7efd8")
    d.rectangle((53, 72, 333, 381), fill="#311f28")
    im.paste(portrait(data).resize((260, 260)), (63, 82))
    label(d, (80, 347), "MEMBER   /   ID", 19, 230, "white")
    label(d, (431, 65), name, 43, 467, "#311f28")
    for i, (k, v) in enumerate(
        [("Joined server", joined), ("Discord since", created), ("Roles", str(roles))]
    ):
        y = 153 + i * 85
        label(d, (434, y), k.upper(), 17, 440, "#99402d")
        label(d, (432, y + 25), v, 27, 455, "#311f28")
    return im


def guide(title, items):
    im, d = surface(1020, 536, "#10121b")
    label(d, (49, 36), "BOOOT     /     COMMAND GUIDE", 20, 700, "#8f9ae7")
    label(d, (46, 79), title, 52, 800, "white")
    for n, (cmd, hint) in enumerate(items):
        x = 48 + (n % 2) * 470
        y = 179 + n // 2 * 111
        d.rounded_rectangle((x, y, x + 449, y + 94), 17, fill="#242737")
        label(d, (x + 20, y + 10), cmd, 25, 410, "#b2ffd0")
        label(d, (x + 20, y + 51), hint, 20, 410, "white", bold=False)
    return im


def palette(rgb):
    im, d = surface(900, 350, "white")
    for n, factor in enumerate([0.35, 0.65, 1, 1.35, 1.7]):
        color = tuple(
            round(c * factor if factor <= 1 else c + (255 - c) * (factor - 1))
            for c in rgb
        )
        x = n * 180
        d.rectangle((x, 0, x + 179, 274), fill=color)
        label(
            d, (x + 24, 298), "#{:02X}{:02X}{:02X}".format(*color), 24, 140, "#242431"
        )
    return im


def welcome(name, data, guild):
    im, d = surface(1080, 440, "#ffb689")
    for y in range(440):
        d.line((0, y, 1080, y), fill=(255, 143 + y // 5, 130 + y // 4))
    d.ellipse((715, 47, 996, 328), fill="#ffedab")
    d.polygon(
        [
            (0, 352),
            (156, 299),
            (353, 365),
            (633, 270),
            (815, 352),
            (1080, 202),
            (1080, 440),
            (0, 440),
        ],
        fill="#9c506d",
    )
    d.polygon(
        [
            (0, 376),
            (314, 401),
            (600, 346),
            (755, 399),
            (1080, 296),
            (1080, 440),
            (0, 440),
        ],
        fill="#452955",
    )
    circle(im, data, 731, 63, 249)
    label(d, (57, 58), "WELCOME TO", 23, 600, "#58264f")
    label(d, (54, 102), guild, 57, 625, "#371d3c")
    label(d, (57, 201), name, 39, 615, "#58264f")
    return im
