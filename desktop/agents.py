#!/usr/bin/python3
"""Aurora Dev. Start a selected tool in an interactive project terminal."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tkinter as tk
from tkinter import filedialog, font

TOOLS = {
    "claude": ("Claude Code", "C", "#bd542f"),
    "codex": ("Codex", ">_", "#2162b8"),
    "tmux": ("tmux", "tm", "#197454"),
    "cmux": ("cmux", "cm", "#6550ad"),
    "files": ("Codex ファイル", "F", "#286957"),
}
WRAPPER = "/usr/local/bin/aurora-dev"
SHELL = "bash"
FONT = "Noto Sans CJK JP"
HEIGHT = 480


def project_env(project):
    # A project can have spaces, shell characters or executable files named
    # after the tools. Never search the working directory for commands.
    env = os.environ.copy()
    env.pop("AURORA_ANDROID", None)
    env.pop("AURORA_CAST", None)
    env.pop("AURORA_READY_DIR", None)
    env.setdefault("BROWSER", "/usr/bin/firefox-esr")
    paths = [str(Path.home() / ".local/bin"), "/usr/local/bin", "/usr/bin", "/bin"]
    paths += [p for p in env.get("PATH", "").split(os.pathsep) if os.path.isabs(p)]
    env.update(PATH=os.pathsep.join(dict.fromkeys(paths)), PWD=str(project))
    return env


def run_tool(tool):
    """Run on the terminal's own PTY. Leave diagnostics visible on failure."""
    if tool not in TOOLS:
        return 2
    try:
        status = subprocess.run([WRAPPER, tool]).returncode
    except OSError as exc:
        print(exc, file=sys.stderr)
        status = 127
    except KeyboardInterrupt:
        return 130
    if status:
        print(f"{TOOLS[tool][0]} の終了コード {status}", file=sys.stderr)
        if sys.stdin.isatty():
            try:
                input("Enter で閉じます。")
            except (EOFError, KeyboardInterrupt):
                pass
    return status if status >= 0 else 128 - status


def launch(tool, project, width, height, dpi):
    if tool == SHELL:
        title, command = "Bash", ["/bin/bash", "-i"]
    else:
        title = TOOLS[tool][0]
        command = [sys.executable, "-I", str(Path(__file__).resolve()), "--run", tool]
    # xterm uses points for its font and character cells for its geometry.
    points = 11
    pixel = points * dpi / 72
    cols = max(22, min(96, int((width - 64) / (.65 * pixel))))
    rows = max(6, min(30, int((height - 240) / (1.35 * pixel))))
    argv = ["/usr/bin/xterm", "-class", "AuroraDevTerminal", "-title", "Aurora Dev " + title,
            "-fa", "DejaVu Sans Mono", "-fs", str(points), "-bg", "#141a30", "-fg", "#eef3ff",
            "-tn", "xterm-256color", "-xrm", "*selectToClipboard: true",
            "-b", "10", "-geometry", f"{cols}x{rows}", "-e", *command]
    return subprocess.Popen(argv, cwd=project, env=project_env(project), stdin=subprocess.DEVNULL)


