"""Play a synthetic WebM in the active Xvfb Firefox and check the CI null sink."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import os
from pathlib import Path
import subprocess
import tempfile
import threading
import time


PAGE = b"""<!doctype html>
<video src="/test.webm" preload="auto" controls width="480"></video>
<script>
const video = document.querySelector('video');
const ctx = document.createElement('canvas').getContext('2d');
video.onerror = () => document.title = 'Media error ' + video.error.code;
window.addEventListener('keydown', event => {
    if (event.key !== ' ') return;
    event.preventDefault();
    video.play().catch(e => document.title = e.name);
});
video.ontimeupdate = () => {
    if (video.currentTime < 0.5 || video.readyState < 2) return;
    ctx.drawImage(video, 0, 0);
    const [r, g, b] = ctx.getImageData(32, 32, 1, 1).data;
    if (r > 220 && g < 35 && b < 35) document.title = 'Aurora VP9 playing';
};
document.title = 'Aurora AV ready';
</script>"""


class Page(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/":
            mime, data = "text/html", PAGE
        elif self.path == "/test.webm":
            mime, data = "video/webm", self.server.clip
        else:
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


def send(*args):
    subprocess.run(["xdotool", *args], check=True, timeout=15)


def check_audio(pcm, recorder):
    # Read independently of the writer's file position. Require an audible
    # stretch of the 997 Hz test tone, not silence, dither or a start-up pop.
    deadline = time.monotonic() + 8
    offset = 0
    while time.monotonic() < deadline:
        if recorder.poll() is not None:
            raise RuntimeError(f"parec exited with {recorder.returncode}")
        data = os.pread(pcm.fileno(), 9600, offset)  # 100 ms, 48 kHz mono
        if len(data) < 9600:
            time.sleep(.1)
            continue
        offset += len(data)
        samples = memoryview(data).cast("h")
        rises = sum(a < 0 <= b for a, b in zip(samples, samples[1:]))
        if 95 <= rises <= 105 and max(samples) > 128:
            print("Firefox decoded VP9 and sent the Opus test tone to aurora.monitor.")
            return
    raise AssertionError(f"No test tone on aurora.monitor in {offset} PCM bytes")


def run(port):
    send("key", "ctrl+l")
    send("type", "--delay", "35", f"http://127.0.0.1:{port}/")
    send("key", "Return")
    send("search", "--sync", "--onlyvisible", "--name", "Aurora AV ready")
    with tempfile.TemporaryFile() as pcm:
        rec = subprocess.Popen(["parec", "--raw", "--device=aurora.monitor", "--format=s16le",
                                "--rate=48000", "--channels=1", "--latency-msec=50"], stdout=pcm)
        try:
            time.sleep(.4)
            send("key", "space")  # real input, no autoplay-policy override
            send("search", "--sync", "--onlyvisible", "--name", "Aurora VP9 playing")
            check_audio(pcm, rec)
        finally:
            rec.terminate()
            try:
                rec.wait(timeout=3)
            except subprocess.TimeoutExpired:
                rec.kill()
                rec.wait(timeout=3)


if __name__ == "__main__":
    if not os.environ.get("PULSE_SERVER"):
        raise SystemExit("A dedicated CI PulseAudio server with a null sink named aurora is required.")
    with tempfile.TemporaryDirectory() as tmp, ThreadingHTTPServer(("127.0.0.1", 0), Page) as server:
        clip = Path(tmp) / "test.webm"
        subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-f", "lavfi", "-i",
                        "color=c=red:s=160x90:r=10:d=4", "-f", "lavfi", "-i",
                        "sine=frequency=997:sample_rate=48000:duration=4",
                        "-c:v", "libvpx-vp9", "-threads", "1", "-deadline", "realtime",
                        "-c:a", "libopus", clip], check=True, timeout=20)
        server.clip = clip.read_bytes()
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            run(server.server_port)
        finally:
            server.shutdown()
