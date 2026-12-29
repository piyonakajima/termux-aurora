#!/usr/bin/env python3
"""Generate a flat Openbox 3 theme for Aurora's lightweight desktop."""
import argparse
from pathlib import Path


THEME = """border.width: 1
undecorated.border.width: 0
padding.width: 6
padding.height: 7
window.client.padding.width: 1
window.client.padding.height: 0
window.handle.width: 3
window.label.text.justify: Center
window.active.border.color: #b7b8c1
window.inactive.border.color: #d0d1d8
window.*.title.separator.color: #d4d5dc
window.*.client.color: #f4f4f8
window.active.title.bg: Flat Gradient Vertical
window.active.title.bg.color: #fbfbfd
window.active.title.bg.colorTo: #f1f1f6
window.inactive.title.bg: Flat Solid
window.inactive.title.bg.color: #f7f7fa
window.*.label.bg: Parentrelative
window.active.label.text.color: #282931
window.inactive.label.text.color: #868791
window.*.handle.bg: Flat Solid
window.*.handle.bg.color: #f4f4f8
window.*.grip.bg: Parentrelative
window.*.button.*.bg: Parentrelative
window.*.button.*.image.color: #ccced5

menu.border.color: #c7c8d0
menu.title.bg: Flat Solid
menu.title.bg.color: #f0f1f6
menu.title.text.color: #515360
menu.items.bg: Flat Solid
menu.items.bg.color: #fcfcff
menu.items.text.color: #23242b
menu.items.disabled.text.color: #91939d
menu.items.active.bg: Flat Solid
menu.items.active.bg.color: #1872ef
menu.items.active.text.color: #ffffff
menu.separator.color: #dedfe6
osd.bg: Flat Solid
osd.bg.color: #f5f6fa
osd.border.color: #b7b8c1
osd.active.label.text.color: #242632
osd.inactive.label.text.color: #71737c
"""

LIGHTS = {
    "close": ("#ff5f57", "#d9433d"),
    "iconify": ("#ffbd2e", "#d69512"),
    "max": ("#28c840", "#16a431"),
}


def glyph(name, x, y):
    if name == "close":
        return max(abs(x), abs(y)) < 4 and abs(abs(x) - abs(y)) <= 1
    if name == "iconify":
        return abs(x) < 4 and abs(y) < 1
    if name == "max_toggled":
        return x * y < 0 and abs(x) + abs(y) <= 4
    return max(abs(x), abs(y)) < 4 and abs(x - y) > 1


def mask(name, state):
    # XBM packs rows least significant bit first, rounded to whole bytes.
    rows = []
    for row in range(14):
        bits = 0
        for col in range(14):
            x, y = col - 6.5, row - 6.5
            if x*x + y*y <= 49 and not (state and glyph(name, x, y)):
                bits |= 1 << col
        rows.append(f"0x{bits & 255:02x}, 0x{bits >> 8:02x}")
    return ("#define light_width 14\n#define light_height 14\n"
            "static unsigned char light_bits[] = {\n  " + ",\n  ".join(rows) + "};\n")


def build(directory):
    directory.mkdir(parents=True, exist_ok=True)
    colors = []
    for button, (normal, pressed) in LIGHTS.items():
        for toggle in ("", "_toggled") if button == "max" else ("",):
            name = button + toggle
            prefix = f"window.active.button.{button}." + ("toggled." if toggle else "")
            for state, color in (("unpressed", normal), ("hover", normal), ("pressed", pressed)):
                suffix = "" if state == "unpressed" else "_" + state
                colors.append(f"{prefix}{state}.image.color: {color}")
                (directory / f"{name}{suffix}.xbm").write_text(mask(name, suffix), encoding="ascii")
    (directory / "themerc").write_text(THEME + "\n".join(colors) + "\n", encoding="ascii")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    build(parser.parse_args().directory)
