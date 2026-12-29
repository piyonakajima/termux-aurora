#!/usr/bin/env python3
"""Build an XDG icon theme for Thunar. Other applications inherit Adwaita."""
import argparse
from pathlib import Path

INDEX = """[Icon Theme]
Name=Aurora
Comment=Blue folders and outline sidebar icons
Example=folder
Inherits=Adwaita,hicolor
Directories=small/places,scalable/places

[small/places]
Context=Places
Type=Scalable
Size=32
MinSize=8
MaxSize=32

[scalable/places]
Context=Places
Type=Scalable
Size=64
MinSize=33
MaxSize=512
"""

# Kept here so the README renderer uses the exact same file and sidebar art.
FOLDER = """
  <defs>
    <linearGradient id="folderblue" x2="0" y2="1">
      <stop stop-color="#87e0ff"/><stop offset=".16" stop-color="#67cbff"/><stop offset="1" stop-color="#2995ee"/>
    </linearGradient>
  </defs>
  <g id="folder">
    <path fill="#135391" opacity=".14" d="M0 20H76V57Q76 63 70 63H6Q0 63 0 57Z"/>
    <path fill="#278bd7" d="M0 8Q0 2 6 2H26C31 2 32 8 37 8H70Q76 8 76 14V55H0Z"/>
    <rect x="3" y="12" width="70" height="32" rx="4" fill="#f9feff" stroke="#a8d1eb"/>
    <rect y="16" width="76" height="45" rx="5" fill="url(#folderblue)" stroke="#287cb3" stroke-opacity=".31"/>
    <path d="M2 18Q3 17 6 17H70Q73 17 74 18" stroke="#c6f3ff" fill="none"/>
  </g>"""

GLYPHS = {
    "folder": '<path d="M1 5Q1 3 3 3H8L11 6H17Q19 6 19 8V15Q19 17 17 17H3Q1 17 1 15ZM1 8H19"/>',
    "user-home": '<path d="M1 9L10 1L19 9M3 8V18H8V12H12V18H17V8"/>',
    "user-desktop": '<rect x="1" y="2" width="18" height="13" rx="2"/><path d="M10 15v3M6 18h8"/>',
    "folder-download": '<circle cx="10" cy="10" r="9"/><path d="M10 5v10M6 11l4 4 4-4"/>',
    "folder-documents": '<path d="M3 1H12L17 6V19H3ZM12 1V6H17M6 10H14M6 14H14"/>',
    "folder-pictures": '<rect x="1" y="2" width="18" height="16" rx="2"/><circle cx="6" cy="7" r="1.5"/><path d="M2 16L7 11L10 14L15 8L19 13"/>',
    "folder-music": '<path d="M8 15V4L18 2V13M8 7L18 5"/><ellipse cx="5" cy="15.5" rx="3" ry="2.6"/><ellipse cx="15" cy="13.5" rx="3" ry="2.6"/>',
    "folder-videos": '<rect x="1" y="4" width="12" height="12" rx="2"/><path d="M13 8L19 5V15L13 12"/>',
    "user-trash": '<path d="M2 5H18M4 5L5 18H15L16 5M7 5V2H13V5M8 8V15M12 8V15"/>',
    "user-trash-full": '<path d="M1 4L17 1M4 6L5 18H15L16 6M6 3V1H11V2M8 10V15M12 10V15M5 8H15"/>',
}
ALIASES = {
    "go-home": "user-home", "folder-home": "user-home",
    "folder-desktop": "user-desktop", "folder-downloads": "folder-download",
    "folder-open": "folder", "folder-drag-accept": "folder",
    "folder-visiting": "folder", "inode-directory": "folder",
    "folder-templates": "folder", "folder-publicshare": "folder",
}


def outline(key, color="#087bf2"):
    return (f'<g stroke="{color}" stroke-width="1.65" stroke-linecap="round" '
            f'stroke-linejoin="round" fill="none">{GLYPHS[key]}</g>')


def svg(size, viewbox, art):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{size}" height="{size}" '
            f'viewBox="{viewbox}">{art}</svg>\n')


def build(dest):
    small, large = dest / "small/places", dest / "scalable/places"
    for directory in (small, large):
        directory.mkdir(parents=True, exist_ok=True)
    for name in (*GLYPHS, *ALIASES):
        key = ALIASES.get(name, name)
        line = svg(20, "0 0 20 20", outline(key))
        symbolic = svg(20, "0 0 20 20", outline(key, "#2e3436"))
        # GTK recolors symbolic icons. Regular toolbar icons keep their own color.
        if name == "go-home":
            line = svg(20, "0 0 20 20", outline(key, "#555560"))
        if key in ("user-home", "user-trash", "user-trash-full"):
            tile = line
        else:
            tile = svg(80, "-2 -8 80 80", FOLDER)
        (small / f"{name}.svg").write_text(line, encoding="utf-8")
        (large / f"{name}.svg").write_text(tile, encoding="utf-8")
        (small / f"{name}-symbolic.svg").write_text(symbolic, encoding="utf-8")
        (large / f"{name}-symbolic.svg").write_text(symbolic, encoding="utf-8")
    (dest / "index.theme").write_text(INDEX, encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dest", type=Path, help="icon theme directory, e.g. ~/.icons/Aurora")
    build(parser.parse_args().dest)
