"""Small nonblocking bandwidth meter. No URLs, proxy, or test downloads."""
from collections import deque
import os
import re
import stat
from time import monotonic


def short_rate(bps):
    """SI bits/second, at most five characters including the prefix."""
    for scale, suffix in ((1, ""), (1000, "k"), (10**6, "M"), (10**9, "G")):
        value = bps / scale
        if value < 999.5:
            digits = 0 if not suffix or value >= 99.95 else 1 if value >= 9.995 else 2
            return f"{value:.{digits}f}{suffix}"
    return ">999G"


class TrafficMeter:
    """Sample the session pipe at most once per UI tick, even during stalls."""
    def __init__(self):
        self.stream = None
        self.buffer = b""
        self.last = self.rates = None
        self.history = deque(maxlen=64)
        self.updated = monotonic()
        path = os.environ.pop("AURORA_TRAFFIC", None)
        if path:
            try:
                if stat.S_ISFIFO(os.lstat(path).st_mode):
                    fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
                    if stat.S_ISFIFO(os.fstat(fd).st_mode):
                        self.stream = os.fdopen(fd, "rb", buffering=0)
                    else:
                        os.close(fd)
            except (ValueError, OSError):
                pass

    def sample(self, now, timestamp, rx, tx):
        previous = self.last
        self.last = (timestamp, rx, tx)
        self.updated = now
        if not previous:
            return
        ts, down, up = previous
        elapsed = timestamp - ts
        if not 250 <= elapsed <= 5000 or rx < down or tx < up:
            # Suspend/resume and resets must not appear as traffic spikes.
            self.history.clear()
            self.rates = None
            return
        self.rates = ((rx-down)*8000 / elapsed, (tx-up)*8000 / elapsed)
        self.history.append((timestamp, *self.rates))
        while self.history[0][0] <= timestamp - 60000:
            self.history.popleft()

    def poll(self):
        now = monotonic()
        if self.stream:
            try:
                data = self.stream.read(4096)
            except OSError:
                data = None
            if data:
                *lines, self.buffer = (self.buffer + data).split(b"\n")
                if len(self.buffer) > 64:
                    self.buffer = b""
                for line in lines:
                    if re.fullmatch(rb"\d{1,19} \d{1,19} \d{1,19}", line):
                        self.sample(now, *map(int, line.split()))
        if now - self.updated >= 5 or not self.stream:
            self.last = self.rates = None
            self.history.clear()
            return ("N/A", "N/A")
        if not self.rates:
            return ("…", "…")
        return tuple(short_rate(rate) for rate in self.rates)

    def detail(self):
        if self.rates is None:
            if self.stream and monotonic() - self.updated < 5:
                return "Termux の通信速度を計測中です。"
            return "通信速度を取得できません。\nTermux で aurora doctor をお試しください。"
        rx, tx = [short_rate(rate) for rate in self.rates]
        peak = short_rate(max(row[1] for row in self.history))
        return (f"Termux 全体　受信 {rx}bps　送信 {tx}bps\n"
                f"直近60秒の最大受信速度　{peak}bps")
