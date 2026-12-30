#!/usr/bin/python3
"""Aurora Dev. Start a selected tool in an interactive project terminal."""
import os
from pathlib import Path
import shutil
import stat
from time import monotonic
import subprocess
import sys
import tempfile
import tkinter as tk
from tkinter import filedialog, font

TOOLS = {
    "pair": ("Codex × 2", "02", "#2658ce"),
    "mix": ("Codex ＋ Claude", "C+", "#394364"),
    "codex": ("Codex", ">_", "#2162b8"),
    "claude": ("Claude Code", "C", "#bd542f"),
    "tmux": ("tmux", "tm", "#197454"),
    "files": ("Codex ファイル", "F", "#286957"),
}
NEEDS_CODEX = {"pair", "mix", "codex", "files"}
WRAPPER = "/usr/local/bin/aurora-dev"
SHELL = "bash"
FONT = "Noto Sans CJK JP"
HEIGHT = 558
DEVICE_URL = "https://auth.openai.com/codex/device"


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
    points = 10 if tool in ('pair', 'mix') else 11
    pixel = points * dpi / 72
    cols = max(22, min(144, int((width - 64) / (.65 * pixel))))
    rows = max(6, min(50, int((height - 240) / (1.35 * pixel))))
    argv = ["/usr/bin/xterm", "-class", "AuroraDevTerminal", "-title", "Aurora Dev " + title,
            "-fa", "DejaVu Sans Mono", "-fs", str(points), "-bg", "#141a30", "-fg", "#eef3ff",
            "-tn", "xterm-256color", "-xrm", "*selectToClipboard: true",
            "-b", "10", "-geometry", f"{cols}x{rows}", "-e", *command]
    return subprocess.Popen(argv, cwd=project, env=project_env(project), stdin=subprocess.DEVNULL)


