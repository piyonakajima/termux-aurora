"""Exercise Firefox navigation and JavaScript over a loopback-only HTTP server."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import subprocess
import threading
import time


class Page(BaseHTTPRequestHandler):
    def do_GET(self):
        body = b"""<!doctype html><title>Test page</title>
            <p>Local page</p><script>
              const ctx = document.createElement("canvas").getContext("2d");
              ctx.fillStyle = "#ff0000";
              ctx.fillRect(0, 0, 1, 1);
              if (ctx.getImageData(0, 0, 1, 1).data[0] === 255)
                document.title = "Aurora HTTP and canvas OK";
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
        send("search", "--sync", "--onlyvisible", "--name", "Aurora HTTP and canvas OK")
        print("Firefox navigation, HTTP, JavaScript and 2D canvas passed.")
    finally:
        server.shutdown()
