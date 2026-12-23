"""Run from the project root with python -m docs.preview."""

from PIL import Image

import visuals as v
from tools_ui import PAGES


def main():
    out = Image.new("RGB", (1240, 900), "#ebeaf1")
    samples = [
        v.dashboard("Moonlight Cafe", 2134, 87, 36, 12, "04 Jul 2024"),
        v.guide("Get started", PAGES["Get started"]),
        v.profile("Mango Penguin", None, "15 Jan 2026", "04 Jan 2024", 8),
        v.receipt(
            47,
            "Timeout 30 min",
            "Staff member",
            "User name",
            "Sending the same message repeatedly.",
        ),
        v.rank("Mango Penguin", None, 2375, 11),
        v.welcome("Mango Penguin", None, "Moonlight Cafe"),
    ]
    for i, im in enumerate(samples):
        im.thumbnail((590, 290))
        out.paste(
            im,
            (
                310 + 620 * (i % 2) - im.width // 2,
                150 + 300 * (i // 2) - im.height // 2,
            ),
        )
    out.save("docs/preview.webp", quality=85)


if __name__ == "__main__":
    main()
