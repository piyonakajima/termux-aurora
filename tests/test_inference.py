"""Loopback integration using an inert, short-lived llama-server stand-in."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import os
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "compat"))
import aurora_inference as llm


STUB = r'''
import http.server, json, os, pathlib, stat, sys, time
home = pathlib.Path.home()
argv = sys.argv
mode = (home / "mode").read_text()
if "--list-devices" in argv:
    print("Available devices:")
    print("  Vulkan0: SwiftShader CPU")
    if mode == "gpu":
        print("  OpenCL: QUALCOMM Adreno")
    sys.exit(0)
def param(flag):
    return argv[argv.index(flag)+1]
assert not any(k in os.environ for k in ["LLAMA_ARG_HOST", "LLAMA_API_KEY", "AIP_HTTP_PORT", "HF_TOKEN"])
assert param("--host") == "127.0.0.1" and param("--port") != "8080"
assert {"--offline", "--no-webui", "--no-slots", "--log-disable"} <= set(argv)
assert param("--reasoning") == "off"
assert param("--device") == ("OpenCL" if mode == "gpu" else "none")
assert param("-ngl") == ("99" if mode == "gpu" else "0")
assert (param("-c"), param("-t"), param("-np")) == ("4096", "4", "1")
keyfile = pathlib.Path(param("--api-key-file"))
assert stat.S_IMODE(keyfile.stat().st_mode) == 0o600
key = keyfile.read_text().strip()
assert len(key) >= 32 and key not in " ".join(argv) and "PRIVATE" not in " ".join(argv)
with (home / "pids").open("a") as f:
    print(os.getpid(), file=f)
if mode == "exit":
    sys.exit(1)
if mode == "stall":
    time.sleep(45)
class Handler(http.server.BaseHTTPRequestHandler):
    def begin(self, code=200):
        assert self.headers["Authorization"] == "Bearer " + key
        self.send_response(code)
        self.end_headers()
    def do_GET(self):
        assert self.path == "/v1/models"
        self.begin()
        alias = "not-us" if mode == "wrong" else param("--alias")
        self.wfile.write(json.dumps(dict(data=[dict(id=alias)])).encode())
    def do_POST(self):
        assert not keyfile.exists()
        assert self.path == "/v1/chat/completions"
        payload = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        assert payload["messages"][-1]["content"] == "質問 PRIVATE"
        assert payload["model"] == param("--alias")
        assert payload["stream"] and payload["max_tokens"] == 128
        assert payload["chat_template_kwargs"] == {"enable_thinking":False}
        assert payload["stream_options"] == {"include_usage":True}
        (home / "sent").touch()
        if mode == "oversize":
            self.begin(400)
            self.wfile.write(b"PRIVATE")
            return
        self.begin()
        if mode == "hang":
            time.sleep(45)
        def send(**event):
            data = json.dumps(event,ensure_ascii=False)
            self.wfile.write(("data: "+data+"\n\n").encode())
        send(choices=[dict(delta=dict(role="assistant"))])
        send(choices=[dict(delta=dict(reasoning_content="PRIVATE"))])
        for text in ("大", "丈夫", "です。"):
            send(choices=[dict(delta=dict(content=text))])
        send(choices=[dict(delta={},finish_reason="length" if mode == "length" else "stop")])
        if mode == "partial":
            return
        send(choices=[],usage=dict(completion_tokens=6),timings=dict(predicted_per_second=20.5))
        self.wfile.write(b"data: [DONE]\n\n")
http.server.HTTPServer(("127.0.0.1",int(param("--port"))),Handler).serve_forever()
'''


class TestEngine(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.bin = self.home / "llama-server"
        self.bin.write_text("#!" + sys.executable + "\n" + STUB)
        self.bin.chmod(0o700)
        self.enterContext(patch.dict(os.environ, HOME=str(self.home),
                                      PATH=str(self.home)+os.pathsep+os.environ["PATH"],
                                      LLAMA_ARG_HOST="0.0.0.0", LLAMA_API_KEY="obscured",
                                      HF_TOKEN="obscured", AIP_HTTP_PORT="1234",
                                      HTTP_PROXY="http://127.0.0.1:1"))
        self.model = self.home / "Local model.gguf"
        self.model.touch()
        self.engine = llm.Engine(self.model)
        self.addCleanup(self.engine.close)
        self.cancel = threading.Event()
        self.events = []
        self.mode = self.home / "mode"
        self.mode.write_text("normal")

    def ask(self):
        return self.engine.generate([dict(role="user", content="質問 PRIVATE")],
                                    self.events.append, self.cancel, limit=128)

    def dead(self):
        pid = int((self.home / "pids").read_text().splitlines()[-1])
        with self.assertRaises(ProcessLookupError):
            os.kill(pid, 0)

    def test_reuse_stream_metrics_and_cleanup(self):
        for _ in range(2):
            # The desktop bridge creates a short-lived thread for each turn.
            with ThreadPoolExecutor(max_workers=1) as worker:
                result = worker.submit(self.ask).result()
            self.assertEqual(result["tokens"], 6)
            self.assertEqual(result["tps"], 20.5)
            self.assertGreater(result["elapsed"], 0)
            self.assertFalse(result["truncated"])
        self.assertEqual("".join(e.get("text","") for e in self.events), "大丈夫です。"*2)
        self.assertEqual(len((self.home / "pids").read_text().splitlines()), 1)
        self.engine.close()
        self.engine.close()
        self.dead()

    def test_wrong_endpoint_no_prompt_sent(self):
        self.mode.write_text("wrong")
        with self.assertRaisesRegex(llm.InferenceError, "接続先"):
            self.ask()
        self.dead()
        self.assertFalse((self.home / "sent").exists())

    def test_length_stop(self):
        self.mode.write_text("length")
        self.assertTrue(self.ask()["truncated"])

    def test_gpu_requires_device(self):
        self.engine.gpu = True
        with self.assertRaisesRegex(llm.InferenceError, "GPU"):
            self.ask()
        self.assertFalse((self.home / "pids").exists())
        self.mode.write_text("gpu")
        self.assertEqual(self.ask()["tokens"], 6)
        self.assertIn("OpenCL", str(self.events))

    def test_disconnect_crash_and_context_overflow(self):
        for mode in ("exit", "partial", "oversize"):
            self.mode.write_text(mode)
            with self.subTest(mode=mode), self.assertRaises(llm.InferenceError) as failure:
                self.ask()
            self.assertNotIn("PRIVATE", str(failure.exception))
            self.dead()

    def test_cancel_during_blocking_stream(self):
        self.mode.write_text("hang")
        def signal_stop():
            for _ in range(300):
                if (self.home / "sent").exists():
                    self.cancel.set()
                    return
                time.sleep(.01)
            self.cancel.set()
        event = threading.Thread(target=signal_stop)
        event.start()
        with self.assertRaisesRegex(llm.InferenceError, "中止"):
            self.ask()
        event.join()
        self.assertTrue((self.home / "sent").exists())
        self.dead()

    def test_timeout_during_loading(self):
        self.mode.write_text("stall")
        with patch.object(llm, "_LOAD_TIMEOUT", .7), self.assertRaisesRegex(llm.InferenceError, "タイムアウト"):
            self.ask()
        self.dead()

    def test_timeout_during_generation(self):
        self.mode.write_text("hang")
        with patch.object(llm, "_TURN_TIMEOUT", 1), self.assertRaisesRegex(llm.InferenceError, "時間"):
            self.ask()
        self.dead()

    def test_text_only_and_missing_model(self):
        with self.assertRaises(llm.InferenceError):
            self.engine.generate([dict(role="user", content="Hello", tool_calls=[])],
                                 self.events.append, self.cancel)
        self.model.unlink()
        with self.assertRaisesRegex(llm.InferenceError, "setup"):
            self.ask()
        self.assertFalse((self.home / "pids").exists())
