"""Discoverable prefix shortcuts generated from zoneinfo and unit definitions."""

import math
from datetime import UTC, datetime
from itertools import permutations
from zoneinfo import ZoneInfo, available_timezones

REGIONS = {
    "Africa",
    "America",
    "Antarctica",
    "Arctic",
    "Asia",
    "Atlantic",
    "Australia",
    "Europe",
    "Indian",
    "Pacific",
}
ZONES = {
    z.lower().replace("/", "-"): z
    for z in sorted(available_timezones())
    if z.split("/")[0] in REGIONS
}
ZONES["utc"] = "UTC"
TIME = {
    f"{kind}-{name}": (kind, zone)
    for name, zone in ZONES.items()
    for kind in ("time", "when", "local")
}
UNITS = {
    "distance": {
        "nm": 1e-9,
        "um": 1e-6,
        "mm": 0.001,
        "cm": 0.01,
        "dm": 0.1,
        "m": 1,
        "km": 1000,
        "inch": 0.0254,
        "ft": 0.3048,
        "yd": 0.9144,
        "mi": 1609.344,
        "nmi": 1852,
    },
    "mass": {
        "mg": 1e-6,
        "g": 0.001,
        "kg": 1,
        "t": 1000,
        "lb": 0.45359237,
        "oz": 0.028349523125,
        "stone": 6.35029318,
    },
    "duration": {
        "ns": 1e-9,
        "us": 1e-6,
        "ms": 0.001,
        "sec": 1,
        "min": 60,
        "hr": 3600,
        "day": 86400,
        "week": 604800,
    },
    "speed": {
        "mps": 1,
        "kph": 1 / 3.6,
        "mph": 0.44704,
        "knot": 1852 / 3600,
        "fps": 0.3048,
    },
    "volume": {
        "ml": 0.001,
        "cl": 0.01,
        "l": 1,
        "m3": 1000,
        "usgal": 3.785411784,
        "usqt": 0.946352946,
        "uspt": 0.473176473,
        "usfloz": 0.0295735295625,
        "impgal": 4.54609,
    },
    "area": {
        "mm2": 1e-6,
        "cm2": 0.0001,
        "m2": 1,
        "km2": 1e6,
        "ha": 1e4,
        "acre": 4046.8564224,
        "ft2": 0.09290304,
        "yd2": 0.83612736,
        "mi2": 2589988.110336,
    },
    "data": {
        "bit": 0.125,
        "byte": 1,
        "kb": 1000,
        "mb": 10**6,
        "gb": 10**9,
        "tb": 10**12,
        "pb": 10**15,
        "kib": 1024,
        "mib": 1024**2,
        "gib": 1024**3,
        "tib": 1024**4,
        "pib": 1024**5,
    },
    "energy": {
        "j": 1,
        "kj": 1000,
        "mj": 1e6,
        "wh": 3600,
        "kwh": 3.6e6,
        "cal": 4.184,
        "kcal": 4184,
    },
    "pressure": {
        "pa": 1,
        "kpa": 1000,
        "mpa": 1e6,
        "bar": 1e5,
        "atm": 101325,
        "torr": 101325 / 760,
        "psi": 6894.757293,
    },
    "frequency": {"hz": 1, "khz": 1e3, "mhz": 1e6, "ghz": 1e9, "thz": 1e12},
}
PAIRS = {
    f"{a}-to-{b}": (a, b, units[a] / units[b])
    for units in UNITS.values()
    for a, b in permutations(units, 2)
}


def calculate(key, arg):
    if key == "zones":
        matches = [z for z in ZONES if arg.lower() in z][:18]
        return (
            "Use !time-ZONE, !when-ZONE YYYY-MM-DD HH:MM or !local-ZONE UNIX_SECONDS\n"
            + " · ".join(matches or ["No match"])
        )
    if key == "units":
        return "\n".join(f"**{k}** · {', '.join(v)}" for k, v in UNITS.items())
    if key == "convert":
        parts = arg.lower().split()
        if len(parts) != 3:
            return "Example · !convert km mi 10"
        key = f"{parts[0]}-to-{parts[1]}"
        arg = parts[2]
        if key not in PAIRS:
            return "Use !units to choose two units from the same category."
    if key in PAIRS:
        a, b, factor = PAIRS[key]
        try:
            x = float(arg)
            if not math.isfinite(x * factor):
                raise ValueError
            return f"{x:.10g} {a} = **{x * factor:.10g} {b}**"
        except ValueError:
            return f"Example · !{key} 10"
    kind, name = TIME[key]
    z = ZoneInfo(name)
    try:
        if kind == "when":
            wall = datetime.strptime(arg, "%Y-%m-%d %H:%M")
            stamps = {int(wall.replace(tzinfo=z, fold=f).timestamp()) for f in (0, 1)}
            valid = sorted(
                t
                for t in stamps
                if datetime.fromtimestamp(t, z).replace(tzinfo=None) == wall
            )
            if not valid:
                return "That time is skipped by a clock change."
            return f"{name} · {arg} → " + " or ".join(
                f"<t:{t}:F> (<t:{t}:R>)" for t in valid
            )
        dt = (
            datetime.now(UTC).astimezone(z)
            if kind == "time"
            else datetime.fromtimestamp(int(arg), z)
        )
        return f"**{name}** · {dt:%a %d %b %Y · %H:%M %Z (%z)}"
    except (ValueError, OverflowError, OSError):
        return f"Use !{key} " + (
            "YYYY-MM-DD HH:MM" if kind == "when" else "UNIX_SECONDS"
        )
