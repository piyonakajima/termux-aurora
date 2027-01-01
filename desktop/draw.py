"""Aurora Draw. Only the Termux host runs the diffusion model."""
import os
from math import ceil, isclose
from pathlib import Path
import re
from time import monotonic
import tkinter as tk
from tkinter import TclError

from draw_client import DrawClient
from layout import profile

FONT = "Noto Sans CJK JP"
BG, INK, MUTED = "#f1f4fb", "#182745", "#506587"
BLUE, NAVY, TEAL, RED = "#2859ce", "#152c59", "#076a68", "#ad2e3a"
COMMAND = "aurora draw setup"
GPU_COMMAND = COMMAND + " --gpu"
FAST_COMMAND = COMMAND + " --fast"
RENDER = {"cpu": {512: "ask", 256: "low", "fast": "fast"},
          "gpu": {512: "gpu", 256: "glow", "fast": "fgpu"},
          "compare": {512: "bench", 256: "mini", "fast": "fbench"}}
JOBS = {command for sizes in RENDER.values() for command in sizes.values()}
EXAMPLE = "A quiet mountain lake at sunrise, pine trees, warm light, anime landscape"
LIMIT = 1200
# Let the host stop the renderer and report its own timeout first.
TIMEOUT = {job: (32 if job in RENDER["compare"].values() else 16) * 60 for job in JOBS}
TIMEOUT.update(status=30, cancel=45)
DISCONNECTED = "Termux に接続できません。Aurora を起動し直してください。"


def number(value):
    return type(value) in (int, float) and 0 <= value < 10**9


def clock(seconds):
    minutes, seconds = divmod(int(seconds), 60)
    return f"{minutes:02d}:{seconds:02d}"


def gpu_name(event):
    if event.get("profile") == "decode":
        return "CPU描画＋GPU復元"
    return "GPU＋CPU" if event.get("profile") == "mixed" else "GPU"


def comparison(event):
    """Only show an acceleration claim if both measured times back it up."""
    cpu, gpu, ratio = (event.get(k) for k in ("cpu_seconds", "gpu_seconds", "speedup"))
    if not (all(number(n) and n > 0 for n in (cpu, gpu, ratio))
            and isclose(cpu / gpu, ratio, abs_tol=.005)):
        return None
    device = gpu_name(event)
    label = ("ほぼ同速" if round(ratio, 2) == 1 else
             f"CPU 単体との比較　{ratio:.2f} 倍速" if event.get("profile") == "decode" else
             f"{device} は CPU の {ratio:.2f} 倍速" if ratio > 1 else
             f"CPU が速い　{device} は {ratio:.2f} 倍速")
    return label, f"CPU  {cpu:.1f} 秒　　 {device}  {gpu:.1f} 秒"


def save_copy(filename, png):
    """Store a second copy inside the desktop. Never clobber an existing file."""
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,120}\.png", filename):
        raise ValueError("filename")
    directory = Path.home()
    for folder in ("Pictures", "Aurora"):
        directory /= folder
        if directory.is_symlink():
            raise ValueError("folder")
        directory.mkdir(mode=0o700, exist_ok=True)
    path = directory / filename
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    try:
        with os.fdopen(fd, "wb") as out:
            out.write(png)
            out.flush()
            os.fsync(out.fileno())
    except OSError:
        path.unlink(missing_ok=True)
        raise
    return path


