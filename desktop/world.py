"""Aurora World: offline exploration and a resident sharing one local Qwen bridge."""
import os
from pathlib import Path
from time import monotonic
import tkinter as tk
from tkinter import messagebox

from layout import profile
from prompt_client import PromptClient
from world_state import (Store, advance, bounded_text, choices, dungeon_prompt, fresh_game,
                         fresh_memory, resident_prompt, scene, validate_game, validate_memory)

BG, PANEL, INK, MUTED, GOLD, BLUE, MINT = (
    "#111b31", "#202d46", "#f4f6fc", "#a1b2ce", "#f2cd81", "#5977ba", "#8ee7d0")
FONT = "Noto Sans CJK JP"


class WorldClient(PromptClient):
    text_actions = ("world",)

    def __init__(self, directory):
        if directory:
            os.environ["AURORA_QWEN"] = directory
        super().__init__("qwen", 3072)


class AI:
    """Single outstanding turn; route text to its original view/revision only."""
    def __init__(self, directory, factory=WorldClient, now=monotonic):
        self.directory, self.factory, self.now = directory, factory, now
        self.client = None
        self.pending = None
        self.status = "AI 未接続。再確認でローカル Qwen に接続"
        self.ready = False
        self.text = ""
        self.deadline = 0

    def disconnect(self):
        if self.client is not None:
            self.client.send("close")
            self.client.close()
        self.client = None
        self.pending = None
        self.ready = False
        self.text = ""

    def connect(self):
        self.disconnect()
        self.client = self.factory(self.directory)
        if self.client.busy:
            self.status = "別の Qwen 画面を閉じて再確認。探索は続けられます。"
        elif not self.client.send("status"):
            self.status = "Qwen に接続できません。Aurora を再起動してください。"
        else:
            self.pending = ("status", 0)
            self.deadline = self.now() + 15
            self.status = "ローカル AI を確認中…"
            return
        self.disconnect()

    def request(self, target, revision, prompt):
        if self.pending:
            self.status = "AI 生成中。現在の処理が終わってからお試しください。"
            return False
        if not self.ready or not self.client:
            self.status = "AI 未接続。再確認してください。探索・記憶は利用できます。"
            return False
        if not self.client.send("world", prompt):
            self.disconnect()
            self.status = "AI への送信に失敗。再確認してください。"
            return False
        self.pending = (target, revision)
        self.text = ""
        self.deadline = self.now() + 150
        self.status = "Qwen 生成中… 画面切替・探索は可能"
        return True

    def cancel(self):
        if self.pending and self.pending[0] != "status" and self.client:
            self.client.send("cancel")
            self.status = "中止しました。AI を再確認できます。"
            self.disconnect()  # New session id; discard late replies.

    def poll(self):
        """Return completed original target, revision and plain text."""
        if not self.client:
            return None
        result = None
        for event in self.client.poll():
            if not self.pending:
                continue
            kind = event["status"]
            target, revision = self.pending
            if kind == "ready" and target == "status":
                self.ready = True
                self.pending = None
                self.status = "Qwen 接続済み • 端末内のみ"
            elif kind in ("error", "missing", "cancelled"):
                self.pending = None
                self.text = ""
                if kind == "missing":
                    self.ready = False
                    self.status = "初回のみ Termux で aurora llm setup"
                elif kind == "cancelled":
                    self.status = "AI の生成を中止しました"
                else:
                    self.status = bounded_text(event.get("message") or "AI の応答エラー", 100)
                    if target == "status":
                        self.ready = False
            elif kind == "delta" and target != "status":
                piece = event.get("text")
                if isinstance(piece, str):
                    self.text = (self.text + piece)[:1600]
                self.deadline = self.now() + 150
            elif kind == "done" and target != "status":
                result = (target, revision, bounded_text(self.text, 1000))
                self.pending = None
                self.text = ""
                self.status = "Qwen 生成完了 • 端末内のみ"
        if self.pending and self.now() >= self.deadline:
            self.disconnect()
            self.status = "AI がタイムアウト。再確認できます。セーブはそのままです。"
        return result


