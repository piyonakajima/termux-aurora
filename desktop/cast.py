"""Full-screen mirroring shortcuts. Android handles consent and streaming."""
import os
import stat
import tkinter as tk

from layout import profile


def request(key):
    """Only request a settings screen. There is no automatic connection."""
    pipe = os.environ.get("AURORA_CAST")
    if not pipe or not isinstance(key, bytes) or key not in (b"T", b"G"):
        return False
    try:
        if not stat.S_ISFIFO(os.lstat(pipe).st_mode):
            return False
        fd = os.open(pipe, os.O_WRONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
        try:
            return stat.S_ISFIFO(os.fstat(fd).st_mode) and os.write(fd, key) == 1
        finally:
            os.close(fd)
    except (OSError, ValueError):
        return False


class Cast:
    def __init__(self, root):
        sw, sh = root.winfo_screenwidth(), root.winfo_screenheight()
        view = profile(sw, sh, int(os.environ.get("AURORA_DPI", "110")))
        scale = min(view.scale, max(1, (sw - 24) / 352))

        def px(value):
            return round(value * scale)

        root.title("Aurora Cast")
        root.bind("<Escape>", lambda _: root.destroy())
        root.rowconfigure(0, weight=1)
        root.columnconfigure(0, weight=1)
        bg = "#f1f4fa"
        canvas = self.canvas = tk.Canvas(root, bg=bg, bd=0, highlightthickness=0, takefocus=0)
        canvas.grid(row=0, column=0, sticky="nsew")
        scroll = tk.Scrollbar(root, command=canvas.yview, width=px(14), takefocus=0)
        canvas.configure(yscrollcommand=scroll.set, yscrollincrement=px(12))
        body = self.body = tk.Frame(canvas, bg=bg, padx=px(16), pady=px(12))
        item = canvas.create_window(0, 0, anchor="nw", window=body)
        labels = []

        def label(text, size=13, color="#445475", bold=False, pad=3):
            line = tk.Label(body, text=text, bg=bg, fg=color, anchor="w", justify="left",
                            padx=0, pady=0, bd=0, wraplength=px(390),
                            font=("Noto Sans CJK JP", -px(size), "bold" if bold else "normal"))
            line.pack(fill="x", pady=(px(pad), 0))
            labels.append(line)
            return line

        def button(title, key, primary):
            btn = tk.Button(body, text=title, command=lambda: self.open(key),
                            font=("Noto Sans CJK JP", -px(15), "bold"), takefocus=1,
                            bg="#225dd3" if primary else "#dce8ff",
                            fg="#ffffff" if primary else "#15469f",
                            activebackground="#143f98", activeforeground="white",
                            highlightcolor="#173564", highlightbackground=bg,
                            highlightthickness=px(2), bd=0, relief="flat", pady=px(9))
            btn.pack(fill="x", pady=(px(8), 0))
            btn.bind("<Return>", lambda _: btn.invoke())
            btn.bind("<FocusIn>", lambda _: self.reveal(btn))
            return btn

        label("テレビに画面全体を映す", 20, "#172846", True, 0)
        label("テレビと同じ Wi-Fi に接続します。通知や他のアプリも映るので、共有前に隠してください。")
        first = button("キャスト設定を開く", b"T", True)
        label("Galaxy は画面右上から下にスワイプし、Smart View でテレビを選んで「開始」。")
        button("Google Home を開く", b"G", False)
        label("Google Cast 対応テレビを長押しし、キャストの「画面をキャスト」を選びます。")
        label("接続したら", 14, "#172846", True, 12)
        label("共有範囲を聞かれたら「画面全体」を選び、Termux:X11 に戻ります。")
        label("終了は Smart View の「接続を解除」か、Google Home の「ミラーリングを停止」。")
        self.status = label("接続先は Android で選びます。", 13, "#15469f", True, 10)

        def resize(_):
            w = canvas.winfo_width()
            canvas.itemconfigure(item, width=w)
            for line in labels:
                line.configure(wraplength=max(80, w - px(34)))
            content()  # A height-only resize need not resize the body.

        def content(_=None):
            canvas.configure(scrollregion=canvas.bbox("all"))
            if body.winfo_height() > canvas.winfo_height():
                scroll.grid(row=0, column=1, sticky="ns")
            else:
                scroll.grid_remove()

        canvas.bind("<Configure>", resize)
        body.bind("<Configure>", content)
        for number, delta in ((4, -2), (5, 2)):
            root.bind(f"<Button-{number}>", lambda _, n=delta: canvas.yview_scroll(n, "units"))
        w = min(px(440), sw - 24)
        h = min(px(470), max(130, sh - view.bar - px(137)))
        root.geometry(f"{w}x{h}")
        first.focus_set()

    def reveal(self, button):
        canvas = self.canvas
        top = canvas.canvasy(0)
        if (button.winfo_y() < top or
                button.winfo_y() + button.winfo_height() > top + canvas.winfo_height()):
            canvas.yview_moveto(max(0, button.winfo_y() - 12) / max(1, self.body.winfo_height()))

    def open(self, key):
        if request(key):
            note = "開かない場合は端末側で操作してください。"
        else:
            note = "端末側で直接操作してください。"
        self.status.configure(text=note)
        self.canvas.yview_moveto(1)


if __name__ == "__main__":
    window = tk.Tk(className="AuroraCast")
    Cast(window)
    window.mainloop()
