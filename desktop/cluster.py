"""Touch controls for single-device and distributed GPU benchmarks."""
import os
from time import monotonic
import tkinter as tk

from cluster_client import ClusterClient
from cluster_compare import Comparison
from layout import profile

FONT = "Noto Sans CJK JP"
BG, INK, MUTED = "#f1f4fa", "#192b49", "#526582"
PANEL, LIGHT, MINT = "#172e54", "#bdcff1", "#75f0cc"
TESTS = {"quick": 5, "long": 30}
CANCELLABLE = {*TESTS, "pair", "compare"}
TIMEOUT = 22  # Allow the worker's own driver timeout and process cleanup first.


def score(value):
    return f"{value:,.1f}" if value >= 1 else f"{value:.3g}"


def readable(row):
    return (isinstance(row, dict) and isinstance(row.get("date"), str)
            and all(isinstance(row.get(key), (int, float)) and 0 < row[key] < 10**12
                    for key in ("seconds", "size", "samples", "gflops", "peak", "first", "last")))


class Cluster:
    def __init__(self, root, client):
        self.root, self.client = root, client
        self.device = {}
        self.history = []
        self.action = self.timer = None
        self.dpi = int(os.environ.get("AURORA_DPI", "110"))
        root.tk.call("tk", "scaling", self.dpi / 72)
        sw, sh = root.winfo_screenwidth(), root.winfo_screenheight()
        view = profile(sw, sh, self.dpi)
        w = min(round(520 * view.scale), sw - 20)
        h = min(round(620 * view.scale), max(150, sh - view.bar - round(138 * view.scale)))
        root.title("Aurora Cluster")
        root.geometry(f"{w}x{h}")
        root.minsize(min(w, 270), min(h, 150))
        root.configure(bg=BG)
        root.protocol("WM_DELETE_WINDOW", self.close)
        root.bind("<Escape>", self.close)
        self.body = tk.Canvas(root, bg=BG, bd=0, highlightthickness=0, takefocus=0)
        self.scroll = tk.Scrollbar(root, command=self.body.yview, takefocus=0)
        self.body.configure(yscrollcommand=self.scroll.set)
        self.body.bind("<ButtonPress-1>", lambda e: self.body.scan_mark(e.x, e.y))
        self.body.bind("<B1-Motion>", lambda e: self.body.scan_dragto(e.x, e.y, gain=1))
        for n, delta in ((4, -3), (5, 3)):
            root.bind(f"<Button-{n}>", lambda _, d=delta: self.body.yview_scroll(d, "units"))

        def button(label, action, bg, fg, parent=None):
            command = action if callable(action) else lambda: self.request(action)
            b = tk.Button(parent or root, text=label, command=command, padx=0, pady=0,
                          bg=bg, fg=fg, activebackground="#143f98", activeforeground="white",
                          relief="flat", bd=0, highlightcolor=INK, highlightbackground=BG,
                          highlightthickness=2, takefocus=1)
            b.bind("<Return>", lambda _: b.invoke())
            return b

        self.quick = button("5秒テスト", "quick", "#215dd0", "white")
        self.long = button("30秒テスト", "long", "#dbe7ff", "#124599")
        self.cancel = button("中止", "cancel", "#ffe2e1", "#a52130")
        self.retry = button("もう一度確認", "probe", "#215dd0", "white")
        self.comparison = Comparison(self, tk, button)
        self.resize(w, h)
        root.bind("<Configure>", self.configured)
        self.request("probe")

    def configured(self, event):
        if event.widget is self.root and (event.width, event.height) != self.dimensions:
            self.resize(event.width, event.height)
            self.render()

    def resize(self, width, height):
        self.dimensions = width, height
        view = profile(self.root.winfo_screenwidth(), self.root.winfo_screenheight(), self.dpi)
        self.scale = min(view.scale, width / 300, height / 150)
        self.width = width / self.scale
        self.height = height - self.px(76)
        self.body.place(x=0, y=0, width=width, height=self.height)
        self.body.configure(yscrollincrement=self.px(12))

    def px(self, n):
        return round(n * self.scale)

    def controls(self):
        # Keep the touch targets in reach even with the cover screen rotated.
        if self.action in CANCELLABLE or self.action == "cancel":
            buttons = (self.cancel,)
            waiting = self.action == "cancel"
            self.cancel.configure(text="中止しています…" if waiting else "中止",
                                  state="disabled" if waiting else "normal")
        elif self.comparison.active:
            buttons = self.comparison.controls()
        elif self.action == "probe" or self.report["status"] == "error":
            buttons = (self.retry,)
            waiting = self.action == "probe"
            self.retry.configure(text="確認中…" if waiting else "もう一度確認",
                                 state="disabled" if waiting else "normal", disabledforeground="white")
        else:
            buttons = (self.quick, self.long)
        for b in (self.quick, self.long, self.cancel, self.retry, *self.comparison.footer):
            if b not in buttons:
                b.place_forget()
        if not buttons:
            return
        width = (self.width - 32 - (len(buttons) - 1) * 10) / len(buttons)
        for i, b in enumerate(buttons):
            b.configure(font=(FONT, -self.px(15), "bold"))
            b.place(x=self.px(16 + i * (width + 10)), y=self.height + self.px(13),
                    width=self.px(width), height=self.px(50))

    def request(self, action):
        if self.action and not (action == "cancel" and self.action in CANCELLABLE):
            return
        if not self.client.send(action):
            self.failed("Termux に接続できません。Aurora を起動し直してください。")
            return
        self.action = action.split(" ", 1)[0]
        self.deadline = monotonic() + (75 if self.action == "pair" else TIMEOUT)
        if action == "probe":
            self.report = {"status": "probing"}
        elif action in TESTS:
            self.report = {"status": "running", "target": TESTS[action]}
        self.render(reveal=True)
        if self.timer is None:
            self.timer = self.root.after(250, self.poll)

    def failed(self, message):
        self.action = None
        if self.comparison.active:
            self.comparison.failed(message)
        else:
            self.report = {"status": "error", "error": message}
        self.render(reveal=True)

    def receive(self, data):
        status = data["status"]
        if self.comparison.active:
            if self.comparison.receive(data):
                self.deadline = monotonic() + (75 if self.action == "pair" else TIMEOUT)
                self.render(reveal=not self.action or status == "pairing")
            return
        if status not in ("ready", "running", "done", "error", "cancelled"):
            return
        # A reply can already be in the pipe when we cancel or reopen the window.
        if self.action == "probe" and status not in ("ready", "error"):
            return
        if self.action == "cancel" and status == "running":
            return
        if status == "done" and not readable(data):
            self.failed("測定結果を読み取れませんでした。")
            return
        self.deadline = monotonic() + TIMEOUT
        self.device.update({k: data[k] for k in ("model", "android", "ram_gb", "gpu", "vendor", "gl")
                            if data.get(k)})
        if isinstance(data.get("history"), list):
            self.history = [row for row in data["history"][:4] if readable(row)]
        elif status == "done":
            self.history = [data, *self.history[:3]]
        self.report = data
        if status != "running":
            self.action = None
        self.render(reveal=not self.action)

    def poll(self):
        self.timer = None
        if not self.action:
            return
        data = self.client.poll()
        if data:
            self.receive(data)
        if self.action and monotonic() >= self.deadline:
            if self.action in CANCELLABLE:
                self.client.send("cancel")
            self.failed("端末からの応答がありません。Termux の起動状態を確認してください。")
        if self.action:
            self.timer = self.root.after(250, self.poll)

    def close(self, _=None):
        if self.timer is not None:
            self.root.after_cancel(self.timer)
        if self.action in CANCELLABLE:
            self.client.send("cancel")
        self.root.destroy()

    def text(self, x, y, value, size=13, color=INK, bold=False, right=False, width=0):
        item = self.body.create_text(self.px(x), self.px(y), text=value,
                                     anchor="ne" if right else "nw", fill=color, width=self.px(width),
                                     font=(FONT, -self.px(size), "bold" if bold else "normal"))
        _, top, _, bottom = self.body.bbox(item)
        return (bottom - top) / self.scale

    def card(self, top, bottom, color="white"):
        left, right, r = 16, self.width - 16, 14
        points = (left+r, top, right-r, top, right, top, right, top+r,
                  right, bottom-r, right, bottom, right-r, bottom, left+r, bottom,
                  left, bottom, left, bottom-r, left, top+r, left, top)
        item = self.body.create_polygon(*map(self.px, points), fill=color, smooth=True)
        self.body.tag_lower(item)

    def device_card(self, top):
        d, width = self.device, self.width - 64
        y = top + 9
        if not d:
            note = "端末を確認しています…" if self.action == "probe" else "端末情報を取得できません"
            y += self.text(32, y, note, 14, MUTED)
        else:
            y += self.text(32, y, d.get("model", "この端末"), 17, INK, True, width=width)
            facts = []
            if d.get("android"):
                facts.append("Android " + d["android"])
            if d.get("ram_gb"):
                facts.append(f"RAM {d['ram_gb']:.1f} GiB")
            if facts:
                y += self.text(32, y, "　".join(facts), 13, MUTED, width=width)
            y += 7
            self.body.create_line(self.px(32), self.px(y), self.px(self.width-32), self.px(y), fill=BG)
            y += 6
            gpu = "  ".join(d[k] for k in ("gpu", "vendor") if d.get(k))
            # Android appends a long vendor build string after the API version.
            gl = d.get("gl", "")
            if gl.startswith("OpenGL ES "):
                gl = " ".join(gl.split()[:3])
            for label, value in (("GPU", gpu), ("GL", gl)):
                self.text(32, y, label, 12, MUTED, True)
                y += self.text(76, y, value or "未取得", width=width - 44)
        self.card(top, y + 10)
        return y + 10

    def benchmark(self, top):
        report, right = self.report, self.width - 32
        status = report["status"]
        self.text(32, top+13, "FP32 行列積", 14, LIGHT, True)
        result = None
        if status == "done":
            result, state = report, "今回の平均"
        elif status == "ready" and self.history:
            result, state = self.history[0], "前回の平均"
        elif status == "running":
            state = "中止を依頼中" if self.action == "cancel" else "計測中"
        else:
            state = {"probing": "確認中", "ready": "未測定", "error": "エラー",
                     "cancelled": "中止しました"}[status]
        self.text(right, top+13, state, 13, "#ffb6b5" if status == "error" else MINT, True, True)
        bottom = top + 180
        if result or status == "running":
            value = (result or report).get("gflops")
            if value is None:
                self.text(32, top+51, "GPU を準備しています…", 17, "white", True)
            else:
                self.text(32, top+36, score(value), 33, "white", True)
                self.text(right, top+59, "GFLOPS", 14, LIGHT, True, True)
            if result:
                n = result["size"]
                detail = f"{result['seconds']:.1f} 秒　{n} × {n}　{result['samples']} サンプル"
                self.text(32, top+89, detail, 12, LIGHT)
                for i, (label, key) in enumerate((("最大", "peak"), ("序盤", "first"), ("終盤", "last"))):
                    x = 32 + i * (self.width - 50) / 3
                    self.text(x, top+117, label, 12, LIGHT)
                    self.text(x, top+136, score(result[key]), 17, "white", True)
            else:
                elapsed = report.get("elapsed", 0)
                target = report.get("target", TESTS.get(self.action, 0))
                progress = min(1, elapsed / target) if target else 0
                for fraction, color in ((1, "#3f567d"), (progress, MINT)):
                    if fraction:
                        self.body.create_line(self.px(35), self.px(top+116),
                                              self.px(35 + (self.width - 70) * fraction),
                                              self.px(top+116), fill=color, width=self.px(6), capstyle="round")
                if target:
                    self.text(32, top+134, f"{elapsed:.1f} 秒 / {target} 秒", 14, "white")
                    self.text(right, top+134, f"{progress:.0%}", 14, MINT, True, True)
        else:
            title, note = "GPU の演算速度", "1秒あたりの計算量を GFLOPS で表示します。値が大きいほど高速です。"
            if status == "error":
                title = "測定できません"
                note = report.get("error") or "端末の状態を確認してください。"
            elif status == "cancelled":
                note = "中止したテストは履歴に残りません。"
            self.text(32, top+47, title, 21, "white", True)
            height = self.text(32, top+89, note, 14, LIGHT, width=right-32)
            bottom = max(bottom, top + 107 + height)
        self.card(top, bottom, PANEL)
        return bottom

    def history_card(self, top):
        right = self.width - 32
        self.text(18, top, "測定履歴" if self.history else "テストの選び方", 14, INK, True)
        y = top + 30
        if self.history:
            self.text(right, top, "GFLOPS", 12, MUTED, True, True)
            for row in self.history:
                self.text(32, y+5, row["date"], 12, MUTED)
                self.text(self.width*.56, y+5, f"{row['seconds']:.1f} 秒", 12, MUTED)
                self.text(right, y+4, score(row["gflops"]), 13, INK, True, True)
                y += 27
        else:
            for duration, tip in (("5秒", "短時間で速度を測ります。"),
                                  ("30秒", "序盤と終盤の速度を比べます。")):
                self.text(32, y+9, duration, 13, "#174ba6", True)
                y += self.text(81, y+9, tip, 13, width=right-81) + 9
            y += 9
        self.card(top+30, y)
        return y

    def render(self, reveal=False):
        self.body.delete("all")
        if self.comparison.active:
            height, offset = self.comparison.render()
        else:
            self.text(18, 11, "クラスタ管理", 21, INK, True)
            if self.width >= 398:
                self.text(self.width-146, 19, "この端末・1台", 13, MUTED, True, True)
            self.comparison.link()
            top = self.device_card(55) + 12
            bottom = self.benchmark(top)
            height = self.history_card(bottom + 13)
            offset = top - 6 if self.px(bottom) > self.height else 0
        total = self.px(height + 10)
        self.body.configure(scrollregion=(0, 0, self.dimensions[0], total))
        if total > self.height:
            self.scroll.place(relx=1, anchor="ne", width=self.px(14), height=self.height)
        else:
            self.scroll.place_forget()
        if reveal:
            self.body.yview_moveto(self.px(offset) / total)
        self.controls()


def main():
    client = ClusterClient()
    try:
        if not client.busy:
            root = tk.Tk(className="AuroraCluster")
            Cluster(root, client)
            root.mainloop()
    finally:
        client.close()


if __name__ == "__main__":
    main()
