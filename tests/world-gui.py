"""Exercise the actual Tk controls in a virtual X11 display, with local fake inference."""
import os
from pathlib import Path
import socket
import sys
import tempfile
import tkinter as tk
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "desktop"))
from world import AI, World


class LocalModel:
    """In-memory test double; no network or installed model needed."""
    busy = False

    def __init__(self, _):
        self.events = []

    def send(self, action, text=""):
        if action == "status":
            self.events.append(dict(status="ready"))
        if action == "world":
            self.events.extend([dict(status="delta", text="ローカルの物語。"),
                                dict(status="done")])
        return True

    def poll(self):
        events, self.events = self.events, []
        return events

    def close(self):
        pass


def click(parent, text):
    for child in parent.winfo_children():
        if isinstance(child, tk.Button) and child.cget("text") == text:
            assert child.winfo_ismapped() and child.winfo_width() > 20 and child.winfo_height() > 10, text
            child.invoke()
            return True
        if click(child, text):
            return True
    return False


def refresh(window):
    window.root.update_idletasks()
    window.root.update()
    window.root.after_cancel(window.timer)
    window.poll()
    window.root.update_idletasks()


def check_layout(window):
    window.root.update_idletasks()
    assert window.root.winfo_width() <= window.root.winfo_screenwidth()
    assert window.root.winfo_height() <= window.root.winfo_screenheight()
    assert window.text.winfo_height() > 16
    assert window.body.winfo_height() > 90


def main():
    # Python networking is expressly unavailable during this test.
    with tempfile.TemporaryDirectory() as folder, patch.object(socket, "socket", side_effect=AssertionError("network")), \
            patch("world.messagebox.askyesno", return_value=True):
        root = tk.Tk()
        w = World(root, AI("offline", factory=LocalModel), Path(folder))
        refresh(w)
        check_layout(w)
        assert click(root, "小道を探索する")
        refresh(w)
        assert w.game["step"] == 1
        assert "ローカルの物語" in w.narration
        assert click(root, "小道を探索する")
        # Switch to resident before completion; dungeon prose cannot become resident dialogue.
        assert click(root, "AI 住人・ミカ")
        refresh(w)
        assert "ローカルの物語" not in w.resident_reply
        check_layout(w)
        assert click(root, "AI ダンジョン")
        refresh(w)
        assert click(root, "慎重に回収する")
        refresh(w)
        relic = w.game["last_relic"]
        assert relic
        assert click(root, "住人に思い出を渡す")
        refresh(w)
        assert relic in w.memory["memory"]
        w.entry.insert(0, "こんにちは")
        assert click(root, "話す")
        refresh(w)
        assert "ローカルの物語" in w.resident_reply
        assert click(root, "常駐")
        root.update_idletasks()
        assert w.pinned
        assert click(root, "常駐解除")
        w.close()
        root = tk.Tk()
        w = World(root, AI("offline", factory=LocalModel), Path(folder))
        refresh(w)
        assert w.game["step"] == 3 and w.game["last_relic"] == relic
        assert click(root, "AI 住人・ミカ")
        refresh(w)
        assert relic in w.resident_reply
        check_layout(w)
        assert click(root, "記憶を消す")
        assert w.memory["memory"] == ""
        assert w.game["last_relic"] == relic
        w.close()
        print("PASS: actual Tk buttons, local-only model double, two views, reopen, saves, clear, resident pin")


if __name__ == "__main__":
    main()
