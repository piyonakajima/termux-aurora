"""Aurora Qwen. The Termux host owns the model and conversation context."""
import os
from time import monotonic
import tkinter as tk

from layout import profile
from qwen_client import QwenClient

FONT = "Noto Sans CJK JP"
BG, INK, MUTED = "#f1f4fb", "#182745", "#506587"
BLUE, SOFT, NAVY = "#2859ce", "#e1eaff", "#152c59"
VIOLET, TEAL, RED = "#5842ba", "#076a68", "#ad2e3a"
SETUP = "aurora llm setup"
LIMIT = 3072  # UTF-8 bytes, including line breaks.
TIMEOUT = {"status": 15, "ask": 150, "cancel": 15, "clear": 15}
DISCONNECTED = "Termux と接続できません。Aurora を起動し直してください。"


class Chat:
    def __init__(self, root, client):
        self.root, self.client = root, client
        self.action = self.timer = None
        self.answer = self.note = ""
        self.connected = self.has_turn = self.missing = False
        self.dpi = int(os.environ.get("AURORA_DPI", "110"))
        root.tk.call("tk", "scaling", self.dpi / 72)
        sw, sh = root.winfo_screenwidth(), root.winfo_screenheight()
        view = profile(sw, sh, self.dpi)
        w = min(round(580 * view.scale), sw - 20)
        h = min(round(680 * view.scale), max(164, sh - view.bar - round(138 * view.scale)))
        root.title("Aurora Qwen")
        root.geometry(f"{w}x{h}")
        root.minsize(min(w, 268), min(h, 164))
        root.configure(bg=BG)
        root.protocol("WM_DELETE_WINDOW", self.close)
        root.bind("<Control-w>", self.close)
        root.bind("<Escape>", self.escape)

        def button(label, callback, bg, fg):
            widget = tk.Button(root, text=label, command=callback, bg=bg, fg=fg, padx=0, pady=0,
                               activebackground="#2146a4", activeforeground="white", bd=0,
                               relief="flat", highlightcolor=BLUE, highlightbackground=bg,
                               highlightthickness=1, disabledforeground="#91a0bc")
            widget.bind("<Return>", lambda _: widget.invoke())
            return widget

        self.header = tk.Frame(root, bg=NAVY)
        self.title = tk.Label(root, text="Qwen3.5-2B", bg=NAVY, fg="white", anchor="w")
        self.mode = tk.Label(root, text="この端末で実行", bg=NAVY, fg="#8ef5d7", anchor="w")
        self.new = button("新しい会話", self.clear, "#29447e", "white")
        self.log = tk.Text(root, wrap="char", bg="white", fg=INK, bd=0, highlightthickness=0,
                           exportselection=False, state="disabled", selectbackground="#bed7ff",
                           selectforeground=INK, cursor="xterm", takefocus=0)
        self.scroll = tk.Scrollbar(root, command=self.log.yview, takefocus=0)
        self.log.configure(yscrollcommand=self.scroll.set)
        self.notice = tk.Label(root, text="", bg=BG, fg=MUTED, anchor="w")
        self.copy = button("回答をコピー", self.copy_text, SOFT, BLUE)
        self.editor = tk.Text(root, wrap="char", bg="white", fg=INK, bd=0, highlightthickness=2,
                              highlightbackground="#c7d4ec", highlightcolor=BLUE, insertbackground=BLUE,
                              exportselection=False)
        self.editor.bind("<Return>", self.submit)
        self.editor.bind("<Shift-Return>", self.newline)
        self.editor.bind("<KP_Enter>", self.submit)
        # Local bindings run before Tk's optional Emacs-style Cut action.
        self.editor.bind("<Control-w>", self.close)
        self.log.bind("<Control-w>", self.close)
        self.primary = button("送信", self.go, BLUE, "white")
        self.resize(w, h)
        root.bind("<Configure>", self.configured)
        self.check()

    def configured(self, event):
        if event.widget is self.root and (event.width, event.height) != self.dimensions:
            self.resize(event.width, event.height)

    def resize(self, width, height):
        self.dimensions = width, height
        view = profile(self.root.winfo_screenwidth(), self.root.winfo_screenheight(), self.dpi)
        scale = min(view.scale, width / 288, max(.82, height / 295))

        def px(n):
            return round(n * scale)

        def font(size, weight="normal"):
            return FONT, -px(size), weight

        def place(widget, x, y, w, h):
            widget.place(x=px(x), y=px(y), width=px(w), height=px(h))

        w, h = width / scale, height / scale
        self.narrow = w < 410
        small = h < 330
        top, footer = (44, 91) if small else (68, 126)
        place(self.header, 0, 0, w, top)
        self.title.configure(font=font(18, "bold"))
        self.mode.configure(font=font(12))
        place(self.title, 16, 6, w-150, 32)
        if small:
            self.mode.place_forget()
        else:
            place(self.mode, 16, 36, w-150, 23)
        self.new.configure(font=font(13, "bold"))
        place(self.new, w-125, (top-36)/2, 110, 36)
        place(self.log, 0, top, w-15, h-top-footer)
        place(self.scroll, w-15, top, 15, h-top-footer)
        self.log.configure(font=font(15), padx=px(18), pady=px(13), spacing2=px(4))
        self.log.tag_configure("title", font=font(19, "bold"), foreground=NAVY, spacing3=px(10))
        self.log.tag_configure("hint", font=font(14), foreground=MUTED, spacing3=px(10))
        self.log.tag_configure("example", font=font(14, "bold"), foreground=BLUE, spacing1=px(8))
        self.log.tag_configure("you", font=font(13, "bold"), foreground=BLUE,
                               spacing1=px(10), spacing3=px(3))
        self.log.tag_configure("question", background="#eef4ff", spacing1=px(6), spacing3=px(6))
        self.log.tag_configure("model", font=font(13, "bold"), foreground=VIOLET,
                               spacing1=px(15), spacing3=px(4))
        self.log.tag_configure("error", font=font(14), foreground=RED, spacing1=px(7))
        self.notice.configure(font=font(12))
        self.copy.configure(font=font(12, "bold"))
        place(self.notice, 14, h-footer+6, w-145, 32)
        place(self.copy, w-125, h-footer+6, 110, 32)
        editor_h = footer - 56
        self.editor.configure(font=font(15), padx=px(9), pady=px(3 if small else 7))
        self.primary.configure(font=font(15, "bold"))
        place(self.editor, 14, h-editor_h-11, w-123, editor_h)
        place(self.primary, w-99, h-editor_h-11, 85, editor_h)
        self.feedback(self.note)

    def feedback(self, note="", color=MUTED):
        self.note = note
        hint = "Enter で送信" if self.narrow else "Enter で送信　Shift + Enter で改行"
        self.notice.configure(text=note or hint, fg=color)

    def controls(self):
        busy = self.action is not None
        waiting = busy and self.action != "ask"
        stop = self.action in ("ask", "cancel")
        label = "中止" if stop else ("送信" if self.connected else "再確認")
        bg = RED if stop else BLUE
        self.primary.configure(text=label, state="disabled" if waiting else "normal",
                               bg=bg, highlightbackground=bg)
        self.new.configure(state="normal" if self.connected and self.has_turn and not busy else "disabled")
        self.copy.configure(text="コマンドをコピー" if self.missing else "回答をコピー",
                            state="normal" if self.missing or self.answer else "disabled")
        self.editor.configure(state="normal" if self.connected else "disabled")

    def write(self, text, tag="", reset=False):
        follow = reset or self.log.yview()[1] >= .995
        self.log.configure(state="normal")
        if reset:
            self.log.delete("1.0", "end")
        self.log.insert("end", text, tag)
        self.log.configure(state="disabled")
        if follow:
            self.log.see("end")

    def welcome(self):
        self.write("この端末でチャット\n", "title", reset=True)
        self.write("会話はこのウインドウを閉じると消えます。質問を入力するか、例文を選んでください。\n", "hint")
        for index, prompt in enumerate(("日本語で簡単に自己紹介して。", "次のメモを3行に要約して。\n")):
            tag = f"sample{index}"
            self.write(prompt.rstrip() + "\n", ("example", tag))
            self.log.tag_bind(tag, "<Button-1>", lambda _, text=prompt: self.fill(text))

    def fill(self, text):
        if self.connected and not self.editor.get("1.0", "end-1c").strip():
            self.editor.insert("1.0", text)
            self.editor.focus_set()

    def send(self, action, text=""):
        sent = self.client.send(action, text) if text else self.client.send(action)
        if not sent:
            self.failed(DISCONNECTED, offline=True)
            return False
        self.action = action
        self.deadline = monotonic() + TIMEOUT[action]
        if not self.timer:
            self.timer = self.root.after(70, self.poll)
        return True

    def check(self):
        self.feedback("準備を確認中…")
        self.send("status")
        self.controls()

    def newline(self, _):
        if self.connected:
            self.editor.insert("insert", "\n")
        return "break"

    def submit(self, _=None):
        if self.connected and not self.action:
            text = self.editor.get("1.0", "end-1c").strip()
            if not text:
                self.feedback("質問を入力してください。", RED)
            elif len(text.encode("utf-8")) > LIMIT:
                self.feedback("全角約1,000文字まで", RED)
            elif self.send("ask", text):
                self.answer = ""
                self.editor.delete("1.0", "end")
                self.write("あなた\n", "you", reset=not self.has_turn)
                self.write(text + "\n", "question")
                self.write("Qwen\n", "model")
                self.log.see("end")
                self.has_turn = True
                self.feedback("応答を待っています…")
                self.controls()
        return "break"

    def clear(self):
        if self.connected and self.has_turn and not self.action and self.send("clear"):
            self.feedback("会話を消去中…")
            self.controls()

    def go(self):
        if self.action == "ask":
            if self.send("cancel"):
                self.feedback("中止しています…")
                self.controls()
        elif not self.action:
            if self.connected:
                self.submit()
            else:
                self.check()

    def copy_text(self):
        text = SETUP if self.missing else self.answer
        if text:
            self.root.clipboard_clear()
            self.root.clipboard_append(text)
            self.feedback("コピーしました", TEAL)

    def failed(self, message, offline=False):
        self.action = None
        if offline:
            self.connected = False
        self.write(message + "\n", "error", reset=not self.has_turn)
        self.feedback("接続を確認してください" if offline else "応答エラー", RED)
        self.controls()

    def receive(self, event):
        kind = event.get("status")
        message = event.get("message")
        if not self.action:
            return
        if kind == "error":
            self.failed(message or "応答を受け取れませんでした。", self.action == "status")
        elif kind == "missing":
            self.connected = False
            self.missing = True
            self.action = None
            self.write("初回の準備\n", "title", reset=not self.has_turn)
            self.write("Termux で別のタブを開き、次のコマンドを実行してください。\n", "hint")
            self.write(SETUP + "\n", "example")
            self.write("\n初回に約1.28 GB のモデルを取得します。準備が終わったら「再確認」を押してください。\n", "hint")
            self.log.see("end")
            self.feedback("Termux で実行", BLUE)
        elif (kind, self.action) in (("ready", "status"), ("cleared", "clear")):
            if kind == "ready":
                self.title.configure(text=event.get("model") or "Qwen3.5-2B")
                self.mode.configure(text=f"この端末で実行　{event.get('backend') or 'CPU'}")
            self.action = None
            self.connected = True
            self.missing = False
            self.feedback()
            if kind == "cleared" or not self.has_turn:
                self.has_turn = False
                self.answer = ""
                self.welcome()
            self.editor.focus_set()
        elif self.action not in ("ask", "cancel"):
            return
        elif kind == "loading" and self.action == "ask":
            self.feedback(message or "モデルを読み込み中…")
        elif kind == "delta" and self.action == "ask":
            piece = event.get("text")
            if not isinstance(piece, str) or not piece:
                return
            if not self.answer:
                self.feedback("生成中…", VIOLET)
                self.copy.configure(state="normal")
            self.answer += piece
            self.write(piece)
            self.deadline = monotonic() + TIMEOUT["ask"]
            return  # Do not repaint the controls for every token.
        elif kind == "cancelled":
            self.action = None
            self.write("\n中止しました。\n", "hint")
            self.feedback("中止しました")
        elif kind == "done":
            self.action = None
            self.write("\n")
            if event.get("truncated"):
                self.write("長さの上限に達しました。\n", "hint")
            rate = event.get("tps")
            summary = "回答完了"
            if type(rate) in (int, float) and 0 < rate < 1e8:
                summary = f"毎秒 {rate:.1f} トークン"
                if not self.narrow and type(event.get("tokens")) is int:
                    summary = f"{event['tokens']} トークン　{summary}"
            self.feedback(summary, TEAL)
        else:
            return
        if self.action:
            self.deadline = monotonic() + TIMEOUT[self.action]
        self.controls()

    def poll(self):
        self.timer = None
        pending = []
        for event in self.client.poll():
            # Drain the whole queue but redraw once per burst. In particular,
            # render the last text before its completion metadata.
            if event.get("status") == "delta" and isinstance(event.get("text"), str):
                pending.append(event["text"])
                continue
            if pending:
                self.receive(dict(status="delta", text="".join(pending)))
                pending.clear()
            self.receive(event)
        if pending:
            self.receive(dict(status="delta", text="".join(pending)))
        if self.action and monotonic() >= self.deadline:
            if self.action == "ask":
                self.client.send("cancel")
            self.failed("応答がありません。Termux で aurora llm status を確認してください。", offline=True)
        if self.action:
            self.timer = self.root.after(70, self.poll)

    def escape(self, _):
        if self.action == "ask":
            self.go()
        elif not self.action:
            self.close()

    def close(self, _=None):
        if self.timer:
            self.root.after_cancel(self.timer)
        self.client.send("close")
        self.client.close()
        self.root.destroy()
        return "break"


def main():
    client = QwenClient()
    try:
        if not client.busy:
            root = tk.Tk(className="AuroraQwen")
            Chat(root, client)
            root.mainloop()
    finally:
        client.close()


if __name__ == "__main__":
    main()
