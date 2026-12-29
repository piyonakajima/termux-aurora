#!/usr/bin/env python3
"""Generate Aurora's Xfwm4 artwork and install the matching GTK 3 theme."""
import argparse
import math
from pathlib import Path
from string import ascii_letters, digits

HEIGHT = 36
FACE = "#f6f6fa"
RIM = "#c7c7ce"
LIGHTS = {
    "close": "#ff5f57",
    "hide": "#ffbd2e",
    "maximize": "#28c840",
    "maximize-toggled": "#28c840",
}
# Include optional buttons for people who later change the Xfwm layout.
EXTRAS = ("menu", "stick", "stick-toggled", "shade", "shade-toggled")
THEMERC = """active_text_color=#2a2a32
inactive_text_color=#93939a
button_offset=0
button_spacing=0
full_width_title=true
frame_border_top=4
maximized_offset=6
show_app_icon=false
shadow_delta_height=0
shadow_delta_width=0
shadow_delta_x=0
shadow_delta_y=-3
shadow_opacity=33
title_horizontal_offset=0
title_shadow_active=false
title_shadow_inactive=false
title_vertical_offset_active=0
title_vertical_offset_inactive=0
"""


def xpm(folder, name, width, height, pixel):
    # Xfwm reads an XPM for every part, including rollover and toggle states.
    palette = {}
    rows = []
    symbols = ascii_letters + digits
    for row in range(height):
        colors = [pixel(x + 0.5, row + 0.5) for x in range(width)]
        for color in colors:
            if color not in palette:
                palette[color] = symbols[len(palette)]
        rows.append("".join(palette[c] for c in colors))

    header = [f"{width} {height} {len(palette)} 1"]
    table = [f"{key} c {value}" for value, key in palette.items()]
    data = ",\n".join(f'"{line}"' for line in header + table + rows)
    content = f'/* XPM */\nstatic char *{name.replace("-", "_")}[] = {{\n{data}}};\n'
    (folder / (name + ".xpm")).write_text(content, encoding="ascii")


def blend(a, b, amount):
    def channel(i):
        first, second = int(a[i:i+2], 16), int(b[i:i+2], 16)
        return round(first + (second - first) * amount)
    return "#" + "".join(f"{channel(i):02x}" for i in (1, 3, 5))


def corner(right, bottom):
    # Only the outer part of the bottom curve is ours. Xfwm cannot clip
    # square client content, so keep its radius close to the frame width.
    size, radius = (8, 6) if bottom else (11, 11)

    def draw(x, y):
        if right:
            x = size - x
        if bottom:
            y = size - y
            if x >= 4 and y >= 4:
                return "None"
        edge = radius - math.hypot(max(radius - x, 0), max(radius - y, 0))
        if edge < 0:
            return "None"
        return blend(RIM, FACE, min(edge, 1))
    return draw


def symbol(button, x, y):
    """Hover glyphs in coordinates relative to the button center."""
    u, v = abs(x), abs(y)
    if button == "close":
        return abs(u - v) < 1.2 and max(u, v) < 3.6
    if button == "hide":
        return u < 4 and v < 1
    if button == "maximize":
        return max(u, v) < 3.6 and abs(x - y) > 1.2
    if button == "maximize-toggled":
        return max(u, v) < 4 and x * y < 0 and u + v <= 4
    if button == "menu":
        return u < 4 and int(v) in (0, 3)
    if button.startswith("stick"):
        return math.hypot(x, y) <= 3 if button == "stick-toggled" else 2 <= math.hypot(x, y) < 4
    if button == "shade-toggled":
        y = -y
    return u < 4 and abs(u - y - 2) < 1.1


def control(button, state):
    face = LIGHTS.get(button, "#dadbe3")
    if state == "inactive":
        face = "#d4d4d9"
    if state == "pressed":
        face = blend(face, "#000000", 0.17)
    outline = blend(face, "#000000", 0.14)
    ink = blend(face, "#000000", 0.65)
    show = state in ("prelight", "pressed") or button in EXTRAS

    def draw(x, y):
        x, y = x - 12, y - HEIGHT / 2
        distance = math.hypot(x, y)
        # Preblend the narrow edge against the titlebar for smooth curves
        # even when the compositor is disabled and alpha is one bit.
        if distance >= 8:
            return "None"
        if distance >= 7:
            return blend(outline, FACE, distance - 7)
        if distance >= 6:
            return blend(face, outline, distance - 6)
        if show and symbol(button, x, y):
            return ink
        return face
    return draw


def build(root):
    wm = root / "xfwm4"
    gtk = root / "gtk-3.0"
    for folder in (wm, gtk):
        folder.mkdir(exist_ok=True, parents=True)
    (wm / "themerc").write_text(THEMERC, encoding="ascii")
    (gtk / "gtk.css").write_bytes(Path(__file__).with_name("gtk.css").read_bytes())
    for state in ("active", "inactive"):
        for i in range(1, 6):
            xpm(wm, f"title-{i}-{state}", 4, HEIGHT, lambda x, y: RIM if y < 1 else FACE)
        for side in ("left", "right"):
            xpm(wm, f"top-{side}-{state}", 11, HEIGHT, corner(side == "right", False))
            xpm(wm, f"bottom-{side}-{state}", 8, 8, corner(side == "right", True))
        xpm(wm, f"left-{state}", 4, 8, lambda x, y: RIM if x < 1 else FACE)
        xpm(wm, f"right-{state}", 4, 8, lambda x, y: RIM if x > 3 else FACE)
        xpm(wm, f"bottom-{state}", 8, 4, lambda x, y: RIM if y > 3 else FACE)
    for button in (*LIGHTS, *EXTRAS):
        for state in ("active", "inactive", "prelight", "pressed"):
            xpm(wm, f"{button}-{state}", 24, HEIGHT, control(button, state))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, help="Theme root, e.g. ~/.themes/Aurora")
    build(parser.parse_args().directory.expanduser())
