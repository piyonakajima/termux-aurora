"""Shared constants and layout calculations. These work without X11."""
from dataclasses import dataclass
from pathlib import Path

BASE = Path(__file__).resolve().parent
HOME = Path.home()
CONFIG = HOME / ".config" / "aurora"
FOLDERS = ("デスクトップ", "ダウンロード", "書類", "ピクチャ", "ミュージック", "ビデオ")
WALLS = ("海岸", "夜の海岸")


@dataclass(frozen=True)
class App:
    icon: str
    name: str
    command: tuple[str, ...] = ()
    classes: tuple[str, ...] = ()
    keywords: str = ""


APPS = (
    App("files", "ファイル", ("thunar",), ("thunar",), "finder フォルダ"),
    App("search", "アプリを検索", keywords="spotlight launchpad"),
    App("browser", "Firefox", ("firefox-esr",), ("firefox", "firefox-esr", "aurora-compat"), "ブラウザ web"),
    App("youtube", "YouTube", classes=("aurora-youtube",), keywords="動画 再生 ユーチューブ youtube"),
    App("piyoband", "Piyo Band Player", ("/opt/aurora/piyo-band-player",), ("piyobandplayer",),
        "midi mid vst3 ミディ 音楽 プレイヤー ピヨバンド オフライン"),
    App("photos", "写真", ("ristretto",), ("ristretto",), "写真 ビューア"),
    App("calendar", "カレンダー", keywords="calendar 日付"),
    App("notes", "メモ", ("mousepad",), ("mousepad",), "editor テキストエディタ"),
    App("terminal", "ターミナル", ("xfce4-terminal",), ("xfce4-terminal",), "端末 bash"),
    App("settings", "設定", ("xfce4-settings-manager",), ("xfce4-settings-manager",), "settings"),
    App("trash", "ゴミ箱", ("thunar", "trash:///"), keywords="trash ごみ箱"),
)
DEV = App("dev", "AI 開発", ("python3", "/opt/aurora/agents.py"), ("auroradev",),
          "aurora dev claude code codex tmux cmux エージェント")
CAST = App("cast", "テレビに映す", ("python3", "/opt/aurora/cast.py"), ("auroracast",),
           "aurora cast tv smart view google home chromecast miracast キャスト ミラーリング 画面共有")
CLUSTER = App("cluster", "クラスタ管理", ("python3", "/opt/aurora/cluster.py"), ("auroracluster",),
              "aurora cluster gpu クラスター ノード")
QWEN = App("qwen", "ローカルAI（Qwen）", ("python3", "/opt/aurora/qwen.py"), ("auroraqwen",),
           "aurora llm qwen チャット ローカルLLM オフライン")
DRAW = App("draw", "Aurora Draw（画像生成）", ("python3", "/opt/aurora/draw.py"), ("auroradraw",),
           "aurora draw hassaku lcm stable diffusion イラスト 画像生成 オフライン")
WORLD = App("world", "AI ワールド（ダンジョン・住人）", ("python3", "/opt/aurora/world.py"),
            ("auroraworld",), "aurora world AI ダンジョン デスクトップ住人 オフライン ミカ")
SEARCH_APPS = (*APPS, DEV, CAST, CLUSTER, QWEN, DRAW, WORLD)
BY_ICON = {a.icon: a for a in SEARCH_APPS}


def dock_metrics(width, height, dpi, compact):
    """Fit every launch target, even after a Fold changes orientation."""
    size = round(64 * dpi / 110)
    size = min(size, max(20, height // 7), 94)
    # The panel adds 32px of padding and divider. Keep 5px of clearance
    # on each side and shrink gaps before reducing narrow-screen icons.
    available = (width - 42) // len(APPS)
    gap = min(10 if width >= 640 else 4, max(1, available - 25))
    size = max(16, min(size, available - gap))
    if compact:
        size = min(size, max(24, round(size * .75)))
    cell = size + gap
    return size, cell, len(APPS) * cell + 32, size + 20


def app_for(class_name):
    key = (class_name or "").lower()
    return next((a for a in SEARCH_APPS if key in a.classes), None)


def results(entries, term):
    words = term.casefold().split()
    found = [e for e in entries if all(w in e[1] for w in words)]
    if words:
        found.sort(key=lambda e: not e[0].casefold().startswith(words[0]))
    return found


def wallpaper(night):
    svg = (BASE / "coast.svg").read_text()
    if night:
        colors = {
            "#414cba": "#09123b", "#aa89f2": "#35306f", "#ffb6b8": "#633f9f",
            "#ffcc8b": "#ad5ba5", "#fff6c7": "#ffc8ac", "#fff891": "#ffa46b",
            "#ffae87": "#f373a5", "#ff5369": "#282c75", "#ff7e67": "#af469d",
            "#ffd773": "#ff94ad", "#ec145c": "#241858", "#ff335c": "#6b36a2",
            "#ffa165": "#ff4d82", "#972378": "#110f42", "#d82e8b": "#4634a4",
            "#ff6184": "#7744fc", "#d2faff": "#95f3ff", "#60d2ff": "#27c8da",
            "#4680fb": "#1f62c6", "#60ceff": "#1793bb", "#317af9": "#1964b8",
            "#3034bb": "#162274", "#1286f8": "#085494", "#3349e6": "#0f318b",
            "#151365": "#060e3a", "#1c105c": "#08092a", "#0c1587": "#081344",
            "#1c34b2": "#0b1c6a",
        }
        for before, after in colors.items():
            svg = svg.replace(before, after)
    return svg.encode()