class Launcher:
    def __init__(self, root):
        from layout import profile

        self.root = root
        self.dpi = int(os.environ.get("AURORA_DPI", "110"))
        sw, sh = root.winfo_screenwidth(), root.winfo_screenheight()
        self.scale = profile(sw, sh, self.dpi).scale
        w = min(round(460 * self.scale), sw - 24)
        h = min(round(HEIGHT * self.scale), max(160, sh - round(175 * self.scale)))
        root.title("Aurora Dev")
        root.geometry(f"{w}x{h}")
        self.project = Path.home() / "Projects"
        self.message = ""
        try:
            self.project.mkdir(mode=0o700, exist_ok=True)
        except OSError:
            self.project = Path.home()
            self.message = "Projects を作れないためホームを選びました。"
        self.processes = []
        self.targets = {}
        self.focus = "project"
        self.pressed = None
        self.canvas = c = tk.Canvas(root, bg="#f1f4fa", bd=0, highlightthickness=0)
        c.pack(fill="both", expand=True)
        c.focus_set()
        c.bind("<Configure>", self.draw)
        c.bind("<Button-1>", self.press)
        c.bind("<B1-Motion>", self.drag)
        c.bind("<ButtonRelease-1>", self.release)
        for button, amount in ((4, -1), (5, 1)):
            c.bind(f"<Button-{button}>", lambda _, n=amount: c.yview_scroll(n, "units"))
        root.bind("<Escape>", lambda _: root.destroy())
        root.bind("<Control-Return>", lambda _: self.activate(SHELL))
        root.bind("<Return>", lambda _: self.activate(self.focus))
        for key, step in (("Tab", 1), ("Down", 1), ("Up", -1), ("ISO_Left_Tab", -1)):
            root.bind(f"<{key}>", lambda _, n=step: self.move(n))
        self.refresh()
        root.after(1000, self.reap)

    def reap(self):
        running = []
        for p in self.processes:
            status = p.poll()
            if status is None:
                running.append(p)
            elif status and self.message == "":
                self.message = f"端末が終了しました。終了コード {status}"
                self.draw()
        self.processes = running
        self.root.after(1000, self.reap)

    def refresh(self):
        path = project_env(self.project)["PATH"]
        self.available = {tool: bool(shutil.which("codex" if tool == "files" else tool, path=path)) for tool in TOOLS}
        self.draw()

    def activate(self, key):
        self.message = ""
        if key == "project":
            choice = filedialog.askdirectory(parent=self.root, initialdir=self.project,
                                             title="プロジェクトを選択", mustexist=True)
            if choice:
                self.project = Path(choice)
        elif key == "refresh":
            self.refresh()
            return
        elif key in TOOLS and not self.available[key]:
            self.message = "Termux で aurora dev install を実行してください。"
        else:
            try:
                self.processes.append(launch(key, self.project, self.root.winfo_screenwidth(),
                                             self.root.winfo_screenheight(), self.dpi))
                if key == "tmux":
                    self.message = "前回のセッションがあれば、その作業を再開します。"
                elif key == "files":
                    self.message = "シェルなしで開きます。/exit の後に差分を確認します。"
                elif key != SHELL:
                    self.message = "初回のログインは開いた端末で進めてください。"
            except OSError as exc:
                self.message = f"端末を開けません。{exc.strerror}"
        self.draw()

    def hit(self, event):
        y = self.canvas.canvasy(event.y)
        return next((k for k, (x1, y1, x2, y2) in self.targets.items()
                     if x1 <= event.x < x2 and y1 <= y < y2), None)

    def press(self, event):
        self.pressed = self.hit(event)
        self.canvas.scan_mark(0, event.y)
        self.anchor = event.y

    def drag(self, event):
        if abs(event.y - self.anchor) > 8 * self.scale:
            self.pressed = None
            self.canvas.scan_dragto(0, event.y, gain=1)

    def release(self, event):
        key, self.pressed = self.pressed, None
        if key and key == self.hit(event):
            self.focus = key
            self.activate(key)

    def move(self, step):
        keys = list(self.targets)
        if self.focus in keys:
            self.focus = keys[(keys.index(self.focus) + step) % len(keys)]
            self.draw()
            y = self.targets[self.focus][1]
            self.canvas.yview_moveto((y - self.canvas.winfo_height() // 2) / self.content)
        return "break"

    def draw(self, _=None):
        c = self.canvas
        w, h = c.winfo_width(), c.winfo_height()
        if min(w, h) < 2:
            return
        scale = min(self.scale, w / 332, max(.94, h / HEIGHT))
        def px(n):
            return round(n * scale)
        self.content = px(HEIGHT)
        c.configure(scrollregion=(0, 0, w, self.content))
        c.delete("all")
        self.targets.clear()
        self.pressed = None

        def label(x, y, text, size=14, color="#192741", bold=False, anchor="w", **kwargs):
            c.create_text(px(x), px(y), text=text, fill=color, anchor=anchor,
                          font=(FONT, -px(size), "bold" if bold else "normal"), **kwargs)

        def card(key, x, y, right, bottom, color="#ffffff"):
            x, y, right, bottom = bounds = tuple(map(px, (x, y, right, bottom)))
            if key:
                self.targets[key] = bounds
            edge = "#427cf0" if key == self.focus else color
            r = px(12)
            c.create_polygon(x + r, y, right - r, y, right, y, right, y + r, right, bottom - r,
                             right, bottom, right - r, bottom, x + r, bottom, x, bottom,
                             x, bottom - r, x, y + r, x, y, smooth=True, fill=color,
                             outline=edge, width=px(2))

        width = w / scale
        label(20, 27, "Aurora Dev", 21, bold=True)
        card("refresh", width-98, 10, width-16, 45, "#dfe9ff")
        label(width-57, 27, "再確認", 13, "#154fbb", True, "center")
        card("project", 16, 58, width-16, 116)
        label(30, 74, "作業フォルダ", 11, "#586884")
        path = str(self.project).replace("\n", " ").replace("\r", " ")
        face = font.Font(family=FONT, size=-px(14))
        if face.measure(path) > px(width-136):
            path = "…" + path[-80:]
            while len(path) > 1 and face.measure(path) > px(width-136):
                path = "…" + path[2:]
        label(30, 96, path)
        label(width-31, 87, "変更  ›", 14, "#154fbb", True, "e")
        for i, (tool, (title, icon, color)) in enumerate(TOOLS.items()):
            y = 126 + 52*i
            card(tool, 16, y, width-16, y+46)
            card(None, 27, y+6, 62, y+41, color)
            label(44, y+23, icon, 15, "white", True, "center")
            label(75, y+23, title, 16, bold=True)
            present = self.available[tool]
            action = "接続  ›" if tool == "tmux" else "起動  ›"
            label(width-32, y+23, action if present else "未導入", 13,
                  "#165ac1" if present else "#795022", True, "e")
        card(SHELL, 16, 386, width-16, 431, "#225dd3")
        label(width/2, 408, "ここで Bash を開く", 15, "white", True, "center")
        hint = ("初回のログインは各端末で進めます。" if all(self.available.values())
                else "未導入のツールは Termux で aurora dev install")
        label(width/2, 455, self.message or hint, 12, "#445475", False,
              "center", width=w-px(36), justify="center")


if __name__ == "__main__":
    if sys.argv[1:]:
        sys.exit(run_tool(sys.argv[2]) if len(sys.argv) == 3 and sys.argv[1] == "--run" else 2)
    window = tk.Tk(className="AuroraDev")
    Launcher(window)
    window.mainloop()
