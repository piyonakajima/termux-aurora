"""One-shot notification to the Termux launcher, shared by both desktops."""
import os


def notify_ready():
    directory = os.environ.pop("AURORA_READY_DIR", None)
    if directory:
        try:
            os.mkdir(os.path.join(directory, "ready"), 0o700)
        except OSError:
            print("自動切り替えを通知できません。手動で Termux:X11 を開いてください。", flush=True)