class World:
    def __init__(self, root, ai, folder=None):
        self.root, self.ai = root, ai
        folder = folder or Path.home() / ".local/share/aurora/world"
        self.game_store = Store(folder, "dungeon.json", validate_game, fresh_game)
        self.memory_store = Store(folder, "resident.json", validate_memory, fresh_memory)
        self.game = self.game_store.load()
        self.game_store.save(self.game)
        self.memory = self.memory_store.load()
        self.memory["visits"] = min(10**9, self.memory["visits"] + 1)
        self.memory_store.save(self.memory)
        self.resident_revision = 0
        self.narration = ""
        self.resident_reply = self.greeting()
        self.view, self.pinned = "dungeon", False
        self.last_status = ""
        self.dpi = int(os.environ.get("AURORA_DPI", "110"))
        root.tk.call("tk", "scaling", self.dpi / 72)
        sw, sh = root.winfo_screenwidth(), root.winfo_screenheight()
        view = profile(sw, sh, self.dpi)
        # Keep controls visible on Fold's outer display and with the IME up.
        w = min(round(575 * view.scale), sw - 14)
        h = min(round(600 * view.scale), max(240, sh - view.bar - 85))
        self.normal_geometry = f"{w}x{h}"
        root.geometry(self.normal_geometry)
        root.minsize(min(w, 280), min(h, 270))
        root.title("Aurora World")
        root.configure(bg=BG)
        root.protocol("WM_DELETE_WINDOW", self.close)
        root.bind("<Control-w>", self.close)
        root.bind("<Configure>", self.resized)

        head = tk.Frame(root, bg=BG)
        head.pack(fill="x", padx=12, pady=(8, 4))
        tk.Label(head, text="✦  AURORA WORLD", fg=MINT, bg=BG,
                 font=(FONT, 14, "bold")).pack(side="left")
        self.pin = self.button(head, "常駐", self.toggle_pin, PANEL)
        self.pin.pack(side="right")

        tabs = tk.Frame(root, bg=BG)
        tabs.pack(fill="x", padx=10, pady=(0, 4))
        self.dungeon_tab = self.button(tabs, "AI ダンジョン", lambda: self.select("dungeon"))
        self.resident_tab = self.button(tabs, "AI 住人・ミカ", lambda: self.select("resident"))
        self.dungeon_tab.pack(side="left", fill="x", expand=True, padx=2)
        self.resident_tab.pack(side="left", fill="x", expand=True, padx=2)

        toolbar = tk.Frame(root, bg=BG)
        toolbar.pack(side="bottom", fill="x", padx=10, pady=(0, 6))
        self.status_label = tk.Label(toolbar, text="", bg=BG, fg=MUTED, anchor="w", justify="left",
                                     font=(FONT, 10))
        self.status_label.pack(fill="x")
        self.status_label.bind("<Configure>", lambda e: self.status_label.configure(wraplength=e.width))
        actions = tk.Frame(toolbar, bg=BG)
        actions.pack(fill="x")
        self.button(actions, "AI 再確認", self.connect, PANEL).pack(side="left", fill="x", expand=True, padx=2)
        self.button(actions, "中止 / 解放", self.release_ai, PANEL).pack(side="left", fill="x", expand=True, padx=2)
        self.save_label = tk.Label(root, text="", bg=BG, fg=MUTED, anchor="w", font=(FONT, 10))
        self.save_label.pack(side="bottom", fill="x", padx=12)
        self.body = tk.Frame(root, bg=PANEL, bd=0)
        self.body.pack(fill="both", expand=True, padx=12, pady=(0, 4))
        self.build_dungeon()
        self.ai.connect()
        self.timer = root.after(100, self.poll)
        self.refresh_status()

    def button(self, parent, label, callback, color=BLUE):
        return tk.Button(parent, text=label, command=callback, font=(FONT, 11, "bold"),
                         bg=color, fg=INK, activebackground="#344d79", activeforeground=INK,
                         bd=0, relief="flat", padx=6, pady=4, wraplength=160)

    def clear_body(self):
        for child in self.body.winfo_children():
            child.destroy()

    def select(self, target):
        if self.view == target:
            return
        self.view = target
        if target == "dungeon":
            self.build_dungeon()
        else:
            self.build_resident()
        self.refresh_status()

    def tabs(self):
        self.dungeon_tab.configure(bg=BLUE if self.view == "dungeon" else PANEL)
        self.resident_tab.configure(bg=BLUE if self.view == "resident" else PANEL)

    def text_area(self, text):
        frame = tk.Frame(self.body, bg=PANEL)
        self.text = tk.Text(frame, bg=PANEL, fg=INK, wrap="char", font=(FONT, 12),
                            bd=0, padx=6, pady=4, height=3, state="disabled")
        scroll = tk.Scrollbar(frame, command=self.text.yview)
        self.text.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.text.pack(side="left", fill="both", expand=True)
        frame.pack(fill="both", expand=True, padx=8, pady=3)
        self.set_text(text)

    def set_text(self, text):
        self.text.configure(state="normal")
        self.text.delete("1.0", "end")
        self.text.insert("end", text)
        self.text.configure(state="disabled")

    def build_dungeon(self):
        self.clear_body()
        self.tabs()
        name, _, _, _ = scene(self.game)
        g = self.game
        tk.Label(self.body, text=f"FLOOR {g['floor']}  •  {name}", bg=PANEL, fg=GOLD,
                 anchor="w", font=(FONT, 14, "bold")).pack(fill="x", padx=12, pady=(5, 0))
        tk.Label(self.body, text=f"HP {g['hp']}/10　 GOLD {g['gold']}　 遺物 {g['relics']}",
                 bg=PANEL, fg=MINT, anchor="w", font=(FONT, 11)).pack(fill="x", padx=12)
        self.canvas = tk.Canvas(self.body, bg=PANEL, height=74, highlightthickness=0)
        self.canvas.pack(fill="x", padx=10)
        self.canvas.configure(height=52 if self.root.winfo_height() < 420 else 74)
        self.canvas.bind("<Configure>", lambda _: self.map_art())
        row = tk.Frame(self.body, bg=PANEL)
        row.pack(side="bottom", fill="x", padx=8, pady=(3, 8))
        for i, label in enumerate(choices(g)):
            self.button(row, label, lambda j=i: self.move(j)).pack(side="left", fill="x", expand=True, padx=2)
        tools = tk.Frame(self.body, bg=PANEL)
        tools.pack(side="bottom", fill="x", padx=8)
        self.button(tools, "AI で情景描写", self.describe, "#354665").pack(side="left", fill="x", expand=True, padx=2)
        self.button(tools, "住人に思い出を渡す", self.remember_event, "#354665").pack(side="left", fill="x", expand=True, padx=2)
        self.text_area(self.dungeon_text())

    def resized(self, event):
        if event.widget is self.root and self.view == "dungeon" and hasattr(self, "canvas"):
            if self.canvas.winfo_exists():
                desired = 36 if event.height < 400 else 74
                if int(self.canvas.cget("height")) != desired:
                    self.canvas.configure(height=desired)

    def map_art(self):
        c, g = self.canvas, self.game
        w, h = c.winfo_width(), c.winfo_height()
        if w < 20 or h < 20:
            return
        c.delete("all")
        _, _, color, _ = scene(g)
        c.create_rectangle(1, 1, w-1, h-1, fill=color, outline="#536582")
        for i in range(8):
            x = (i*79 + 19) % w
            y = (i*17 + 5) % max(1, h//2)
            c.create_oval(x, y, x+3, y+3, fill=GOLD, outline="")
        for i in range(4):
            x = w*(i+1)/5
            y = h*.69
            if i < 3:
                c.create_line(x, y, w*(i+2)/5, y, width=3, fill="#91a8c1" if i < g["step"] else "#4a627e")
            fill = MINT if i == g["step"] else ("#6c92a0" if i < g["step"] else BG)
            c.create_oval(x-10, y-10, x+10, y+10, fill=fill, outline=INK if i == g["step"] else "#7092a4")
            c.create_text(x, y, text=str(i+1) if i < 3 else "★", fill=BG if i <= g["step"] else INK,
                          font=(FONT, 9, "bold"))

    def dungeon_text(self):
        name, setting, _, _ = scene(self.game)
        return f"{setting}\n\n{self.game['last_event']}" + (
            "\n\n✦ Qwen の物語\n" + self.narration if self.narration else "")

    def move(self, choice):
        self.game = advance(self.game, choice)
        self.game_store.save(self.game)
        self.narration = ""
        self.build_dungeon()
        if self.ai.ready and not self.ai.pending:
            self.describe()
        self.refresh_status()

    def describe(self):
        self.ai.request("dungeon", self.game["turns"], dungeon_prompt(self.game))
        self.refresh_status()

    def greeting(self):
        memory = self.memory["memory"]
        if memory:
            return f"おかえり。預けてくれた思い出、ちゃんと残っているよ。\n「{memory}」"
        return "こんにちは、ぼくはミカ。ここは君の端末の中だけの場所。冒険の話を聞かせてね。"

    def remember_event(self):
        if not messagebox.askyesno("思い出を渡す", "今の冒険の出来事をミカの記憶として保存しますか？",
                                    parent=self.root):
            return
        self.save_memory(self.game["last_event"])
        self.select("resident")

    def build_resident(self):
        self.clear_body()
        self.tabs()
        header = tk.Frame(self.body, bg=PANEL)
        header.pack(fill="x", padx=8, pady=(4, 0))
        avatar = tk.Canvas(header, width=66, height=62, bg=PANEL, highlightthickness=0)
        avatar.pack(side="left")
        avatar.create_oval(4, 2, 62, 60, fill="#31436b", outline="#72b8c9", width=2)
        avatar.create_polygon(33, 7, 41, 20, 54, 25, 44, 36, 47, 50, 33, 44, 19, 50, 22, 36, 12, 25, 25, 20,
                              fill=GOLD, outline="#f9e6bd")
        avatar.create_oval(25, 27, 30, 32, fill=BG, outline="")
        avatar.create_oval(36, 27, 41, 32, fill=BG, outline="")
        avatar.create_arc(29, 30, 37, 38, start=190, extent=160, style="arc", outline=BG, width=2)
        tk.Label(header, text=f"ミカ  ✦  {self.memory['visits']} 回目の訪問", bg=PANEL, fg=GOLD,
                 font=(FONT, 12, "bold"), anchor="w").pack(side="left", fill="x", expand=True)
        footer = tk.Frame(self.body, bg=PANEL)
        footer.pack(side="bottom", fill="x", padx=8, pady=6)
        self.entry = tk.Entry(footer, bg="#293951", fg=INK, insertbackground=INK,
                              relief="flat", font=(FONT, 12))
        self.entry.pack(fill="x", ipady=5, pady=2)
        self.entry.bind("<Return>", lambda _: self.speak())
        row = tk.Frame(footer, bg=PANEL)
        row.pack(fill="x")
        self.button(row, "話す", self.speak).pack(side="left", fill="x", expand=True, padx=2)
        self.button(row, "覚えて", self.remember_text, "#354665").pack(side="left", fill="x", expand=True, padx=2)
        self.button(row, "記憶を消す", self.forget, "#354665").pack(side="left", fill="x", expand=True, padx=2)
        self.text_area(self.resident_reply + "\n\n会話は保存しません。「覚えて」を押した内容だけ端末内に保存します。")

    def save_memory(self, text):
        text = bounded_text(text, 240)
        if not text:
            return
        self.resident_revision += 1
        self.memory["memory"] = text
        self.memory_store.save(self.memory)
        self.resident_reply = f"思い出を預かったよ。\n「{text}」"
        if self.view == "resident":
            self.set_text(self.resident_reply)
        self.refresh_status()

    def remember_text(self):
        text = self.entry.get()
        if text.strip():
            self.save_memory(text)
            self.entry.delete(0, "end")

    def forget(self):
        if messagebox.askyesno("記憶を消す", "ミカに預けた思い出だけ消しますか？", parent=self.root):
            self.resident_revision += 1
            self.memory["memory"] = ""
            self.memory_store.save(self.memory)
            self.resident_reply = self.greeting()
            self.set_text(self.resident_reply)
            self.refresh_status()

    def speak(self):
        text = bounded_text(self.entry.get(), 240)
        if not text:
            return
        if self.ai.pending:
            self.ai.status = "AI 生成中。終わってから話しかけてください。"
            self.refresh_status()
            return
        rev = self.resident_revision + 1
        if self.ai.request("resident", rev, resident_prompt(self.memory, text)):
            self.resident_revision = rev
            self.entry.delete(0, "end")
            self.resident_reply = "ミカは少し考えています…"
        else:
            self.resident_reply = self.greeting() + "\n\nAI 未接続時は、保存した記憶だけを表示します。"
        self.set_text(self.resident_reply)
        self.refresh_status()

    def toggle_pin(self):
        self.pinned = not self.pinned
        self.root.attributes("-topmost", self.pinned)
        self.pin.configure(text="常駐解除" if self.pinned else "常駐")
        if self.pinned:
            self.normal_geometry = self.root.geometry()
            self.select("resident")
            w = min(self.root.winfo_screenwidth()-14, 360)
            h = min(self.root.winfo_screenheight()-50, 430)
            self.root.geometry(f"{w}x{h}")
        else:
            self.root.geometry(self.normal_geometry)
        # No background inference; the resident is visible while Aurora runs.

    def connect(self):
        if not self.ai.pending:
            self.ai.connect()
        self.refresh_status()

    def release_ai(self):
        self.ai.disconnect()
        self.ai.status = "AI を解放しました。他の Qwen 画面を開けます。"
        if self.view == "resident" and self.resident_reply.endswith("考えています…"):
            self.resident_reply = self.greeting()
            self.set_text(self.resident_reply)
        self.refresh_status()

    def poll(self):
        result = self.ai.poll()
        if result:
            target, revision, text = result
            if target == "dungeon" and revision == self.game["turns"] and text:
                self.narration = text
                if self.view == "dungeon":
                    self.set_text(self.dungeon_text())
            elif target == "resident" and revision == self.resident_revision and text:
                self.resident_reply = text
                if self.view == "resident":
                    self.set_text(text)
        elif not self.ai.pending and self.resident_reply.endswith("考えています…"):
            self.resident_reply = self.greeting()
            if self.view == "resident":
                self.set_text(self.resident_reply)
        self.refresh_status()
        self.timer = self.root.after(100, self.poll)

    def refresh_status(self):
        status = self.ai.status
        if status != self.last_status:
            self.status_label.configure(text=status)
            self.last_status = status
        error = self.game_store.error if self.view == "dungeon" else self.memory_store.error
        self.save_label.configure(text=error or "端末内に自動保存 • ネット不要", fg=GOLD if error else MUTED)

    def close(self, _=None):
        self.root.after_cancel(self.timer)
        self.ai.disconnect()
        self.root.destroy()
        return "break"


def main():
    # A second application must not share the save file or the output pipe.
    import fcntl
    folder = Path.home() / ".local/share/aurora/world"
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    with (folder / "window.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return
        root = tk.Tk(className="AuroraWorld")
        world = World(root, AI(os.environ.get("AURORA_QWEN", "")), folder)
        try:
            root.mainloop()
        finally:
            world.ai.disconnect()


if __name__ == "__main__":
    main()
