#!/usr/bin/env python3
"""Build the README illustration from the wallpaper and dock vectors, offline."""
from pathlib import Path
import re
import runpy
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
FOLDERS = runpy.run_path(str(ROOT / "desktop/folders/build.py"))
APPS = "files search browser photos calendar notes terminal settings trash".split()


def embed(name, x, y, scale):
    path = "coast.svg" if name == "coast" else f"icons/{name}.svg"
    content = (ROOT / "desktop" / path).read_text(encoding="utf-8")
    content = content.split(">", 1)[1].rsplit("</svg>", 1)[0].strip()
    content = re.sub(r'<title>.*?</title>', '', content)
    # The individual icons share short IDs like "tile" and "base".
    content = re.sub(r'(id="|href="#|url\(#)([\w.-]+)', rf'\g<1>{name}-\2', content)
    return f'<g transform="translate({x} {y}) scale({scale})">\n{content}\n</g>'


def menubar():
    entries = [(53, "Thunar"), (141, "ファイル"), (223, "移動"),
               (277, "表示"), (331, "ウインドウ"), (426, "ヘルプ")]
    labels = ''.join(f'<text x="{x}" y="22">{label}</text>' for x, label in entries)
    return f"""
<rect width="1440" height="34" fill="#000" fill-opacity=".18"/>
{embed("home", 17, 6, 22/96)}
<g fill="white" font-size="14" font-weight="bold">
  {labels}
  {embed("find", 1210, 8, .75)}
  {embed("control", 1247, 7, 20/24)}
  <text x="1421" y="22" text-anchor="end">12月29日(火) 12:35</text>
</g>"""


def dock():
    icons = '\n'.join(embed(name, 10 + i * 74 + (12 if i == 8 else 0), 6, 64/96)
                      for i, name in enumerate(APPS))
    return f"""
<g transform="translate(376 864)">
  <rect x="0" y="4" width="688" height="84" rx="24" fill="#00001f" fill-opacity=".18" filter="url(#soft)"/>
  <rect width="688" height="84" rx="24" fill="white" fill-opacity=".32" stroke="white" stroke-opacity=".48"/>
  <path d="M603 14V70" stroke="#18224a" stroke-opacity=".38"/>
  {icons}
  <circle cx="42" cy="76" r="2.6" fill="#172039"/>
</g>"""


DEFS = """
<defs>
  <filter id="shadow" x="-25%" y="-25%" width="150%" height="160%"><feGaussianBlur stdDeviation="22"/></filter>
  <filter id="soft" x="-25%" y="-50%" width="150%" height="200%"><feGaussianBlur stdDeviation="5"/></filter>
  {folder}
  <g id="magnifier" stroke="currentColor" stroke-width="2" stroke-linecap="round" fill="none">
    <circle cx="8" cy="8" r="5.7"/><path d="M12.5 12.5l5 5"/>
  </g>
  <g id="house">{house}</g>
  <clipPath id="window"><rect width="820" height="484" rx="11"/></clipPath>
</defs>""".format(folder=FOLDERS["FOLDER"], house=FOLDERS["GLYPHS"]["user-home"])


def sidebar():
    rows = [
        ("aurora", "user-home"), ("デスクトップ", "user-desktop"),
        ("ダウンロード", "folder-download"), ("書類", "folder-documents"),
        ("ピクチャ", "folder-pictures"), ("ミュージック", "folder-music"),
        ("ビデオ", "folder-videos"), ("ゴミ箱", "user-trash"),
    ]
    items = []
    for i, (name, glyph) in enumerate(rows):
        items.append(f"""
    <g transform="translate(21 {124+34*i})">
      {FOLDERS["outline"](glyph)}
      <text x="31" y="15">{name}</text>
    </g>""")
    return """
  <rect y="82" width="188" height="374" fill="#efeff5"/>
  <path d="M188 82V456" stroke="#d8d8de"/>
  <text x="17" y="108" fill="#81818b" font-size="13" font-weight="bold">場所</text>
  <rect x="9" y="118" width="170" height="32" rx="6" fill="#dcdde6"/>""" + ''.join(items)


def thunar():
    folders = ["ダウンロード", "デスクトップ", "書類",
               "ビデオ", "ピクチャ", "ミュージック"]
    cells = []
    for i, label in enumerate(folders):
        cells.append(f"""
  <g transform="translate({313 + (i % 3)*191} {122 + (i//3)*143})">
    <use xlink:href="#folder" x="-38"/>
    <text text-anchor="middle" y="86">{label}</text>
  </g>""")
    return f"""
<g transform="translate(310 193)" fill="#26262d" font-size="15">
  <rect y="17" width="820" height="484" rx="12" fill="#080325" opacity=".30" filter="url(#shadow)"/>
  <rect y="3" width="820" height="484" rx="11" fill="#140b29" opacity=".20" filter="url(#soft)"/>
  <g clip-path="url(#window)">
    <rect width="820" height="484" fill="#f6f6fa"/>
    <g stroke="#000" stroke-opacity=".14">
      <circle cx="23" cy="18" r="7" fill="#ff5f57"/>
      <circle cx="47" cy="18" r="7" fill="#ffbd2e"/>
      <circle cx="71" cy="18" r="7" fill="#28c840"/>
    </g>
    <text x="410" y="23" text-anchor="middle" font-weight="bold">aurora</text>
    <g fill="none" stroke="#555560" stroke-linecap="round" stroke-linejoin="round" stroke-width="2">
      <path d="M31 50L23 58L31 66"/><path d="M62 50L70 58L62 66" opacity=".42"/>
      <path d="M96 57L104 49L112 57M104 50V67"/>
      <use xlink:href="#house" x="135" y="48"/>
      <rect x="175" y="42" width="548" height="32" rx="7" fill="#fff" stroke="#d8d8de" stroke-width="1"/>
      <use xlink:href="#magnifier" x="741" y="48" color="#555560"/>
      <rect x="781" y="50" width="6" height="6" rx="1"/><rect x="792" y="50" width="6" height="6" rx="1"/>
      <rect x="781" y="61" width="6" height="6" rx="1"/><rect x="792" y="61" width="6" height="6" rx="1"/>
    </g>
    <text x="191" y="63" fill="#494952">/home/aurora/</text>
    <rect x="188" y="82" width="632" height="374" fill="#fff"/>
    {sidebar()}
    {''.join(cells)}
    <path d="M0 82H820M0 456H820" stroke="#d8d8de"/>
    <text x="204" y="475" font-size="13" fill="#66666e">6 個のフォルダー</text>
  </g>
  <rect width="820" height="484" rx="11" stroke="#282338" stroke-opacity=".26" fill="none"/>
</g>"""


def main():
    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink"
     width="1440" height="960" viewBox="0 0 1440 960" xml:lang="ja"
     font-family="Noto Sans CJK JP, Hiragino Sans, Meiryo, sans-serif">
<title>Aurora デスクトップのイメージ</title>
{DEFS}
{embed("coast", 0, 0, .75)}
{menubar()}
{thunar()}
{dock()}
</svg>
"""
    elements = list(ET.fromstring(svg).iter())
    ids = [el.attrib['id'] for el in elements if 'id' in el.attrib]
    if len(ids) != len(set(ids)):
        raise ValueError("Duplicate asset ID")
    for ref in re.findall(r'(?:href="#|url\(#)([\w.-]+)', svg):
        if ref not in ids:
            raise ValueError(f"Unknown asset reference: {ref}")
    (ROOT / "docs" / "preview.svg").write_text(re.sub(r" +\n", "\n", svg), encoding="utf-8")


if __name__ == "__main__":
    main()
