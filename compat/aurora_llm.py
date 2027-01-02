"""Termux host for first-run setup, offline Qwen chat and the private X11 bridge."""
import fcntl
from pathlib import Path
import shutil
import signal
import sys
import threading
from time import monotonic

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))
import aurora_model as model
from aurora_bridge import PromptBridge, serve_prompts, write_event, fail
from aurora_inference import Engine, InferenceError

NAME = "Qwen3.5-2B"
LIMIT = 3072
IDLE_SECONDS = 300
PROMPT = "あなたは端末内で動くアシスタントです。日本語で簡潔に、正確に答えてください。"
DEMO = "次の一文だけを日本語で返してください。こんにちは。ローカルで動作しています。"
BENCH = "日本で四季を感じられることを、春夏秋冬の順に、各季節について具体例を交えて説明してください。"


def status():
    if not shutil.which("llama-server") or not model.ready():
        return dict(status="missing", message="Termux で aurora llm setup を実行してください。初回は約1.28 GB のモデルを取得します。")
    return dict(status="ready", model=NAME, backend="CPU")


def messages(history, text):
    if not text.strip() or "\0" in text or len(text.encode()) > LIMIT:
        raise InferenceError("入力は空白以外で、UTF-8 で3,072バイト以内にしてください。")
    # One token per byte is a conservative bound. Keep complete turns only,
    # leaving room for the template, system message and 512 output tokens.
    budget = LIMIT - len(text.encode())
    previous = []
    for question, answer in reversed(history[-8:]):
        budget -= len(question.encode()) + len(answer.encode()) + 32
        if budget < 0:
            break
        previous[:0] = [dict(role="user", content=question), dict(role="assistant", content=answer)]
    return [dict(role="system", content=PROMPT), *previous, dict(role="user", content=text)]


class Session:
    text_actions = ("ask", "world")

    def __init__(self, gpu=False):
        self.history = []
        self.gpu = gpu
        self.lock = self.engine = None
        self.last_use = monotonic()

    def release(self):
        if self.engine is not None:
            self.engine.close()
            self.engine = None
        if self.lock is not None:
            self.lock.close()
            self.lock = None

    def clear(self):
        self.history.clear()
        self.release()

    def load(self):
        # Avoid loading a second copy on memory-constrained phones.
        if self.engine is None:
            folder = Path.home() / ".local/state/aurora"
            folder.mkdir(mode=0o700, parents=True, exist_ok=True)
            self.lock = (folder / "qwen.lock").open("a")
            try:
                fcntl.flock(self.lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                raise InferenceError("別の画面で Qwen を使用中です。その会話を閉じてから再試行してください。") from None
            self.engine = Engine(model.MODEL, gpu=self.gpu)

    def reply(self, text, emit, cancel, limit=512, action="ask"):
        info = status()
        if info["status"] != "ready":
            return info
        parts = []

        def forward(event):
            if event["status"] == "delta":
                parts.append(event["text"])
            if not cancel.is_set():
                emit(event)
        try:
            turns = messages(self.history if action == "ask" else [], text)
            if action == "world":
                limit = min(limit, 160)
            self.load()
            stats = self.engine.generate(turns, forward, cancel, limit=limit)
            if cancel.is_set():
                self.release()
                return dict(status="cancelled")
            answer = "".join(parts)
            if not answer.strip():
                raise InferenceError("回答を受け取れませんでした。もう一度お試しください。")
            if action == "ask":
                self.history.append((text, answer))
                self.history = self.history[-8:]
            self.last_use = monotonic()
            return dict(status="done", **stats)
        except (OSError, InferenceError, ValueError) as exc:
            self.release()
            if cancel.is_set():
                return dict(status="cancelled")
            return fail(str(exc) if isinstance(exc, InferenceError) else "Qwen の起動に失敗しました。Termux で aurora llm status を確認してください。")


class Bridge(PromptBridge):
    def __init__(self, output):
        super().__init__(output, Session(), status, LIMIT)


def serve(directory):
    return serve_prompts(directory / "qwen-in", Bridge(directory / "qwen-out"), IDLE_SECONDS)


def plain(text):
    return "".join(c for c in text if c.isprintable() or c in "\n\t")


def terminal(command, gpu=False):
    if command == "setup":
        if not shutil.which("llama-server"):
            print("Termux で pkg install llama-cpp を実行してください。", file=sys.stderr)
            return 1
        print("[2/3] Qwen3.5-2B Q4_K_M の取得と検証（初回約1.28 GB）", flush=True)
        def progress(percent, message):
            print(f"\r{percent:3d}%  {message}   ", end="", flush=True)
        model.install(progress)
        print("\n[3/3] インターネットを使わずに応答をテストします。", flush=True)
    info = status()
    if info["status"] != "ready":
        print(info["message"], file=sys.stderr)
        return 1
    if command == "status":
        print(f"{NAME} Q4_K_M  {model.MODEL}\nllama-server  {shutil.which('llama-server')}")
        if not model.verify():
            print("検証に失敗しました。モデルを別名に移動し、aurora llm setup で再取得してください。", file=sys.stderr)
            return 1
        print("SHA-256 検証済み。aurora llm chat で会話できます。")
        return 0

    def show(event):
        if event["status"] == "delta":
            print(plain(event["text"]), end="", flush=True)
        else:
            print(plain(event.get("message", "")), file=sys.stderr, flush=True)

    session = Session(gpu=gpu)
    try:
        print(NAME, "GPU 指定（試験用）" if gpu else "CPU", file=sys.stderr)
        if command == "chat":
            print("終了は /exit、会話のリセットは /clear。履歴は保存しません。", file=sys.stderr)
        while True:
            if command in ("setup", "bench"):
                prompt = DEMO if command == "setup" else BENCH
            else:
                try:
                    prompt = input("あなた > " if sys.stdin.isatty() else "")
                except EOFError:
                    return 0
                if prompt == "/exit":
                    return 0
                if prompt == "/clear":
                    session.clear()
                    continue
                if not prompt.strip():
                    continue
            if sys.stdin.isatty():
                print("Qwen > ", end="", flush=True)
            limit = {"setup": 48, "bench": 128}.get(command, 512)
            result = session.reply(prompt, show, threading.Event(), limit)
            print()
            if result["status"] != "done":
                print(result.get("message", "回答を中止しました。"), file=sys.stderr)
                return 1
            print(f'{result["tokens"]} トークン  {result["tps"]:.1f} トークン/秒  {result["elapsed"]:.1f} 秒', file=sys.stderr)
            if result["truncated"]:
                print("回答は長さの上限で終了しました。", file=sys.stderr)
            if command != "chat":
                return 0
    finally:
        session.clear()


def main(args):
    if len(args) == 2 and args[0] == "_serve":
        signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
        return serve(Path(args[1]))
    if args in (["setup"], ["status"], ["chat"], ["bench"], ["chat", "--gpu"], ["bench", "--gpu"]):
        return terminal(args[0], len(args) == 2)
    return 2


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except KeyboardInterrupt:
        print("\n中止しました。", file=sys.stderr)
        sys.exit(130)
    except (OSError, model.ModelError, InferenceError) as exc:
        print(f"Qwen  {exc}", file=sys.stderr)
        sys.exit(1)
