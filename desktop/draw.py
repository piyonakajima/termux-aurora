"""Aurora Draw. Only the Termux host runs the diffusion model."""
import os
from pathlib import Path
import re
from time import monotonic
import tkinter as tk

from draw_client import DrawClient
from layout import profile

FONT = "Noto Sans CJK JP"
BG, INK, MUTED = "#f1f4fb", "#182745", "#506587"
BLUE, NAVY, TEAL, RED = "#2859ce", "#152c59", "#076a68", "#ad2e3a"
COMMAND = "aurora draw setup"
EXAMPLE = "A quiet mountain lake at sunrise, pine trees, warm light, anime landscape"
LIMIT = 1200
# Let the host stop the renderer and report its own timeout first.
TIMEOUT = {"status": 30, "ask": 16 * 60, "cancel": 45}
DISCONNECTED = "Termux に接続できません。Aurora を起動し直してください。"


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
        self.canvas = tk.Canvas(root, bg="white", bd=0, highlightthickness=0, takefocus=0)
        self.label = tk.Label(root, bg=BG, fg=INK, anchor="w")
        self.editor = tk.Text(root, wrap="word", bg="white", fg=INK, bd=0, highlightthickness=2,
                              highlightbackground="#c7d4ec", highlightcolor=BLUE,
                              insertbackground=BLUE, exportselection=False, undo=True)
        self.editor.insert("1.0", EXAMPLE)
        self.editor.bind("<Control-a>", self.select_all)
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

    def configured(self, event):
        if event.widget is self.root and (event.width, event.height) != self.dimensions:
            self.resize(event.width, event.height)
            if self.redraw:
                self.root.after_cancel(self.redraw)
            self.redraw = self.root.after(90, self.render)

    def resize(self, width, height):
        self.dimensions = width, height
        view = profile(self.root.winfo_screenwidth(), self.root.winfo_screenheight(), self.dpi)
        self.scale = min(view.scale, width / 310, max(.83, height / 308))
        px = self.px
        w, h = width / self.scale, height / self.scale
        self.narrow = w < 420
        self.short = h < 330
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
            self.mode.configure(font=self.font(12), text="CPU   512 × 512   4ステップ" if self.narrow
                                else "この端末で生成　CPU　512 × 512　4ステップ")
            place(self.mode, 14, 32, w-154, 24)
            self.label.configure(font=self.font(13, "bold"), text="描きたい絵を英語で入力" if self.narrow
                                 else "描きたい絵を英語で入力　　　　Ctrl + Enter で生成")
            place(self.label, 14, h-footer+3, w-28, 30)
        self.copy.configure(font=self.font(12, "bold"))
        place(self.copy, w-136, (top-34)/2, 122, 34)
        self.area = (px(w), px(h-top-footer))
        place(self.canvas, 0, top, w, h-top-footer)
        self.editor.configure(font=self.font(14), padx=px(8), pady=px(4))
        place(self.editor, 14, h-footer+(4 if self.short else 34), w-28, 42 if self.short else 74)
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

    def controls(self):
        generating = self.action in ("ask", "cancel")
        caption = "中止" if generating else ("画像を生成" if self.connected else "再確認")
        bg = RED if generating else BLUE
        self.primary.configure(text=caption, bg=bg, highlightbackground=bg,
                               state="disabled" if self.action in ("status", "cancel") else "normal")
        self.copy.configure(text="コマンドをコピー" if self.missing else
                            ("保存済み" if self.copied else "Auroraにも保存"),
                            state="normal" if self.missing or (self.png and not self.copied
                                                               and not self.action) else "disabled")
        self.editor.configure(state="disabled" if self.action or not self.connected else "normal")
        self.render()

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
        elif self.missing:
            line("Termux の別タブで実行してください", -1)
            line(COMMAND, 0, 17, BLUE, "bold")
            line("完了後に「再確認」を押してください。", 1)
        elif self.action in ("ask", "cancel"):
            self.seconds = int(monotonic() - self.started)
            line("画像を生成中" if self.action == "ask" else "中止しています…", -.6, 17, NAVY, "bold")
            line(f"{self.seconds//60:02d} 分  {self.seconds%60:02d} 秒", .6, 15, BLUE)
        elif not self.connected:
            line("Termux との接続を確認してください。")
        elif self.png:
            try:
                self.photo = preview(self.png, min(w, h, 1024))
                c.create_image(w/2, mid, image=self.photo)
            except (ImportError, ValueError, tk.TclError):
                line("プレビューを表示できません。")
        else:
            if h > self.px(165):
                # Small landscape glyph for the empty preview.
                x, y, p = w/2, mid - self.px(46), self.px(9)
                c.create_oval(x, y-p, x+2*p, y+p, fill="#ffb873", outline="")
                c.create_polygon(x-3*p, y+2*p, x-p, y-p, x+1.5*p, y+2*p, fill="#8965d8")
                c.create_polygon(x-p, y+2*p, x+p, y+.3*p, x+3*p, y+2*p, fill="#405bb5")
            line("画像のプレビュー", .2, 17, NAVY, "bold")
            if h > self.px(110):
                line("下の例文で、朝の湖を描いてみましょう。", 1)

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
        if self.action == "ask":
            if self.send("cancel"):
                self.feedback("中止を待っています…")
        elif not self.action:
            if self.connected:
                self.submit()
            else:
                self.send("status")

    def submit(self, _=None):
        if self.connected and not self.action:
            text = self.editor.get("1.0", "end-1c").strip()
            if not text or "\0" in text or len(text.encode()) > LIMIT:
                self.feedback("英語で1～1,200バイト以内にしてください。", RED)
            else:
                self.started = monotonic()
                if self.send("ask", text):
                    self.feedback("生成には数分かかる場合があります。")
        return "break"

    def copy_action(self):
        if self.missing:
            self.root.clipboard_clear()
            self.root.clipboard_append(COMMAND)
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
            self.feedback(message or "画像を生成できませんでした。", RED)
        elif self.action == "status" and kind == "ready":
            self.connected = True
            self.missing = False
            self.feedback("Termux の ~/Pictures/Aurora/ に自動保存")
        elif self.action not in ("ask", "cancel"):
            return
        elif kind in ("loading", "progress"):
            if self.action == "ask":
                self.feedback(message or "モデルを読み込んでいます…")
                self.deadline = monotonic() + TIMEOUT["ask"]
            return
        elif kind == "cancelled":
            self.feedback("生成を中止しました。")
        elif kind == "done":
            png = event.get("png")
            if png_header(png) and isinstance(event.get("filename"), str):
                self.png, self.filename = png, event["filename"]
                self.copied = False
                elapsed, seed = event.get("elapsed"), event.get("seed")
                details = f"{elapsed:.1f} 秒　シード {seed}\n" if isinstance(elapsed, (int, float)) else ""
                self.feedback(details + "Termux の ~/Pictures/Aurora/ に保存", TEAL)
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
            if self.action == "ask":
                self.client.send("cancel")
            self.action = None
            self.connected = False
            self.feedback(DISCONNECTED, RED)
            self.controls()
        if self.action in ("ask", "cancel") and int(monotonic() - self.started) != self.seconds:
            self.render()
        if self.action:
            self.timer = self.root.after(120, self.poll)

    def escape(self, _):
        if self.action == "ask":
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