def png_header(png):
    return (isinstance(png, bytes) and 33 <= len(png) <= 2 * 1024 * 1024
            and png.startswith(b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR")
            and all(0 < int.from_bytes(png[i:i+4], "big") <= 512 for i in (16, 20)))


def preview(png, bound):
    """Keep full-resolution bytes for saving, scale just the preview on fold."""
    # Aurora already ships the same decoder for the recovery desktop icons.
    import gi
    gi.require_version("GdkPixbuf", "2.0")
    from gi.repository import GdkPixbuf, GLib
    try:
        loader = GdkPixbuf.PixbufLoader.new_with_type("png")
        loader.write(png)
        loader.close()
        pixels = loader.get_pixbuf()
        if not pixels:
            raise ValueError("png")
        factor = bound / max(pixels.get_width(), pixels.get_height())
        if factor != 1:
            pixels = pixels.scale_simple(max(1, round(pixels.get_width() * factor)),
                                         max(1, round(pixels.get_height() * factor)),
                                         GdkPixbuf.InterpType.BILINEAR)
        data = pixels.save_to_bufferv("png", ["compression"], ["1"])[1]
        return tk.PhotoImage(data=data, format="png")
    except GLib.Error as exc:
        raise ValueError("png") from exc


class Draw:
    def __init__(self, root, client):
        self.root, self.client = root, client
        self.action = self.timer = self.redraw = None
        self.png = self.photo = None
        self.connected = self.copied = self.missing = False
        self.gpu = self.chosen = False
        self.processor, self.preset = "cpu", 512
        self.fast_steps = None
        self.fast_gpu = self.initialized = False
        self.gpu_message = ""
        self.progress, self.measurement = {}, None
        self.filename = ""
        self.dpi = int(os.environ.get("AURORA_DPI", "110"))
        root.tk.call("tk", "scaling", self.dpi / 72)
        sw, sh = root.winfo_screenwidth(), root.winfo_screenheight()
        view = profile(sw, sh, self.dpi)
        w = min(round(560 * view.scale), sw - 20)
        h = min(round(788 * view.scale), max(164, sh - view.bar - round(138 * view.scale)))
        root.title("Aurora Draw")
        root.geometry(f"{w}x{h}")
        root.minsize(min(w, 278), min(h, 164))
        root.configure(bg=BG)
        root.protocol("WM_DELETE_WINDOW", self.close)
        root.bind("<Control-w>", self.close)
        root.bind("<Escape>", self.escape)

        def button(callback, bg):
            b = tk.Button(root, command=callback, bg=bg, fg="white", padx=0, pady=0,
                          activebackground="#2146a4", activeforeground="white",
                          disabledforeground="#a2b7dc", bd=0, relief="flat", highlightcolor=INK,
                          highlightbackground=bg, highlightthickness=1)
            b.bind("<Return>", lambda _: b.invoke())
            return b

        self.header = tk.Frame(root, bg=NAVY)
        self.title = tk.Label(root, text="イラスト生成", bg=NAVY, fg="white", anchor="w")
        self.mode = tk.Label(root, bg=NAVY, fg="#acfae0", anchor="w")
        self.copy = button(self.copy_action, "#29447e")
        self.options = {key: button(lambda key=key: self.choose(key), BLUE)
                        for key in (*RENDER, 256, "fast", 512)}
        self.canvas = tk.Canvas(root, bg="white", bd=0, highlightthickness=0, takefocus=0)
        self.label = tk.Label(root, bg=BG, fg=INK, anchor="w")
        self.paste = button(self.paste_prompt, TEAL)
        self.paste.configure(text="貼り付け")
        self.editor = tk.Text(root, wrap="word", bg="white", fg=INK, bd=0, highlightthickness=2,
                              highlightbackground="#c7d4ec", highlightcolor=BLUE,
                              insertbackground=BLUE, exportselection=False, undo=True)
        self.editor.insert("1.0", EXAMPLE)
        self.editor.bind("<Control-a>", self.select_all)
        self.editor.bind("<Control-v>", self.paste_prompt)
        self.editor.bind("<<Paste>>", self.paste_prompt)
        self.editor.bind("<Control-Return>", self.submit)
        self.editor.bind("<Control-w>", self.close)
        self.notice = tk.Label(root, bg=BG, anchor="w", justify="left")
        self.primary = button(self.go, BLUE)
        self.resize(w, h)
        root.bind("<Configure>", self.configured)
        self.send("status")

    def select_all(self, _):
        self.editor.tag_add("sel", "1.0", "end-1c")
        return "break"

    def paste_prompt(self, _=None):
        # Read only on an explicit paste. Replace the entire example in one
        # undoable edit, then suppress Tk's default second insertion.
        if not self.connected or self.action:
            return "break"
        try:
            value = self.root.clipboard_get()
            text = value.strip().replace("\r\n", "\n").replace("\r", "\n") if isinstance(value, str) else ""
            if not text:
                self.feedback("コピーした文字がありません。Termux:X11 の同期を確認してください。", RED)
            elif "\0" in text or "<" in text or ">" in text:
                self.feedback("制御文字や山かっこを外してください。", RED)
            elif len(text) > LIMIT or len(text.encode("utf-8")) > LIMIT:
                self.feedback("1,200 バイト以内の文章をコピーしてください。", RED)
            else:
                self.editor.edit_separator()
                self.editor.replace("1.0", "end-1c", text)
                self.editor.edit_separator()
                self.editor.focus_set()
                self.editor.see("1.0")
                self.feedback("入力欄を貼り付けた文章に置き換えました。", TEAL)
        except (TclError, UnicodeError, ValueError):
            self.feedback("Termux:X11 のクリップボード同期を確認してください。", RED)
        return "break"

    def configured(self, event):
        if event.widget is self.root and (event.width, event.height) != self.dimensions:
            self.resize(event.width, event.height)
            if self.redraw:
                self.root.after_cancel(self.redraw)
            self.redraw = self.root.after(90, self.render)

    def resize(self, width, height):
        self.dimensions = width, height
        view = profile(self.root.winfo_screenwidth(), self.root.winfo_screenheight(), self.dpi)
        self.scale = min(view.scale, width / 310, max(.71, height / 308))
        px = self.px
        w, h = width / self.scale, height / self.scale
        self.narrow = w < 420
        self.short = h < 400
        top, footer = (40, 98) if self.short else (64, 176)

        def place(widget, x, y, width, height):
            widget.place(x=px(x), y=px(y), width=px(width), height=px(height))

        place(self.header, 0, 0, w, top)
        self.title.configure(font=self.font(17, "bold"))
        place(self.title, 14, 4, w-154, 31)
        if self.short:
            self.mode.place_forget()
            self.label.place_forget()
        else:
            self.mode.configure(font=self.font(12))
            place(self.mode, 14, 32, w-154, 24)
            self.label.configure(font=self.font(13, "bold"), text="描きたい絵を英語で入力" if self.narrow
                                 else "描きたい絵を英語で入力　　　　Ctrl + Enter で生成")
            place(self.label, 14, h-footer+3, w-120, 30)
        self.paste.configure(font=self.font(12, "bold"))
        place(self.paste, w-98, h-footer+(4 if self.short else 2), 84, 42 if self.short else 30)
        self.copy.configure(font=self.font(12, "bold"))
        place(self.copy, w-136, (top-34)/2, 122, 34)
        # Use two touch-friendly rows on the cover screen, one when the
        # keyboard cuts into the available height or the Fold opens wide.
        stacked = w < 478 and not self.short
        self.compact = not stacked and w < 478
        row = 36 if self.short else 44
        gap = 6 if self.compact else 14
        group = w - 2 * gap if stacked else (w - 3 * gap) * .5
        titles = (("CPU", "GPU", "比較", "256", "高速512", "標準512") if self.compact else
                  ("CPU", "GPU", "速度比較", "プレビュー 256", "高速 512", "標準 512"))
        for i, widget in enumerate(self.options.values()):
            col = i % 3
            widths = (1/3, 1/3, 1/3) if i < 3 or self.compact else (.4, .3, .3)
            x = gap if i < 3 or stacked else group + 2 * gap
            x += group * sum(widths[:col])
            y = top + (row if stacked and i >= 3 else 0)
            size = 10 if self.compact else 11 if group < 245 else 12
            widget.configure(text=titles[i], font=self.font(size, "bold"))
            place(widget, x, y+4, group * widths[col]-2, row-6)
        top += row * (2 if stacked else 1) + 3
        self.option_state()
        self.area = (px(w), px(h-top-footer))
        place(self.canvas, 0, top, w, h-top-footer)
        self.editor.configure(font=self.font(14), padx=px(8), pady=px(4))
        place(self.editor, 14, h-footer+(4 if self.short else 34), w-(120 if self.short else 28),
              42 if self.short else 74)
        row, btn = (51, 94) if self.short else (67, 112 if self.narrow else 142)
        self.notice.configure(font=self.font(12), wraplength=px(w-btn-42))
        place(self.notice, 14, h-row, w-btn-38, row-2)
        self.primary.configure(font=self.font(15, "bold"))
        place(self.primary, w-14-btn, h-row+6, btn, row-14)

    def px(self, n):
        return round(n * self.scale)

    def font(self, size, weight="normal"):
        return FONT, -self.px(size), weight

    def feedback(self, text, color=MUTED):
        self.notice.configure(text=text, fg=color)

    @property
    def needs_gpu(self):
        return self.connected and self.processor != "cpu" and not self.gpu

    @property
    def size(self):
        return 256 if self.preset == 256 else 512

    @property
    def setup_command(self):
        if self.missing:
            return COMMAND
        if self.connected and self.preset == "fast" and not self.fast_steps:
            return FAST_COMMAND
        if self.needs_gpu:
            return GPU_COMMAND

    def default_processor(self):
        if not self.chosen:
            use_gpu = self.gpu and (self.preset != "fast" or self.fast_gpu)
            self.processor = "gpu" if use_gpu else "cpu"

    def choose(self, key):
        if self.action or not self.connected:
            return
        if key in RENDER:
            self.processor, self.chosen = key, True
        else:
            self.preset = key
            self.default_processor()
        self.hint()
        self.controls()

    def hint(self):
        if self.setup_command == FAST_COMMAND:
            self.feedback("1～2ステップで30秒以内を目指します。標準より細部が粗くなります。")
        elif self.needs_gpu:
            self.feedback(self.gpu_message or "GPU の準備が必要です。CPU でも生成できます。")
        elif self.processor == "compare":
            self.feedback("同じ条件で CPU → GPU の順に測ります。")
        elif self.preset == "fast":
            self.feedback("30秒以内が目標です。標準より細部が粗くなります。")
        elif self.size == 256:
            self.feedback("高速プレビューは 256 × 256 で保存します。")
        else:
            self.feedback("Termux の ~/Pictures/Aurora/ に自動保存")

    def option_state(self):
        name = {"cpu": "CPU", "gpu": "Vulkan GPU", "compare": "CPU / GPU"}[self.processor]
        info = f"{name}　{self.size} × {self.size}"
        if self.preset == "fast":
            steps = self.fast_steps or "1～2"
            if self.processor == "gpu":
                name = "CPU描画＋GPU復元"
            info = f"512 × 512　{steps}ステップ"
            self.mode.configure(text=info if self.narrow else f"{name}　{info}")
        else:
            self.mode.configure(text=info if self.narrow else f"この端末で生成　{info}　4ステップ")
        self.options["gpu"].configure(text="GPU 設定" if self.connected and not self.gpu
                                      and not self.compact else "GPU")
        for key, widget in self.options.items():
            active = key in (self.processor, self.preset)
            bg = (BLUE if key in RENDER else TEAL) if active else "#dce6fa"
            widget.configure(bg=bg, fg="white" if active else NAVY, highlightbackground=bg,
                             disabledforeground="white" if active else MUTED,
                             state="normal" if self.connected and not self.action else "disabled")

    def controls(self):
        self.option_state()
        generating = self.action in JOBS or self.action == "cancel"
        setup = self.setup_command
        caption = ("中止" if generating else "再確認" if not self.connected or setup
                   else "比較開始" if self.processor == "compare"
                   else "画像を生成" if self.preset == 512 else "高速生成")
        bg = RED if generating else BLUE
        self.primary.configure(text=caption, bg=bg, highlightbackground=bg,
                               state="disabled" if self.action in ("status", "cancel") else "normal")
        self.copy.configure(text="コマンドをコピー" if setup else
                            ("保存済み" if self.copied else "Auroraにも保存"),
                            state="normal" if not self.action and
                            (setup or (self.png and not self.copied)) else "disabled")
        self.editor.configure(state="disabled" if self.action or not self.connected else "normal")
        self.paste.configure(state="disabled" if self.action or not self.connected else "normal")
        self.render()

    def render_progress(self, w, h):
        c, px, event = self.canvas, self.px, self.progress
        now = monotonic()
        self.seconds = max(0, int(now - self.started))
        compare = self.processor == "compare"
        leg = 2 if event.get("run") == 2 else 1
        gpu = self.processor == "gpu" or (compare and leg == 2)
        title = gpu_name(event) if gpu else "CPU"
        if gpu and self.preset == "fast":
            title = "CPU描画＋GPU復元"
        if title == "GPU":
            title = "GPU（分割）" if event.get("profile") == "segmented" else "GPU (Vulkan)"
        title = f"比較  {leg} / 2　{title}" if compare else f"{title} で生成中"
        if event.get("retry"):
            title = "再試行　" + gpu_name(event)
        if self.action == "cancel":
            title = "中止しています…"
        percent = event.get("percent")
        known = number(percent) and percent <= 100
        value = f"{int(percent)}%" if known else "計測中"
        eta = event.get("eta")
        time_left = "残り時間を計測中"
        if number(eta):
            remaining = ceil(eta - (now - self.updated))
            time_left = f"残り 約 {clock(remaining)}" if remaining > 0 else "残り時間を再計算中"
        times = f"経過 {clock(self.seconds)}　　 {time_left}"
        cpu = event.get("cpu_seconds")
        extra = compare and leg == 2 and number(cpu) and h > px(158)
        y = h / 2 - (px(12) if extra else 0)
        unit = min(px(44), h / 3)
        big = h >= px(110)
        width = min(w - px(40), px(376))
        left, right = (w - width) / 2, (w + width) / 2
        c.create_text(left, y-unit, text=title, fill=NAVY, font=self.font(16 if big else 12, "bold"), anchor="w")
        c.create_text(right, y-unit, text=value, fill=BLUE, font=self.font(18 if big else 12, "bold"), anchor="e")
        c.create_line(left, y, right, y, width=px(8 if big else 4), fill="#dee7f9", capstyle="round")
        if known and percent:
            c.create_line(left, y, left+width*percent/100, y, width=px(8 if big else 4),
                          fill=TEAL if gpu else BLUE, capstyle="round")
        c.create_text(w/2, y+unit, text=times, fill=MUTED, font=self.font(14 if big else 11))
        if extra:
            c.create_text(w/2, y+unit+px(25), text=f"CPU 測定済み　{cpu:.1f} 秒",
                          fill=TEAL, font=self.font(13, "bold"))

    def render_result(self, w, h):
        c, px = self.canvas, self.px
        if self.measurement:
            verdict, times = self.measurement
            panel = min(h, px(66))
            h -= panel
            c.create_rectangle(0, h, w, h+panel, fill="#e4f6f4", outline="")
            c.create_text(w/2, h+panel*.32, text=verdict, fill=TEAL, font=self.font(16, "bold"))
            c.create_text(w/2, h+panel*.72, text=times, fill=INK, font=self.font(13))
        if h > px(32):
            try:
                self.photo = preview(self.png, min(w, h, 1024))
                c.create_image(w/2, h/2, image=self.photo)
            except (ImportError, ValueError, tk.TclError):
                c.create_text(w/2, h/2, text="プレビューを表示できません。", fill=MUTED, font=self.font(13))

    def render(self):
        if self.redraw:
            self.root.after_cancel(self.redraw)
            self.redraw = None
        c = self.canvas
        c.delete("all")
        w, h = self.area
        mid = h / 2
        spacing = min(self.px(39), h / 3)

        def line(text, offset=0, size=14, color=MUTED, style="normal"):
            c.create_text(w/2, mid + spacing * offset, text=text, fill=color,
                          font=self.font(size, style), width=w-self.px(22), justify="center")

        if self.action == "status":
            line("準備を確認中…")
        elif self.setup_command:
            line("Termux の別タブで実行してください", -1)
            line(self.setup_command, 0, 15, BLUE, "bold")
            line("完了後に「再確認」を押してください。", 1)
        elif self.action in JOBS or self.action == "cancel":
            self.render_progress(w, h)
        elif not self.connected:
            line("Termux との接続を確認してください。")
        elif self.png:
            self.render_result(w, h)
        else:
            if h > self.px(165):
                # Small landscape glyph for the empty preview.
                x, y, p = w/2, mid - self.px(46), self.px(9)
                c.create_oval(x, y-p, x+2*p, y+p, fill="#ffb873", outline="")
                c.create_polygon(x-3*p, y+2*p, x-p, y-p, x+1.5*p, y+2*p, fill="#8965d8")
                c.create_polygon(x-p, y+2*p, x+p, y+.3*p, x+3*p, y+2*p, fill="#405bb5")
            compare = self.processor == "compare"
            line("CPU と GPU の速度比較" if compare else "画像のプレビュー", .2, 17, NAVY, "bold")
            if h > self.px(110):
                line("同じシードと解像度で各1枚を生成します。" if compare else
                     "下の例文で、朝の湖を描いてみましょう。", 1, 13)

    def send(self, action, text=""):
        sent = self.client.send(action, text) if text else self.client.send(action)
        if sent:
            self.action = action
            self.deadline = monotonic() + TIMEOUT[action]
            if not self.timer:
                self.timer = self.root.after(120, self.poll)
        else:
            self.connected = self.missing = False
            self.action = None
            self.feedback(DISCONNECTED, RED)
        self.controls()
        return sent

    def go(self):
        if self.action in JOBS:
            if self.send("cancel"):
                self.feedback("中止を待っています…")
        elif not self.action:
            if self.connected and not self.setup_command:
                self.submit()
            else:
                self.send("status")

    def submit(self, _=None):
        if self.connected and not self.setup_command and not self.action:
            text = self.editor.get("1.0", "end-1c").strip()
            if not text or "\0" in text or len(text.encode()) > LIMIT:
                self.feedback("英語で1～1,200バイト以内にしてください。", RED)
            else:
                self.started = self.updated = monotonic()
                self.progress, self.measurement = {}, None
                if self.send(RENDER[self.processor][self.preset], text):
                    self.feedback("保存までの時間を測っています。" if self.preset == "fast"
                                  and self.processor != "compare" else "生成には数分かかる場合があります。")
        return "break"

    def copy_action(self):
        if self.setup_command:
            self.root.clipboard_clear()
            self.root.clipboard_append(self.setup_command)
            self.feedback("コマンドをコピーしました。", TEAL)
        elif self.png and not self.copied and not self.action:
            try:
                save_copy(self.filename, self.png)
            except FileExistsError:
                self.feedback("同じ名前のファイルがあります。", RED)
            except (OSError, ValueError):
                self.feedback("Aurora に保存できません。空き容量を確認してください。", RED)
            else:
                self.copied = True
                self.feedback("Aurora の ~/Pictures/Aurora/ にも保存しました。", TEAL)
                self.controls()

    def receive(self, event):
        kind = event.get("status")
        message = event.get("message")
        if not self.action:
            return
        if kind == "missing":
            self.connected = False
            self.missing = True
            self.feedback("初回は約1.76 GB のモデルを取得します。")
        elif kind == "error":
            if self.action == "status":
                self.connected = False
            cpu = event.get("cpu_seconds")
            detail = f"CPU  {cpu:.1f} 秒\n" if number(cpu) else ""
            self.feedback(detail + (message or "画像を生成できませんでした。"), RED)
        elif self.action == "status" and kind == "ready":
            self.connected = True
            self.missing = False
            self.gpu = event.get("gpu") is True
            self.gpu_message = event.get("gpu_message")
            steps = event.get("fast_steps")
            self.fast_steps = (steps if event.get("fast") is True and type(steps) is int
                               and steps in (1, 2) else None)
            self.fast_gpu = event.get("fast_gpu") is True
            if not self.initialized:
                self.preset = "fast" if self.fast_steps else 512
                self.initialized = True
            self.default_processor()
            self.hint()
        elif self.action not in JOBS and self.action != "cancel":
            return
        elif kind in ("loading", "progress"):
            if self.action in JOBS:
                if (self.action == "gpu" and event.get("retry") and not self.progress.get("retry")):
                    self.deadline = monotonic() + TIMEOUT["gpu"]
                self.feedback(message or "モデルを読み込んでいます…")
                self.updated = monotonic()
                self.progress = event
                self.render()
            return
        elif kind == "cancelled":
            self.feedback("生成を中止しました。")
        elif kind == "done":
            png = event.get("png")
            if png_header(png) and isinstance(event.get("filename"), str):
                self.png, self.filename = png, event["filename"]
                self.copied = False
                elapsed, seed = event.get("elapsed"), event.get("seed")
                backend = "CPU" if event.get("backend", self.processor) == "cpu" else "GPU"
                if backend == "GPU":
                    backend = gpu_name(event)
                details = f"{backend}  {elapsed:.1f} 秒　シード {seed}\n" if number(elapsed) else ""
                if event.get("retried") and number(elapsed):
                    details = f"{backend}　再試行込み {elapsed:.1f} 秒\nシード {seed}　"
                device = event.get("device")
                if not isinstance(device, str):
                    device = ""
                self.measurement = comparison(event) if self.processor == "compare" else None
                if self.processor == "compare" and not self.measurement:
                    self.feedback("比較結果を確認できません。", RED)
                elif self.preset == "fast" and not self.measurement and number(elapsed):
                    steps = event.get("steps", self.fast_steps)
                    result = f"{elapsed:.2f}秒 {steps}ステップ"
                    if event.get("target_met") is True and elapsed <= 30:
                        result += " 30秒以内"
                    elif event.get("target_met") is False:
                        result += " 30秒超過"
                    self.feedback(f"{result}\nシード {seed}", TEAL)
                else:
                    self.feedback(details + (device or "Termux の ~/Pictures/Aurora/ に保存"), TEAL)
            else:
                self.feedback("画像を受け取れませんでした。", RED)
        else:
            return
        self.action = None
        self.controls()
        if self.connected:
            self.editor.focus_set()

    def poll(self):
        self.timer = None
        for event in self.client.poll():
            self.receive(event)
        if self.action and monotonic() >= self.deadline:
            if self.action in JOBS:
                self.client.send("cancel")
            self.action = None
            self.connected = False
            self.feedback(DISCONNECTED, RED)
            self.controls()
        if (self.action in JOBS or self.action == "cancel") and int(monotonic() - self.started) != self.seconds:
            self.render()
        if self.action:
            self.timer = self.root.after(120, self.poll)

    def escape(self, _):
        if self.action in JOBS:
            self.go()
        elif not self.action:
            self.close()
        return "break"

    def close(self, _=None):
        if self.timer:
            self.root.after_cancel(self.timer)
        if self.redraw:
            self.root.after_cancel(self.redraw)
        self.client.send("close")
        self.client.close()
        self.root.destroy()
        return "break"


def main():
    client = DrawClient()
    try:
        if not client.busy:
            root = tk.Tk(className="AuroraDraw")
            Draw(root, client)
            root.mainloop()
    finally:
        client.close()


if __name__ == "__main__":
    main()
