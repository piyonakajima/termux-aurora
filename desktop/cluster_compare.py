"""Distributed comparison screens inside Aurora Cluster. No networking in Tk."""
from ipaddress import IPv4Address, IPv4Network
from math import isclose

FONT = "Noto Sans CJK JP"
BLUE, SOFT, TEXT = "#215dd0", "#dbe7ff", "#124599"
NAVY, SUBTLE, AQUA = "#172e54", "#bdcff1", "#75f0cc"
GRAY, RED = "#526582", "#a52130"
NETWORKS = tuple(map(IPv4Network, ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")))


def number(value):
    return type(value) in (float, int) and 0 <= value < 10**12


def readable_node(row):
    return (isinstance(row, dict) and all(isinstance(row.get(k), str)
            for k in ("ip", "model", "gpu")) and number(row.get("gflops")))


def readable_result(result):
    if not (isinstance(result, dict) and isinstance(result.get("date"), str)
            and all(number(result.get(k)) and result[k] > 0 for k in ("solo", "team", "speedup"))
            and type(result.get("total")) is int and result["total"] > 0):
        return False
    rows = result.get("rows")
    return (isinstance(rows, list) and 2 <= len(rows) <= 8
            and all(readable_node(r) and type(r.get("count")) is int and r["count"] > 0 for r in rows)
            and sum(r["count"] for r in rows) == result["total"]
            and isclose(result["solo"] / result["team"], result["speedup"], abs_tol=.005))


class Comparison:
    def __init__(self, view, tk, button):
        self.v = view
        self.active = self.fresh = False
        self.nodes = self.last = self.selected = None
        self.mode = "home"
        self.notice, self.notice_color = "", TEXT
        self.event = {}
        self.open = button("分散比較", self.enter, BLUE, "white", view.body)
        self.back = button("戻る", self.leave, SOFT, TEXT)
        self.add = button("端末追加", self.add_node, SOFT, TEXT)
        self.start = button("比較開始", self.compare, BLUE, "white")
        self.register = button("接続する", self.connect, BLUE, "white")
        self.remove = button("解除する", self.forget, RED, "white")
        self.refresh = button("再読込", self.enter, BLUE, "white")
        self.footer = (self.back, self.add, self.start, self.register, self.remove, self.refresh)
        self.detach = {slot: button("解除", lambda n=slot: self.confirm(n), "#ffeceb", RED, view.body)
                       for slot in range(1, 8)}
        self.ip = tk.Entry(view.body, bg="white", fg=NAVY, relief="flat", highlightthickness=2,
                           highlightcolor=BLUE, highlightbackground="#b4c6e6", justify="center")
        self.ip.bind("<Return>", lambda _: self.connect())

    def window(self, widget, x, y, width, height, font=14):
        v = self.v
        widget.configure(font=(FONT, -v.px(font), "bold"))
        v.body.create_window(v.px(x), v.px(y), anchor="nw", window=widget,
                             width=v.px(width), height=v.px(height))

    def link(self):
        self.open.configure(state="disabled" if self.v.action else "normal", disabledforeground=SOFT)
        self.window(self.open, self.v.width - 134, 6, 118, 43)

    def controls(self):
        if self.v.action:
            return ()
        if self.mode == "add":
            return self.back, self.register
        if self.mode == "remove":
            return self.back, self.remove
        if self.nodes is None:
            return self.back, self.refresh
        self.start.configure(state="normal" if self.nodes else "disabled",
                             bg=BLUE if self.nodes else "#dee4ee", disabledforeground="#6b7990")
        self.add.configure(bg=SOFT if self.nodes else BLUE, fg=TEXT if self.nodes else "white")
        return self.back, self.add, self.start

    def enter(self):
        if self.v.action:
            return
        self.active, self.mode, self.notice = True, "home", ""
        self.nodes = self.last = None
        self.fresh = False
        self.v.request("nodes")

    def leave(self):
        if self.v.action:
            return
        self.active = self.mode != "home"
        self.mode, self.notice = "home", ""
        self.v.render(reveal=True)

    def add_node(self):
        self.mode, self.notice = "add", ""
        self.ip.delete(0, "end")
        self.v.render(reveal=True)
        self.ip.focus_set()

    def connect(self):
        if self.mode != "add" or self.v.action:
            return
        try:
            address = IPv4Address(self.ip.get().strip())
            if not any(address in net for net in NETWORKS):
                raise ValueError
        except ValueError:
            self.v.failed("子機に表示された Wi-Fi の IPv4 アドレスを入力してください。")
            self.ip.focus_set()
            return
        self.notice, self.event = "", {}
        self.v.request(f"pair {address}")

    def confirm(self, slot):
        self.selected = next(n for n in self.nodes if n["slot"] == slot)
        self.mode, self.notice = "remove", ""
        self.v.render(reveal=True)

    def forget(self):
        if self.mode == "remove" and self.selected:
            self.v.request(f"remove {self.selected['slot']}")

    def compare(self):
        if self.nodes and not self.v.action:
            self.notice, self.event, self.fresh = "", {}, False
            self.v.request("compare")

    def failed(self, message):
        self.notice, self.notice_color = str(message), RED
        self.event, self.fresh = {}, False

    def receive(self, data):
        state, action = data["status"], self.v.action
        if state == "error":
            self.failed(data.get("error") or "操作に失敗しました。")
        elif state == "cancelled" and action in ("cancel", "compare", "pair"):
            self.notice, self.notice_color = "中止しました。", TEXT
        elif state == "nodes" and action in ("nodes", "pair", "remove", "cancel"):
            nodes = data.get("nodes")
            if (not isinstance(nodes, list)
                    or not all(readable_node(n) and type(n.get("slot")) is int
                               and n["slot"] in self.detach for n in nodes)
                    or len({n["slot"] for n in nodes}) != len(nodes)):
                self.failed("登録した端末の情報を読み取れませんでした。")
            else:
                self.nodes, self.mode, self.fresh = nodes, "home", False
                self.last = data.get("last") if readable_result(data.get("last")) else None
                self.notice = {"pair": "子機を登録しました。", "remove": "登録を解除しました。"}.get(action, "")
                self.notice_color = TEXT
        elif state == "pairing" and action == "pair":
            code = data.get("code")
            if isinstance(code, str) and len(code) == 8 and code.isdecimal():
                self.event = data
                return True
            self.v.client.send("cancel")
            self.failed("確認コードを読み取れませんでした。もう一度お試しください。")
        elif state == "comparing" and action == "compare":
            if (data.get("phase") not in ("prepare", "solo", "team")
                    or not all(number(data.get(k, 0)) for k in ("completed", "total", "elapsed"))):
                return False
            self.event = data
            return True
        elif state == "compared" and action in ("compare", "cancel"):
            if readable_result(data.get("result")):
                self.last, self.fresh = data["result"], True
            else:
                self.failed("比較結果を読み取れませんでした。")
        else:
            return False  # Delayed reply to a previous action.
        self.event, self.v.action = {}, None
        return True

    def setup(self, y):
        v = self.v
        width = v.width - 64
        v.text(32, y+12, "子機の準備", 15, NAVY, True)
        top = y
        y += 44
        y += v.text(32, y, "同じ Wi-Fi に接続し、子機の Termux で Aurora のフォルダーを開きます。", 14,
                    width=width) + 10
        y += v.text(32, y, "bash start.sh cluster worker", 14, TEXT, True, width=width) + 10
        note = ("子機に表示された IP アドレスを上の欄に入力してください。" if self.mode == "add" else
                "「端末追加」を押して、子機に表示された IP アドレスを入力してください。")
        y += v.text(32, y, note, 13, GRAY, width=width) + 14
        v.card(top, y)
        return y

    def pairing(self):
        v = self.v
        code = self.event.get("code")
        v.text(18, 11, "子機を追加", 21, NAVY, True)
        if not code:
            v.text(32, 75, "子機に接続しています…", 17, NAVY, True)
            return 140, 0
        v.card(55, 174, NAVY)
        v.text(32, 69, "子機で入力する確認コード", 14, AQUA, True)
        v.text(32, 95, code, 35, "white", True)
        y = 194
        y += v.text(20, y, "60秒以内に、子機の Termux にこの8桁を入力して Enter を押してください。",
                    15, width=v.width - 40)
        return y, 55 if v.height < v.px(174) else 0

    def progress(self):
        v, e = self.v, self.event
        label = {"prepare": "端末の準備", "solo": "1 / 2  この端末のみ", "team": "2 / 2  分散計算"}
        phase = e.get("phase", "prepare")
        done, total = e.get("completed", 0), e.get("total", 0)
        v.card(55, 210, NAVY)
        v.text(32, 69, label[phase], 16, AQUA, True)
        v.text(v.width - 32, 70, f"{e.get('elapsed', 0):.1f} 秒", 13, "white", False, True)
        fraction = min(1, done / total) if total else 0
        for part, color in ((1, "#3f567d"), (fraction, AQUA)):
            if part:
                v.body.create_line(v.px(35), v.px(126), v.px(35 + (v.width - 70) * part),
                                   v.px(126), fill=color, width=v.px(7), capstyle="round")
        unit = "台" if phase == "prepare" else "回"
        detail = f"{done:,} / {total:,} {unit}" if total else "接続しています…"
        v.text(32, 152, detail, 14, "white")
        if total:
            v.text(v.width-32, 152, f"{fraction:.0%}", 14, AQUA, True, True)
        h = v.text(18, 226, "すべての端末で画面を点けたままお待ちください。", 14, GRAY, width=v.width-36)
        return 226 + h, 55 if v.height < v.px(210) else 0

    def result(self, y):
        v, result = self.v, self.last
        n = len(result["rows"])
        solo, team = result["solo"], result["team"]
        delta = solo - team
        change = "同じ時間" if abs(delta) < .005 else f"{abs(delta):.2f} 秒" + ("短縮" if delta > 0 else "増加")
        accent = AQUA if delta >= 0 else "#ffb6b5"
        v.text(32, y+10, "今回の結果" if self.fresh else "前回の結果", 13, SUBTLE, True)
        v.text(v.width-32, y+10, result["date"], 12, SUBTLE, False, True)
        v.text(32, y+32, f"{result['speedup']:.2f} 倍", 27, "white", True)
        v.text(v.width-32, y+46, change, 14, accent, True, True)
        for i, (label, value, color) in enumerate((("単体", solo, SUBTLE), (f"{n}台", team, accent))):
            top = y + 86 + i * 29
            v.text(32, top, label, 13, "white")
            v.text(v.width-32, top, f"{value:.2f} 秒", 13, "white", True, True)
            end = 76 + (v.width - 192) * value / max(solo, team)
            v.body.create_line(v.px(76), v.px(top+11), v.px(end), v.px(top+11),
                               width=v.px(8), fill=color, capstyle="round")
        note = f"各 {result['total']:,} 回の行列積。通信・検算込み"
        height = v.text(32, y+148, note, 12, SUBTLE, width=v.width-64)
        v.card(y, y + 162 + height, NAVY)
        y += 174 + height
        v.text(18, y, "端末ごとの分担", 14, NAVY, True)
        y += 30
        top = y
        for i, row in enumerate(result["rows"]):
            label = row["model"] if i else "この端末"
            v.text(v.width-32, y+7, f"{row['count']:,} 回", 13, NAVY, True, True)
            y += v.text(32, y+7, label, 13, NAVY, True, width=v.width - 156) + 9
            v.text(v.width-32, y, f"{row['gflops']:,.1f} GFLOPS", 12, TEXT, False, True)
            y += v.text(32, y, row["ip"] if i else row["model"], 12, GRAY, width=v.width - 176) + 2
        v.card(top, y+7)
        y += 18
        return y + v.text(18, y, "GFLOPS は準備中に測った値で、子機は通信時間を含みます。",
                          12, GRAY, width=v.width-36) + 12

    def registered(self, y):
        v = self.v
        v.text(18, y, "登録済みの子機", 15, NAVY, True)
        y += 32
        for item in self.nodes:
            top = y
            y += v.text(32, y+9, item["model"], 15, NAVY, True, width=v.width-142) + 11
            y += v.text(32, y, item["ip"], 12, GRAY) + 3
            y += v.text(32, y, item["gpu"], 13, TEXT, width=v.width-64) + 12
            self.window(self.detach[item["slot"]], v.width-92, top+8, 60, 44)
            v.card(top, y)
            y += 10
        y += v.text(18, y, "比較中はすべての子機で worker を起動したままにしてください。",
                    12, GRAY, width=v.width-36)
        return y

    def render(self):
        v = self.v
        if v.action == "pair":
            return self.pairing()
        heading = {"home": "分散比較", "add": "子機を追加", "remove": "登録の解除"}[self.mode]
        v.text(18, 11, heading, 21, NAVY, True)
        if self.nodes is not None:
            v.text(v.width-18, 19, f"登録 {len(self.nodes)} / 7台", 13, GRAY, True, True)
        if v.action == "compare":
            return self.progress()
        if v.action:
            message = "中止しています…" if v.action == "cancel" else "読み込んでいます…"
            v.text(18, 72, message, 15, GRAY)
            return 120, 0
        y = 55
        if self.mode == "add":
            v.text(18, y, "子機の IP アドレス", 14, NAVY, True)
            self.window(self.ip, 18, 87, v.width - 36, 48, 19)
            y = 144
            y += v.text(18, y, "例  192.168.1.8", 13, GRAY) + 9
        if self.notice:
            y += v.text(18, y, self.notice, 14, self.notice_color, True, width=v.width - 36) + 12
        if self.mode == "add":
            return self.setup(y), 72 if v.height < v.px(144) else 0
        if self.mode == "remove":
            subject = self.selected["model"] + "（" + self.selected["ip"] + "）"
            y += v.text(18, y, subject + " の登録を解除しますか？", 16, NAVY, True, width=v.width-36) + 15
            y += v.text(18, y, "再登録には子機での確認が必要です。", 14, GRAY, width=v.width-36)
            return y, 0
        if self.last:
            y = self.result(y)
        elif self.nodes is not None:
            copy = "この端末だけで計算した後、全台で同じ量の計算を分担します。"
            y += v.text(18, y, copy, 15, NAVY, True, width=v.width-36) + 8
            y += v.text(18, y, "FP32 行列積の所要時間を比べます。通信と検算を含み、接続と準備の時間を除きます。",
                        13, GRAY, width=v.width-36) + 18
        if self.nodes is not None:
            y = self.registered(y) if self.nodes else self.setup(y)
        return y, 0
