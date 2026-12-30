"""Exercise Firefox navigation, JavaScript and VP9 over loopback HTTP."""
from base64 import b64decode
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import re
import statistics
import subprocess
import sys
import threading
import time


# Four red frames, no audio. Generate offline with:
# ffmpeg -f lavfi -i color=red:size=32x32:rate=5 -frames:v 4 -c:v libvpx-vp9 \
#   -threads 1 -fflags +bitexact -flags:v +bitexact red.webm
RED_WEBM = (
    b"GkXfo59ChoEBQveBAULygQRC84EIQoKEd2VibUKHgQJChYECGFOAZwEAAAAAAAH4EU2bdLpNu4tTq4QVSalmU6yB"
    b"oU27i1OrhBZUrmtTrIHGTbuMU6uEElTDZ1OsggETTbuMU6uEHFO7a1OsggHi7AEAAAAAAABZAAAAAAAAAAAAAAAA"
    b"AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
    b"AAAAAAAAAAAAAAAVSalmoCrXsYMPQkBNgIRMYXZmV0GETGF2ZkSJiECJAAAAAAAAFlSua8iuAQAAAAAAAD/XgQFz"
    b"xYgAAAAAAAAAAZyBACK1nIN1bmSIgQCGhVZfVlA5g4EBI+ODhAvrwgDgkLCBILqBIJqBAlWwhFW5gQESVMNn1HNz"
    b"0WPAi2PFiAAAAAAAAAABZ8icRaOHRU5DT0RFUkSHj0xhdmMgbGlidnB4LXZwOWfIoUWjiERVUkFUSU9ORIeTMDA6"
    b"MDA6MDAuODAwMDAwMDAwAB9DtnXx54EAo62BAACAgkmDQgAB8AH2ADgkHBhKAAAwYAAAKj///xER/////m7b////"
    b"/1AKAACjk4EAyACGAECSnABQAAADIAAAQ0Cjk4EBkACGAECSnABO4AADIAAAQ0Cjk4ECWACGAECSnABQAAADIAAA"
    b"Q0AcU7trkbuPs4EAt4r3gQHxggFs8IED"
)


def list_benchmark():
    """Time JavaScript and DOM layout before loading the video. No remote data."""
    # Compute expected results independently of the browser. Two warm-ups and
    # seven measured updates alternate between three overlapping filter sets.
    ranked = sorted(range(6000), key=lambda i: (i * 7919) % 65521, reverse=True)
    expected = [[f"Clip {i}" for i in ranked if i % 6 >= cutoff][:60]
                for cutoff in (1, 2, 3)]
    return b"""<ul id="results"></ul><script>
      (() => {
        const expected = EXPECTED_ROWS;
        const data = JSON.stringify(Array.from({length: 6000}, (_, id) => ({
          title: "Clip " + id, score: id * 7919 % 65521, topic: id % 6
        })));
        const list = document.getElementById("results");
        const times = [];
        for (let i = 0; i < 9; i++) {
          const filter = i % 3;
          const start = performance.now();
          const rows = JSON.parse(data).filter(r => r.topic > filter)
                          .sort((a, b) => b.score - a.score).slice(0, 60);
          list.replaceChildren(...rows.map(r => {
            const li = document.createElement("li");
            li.textContent = r.title;
            return li;
          }));
          const height = list.offsetHeight; // include synchronous layout, not paint
          const ms = performance.now() - start;
          const labels = Array.from(list.children, li => li.textContent);
          if (!height || JSON.stringify(labels) !== JSON.stringify(expected[filter]))
            throw new Error("Incorrect list output");
          if (i >= 2) times.push(ms.toFixed(2));
        }
        window.listTimes = " list=" + times.join(",");
        list.remove();
      })();
    </script>""".replace(b"EXPECTED_ROWS", json.dumps(expected).encode())


