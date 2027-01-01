"""Offline tests for native image generation and its private desktop preview."""
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import stat
import struct
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
import zlib

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "compat"), str(ROOT / "desktop")]
import aurora_draw as draw
from draw_client import DrawClient


def png_fixture(size=512):
    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data))
    header = struct.pack(">IIBBBBB", size, size, 8, 0, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header)
            + chunk(b"IDAT", zlib.compress(bytes((size + 1) * size))) + chunk(b"IEND", b""))


STUB = r'''
import hashlib, os, stat, sys, time
from pathlib import Path

home = Path.home()
def value(key):
    return sys.argv[sys.argv.index(key) + 1]

assert os.environ.get("HF_HUB_OFFLINE") == "1"
assert not any(key in os.environ for key in ("HF_TOKEN", "HTTP_PROXY", "AURORA_DRAW"))
assert stat.S_IMODE(Path.cwd().stat().st_mode) == 0o700
mode = (home / "mode").read_text()
if sys.argv[1:] == ["--list-devices"]:
    assert "vulkan" in sys.argv[0]
    if mode == "probe_stall":
        (home / "pid").write_text(str(os.getpid()))
        time.sleep(20)
    print("CPU\tARM")
    if mode not in ("no_gpu", "software"):
        print("Vulkan0\tAdreno (TM) 840")
    elif mode == "software":
        print("Vulkan0\tllvmpipe (LLVM 18)")
    sys.exit(0)
gpu = "vulkan" in sys.argv[0]
fast = "--taesd" in sys.argv
steps = int(value("--steps"))
mixed = value("--backend") == "diffusion=vulkan0,te=cpu,vae=cpu"
decode = value("--backend") == "diffusion=cpu,te=cpu,vae=vulkan0"
if mixed:
    assert gpu and value("--attn-type") == "off" and value("--conv-direct") == "off"
    assert os.environ["GGML_VK_DISABLE_FUSION"] == "1"
elif decode:
    assert gpu and value("--attn-type") == "vae=off"
else:
    assert value("--backend") == ("vulkan0" if gpu else "cpu")
    if gpu and value("-W") == "512":
        assert value("--segmented-compute") == "on" and value("--attn-type") == "diffusion=flash"
if gpu:
    assert os.environ["GGML_VK_MAX_NODES_PER_SUBMIT"] == ("1" if value("-W") == "512" else "8")
    assert os.environ["GGML_VK_SERIALIZE_SUBMISSIONS"] == "1"
else:
    assert not any(key.startswith("GGML_VK_") for key in os.environ)
assert value("--auto-fit") == "off" and value("--log-level") == "verbose"
assert value("--sampling-method") == "lcm"
assert value("-W") == value("-H") and value("-W") in ("256", "512")
assert fast == mode.startswith("test_fast")
if fast:
    assert value("-W") == "512" and steps in (1, 2) and (not gpu or decode)
    assert value("--scheduler") == "lcm" and "--mmap" in sys.argv
    assert "--vae-tiling" not in sys.argv and "--taesd-preview-only" not in sys.argv
    assert Path(value("--taesd")) == home / "tiny decoder.safetensors"
else:
    assert steps == 4 and "--vae-tiling" in sys.argv
assert "--disable-image-metadata" in sys.argv and value("--cfg-scale") == "1"
assert Path(value("-m")) == home / "tiny checkpoint.gguf"
prompt = Path(value("--prompt-file")).read_bytes()
assert "PRIVATE" not in str(sys.argv)
assert sys.argv.count("-o") == sys.argv.count("--seed") == 1
out = Path(value("-o"))
assert out == Path("image.png")
(home / "digest").write_text(hashlib.sha256(prompt).hexdigest())
if mode.startswith("test_"):
    import json
    with (home / "calls").open("a") as log:
        call = [value("--backend"), value("-W"), value("--seed"), hashlib.sha256(prompt).hexdigest()]
        print(json.dumps(call + ([steps] if fast else [])), file=log)
    print("PRIVATE" * 3000)
    print(f"[I] sampling started: method=lcm, steps={steps} --- sampling.cpp:59")
    if gpu and not decode and mode.startswith("test_lost"):
        out.write_bytes(b"partial")
        print("ggml_vulkan: device lost on Vulkan0 waiting for submission (nodes 2 to 3):")
        print("  node 2: PRIVATE (MUL_MAT) [1.03 GFLOP]")
        sys.exit(1)
    if gpu and not decode and mode != "test_cpu_only":
        print("[V] unet compute buffer size: 90.32 MB(VRAM) on Vulkan0 (peak across 1 segment) --- execution_engine.cpp:1303")
    for n in range(1, steps + 1):
        print(f"\r |=====>  | {n}/{steps} -  1.05s/it\x1b[K", end="", flush=True)
        if n == 1 and gpu and (mode == "test_both_fail" or (mode == "test_stop" and not mixed)):
            out.write_bytes(b"partial")
            print("\n[E] generate failed: unet graph execution failed on Vulkan0: VK_ERROR_DEVICE_LOST PRIVATE")
            sys.exit(1)
        time.sleep(.01)
    print("[I] sample completed in 0.04 s --- executor.cpp:22")
    if fast:
        name = "vae" if mode == "test_fast_no_tae" or (gpu and mode == "test_fast_vae") else "taesd"
        place = "MB(VRAM) on Vulkan0" if gpu and mode != "test_fast_cpu" else "MB(RAM) on CPU"
        print(f"[V] {name} compute buffer size: 23.45 {place} (peak across 1 segment) --- execution_engine.cpp:1303")
    elif decode and mode != "test_lost_no_proof":
        print("[V] vae compute buffer size: 23.45 MB(VRAM) on Vulkan0 (peak across 1 segment) --- execution_engine.cpp:1303")
        if mode == "test_lost_twice":
            print("ggml_vulkan: device lost on Vulkan0")
            sys.exit(1)
    if gpu and mode == "test_fallback":
        print("[W] falling back to CPU")
    if gpu and mode == "test_error":
        sys.exit(2)
    if gpu and mode == "test_gpu_hold":
        (home / "pid").write_text(str(os.getpid()))
        time.sleep(20)
if mode == "hold":
    (home / "pid").write_text(str(os.getpid()))
    time.sleep(20)
if mode == "fail":
    print("PRIVATE", file=sys.stderr)
    sys.exit(4)
if mode == "link":
    out.symlink_to(home / "fixture")
else:
    out.write_bytes((home / "fixture").read_bytes())
'''


class DrawTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.dict(os.environ, HOME=str(self.home), PREFIX=str(self.home / "usr"),
                                     AURORA_DRAW=str(self.home), HF_TOKEN="unexpected",
                                     HTTP_PROXY="http://127.0.0.1:1"))
        data = b"GGUF-test"
        self.model = self.home / "tiny checkpoint.gguf"
        self.model.write_bytes(data)
        self.enterContext(patch.multiple(draw.model, MODEL=self.model, SIZE=len(data),
                                         SHA256=hashlib.sha256(data).hexdigest()))
        install = self.enterContext(patch.object(draw.model, "install", side_effect=AssertionError))
        self.addCleanup(install.assert_not_called)
        self.decoder = self.home / "tiny decoder.safetensors"
        self.weights = b"tiny decoder"
        self.enterContext(patch.multiple(draw.tae, MODEL=self.decoder, SIZE=len(self.weights),
                                         SHA256=hashlib.sha256(self.weights).hexdigest()))
        tae_install = self.enterContext(patch.object(draw.tae, "install", side_effect=AssertionError))
        self.addCleanup(tae_install.assert_not_called)
        self.fixture = self.home / "fixture"
        self.fixture.write_bytes(png_fixture())
        self.mode = self.home / "mode"
        self.mode.write_text("ok")
        self.engine = draw.engine()
        self.engine.parent.mkdir(parents=True)
        self.engine.write_text("#!" + sys.executable + "\n" + STUB)
        self.engine.chmod(0o700)
        request, reply = self.home / "draw-in", self.home / "draw-out"
        for fifo in (request, reply):
            os.mkfifo(fifo, 0o600)
        self.reader = os.open(request, os.O_RDONLY | os.O_NONBLOCK)
        self.addCleanup(os.close, self.reader)
        self.client = DrawClient()
        self.addCleanup(self.client.close)
        self.session = draw.DrawSession(self.home)
        self.bridge = draw.PromptBridge(reply, self.session, draw.status, draw.LIMIT)
        self.addCleanup(self.bridge.disconnect)

    def command(self, action, text=""):
        self.assertTrue(self.client.send(action, text))
        frame = os.read(self.reader, 4096)
        self.assertEqual(frame.count(b"\n"), 1)
        self.bridge.command(frame.rstrip(b"\n"))

    def result(self, status):
        self.bridge.thread.join(timeout=5)
        self.assertFalse(self.bridge.thread.is_alive())
        events = self.client.poll()
        self.assertEqual(events[-1]["status"], status, events[-1].get("message"))
        self.assertFalse(list((self.home / ".local/state/aurora").glob("draw-*")))
        return events[-1]

    def ready(self):
        self.command("status")
        self.assertEqual(self.client.poll()[0]["status"], "ready")

    def render(self, prompt="mountain lake"):
        return self.session.reply(prompt, lambda event: None, threading.Event(), seed=42)

    def add_gpu(self, mode="test_ok", size=256):
        binary = draw.engine("gpu")
        binary.parent.mkdir(parents=True)
        binary.write_bytes(self.engine.read_bytes())
        binary.chmod(0o700)
        self.mode.write_text(mode)
        self.fixture.write_bytes(png_fixture(size))

    def test_fast_requires_verified_decoder_without_fetch_or_silent_fallback(self):
        self.add_gpu("test_fast", 512)
        for action in ("fast", "fgpu", "fbench"):
            self.assertFalse(draw.status()["fast"])
            result = self.session.reply("lake", lambda e: None, threading.Event(), action=action)
            self.assertIn("setup --fast", result["message"])
            self.assertNotIn("target_met", result)
            self.decoder.write_bytes(self.weights[::-1])
        self.assertFalse((self.home / "calls").exists())
        self.assertFalse(list(draw.pictures().glob("*.png")))

    def test_fast_desktop_at_native_512_and_matched_benchmark(self):
        self.add_gpu("test_fast", 512)
        self.decoder.write_bytes(self.weights)
        self.assertTrue(draw.status()["fast"])
        self.ready()
        prompt = "PRIVATE sunrise"
        for action in ("fast", "fgpu", "fbench"):
            if action == "fbench":
                (draw.state_dir() / "fast-512-v1.txt").write_text("cpu 2 1 18.000\n")
            self.command(action, prompt)
            result = self.result("done")
            self.assertTrue(result["fast"])
            self.assertEqual(result["size"], 512)
            self.assertEqual(result["steps"], 2 if action == "fbench" else 1)
            self.assertEqual(result["png"], self.fixture.read_bytes())
            self.assertNotIn("PRIVATE", str(result))
            if action != "fast":
                self.assertEqual(result["profile"], "decode")
            if action != "fbench":
                self.assertIs(result["target_met"], True)
                self.assertNotIn("speedup", result)
        self.assertNotIn("target_met", result)
        self.assertEqual(result["speedup"], result["cpu_seconds"] / result["gpu_seconds"])
        calls = [json.loads(t) for t in (self.home / "calls").read_text().splitlines()]
        decode = "diffusion=cpu,te=cpu,vae=vulkan0"
        self.assertEqual([c[0] for c in calls], ["cpu", decode, "cpu", decode])
        self.assertEqual(calls[2][1:], calls[3][1:])
        self.assertEqual(calls[3][1:], ["512", str(draw.BENCH_SEED),
                                        hashlib.sha256(prompt.encode()).hexdigest(), result["steps"]])
        self.assertEqual(len(list(draw.pictures().glob("*.png"))), 3)

    def test_fast_miss_counts_preview_write_and_still_saves(self):
        self.mode.write_text("test_fast")
        self.decoder.write_bytes(self.weights)
        save = draw.save_new
        offset = 0

        def slow(path, data):
            nonlocal offset
            save(path, data)
            if path == self.session.preview:
                offset += 31

        with patch.object(draw, "save_new", slow), patch.object(draw, "monotonic", lambda: time.monotonic() + offset):
            result = self.session.reply("lake", lambda e: None, threading.Event(), action="fast")
        self.assertEqual(result["status"], "done", result)
        self.assertLess(result["cpu_seconds"], 30)
        self.assertGreater(result["elapsed"], 30)
        self.assertIs(result["target_met"], False)
        self.assertEqual((draw.pictures() / result["filename"]).read_bytes(), self.fixture.read_bytes())

    def test_fast_benchmark_requires_taesd_on_actual_gpu(self):
        self.add_gpu(size=512)
        self.decoder.write_bytes(self.weights)
        for mode in ("test_fast_vae", "test_fast_cpu"):
            self.mode.write_text(mode)
            result = self.session.reply("lake", lambda e: None, threading.Event(), action="fbench")
            self.assertEqual(result["status"], "error", result)
            self.assertGreater(result["cpu_seconds"], 0)
            self.assertNotIn("speedup", result)
            self.assertFalse((draw.state_dir() / "last-comparison.txt").exists())
            self.assertFalse(list(draw.pictures().glob("*.png")))

    def test_fast_cpu_rejects_full_vae_and_wrong_size(self):
        self.decoder.write_bytes(self.weights)
        for mode, size in (("test_fast_no_tae", 512), ("test_fast", 256)):
            self.mode.write_text(mode)
            self.fixture.write_bytes(png_fixture(size))
            result = self.session.reply("lake", lambda e: None, threading.Event(), action="fast")
            self.assertEqual(result["status"], "error")
            self.assertNotIn("target_met", result)
            self.assertFalse(list(draw.pictures().glob("*.png")))

    def test_benchmark_checks_both_engines_same_request_and_live_progress(self):
        self.add_gpu()
        prompt = "PRIVATE a fine lake"
        self.ready()
        self.command("mini", prompt)
        self.bridge.thread.join(8)
        events = self.client.poll()
        self.assertNotIn("PRIVATE", str(events))
        out = events[-1]
        self.assertEqual(out["status"], "done", events)
        self.assertEqual(out["size"], 256)
        self.assertEqual(out["device"], "Adreno (TM) 840")
        self.assertEqual(out["png"], self.fixture.read_bytes())
        self.assertEqual(out["speedup"], out["cpu_seconds"] / out["gpu_seconds"])
        self.assertEqual(out["elapsed"], out["gpu_seconds"])
        calls = [json.loads(t) for t in (self.home / "calls").read_text().splitlines()]
        self.assertEqual(calls, [[backend, "256", str(draw.BENCH_SEED),
                                  hashlib.sha256(prompt.encode()).hexdigest()] for backend in ("cpu", "vulkan0")])
        for run in [1, 2]:
            progress = [e for e in events if e.get("run") == run and "percent" in e]
            self.assertEqual([e["percent"] for e in progress], [0, 6, 18, 30, 42, 54, 100])
            self.assertTrue(any(e.get("eta", 0) > 0 for e in progress))
        self.assertEqual(len(list(draw.pictures().glob('*.png'))), 1)
        last = (draw.state_dir() / "last-comparison.txt").read_text()
        self.assertIn("256 × 256", last)
        self.assertNotIn("PRIVATE", last)
        self.assertTrue(draw.status()["gpu"])

    def test_reject_unavailable_software_and_unconfirmed_hardware(self):
        def do():
            return self.session.reply("lake", lambda e: None, threading.Event(), action="mini")

        self.assertFalse(draw.status()["gpu"])
        self.assertIn("setup --gpu", do()["message"])
        self.add_gpu()
        for mode in ("no_gpu", "software"):
            self.mode.write_text(mode)
            self.assertEqual(do()["status"], "error")
            self.assertFalse((self.home / "calls").exists())
        for mode in ("test_error", "test_fallback", "test_cpu_only"):
            self.mode.write_text(mode)
            result = do()
            self.assertEqual(result["status"], "error")
            self.assertGreater(result["cpu_seconds"], 0)
            self.assertNotIn("speedup", result)
            self.assertFalse((draw.state_dir() / "last-comparison.txt").exists())
            self.assertFalse(list(draw.pictures().iterdir()))

    def test_fold_setup_recovers_after_first_step_then_reuses_same_profile(self):
        self.add_gpu("test_stop")
        events = []
        complete = self.session.reply(draw.DEMO, events.append, threading.Event(),
                                      action="glow", seed=42, setup=True)
        self.assertEqual(complete["status"], "done", complete)
        self.assertEqual(complete["profile"], "mixed")
        self.assertIn("DEVICE_LOST", str(events))
        self.assertIn("描画 1/4", str(events))
        self.assertNotIn("PRIVATE", str(events))
        self.assertEqual(len(list(draw.pictures().iterdir())), 1)
        card = draw.device(threading.Event())
        self.assertEqual(draw.gpu_profile(card), "mixed")
        self.assertEqual(draw.gpu_profile(dict(card, device="Mali-G720")), "default")
        self.assertEqual(draw.gpu_profile(dict(card, selector="vulkan1")), "adreno")
        self.assertEqual(draw.gpu_profile(card, setup=True), "adreno")
        self.assertEqual((draw.pictures() / complete["filename"]).read_bytes(), self.fixture.read_bytes())
        # A new session must plan its GPU leg before timing it.
        result = draw.DrawSession().reply("lake", events.append, threading.Event(), action="mini")
        self.assertEqual(result["profile"], "mixed")
        self.assertGreater(result["speedup"], 0)
        self.assertIn("GPU＋CPU", (draw.state_dir() / "last-comparison.txt").read_text())
        calls = [json.loads(line) for line in (self.home / "calls").read_text().splitlines()]
        mixed = "diffusion=vulkan0,te=cpu,vae=cpu"
        self.assertEqual([row[0] for row in calls], ["vulkan0", mixed, "cpu", mixed])
        self.assertEqual(calls[0][1:], calls[1][1:])
        self.assertEqual(calls[2][1:], calls[3][1:])
        # A later successful setup restores the GPU-only preference.
        self.mode.write_text("test_ok")
        retry = self.session.reply(draw.DEMO, events.append, threading.Event(), action="glow", setup=True)
        self.assertEqual(retry["profile"], "adreno")
        self.assertEqual(draw.gpu_profile(card), "adreno")

    def test_no_retry_during_bench_and_no_published_output_on_two_setup_failures(self):
        self.add_gpu("test_both_fail")
        events = []
        for action in ("mini", "glow"):
            result = self.session.reply("lake", events.append, threading.Event(),
                                        action=action, setup=action == "glow")
            self.assertEqual(result["status"], "error")
            self.assertEqual(result["returncode"], 1)
            self.assertIn("DEVICE_LOST", result["message"])
            self.assertNotIn("PRIVATE", str(result))
            self.assertNotIn("speedup", result)
        self.assertEqual(len((self.home / "calls").read_text().splitlines()), 4)
        self.assertFalse(list(draw.pictures().iterdir()))
        self.assertFalse(list(draw.state_dir().glob("gpu-profile-*")))
        self.assertFalse((draw.state_dir() / "last-comparison.txt").exists())

    def test_vulkan_environment_is_private_and_cpu_is_unchanged(self):
        with patch.dict(os.environ, GGML_VK_DISABLE_FUSION="99", GGML_VK_VISIBLE_DEVICES="3"):
            normal = draw.environment()
            safe = draw.environment("adreno")
            hybrid = draw.environment("mixed")
            self.assertFalse(any(k.startswith("GGML_VK_") for k in normal))
            self.assertNotIn("GGML_VK_DISABLE_FUSION", safe)
            self.assertNotIn("GGML_VK_VISIBLE_DEVICES", hybrid)
            self.assertEqual(hybrid["GGML_VK_DISABLE_INTEGER_DOT_PRODUCT"], "1")
            self.assertEqual(os.environ["GGML_VK_DISABLE_FUSION"], "99")

    def test_512_device_loss_recovers_at_full_size_and_uses_verified_gpu_decode(self):
        self.add_gpu("test_lost", size=512)
        events = []
        result = self.session.reply("PRIVATE morning", events.append, threading.Event(), action="gpu")
        self.assertEqual(result["status"], "done", result)
        self.assertEqual(result["profile"], "decode")
        self.assertEqual(result["size"], 512)
        self.assertTrue(result["retried"])
        self.assertGreater(result["elapsed"], result["gpu_seconds"])
        self.assertIn("DEVICE_LOST", str(events))
        self.assertIn("描画 0/4", str(events))
        self.assertNotIn("PRIVATE", str(events))
        self.assertTrue(any(e.get("retry") and e["profile"] == "decode" for e in events))
        self.assertEqual(len(list(draw.pictures().glob("*.png"))), 1)
        self.assertEqual((draw.pictures() / result["filename"]).read_bytes(), self.fixture.read_bytes())
        card = draw.device(threading.Event())
        self.assertEqual(draw.gpu_profile(card, size=256), "adreno")
        self.assertEqual(draw.gpu_profile(card, size=512), "decode")
        self.assertEqual(draw.gpu_profile(dict(card, device="Adreno 830"), size=512), "default")
        bench = draw.DrawSession().reply("lake", events.append, threading.Event(), action="bench")
        self.assertEqual(bench["profile"], "decode")
        self.assertFalse(bench.get("retried"))
        self.assertAlmostEqual(bench["speedup"], bench["cpu_seconds"] / bench["gpu_seconds"])
        self.assertIn("CPU描画＋GPU復元", (draw.state_dir() / "last-comparison.txt").read_text())
        calls = [json.loads(line) for line in (self.home / "calls").read_text().splitlines()]
        recovery = "diffusion=cpu,te=cpu,vae=vulkan0"
        self.assertEqual([row[0] for row in calls], ["vulkan0", recovery, "cpu", recovery])
        self.assertEqual(calls[0][1:], calls[1][1:])
        self.assertEqual(calls[2][1:], calls[3][1:])
        self.assertTrue(all(row[1] == "512" for row in calls))

    def test_512_recovery_is_bounded_cancellable_and_never_counts_cpu_only(self):
        self.add_gpu("test_lost", size=512)
        cancel = threading.Event()
        def stop(event):
            if "DEVICE_LOST" in event["message"]:
                cancel.set()
        result = self.session.reply("lake", stop, cancel, action="gpu")
        self.assertEqual(result["status"], "cancelled")
        self.assertEqual(len((self.home / "calls").read_text().splitlines()), 1)
        for mode, action in (("test_lost", "bench"), ("test_lost_twice", "gpu"),
                            ("test_lost_no_proof", "gpu"), ("test_error", "gpu")):
            self.mode.write_text(mode)
            result = self.session.reply("lake", lambda e: None, threading.Event(), action=action)
            self.assertEqual(result["status"], "error")
            self.assertNotIn("speedup", result)
            if action == "bench":
                self.assertIn("cpu_seconds", result)
        self.assertEqual(len((self.home / "calls").read_text().splitlines()), 8)
        self.assertFalse(list(draw.pictures().iterdir()))
        self.assertFalse(list(draw.state_dir().glob("gpu-profile-*")))
        self.assertFalse((draw.state_dir() / "last-comparison.txt").exists())

    def test_full_size_eta_measures_actual_decode_tiles(self):
        events = []
        with patch.object(draw, "monotonic", return_value=0) as clock:
            report = draw.Progress(events.append, "cpu", None, size=512)
            report.feed("[I] sampling started: method=lcm, steps=4 --- sampling.cpp:59")
            clock.return_value = 48
            report.feed("|====| 4/4 -  12.00s/it")
            self.assertTrue(85 < events[-1]["eta"] < 100)
            clock.return_value = 59
            report.feed("|=>  | 1/9 - 11.00s/it")
            self.assertAlmostEqual(events[-1]["eta"], 88)
            self.assertIn("1 / 9", events[-1]["message"])
            self.assertGreater(events[-1]["percent"], events[-2]["percent"])

    def test_cpu_preview_and_gpu_full_and_cli_dispatch(self):
        self.add_gpu()
        self.ready()
        self.command("low", "lake")
        self.assertEqual(self.result("done")["size"], 256)
        self.fixture.write_bytes(png_fixture())
        self.command("gpu", "lake")
        image = self.result("done")
        self.assertEqual(image["size"], 512)
        self.assertNotIn("speedup", image)
        self.assertEqual(image["backend"], "gpu")
        for argv, action in ((["generate", "--preview", "--gpu", "lake"], "glow"),
                             (["generate", "--preview", "lake"], "low"),
                             (["generate", "--fast", "lake"], "fast"),
                             (["generate", "--fast", "--gpu", "lake"], "fgpu"),
                             (["bench", "--fast"], "fbench"),
                             (["bench"], "bench"), (["bench", "--preview"], "mini")):
            with patch.object(draw, "terminal") as term:
                draw.main(argv)
                self.assertEqual(term.call_args.args[-1], action)
        with patch.object(draw, "terminal") as term:
            self.assertEqual(draw.main(["generate", "--fast", "--preview", "lake"]), 2)
            self.assertEqual(draw.main(["bench", "--preview", "--fast"]), 2)
            term.assert_not_called()
        self.assertIn("CPU が高速", draw.comparison_text(1, 2))
        self.assertIn("GPU が高速", draw.comparison_text(2, 1))

    def test_cancel_probe_or_second_leg_does_not_publish(self):
        self.add_gpu()
        self.ready()
        for mode in ("probe_stall", "test_gpu_hold"):
            self.mode.write_text(mode)
            marker = self.home / "pid"
            self.command("mini", "lake")
            deadline = time.monotonic() + 6
            while not marker.exists() and time.monotonic() < deadline:
                time.sleep(.02)
            self.assertTrue(marker.exists())
            self.command("cancel")
            self.result("cancelled")
            with self.assertRaises(ProcessLookupError):
                os.kill(int(marker.read_text()), 0)
            marker.unlink()
            self.assertFalse(list(draw.pictures().iterdir()))
            self.assertFalse((draw.state_dir() / "last-comparison.txt").exists())

    def test_missing_and_invalid_requests_do_not_install_or_run(self):
        self.model.unlink()
        self.command("status")
        event, = self.client.poll()
        self.assertEqual(event["status"], "missing")
        self.assertIn("aurora draw setup", event["message"])
        self.command("ask", "lake")
        self.result("missing")
        self.assertFalse(self.client.send("setup"))
        self.assertFalse(self.client.send("ask", "字" * 401))
        self.assertFalse(self.client.send("ask", "a\0b"))
        self.model.write_bytes(b"GGUF-test")
        self.ready()
        for prompt in ("  ", "<lora:other:1>", "字" * 401, "bad\0prompt"):
            self.assertEqual(self.render(prompt)["status"], "error")
        self.engine.unlink()
        self.assertEqual(draw.status()["status"], "missing")
        self.assertFalse((self.home / "digest").exists())
        self.assertFalse(draw.pictures().exists())

    def test_prompt_is_data_and_preview_is_private(self):
        self.ready()
        text = 'PRIVATE "lake"\n$(touch "$HOME/injected") ; --seed 2 -o other.png'
        self.command("ask", text)
        event = self.result("done")
        self.assertEqual((self.home / "digest").read_text(), hashlib.sha256(text.encode()).hexdigest())
        self.assertFalse((self.home / "injected").exists())
        self.assertNotIn("PRIVATE", str(event))
        self.assertEqual(event["png"], self.fixture.read_bytes())
        saved = draw.pictures() / event["filename"]
        for path in (saved, self.session.preview):
            self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)
            self.assertEqual(path.read_bytes(), event["png"])
        self.assertEqual(stat.S_IMODE(draw.pictures().stat().st_mode), 0o700)
        with self.assertRaises(ValueError):
            self.client.preview(dict(event, filename="../fixture"))
        self.session.preview.write_bytes(b"wrong")
        with self.assertRaises(ValueError):
            self.client.preview(event)
        self.session.preview.unlink()
        self.session.preview.symlink_to(saved)
        with self.assertRaises(OSError):
            self.client.preview(event)
        self.command("close")
        self.assertFalse(self.session.preview.is_symlink())
        self.assertEqual(saved.read_bytes(), event["png"])

    def test_cancel_reaps_process_and_releases_generation_lock(self):
        self.ready()
        self.mode.write_text("hold")
        self.command("ask", "lake")
        marker = self.home / "pid"
        deadline = time.monotonic() + 4
        while not marker.exists() and time.monotonic() < deadline:
            time.sleep(.02)
        self.assertTrue(marker.exists())
        self.assertEqual(self.render()["status"], "error")
        self.command("cancel")
        self.result("cancelled")
        with self.assertRaises(ProcessLookupError):
            os.kill(int(marker.read_text()), 0)
        self.assertFalse(self.session.preview.exists())
        self.assertFalse(list(draw.pictures().iterdir()))
        self.mode.write_text("ok")
        self.command("ask", "new landscape")
        self.result("done")
        self.assertEqual(len(list(draw.pictures().iterdir())), 1)

    def test_collision_does_not_replace_an_existing_picture(self):
        with patch.object(draw, "datetime") as clock, patch.object(draw.secrets, "token_hex", return_value="abc12345"):
            clock.now.return_value = datetime(2027, 1, 1)
            result = self.render()
            self.assertEqual(result["status"], "done")
            self.assertEqual(result["seed"], 42)
            saved = draw.pictures() / result["filename"]
            saved.write_bytes(b"existing")
            self.assertEqual(self.render()["status"], "error")
            self.assertEqual(saved.read_bytes(), b"existing")

    def test_does_not_follow_pictures_symlink_or_publish_interrupted_save(self):
        target = self.home / "elsewhere"
        target.mkdir()
        pictures = self.home / "Pictures"
        pictures.symlink_to(target)
        self.assertEqual(self.render()["status"], "error")
        self.assertFalse(list(target.iterdir()))
        pictures.unlink()
        with patch.object(draw.os, "fsync", side_effect=OSError):
            self.assertEqual(self.render()["status"], "error")
        self.assertFalse(self.session.preview.exists())
        self.assertFalse(list(draw.pictures().iterdir()))

    def test_timeout_failure_and_invalid_files_publish_nothing(self):
        self.mode.write_text("hold")
        with patch.object(draw, "TIMEOUT", 0):
            self.assertEqual(self.render()["status"], "error")
        for mode in ("link", "fail"):
            self.mode.write_text(mode)
            result = self.render("PRIVATE")
            self.assertEqual(result["status"], "error")
            self.assertNotIn("PRIVATE", result["message"])
        self.mode.write_text("ok")
        image = self.fixture.read_bytes()
        wrong_width = image[:16] + struct.pack(">I", 256) + image[20:]
        for data in (image[:-1], wrong_width, image + bytes(draw.MAX_IMAGE)):
            self.fixture.write_bytes(data)
            self.assertEqual(self.render()["status"], "error")
        self.assertFalse(self.session.preview.exists())
        self.assertFalse(list(draw.pictures().iterdir()))