def device_page():
    """Request the fixed device page. Never transfer a URL, code or clipboard."""
    pipe = os.environ.get("AURORA_CAST")
    if not pipe:
        return False
    try:
        if not stat.S_ISFIFO(os.lstat(pipe).st_mode):
            return False
        fd = os.open(pipe, os.O_WRONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
        try:
            return stat.S_ISFIFO(os.fstat(fd).st_mode) and os.write(fd, b"D") == 1
        finally:
            os.close(fd)
    except (ValueError, OSError):
        return False


class LoginBrowser:
    """A private Firefox instance owned by one login dialog."""
    def __init__(self, url, dpi, window):
        from browser import login_firefox
        self.profile = tempfile.TemporaryDirectory(prefix="aurora-login-", ignore_cleanup_errors=True)
        try:
            self.process = login_firefox(url, Path(self.profile.name), dpi,
                                         window.winfo_screenwidth(), window.winfo_screenheight())
        except OSError:
            self.profile.cleanup()
            raise

    def close(self):
        from codex_login import stop_group
        stop_group(self.process)
        self.profile.cleanup()


class BrowserLogin:
    """Keep the selected action pending until Codex confirms sign-in."""
    def __init__(self, owner):
        self.owner = owner
        self.session = self.browser = self.timer = None
        win = self.window = tk.Toplevel(owner.root)
        win.title("Codex Login")
        win.transient(owner.root)
        win.protocol("WM_DELETE_WINDOW", self.cancel)
        win.bind("<Escape>", self.cancel)
        win.bind("<F2>", self.use_device)
        win.bind("<Destroy>", self.destroyed)
        win.configure(bg="#f1f4fa")
        self.width, self.height = win.winfo_screenwidth(), win.winfo_screenheight()
        scale = min(owner.scale, self.width/360, self.height/320)
        def px(n):
            return round(n * scale)

        w, h = min(self.width - 20, px(450)), px(226)
        win.geometry(f"{w}x{h}")
        tk.Label(win, text="Firefox で Codex にログイン", bg="#f1f4fa", fg="#182440",
                 font=(FONT, -px(16), "bold")).place(relx=.5, rely=.14, anchor="center")
        self.info = tk.Label(win, bg="#f1f4fa", fg="#344967", justify="center",
                             wraplength=w-px(28), font=(FONT, -px(12)))
        self.info.place(relx=.5, rely=.36, anchor="center")
        def button(text, command, color, x, y, width):
            b = tk.Button(win, text=text, command=command, bd=0, relief="flat",
                          font=(FONT, -px(13), "bold"), bg=color, fg="#17468a",
                          activebackground="#c3d6f9", activeforeground="#133561")
            b.place(relx=x, rely=y, anchor="center", relwidth=width, relheight=.19)
            return b
        button("デバイスコードでログイン", self.use_device, "#dce9ff", .5, .61, .9)
        button("中止", self.cancel, "white", .265, .845, .43)
        self.retry = button("やり直す", self.start, "white", .735, .845, .43)
        self.start()

    def start(self):
        from codex_login import Login
        self.stop()
        self.info.configure(text="Aurora 内の Firefox を開いています。")
        try:
            self.session = Login(project_env(Path.home()))
        except OSError:
            self.info.configure(text="Codex を起動できません。導入状況を確認してください。")
            return
        self.timer = self.window.after(150, self.poll)

    def poll(self):
        self.timer = None
        result = self.session.poll()
        if result is True:
            self.stop()
            self.window.destroy()
            self.owner.root.lift()
            self.owner.finish_login()
            return
        if result is False:
            self.stop()
            self.info.configure(text="認証が完了しませんでした。\nやり直すか、デバイスコードを選んでください。")
            return
        if self.session.url and not self.browser:
            try:
                self.browser = LoginBrowser(self.session.url, self.owner.dpi, self.window)
                self.info.configure(text="Firefox で ChatGPT にログインしてください。\n完了すると自動でこの画面に戻ります。")
            except OSError:
                self.stop()
                self.info.configure(text="Firefox を開けません。デバイスコードも使えます。")
                return
        if self.browser and self.browser.process.poll() is not None:
            # Account discovery can finish after the user closed the success tab.
            self.info.configure(text="Firefox が閉じました。認証待ちです。\n必要なら「やり直す」を押してください。")
        self.timer = self.window.after(300, self.poll)

    def stop(self):
        if self.timer is not None:
            self.window.after_cancel(self.timer)
            self.timer = None
        if self.session is not None:
            self.session.close()
            self.session = None
        if self.browser is not None:
            self.browser.close()
            self.browser = None

    def destroyed(self, event):
        if event.widget == self.window:
            self.stop()

    def use_device(self, _=None):
        self.stop()
        self.window.destroy()
        try:
            # The wrapper checks saved login state before starting device auth.
            self.owner.login = DeviceLogin(self.owner)
        except OSError:
            self.owner.finish_login(cancelled=True)
            self.owner.message = "Termux で aurora dev login を実行してください。"
            self.owner.draw()

    def cancel(self, _=None):
        self.stop()
        self.window.destroy()
        self.owner.finish_login(cancelled=True)


class DeviceLogin:
    """Keep the real CLI and the tap target together. No terminal scraping."""
    def __init__(self, owner):
        self.owner = owner
        self.process = None
        self.browser = None
        self.last_request = -10
        window = self.window = tk.Toplevel(owner.root)
        window.title("Codex Login")
        window.transient(owner.root)
        window.protocol("WM_DELETE_WINDOW", self.cancel)
        window.bind("<Escape>", self.cancel)
        window.bind("<Destroy>", self.destroyed)
        sw, sh = window.winfo_screenwidth(), window.winfo_screenheight()
        scale = min(owner.scale, max(.8, (sw - 20) / 360))
        def px(n):
            return round(n * scale)

        w, h = min(sw - 18, px(610)), min(max(210, sh - px(150)), px(480))
        window.geometry(f"{w}x{h}")
        window.configure(bg="#f1f4fa")
        window.columnconfigure(0, weight=1)
        window.rowconfigure(1, weight=1)
        self.info = tk.Label(window, text="コードが出たら認証ページを開いてください。\nコードを他の人に見せないでください。",
                             font=(FONT, -px(13)), wraplength=w-px(18), bg="#f1f4fa", fg="#1b304d",
                             height=2)
        self.info.grid(row=0, column=0, pady=px(6))
        holder = tk.Frame(window, bg="#141a30", bd=0)
        holder.grid(row=1, column=0, sticky="nsew", padx=px(8))
        buttons = tk.Frame(window, bg="#f1f4fa")
        buttons.grid(row=2, column=0, sticky="ew", padx=px(8), pady=(px(6), 0))
        for col, (title, action) in enumerate((("Firefox で開く", self.open_firefox),
                                               ("スマホで開く", self.open_page))):
            buttons.columnconfigure(col, weight=1, uniform="actions")
            button = tk.Button(buttons, text=title, relief="flat", bd=0, padx=0, pady=px(8),
                               font=(FONT, -px(14), "bold"), command=action,
                               bg="#2159c9" if col == 0 else "#dce9ff",
                               fg="white" if col == 0 else "#17468a",
                               activebackground="#16449d", activeforeground="white")
            button.grid(row=0, column=col, sticky="ew", padx=px(2))
        link = tk.Button(window, text=DEVICE_URL + "   コピー", cursor="hand2", command=self.copy_url,
                         relief="flat", bd=0, padx=0, pady=px(6), font=(FONT, -px(12)),
                         fg="#174dba", bg="#f1f4fa", activebackground="#dce9ff")
        link.grid(row=3, column=0, sticky="ew", padx=px(8))
        window.update_idletasks()
        # The code stays in xterm's own PTY. Fit the text to the Fold cover.
        points = max(6, min(10, round((w - 30) * 72 / (56 * .64 * owner.dpi))))
        cell = points * owner.dpi / 72
        cols = max(25, int((holder.winfo_width() - 16) / (.66 * cell)))
        rows = max(6, int((holder.winfo_height() - 14) / (1.4 * cell)))
        try:
            self.process = subprocess.Popen([
                "/usr/bin/xterm", "-into", str(holder.winfo_id()), "-title", "Codex Device",
                "-fa", "DejaVu Sans Mono", "-fs", str(points), "-tn", "xterm-256color",
                "-bg", "#141a30", "-fg", "#eef3ff", "-geometry", f"{cols}x{rows}",
                "-b", "5", "-e", WRAPPER, "login"], cwd=Path.home(),
                env=project_env(Path.home()), stdin=subprocess.DEVNULL)
        except OSError:
            window.destroy()
            raise
        window.after(350, self.poll)

    def open_firefox(self):
        if self.browser:
            self.info.configure(text="Firefox の認証用ウインドウを確認してください。")
            return
        try:
            self.browser = LoginBrowser(DEVICE_URL, self.owner.dpi, self.window)
        except OSError:
            self.info.configure(text="Firefox を起動できません。\nスマホのブラウザで下の URL を開いてください。")
            return
        self.info.configure(text="Aurora 内の Firefox を起動しています。\n認証ページにこのコードを入力してください。")

    def copy_url(self):
        try:
            self.window.clipboard_clear()
            self.window.clipboard_append(DEVICE_URL)
        except tk.TclError:
            self.info.configure(text="コピーできません。ブラウザに下の URL を入力してください。")
            return
        self.info.configure(text="認証ページの URL をコピーしました。\nブラウザのアドレス欄に貼り付けてください。")

    def open_page(self):
        now = monotonic()
        if now - self.last_request < 2:
            return
        self.last_request = now
        if device_page():
            # Writing D to the FIFO cannot tell us if Android displayed a tab.
            self.info.configure(text="スマホに起動を依頼しました。\n開かなければ「Firefox で開く」か「コピー」を。")
        else:
            self.info.configure(text="スマホで開けません。\n「Firefox で開く」か「コピー」をお試しください。")

    def destroyed(self, event):
        if event.widget == self.window and self.browser:
            self.browser.close()
            self.browser = None

    def cancel(self, _=None):
        if self.process and self.process.poll() is None:
            self.process.terminate()
            self.owner.processes.append(self.process)
        self.window.destroy()
        self.owner.finish_login(cancelled=True)

    def poll(self):
        if self.process.poll() is None:
            if self.browser and self.browser.process.poll() is not None:
                self.browser.close()
                self.browser = None
                self.info.configure(text="Firefox が閉じました。認証待ちです。\n再度開くか、スマホで下の URL を開いてください。")
            self.window.after(350, self.poll)
        else:
            self.window.destroy()
            # The xterm exit status alone doesn't establish a successful login.
            self.owner.finish_login()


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
        self.auth_status = None
        self.status_process = None
        self.recheck = False
        self.login = None
        self.pending = None
        self.waiting = None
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
        self.available = {name: bool(shutil.which(name, path=path))
                          for name in ("codex", "claude", "tmux")}
        self.available["files"] = self.available["codex"]
        self.available["pair"] = self.available["codex"] and self.available["tmux"]
        self.available["mix"] = self.available["pair"] and self.available["claude"]
        if not self.available["codex"]:
            self.auth_status = 127
        elif self.status_process is None:
            self.auth_status = None
            try:
                self.status_process = subprocess.Popen([WRAPPER, "status"], cwd=Path.home(),
                    env=project_env(Path.home()), stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                self.root.after(200, self.check_status)
            except OSError:
                self.auth_status = 2
        self.draw()

    def check_status(self):
        result = self.status_process.poll()
        if result is None:
            self.root.after(300, self.check_status)
            return
        self.status_process = None
        if self.recheck:
            self.recheck = False
            self.refresh()
            return
        self.auth_status = result
        if self.waiting is not None:
            key, self.waiting = self.waiting, None
            self.activate(key)
            return
        if self.message == "ログイン状態を確認します。":
            self.message = "Codex にログインしました。" if result == 0 else "認証を確認できません。「ログイン」から再試行してください。"
        if not self.login and self.pending:
            key, self.pending = self.pending, None
            if result == 0:
                self.activate(key)
                return
            self.message = "認証を確認できません。「ログイン」から再試行してください。"
        self.draw()

    def finish_login(self, cancelled=False):
        self.login = None
        self.recheck = self.status_process is not None
        if cancelled:
            self.pending = None
            self.message = "ログインを中止しました。"
        else:
            self.message = "ログイン状態を確認します。"
        self.refresh()

    def activate(self, key):
        if self.login:
            self.login.window.lift()
            return
        self.message = ""
        self.waiting = None
        if key == "project":
            self.pending = None
            choice = filedialog.askdirectory(parent=self.root, initialdir=self.project,
                                             title="プロジェクトを選択", mustexist=True)
            if choice:
                self.project = Path(choice)
        elif key == "refresh":
            self.refresh()
            return
        elif ((key in TOOLS and not self.available[key]) or
              (key == "login" and not self.available["codex"])):
            if key in ("tmux", "pair", "mix") and not self.available["tmux"]:
                self.message = "tmux が必要です。Termux で bash install.sh を実行してください。"
            else:
                tool = "claude" if key == "claude" or (key == "mix" and self.available["codex"]) else "codex"
                self.message = f"ログアウト後に Termux で aurora dev install {tool} を実行してください。"
        elif key == "login" or (key in NEEDS_CODEX and self.auth_status != 0):
            if self.auth_status == 0:
                self.message = "Codex にログイン済みです。下から起動方法を選んでください。"
            elif self.status_process is not None:
                self.waiting = key
                self.message = "ログイン状態を確認中です。"
            elif self.auth_status != 1:
                self.message = "Codex の状態を確認できません。「再確認」を押してください。"
            else:
                try:
                    self.pending = None if key == "login" else key
                    self.login = BrowserLogin(self)
                except OSError:
                    self.pending = None
                    self.message = "Termux で aurora dev login を実行してください。"
        elif key in TOOLS or key == SHELL:
            try:
                self.processes.append(launch(key, self.project, self.root.winfo_screenwidth(),
                                             self.root.winfo_screenheight(), self.dpi))
                if key in ("pair", "mix"):
                    self.message = "下のタブで切り替えて、それぞれに依頼してください。"
                elif key == "tmux":
                    self.message = "前回のセッションがあれば、その作業を再開します。"
                elif key == "files":
                    self.message = "シェルなしで開きます。/exit の後に差分を確認します。"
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
        status = {0: "ログイン済み", 1: "未ログイン", 127: "未導入", None: "確認中"}.get(self.auth_status, "確認が必要")
        card("login", 16, 124, width-16, 173, "#e1f3ec" if self.auth_status == 0 else "#e1ebff")
        # One text item keeps the status clear of the name at high X11 DPI.
        label(30, 148, "Codex   " + status, 13 if width >= 370 else 12,
              "#156249" if self.auth_status == 0 else "#213557", True)
        if self.auth_status not in (0, 127):
            label(width-30, 148, "ログイン  ›", 14, "#174fba", True, "e")
        label(20, 194, "並行して作業", 13, "#445475", True)
        for n, (tool, subtitle) in enumerate((("pair", "実装 ＋ 読み取り専用のレビュー"),
                                              ("mix", "2 つの AI に個別に依頼"))):
            y = 210 + n*66
            enabled = self.available[tool]
            card(tool, 16, y, width-16, y+59, "#2056c1" if enabled else "#ffffff")
            label(31, y+18, TOOLS[tool][0], 16, "white" if enabled else "#213557", True)
            label(31, y+41, subtitle, 11, "#e1ecff" if enabled else "#546583")
            label(width-30, y+29, "開く  ›" if enabled else "未導入", 13,
                  "white" if enabled else "#775020", True, "e")
        label(20, 354, "単独で開く", 13, "#445475", True)
        half = width/2
        for n, tool in enumerate(("codex", "claude", "tmux", "files")):
            y = 370 + n//2*48
            left, right = (16, half-4) if n%2 == 0 else (half+4, width-16)
            card(tool, left, y, right, y+41)
            title, icon, color = TOOLS[tool]
            if width >= 372:
                card(None, left+9, y+7, left+36, y+34, color)
                label(left+22, y+20, icon, 12, "white", True, "center")
            label(left+(44 if width >= 372 else 12), y+20, title, 13,
                  "#1a3155" if self.available[tool] else "#65758e", True)
        card(SHELL, 16, 466, width-16, 506, "#e1eaff")
        label(width/2, 486, "ここで Bash を開く", 14, "#184aa7", True, "center")
        hint = "並行作業では端末の下のタブで AI を切り替えます。"
        label(width/2, 531, self.message or hint, 12, "#244578", False,
              "center", width=w-px(48), justify="center")


if __name__ == "__main__":
    if sys.argv[1:]:
        sys.exit(run_tool(sys.argv[2]) if len(sys.argv) == 3 and sys.argv[1] == "--run" else 2)
    window = tk.Tk(className="AuroraDev")
    Launcher(window)
    window.mainloop()
