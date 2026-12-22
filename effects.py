"""Square avatar treatments, on 640 px RGB portraits."""

import math

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageOps

from canvas import INK, PALETTES, WHITE
from library import FILTERS


def effect(name, im, rng):
    spec = FILTERS[name]
    kind = spec["operation"]
    grey = ImageOps.grayscale(im)
    if kind == "gradient":
        dark, mid, light = spec["colors"]
        return ImageOps.colorize(grey, dark, light, mid)
    if kind == "negative":
        return ImageOps.invert(im)
    if kind == "sepia":
        return ImageOps.colorize(grey, "#251211", "#fff2d5", "#b87a4c")
    if kind == "sketch":
        return ImageOps.invert(grey.filter(ImageFilter.FIND_EDGES)).convert("RGB")
    if kind == "emboss":
        return grey.filter(ImageFilter.EMBOSS).convert("RGB")
    if kind == "blur":
        return im.filter(ImageFilter.GaussianBlur(10))
    if kind == "stamp":
        return ImageOps.colorize(
            grey.point(lambda v: 255 if v > 125 else 0), "#aa1839", WHITE
        )
    if kind == "stretch":
        return im.crop((130, 0, 510, 640)).resize(im.size)
    out = im.copy()
    d = ImageDraw.Draw(out, "RGBA")
    if kind == "blocks":
        cells = [(x, y) for x in range(0, 640, 160) for y in range(0, 640, 160)]
        for (x, y), pos in zip(cells, rng.sample(cells, len(cells))):
            out.paste(im.crop((x, y, x + 160, y + 160)), pos)
        return out
    if kind == "kaleido":
        tile = im.resize((320, 320))
        out.paste(tile)
        out.paste(ImageOps.mirror(tile), (320, 0))
        out.paste(ImageOps.flip(out.crop((0, 0, 640, 320))), (0, 320))
        return out
    if kind == "crt":
        for y in range(0, 640, 5):
            d.line((0, y, 640, y), fill=(0, 0, 30, 110), width=2)
        return out
    if kind == "dots":
        d.rectangle((0, 0, 639, 639), fill=WHITE)
        for y in range(5, 640, 10):
            for x in range(5, 640, 10):
                r = 6 - grey.getpixel((x, y)) / 50
                d.ellipse((x - r, y - r, x + r, y + r), fill=INK)
        return out
    if kind == "diamond":
        d.rectangle((0, 0, 639, 639), fill="#c4ff63")
        tile = (
            ImageOps.expand(im.resize((396, 396)), 12, WHITE)
            .convert("RGBA")
            .rotate(45, expand=True)
        )
        out.paste(INK, (32, 32, 32 + tile.width, 32 + tile.height), tile)
        out.paste(tile, (20, 20), tile)
        return out
    if kind == "echo":
        for size in range(440, 39, -100):
            p = (640 - size) // 2
            out.paste(
                ImageOps.expand(im.resize((size, size)), 4, WHITE), (p - 4, p - 4)
            )
        return out
    if kind == "wave":
        for y in range(0, 640, 2):
            out.paste(
                ImageChops.offset(
                    im.crop((0, y, 640, y + 2)), int(32 * math.sin(y / 29)), 0
                ),
                (0, y),
            )
        return out
    if kind in ("rain", "snow"):
        d.rectangle((0, 0, 639, 639), fill=(16, 37, 93, 90))
        for _ in range(480):
            x, y = rng.randrange(640), rng.randrange(640)
            r = rng.randrange(2, 8)
            if kind == "rain":
                d.line((x, y, x - 8, y + 22), fill=(145, 220, 255, 155), width=2)
            else:
                d.ellipse((x, y, x + r, y + r), fill=(255, 255, 255, 190))
        return out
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
