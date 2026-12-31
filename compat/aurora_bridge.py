"""Local-only, session-scoped prompt and cancellation pipes for the desktop."""
import json
import os
import re
import select
import stat
import threading
from time import monotonic


def fail(message):
    return dict(status="error", message=message)


def write_event(path, sid, event):
    data = (json.dumps(dict(event, session=sid), ensure_ascii=False, separators=(",", ":"),
                       allow_nan=False) + "\n").encode()
    if len(data) > 4096:
        if event["status"] != "delta":
            raise ValueError("oversized event")
        text = event["text"]
        for i in range(0, len(text), 512):
            write_event(path, sid, dict(status="delta", text=text[i:i+512]))
        return
    fd = os.open(path, os.O_WRONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        if not stat.S_ISFIFO(os.fstat(fd).st_mode):
            raise ValueError("reply")
        try:
            os.write(fd, data)
        except BlockingIOError:
            if not select.select([], [fd], [], 2)[1]:
                raise TimeoutError
            os.write(fd, data)
    finally:
        os.close(fd)


class PromptBridge:
    def __init__(self, output, session, status, limit):
        self.output = output
        self.session = session
        self.status = status
        self.limit = limit
        self.text_actions = getattr(session, "text_actions", ("ask",))
        self.sid = None
        self.thread = None
        self.stop = threading.Event()

    def send(self, event):
        write_event(self.output, self.sid, event)

    def disconnect(self):
        self.stop.set()
        if self.thread is not None:
            self.thread.join(timeout=8)
            if self.thread.is_alive():
                # Do not let a wedged worker send text into a new window.
                raise SystemExit(1)
        self.thread = self.sid = None
        self.session.clear()

    def generate(self, text, action):
        try:
            options = {} if action == "ask" else {"action": action}
            result = self.session.reply(text, self.send, self.stop, **options)
        except Exception:
            self.session.release()
            result = fail("ローカル処理が中断されました。もう一度お試しください。")
        try:
            self.send(result)
        except (OSError, ValueError):
            self.session.clear()

    def command(self, line):
        # The desktop cannot run setup, select paths, change flags or run tools.
        if len(line) > self.limit + 32:
            return
        try:
            sid, action, body = line.decode().split(" ", 2)
        except ValueError:
            return
        if not re.fullmatch("[a-f0-9]{24}", sid) or (action not in self.text_actions and body):
            return
        if action == "status" and sid != self.sid:
            self.disconnect()
            self.sid = sid
        if self.sid != sid:
            return
        if action == "close":
            self.disconnect()
        elif action == "cancel":
            self.stop.set()
        elif action == "status":
            self.send(self.status())
        elif self.thread is not None and self.thread.is_alive():
            self.send(fail("生成中です。"))
        elif action == "clear":
            self.session.clear()
            self.send(dict(status="cleared"))
        elif action in self.text_actions:
            self.stop.clear()
            self.thread = threading.Thread(target=self.generate,
                                           args=(body.replace("\0", "\n"), action), daemon=True)
            self.thread.start()


def serve_prompts(request, bridge, idle=None):
    fd = os.open(request, os.O_RDWR | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        if not stat.S_ISFIFO(os.fstat(fd).st_mode):
            return 1
        buffer = b""
        while True:
            if not select.select([fd], [], [], 2 if bridge.sid else None)[0]:
                if bridge.sid:
                    try:
                        test = os.open(bridge.output, os.O_WRONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
                        os.close(test)
                    except OSError:
                        bridge.disconnect()
                        continue
                if (idle and bridge.thread and not bridge.thread.is_alive()
                        and monotonic() - bridge.session.last_use > idle):
                    bridge.session.release()
                continue
            *lines, buffer = (buffer + os.read(fd, 8192)).split(b"\n")
            if len(buffer) > 4096:
                buffer = b""
            for line in lines:
                try:
                    bridge.command(line)
                except OSError:
                    bridge.disconnect()
    finally:
        os.close(fd)
        bridge.disconnect()
