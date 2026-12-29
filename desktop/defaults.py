"""Seed a new profile before starting xfconfd. Preserve subsequent user changes."""
import os
import xml.etree.ElementTree as ET
from model import FOLDERS, HOME


def seed(file, data):
    if not file.exists():
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(data, encoding="utf-8")


def channel(directory, channel_name, values):
    root = ET.Element("channel", name=channel_name, version="1.0")
    groups = {"": root}
    for key, value in values.items():
        path = ""
        parent = root
        parts = key.split("/")
        for part in parts[:-1]:
            path += "/" + part
            if path not in groups:
                groups[path] = ET.SubElement(parent, "property", name=part, type="empty")
            parent = groups[path]
        kind = {str: "string", bool: "bool", int: "int"}[type(value)]
        val = str(value).lower() if kind == "bool" else str(value)
        ET.SubElement(parent, "property", name=parts[-1], type=kind, value=val)
    ET.indent(root)
    seed(directory / (channel_name + ".xml"), ET.tostring(root, encoding="unicode") + "\n")


def setup(home):
    cfg = home / ".config"
    links = home / ".links2"
    if not links.exists() and not links.is_symlink():
        links.mkdir(mode=0o700)
    base = cfg / "xfce4/xfconf/xfce-perchannel-xml"
    channel(base, "xfwm4", {
        "general/theme": "Aurora", "general/button_layout": "CHM|",
        "general/title_font": "Noto Sans Bold 10", "general/title_alignment": "center",
        "general/borderless_maximize": True, "general/titleless_maximize": False,
        "general/show_frame_shadow": True, "general/show_dock_shadow": False,
        "general/show_popup_shadow": True, "general/workspace_count": 1,
        "general/placement_mode": "center", "general/placement_ratio": 100,
    })
    channel(base, "xsettings", {
        "Net/ThemeName": "Aurora", "Net/IconThemeName": "Aurora",
        "Gtk/DecorationLayout": "close,minimize,maximize:", "Gtk/FontName": "Noto Sans 10",
        "Gtk/MonospaceFontName": "DejaVu Sans Mono 10", "Gtk/CursorThemeName": "Adwaita",
        "Xft/DPI": int(os.environ.get("AURORA_DPI", "110")),
        "Xft/Antialias": 1, "Xft/Hinting": 1, "Xft/HintStyle": "hintslight",
    })
    channel(base, "xfce4-keyboard-shortcuts", {
        "commands/custom/override": True,
        "commands/custom/<Super>space": "python3 /opt/aurora/shell.py",
        "commands/custom/<Primary><Alt>space": "python3 /opt/aurora/shell.py",
        "commands/custom/<Primary><Alt>t": "xfce4-terminal",
        "commands/custom/<Super>e": "thunar",
        "commands/custom/<Alt>F2": "xfce4-appfinder --collapsed",
    })
    channel(base, "thunar", {
        "last-view": "ThunarIconView", "last-icon-view-zoom-level": "THUNAR_ZOOM_LEVEL_150_PERCENT",
        "last-menubar-visible": False, "last-window-width": 820, "last-window-height": 470,
        "last-separator-position": 188, "last-statusbar-visible": True,
        "misc-window-title-style": "THUNAR_WINDOW_TITLE_STYLE_FOLDER_NAME_WITHOUT_THUNAR_SUFFIX",
        "misc-small-toolbar-icons": True, "misc-folders-first": True, "misc-single-click": False,
    })
    channel(base, "xfce4-terminal", {
        "font-name": "DejaVu Sans Mono 11", "misc-menubar-default": False,
        "misc-toolbar-default": False, "misc-default-geometry": "78x21",
        "color-use-theme": False, "color-foreground": "#ecefff", "color-background": "#191b2e",
        "color-cursor": "#8bcbff", "scrolling-bar": "TERMINAL_SCROLLBAR_NONE",
    })
    if not (cfg / "user-dirs.dirs").exists():
        keys = ("DESKTOP", "DOWNLOAD", "DOCUMENTS", "PICTURES", "MUSIC", "VIDEOS")
        lines = []
        for key, name in zip(keys, FOLDERS):
            (home / name).mkdir(exist_ok=True)
            lines.append(f'XDG_{key}_DIR="$HOME/{name}"')
        seed(cfg / "user-dirs.dirs", "\n".join(lines) + "\n")
        seed(cfg / "gtk-3.0/bookmarks", "".join(
            (home / name).as_uri() + " " + name + "\n" for name in FOLDERS[1:]))
    seed(cfg / "xfce4/helpers.rc", "TerminalEmulator=xfce4-terminal\nFileManager=Thunar\nWebBrowser=firefox\n")


if __name__ == "__main__":
    setup(HOME)
