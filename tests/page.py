"""Exercise Firefox navigation, JavaScript and VP9 over loopback HTTP."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import subprocess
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


class Page(BaseHTTPRequestHandler):
    def do_GET(self):
        body = b"""<!doctype html><title>Test page</title>
            <p>Local page</p><script>
              const video = document.createElement("video");
              video.muted = true;
              document.body.appendChild(video);
              video.onerror = () => document.title = "VP9 MediaError";
              video.onplaying = () => {
                const ctx = document.createElement("canvas").getContext("2d");
                ctx.drawImage(video, 0, 0);
                const [r,g,b] = ctx.getImageData(8, 8, 1, 1).data;
                if (r > 230 && g < 24 && b < 24)
                  document.title = "Aurora HTTP and VP9 OK";
              };
              video.src = 'data:video/webm;base64,""" + RED_WEBM + b"""';
              video.play().catch(e => document.title = e.name);
            </script>"""
        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def send(*args):
    subprocess.run(["xdotool", *args], check=True, timeout=20)


with ThreadingHTTPServer(("127.0.0.1", 0), Page) as server:
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        send("key", "ctrl+t")
        time.sleep(.5)
        send("key", "ctrl+l")
        send("type", "--delay", "35", f"http://127.0.0.1:{server.server_port}/")
        send("key", "Return")
        send("search", "--sync", "--onlyvisible", "--name", "Aurora HTTP and VP9 OK")
        print("Firefox navigation, HTTP, JavaScript, VP9 playback and 2D canvas passed.")
    finally:
        server.shutdown()