class Page(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/read":
            self.reply("text/html; charset=utf-8",
                       "<!doctype html><title>Aurora Reading OK</title><p>日本語の本文</p>".encode())
            return
        if self.path == "/red.webm":
            self.reply("video/webm", b64decode(RED_WEBM))
            return
        if self.path != "/":
            self.send_response(204)
            self.end_headers()
            return
        bench = list_benchmark() if self.server.benchmark else b""
        self.reply("text/html", b"<!doctype html><title>Test page</title>" + bench + b"""
            <p>Local page</p><video src="/red.webm" muted controls></video>
            <script>
              const video = document.querySelector("video");
              const ctx = document.createElement("canvas").getContext("2d");
              ctx.font = "28px sans-serif";
              ctx.fillText("Aurora \\u65e5\\u672c\\u8a9e", 0, 36);
              const letters = ctx.getImageData(0, 0, 240, 48).data;
              if (!letters.some((value, i) => i % 4 === 3 && value > 127)) {
                document.title = "No text rendered";
                throw new Error(document.title);
              }
              ctx.clearRect(0, 0, 240, 48);
              video.onerror = () => document.title = "VP9 error " + video.error.code;
              video.play().catch(e => document.title = e.name);
              // The playing event can precede presentation of the first frame.
              const sample = setInterval(() => {
                if (video.error || video.readyState < 2 || video.currentTime <= 0) return;
                try {
                  ctx.drawImage(video, 0, 0);
                  const [r, g, b] = ctx.getImageData(8, 8, 1, 1).data;
                  document.title = "VP9 RGB " + [r,g,b];
                  // This is a decode check, not a color calibration. The same
                  // red converts to [253,0,0] or [255,24,0] with different
                  // YUV matrices. Allow up to 32 levels per channel.
                  if (r >= 223 && g <= 32 && b <= 32) {
                    clearInterval(sample);
                    document.title = "Aurora HTTP and VP9 OK" + (window.listTimes || "");
                  }
                } catch (e) {
                  document.title = e.name;
                }
              }, 80);
            </script>""")

    def reply(self, mime, body):
        self.send_response(200)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def send(*args):
    subprocess.run(["xdotool", *args], check=True, timeout=20)


with ThreadingHTTPServer(("127.0.0.1", 0), Page) as server:
    server.benchmark = sys.argv[1:] in (["classic"], ["fast"])
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        if sys.argv[1:] == ["links"]:
            send("key", "g")
            time.sleep(.35)
            send("type", "--delay", "30", f"http://127.0.0.1:{server.server_port}/read")
            send("key", "Return")
            send("search", "--sync", "--onlyvisible", "--name", "Links .*Aurora Reading OK")
            print("Links2 loaded a local HTTP article with Firefox still open.")
            sys.exit(0)
        send("key", "ctrl+t")
        time.sleep(.5)
        send("key", "ctrl+l")
        send("type", "--delay", "35", f"http://127.0.0.1:{server.server_port}/")
        send("key", "Return")
        send("search", "--sync", "--onlyvisible", "--name", "Aurora HTTP and VP9 OK")
        print("Firefox navigation, HTTP, JavaScript, text rendering, VP9 playback and 2D canvas passed.")
        if server.benchmark:
            title = subprocess.check_output(["xdotool", "getactivewindow", "getwindowname"],
                                            text=True, timeout=5)
            match = re.search(r" list=([0-9.,]+)", title)
            if not match:
                raise RuntimeError("The browser did not validate the rendered list")
            times = [float(value) for value in match[1].split(",")]
            if len(times) != 7 or statistics.median(times) <= 0:
                raise RuntimeError(f"Invalid Firefox timing sample {times}")
            print(f"Firefox list benchmark {sys.argv[1]} (6000 records, 60 rows, JS + layout): "
                  f"median {statistics.median(times):.2f} ms, samples {times} ms")
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
        subprocess.run(["xdotool", "getactivewindow", "getwindowname"], timeout=5)
        subprocess.run(["scrot", "-o", ".screens/video-failure.png"], timeout=5)
        raise
    finally:
        server.shutdown()
