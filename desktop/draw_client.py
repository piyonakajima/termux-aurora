"""Read the last preview from the launcher's private X11 directory."""
import hashlib
import os
import re
import stat

from prompt_client import PromptClient


class DrawClient(PromptClient):
    text_actions = ("ask", "gpu", "low", "glow", "bench", "mini", "fast", "fgpu", "fbench")

    def __init__(self):
        super().__init__("draw", 1200)

    def preview(self, event):
        if not re.fullmatch(r"Aurora-[0-9]{8}-[0-9]{6}-[0-9a-f]{8}\.png", str(event.get("filename"))):
            raise ValueError("invalid filename")
        fd = os.open(self.directory / "draw-preview.png", os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd, "rb") as src:
            if not stat.S_ISREG(os.fstat(fd).st_mode):
                raise ValueError("invalid preview")
            data = src.read(2 * 1024 * 1024 + 1)
        if len(data) > 2 * 1024 * 1024 or hashlib.sha256(data).hexdigest() != event.get("sha256"):
            raise ValueError("invalid hash")
        return data

    def poll(self):
        events = super().poll()
        for event in events:
            if event["status"] == "done":
                try:
                    event["png"] = self.preview(event)
                except (OSError, ValueError):
                    event.update(status="error", message="プレビューを開けません。Termux の ~/Pictures/Aurora を確認してください。")
        return events
