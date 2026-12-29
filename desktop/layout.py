"""Display policy shared by the GTK and recovery desktops, independent of X11."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Profile:
    mode: str
    bar: int
    dpi: int
    scale: float
    cover: bool


def profile(width, height, dpi):
    """Classify the X viewport, never assume access to an Android hinge sensor."""
    cover = width < 600 or width * 1.48 < height
    short = height < 480 or width > height * 1.95
    inner = not cover and not short and width <= height * 1.35
    mode = ("横長画面" if short else "カバー画面" if cover else
            "大画面" if inner else "デスクトップ")
    # A native-resolution phone can have more X pixels than a laptop. Keep
    # the shell's touch targets usable without forcing a new DPI on apps.
    scale = max(1, dpi / 110)
    if cover:
        scale = max(scale, min(2.25, width / 475))
    elif inner:
        scale = max(scale, min(2.0, min(width, height) / 900))
    elif short:
        scale = max(scale, min(2.0, height / 550))
    scale = min(scale, max(1, width / 320), max(1, height / 330))
    bar = round((42 if cover or inner else 34) * scale)
    if short:
        bar = min(bar, max(32, height // 11))
    return Profile(mode, bar, max(dpi, round(scale * 110)), scale, cover)


class StableSize:
    """Ignore transient dimensions during rotation, folding and split-screen drag."""
    def __init__(self):
        self.current = self.candidate = None

    def reset(self, size):
        self.current = self.candidate = size

    def changed(self, size):
        if min(size) < 120:
            self.candidate = None
            return False
        if self.current is None or (size != self.current and size == self.candidate):
            self.reset(size)
            return True
        self.candidate = size
        return False


def fit_rect(rect, width, height, top, bottom, left=0):
    """Constrain the decorated frame. The WM still applies client size hints."""
    x, y, w, h = rect
    w = min(w, max(1, width - left))
    h = min(h, max(1, height - top - bottom))
    return (max(left, min(x, width - w)), max(top, min(y, height - bottom - h)), w, h)


def split_rect(width, height, top, bottom, left, second):
    """Split the current work area along its longer axis, including odd pixels."""
    width = max(1, width - left)
    height = max(1, height - top - bottom)
    if width >= height:
        half = width // 2
        return (left + half, top, width - half, height) if second else (
            left, top, max(1, half), height)
    half = height // 2
    return (left, top + half, width, height - half) if second else (
        left, top, width, half)
