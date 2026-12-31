"""Aurora's headless, single-consumer queue. Run only as the Debian user."""
from contextlib import contextmanager
import fcntl
import hashlib
import json
import os
from pathlib import Path
import signal
import sqlite3
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
import auto_codex
import auto_hermes
import auto_telegram
from project_files import Project, _parts

INTERVAL = 300
LABEL = {"queued": "待機", "running": "作業中", "ready": "確認待ち",
         "paused": "保留", "cancelled": "取消", "reviewed": "確認済み"}
INTERRUPTED = "前回の実行が中断されました。自動で再送しません。"


class Notice(ValueError):
    """Safe local diagnostic, never a raw subprocess response."""


def plain(text):
    # The task and model may include terminal escape sequences or bidi controls.
    return "".join(c if c.isprintable() or c == "\n" else " " for c in text)


def folder(name, create=False):
    base = Path.home() / "Projects"
    try:
        if len(_parts(name)) != 1 or base.is_symlink():
            raise ValueError()
        root = base / name
        if create and name == "AuroraFiles":
            root.mkdir(mode=0o700, parents=True, exist_ok=True)
        if root.is_symlink() or not root.is_dir() or root.resolve() != root:
            raise ValueError()
        info = root.stat()
        return root, f"{info.st_dev}.{info.st_ino}"
    except (OSError, ValueError):
        raise Notice("Debian の ~/Projects 直下にあるフォルダ名を指定してください。リンクは使えません。") from None


def choose_project():
    base = Path.home() / "Projects"
    if base.is_dir() and not base.is_symlink():
        print("Debian の ~/Projects")
        for item in sorted(base.iterdir()):
            try:
                folder(item.name)
            except Notice:
                continue
            print(" ", item.name)
    return input("フォルダ名（Enter で AuroraFiles）> ").strip() or "AuroraFiles"


def check(hermes=False):
    if hermes:
        auto_hermes.check()
    auto_codex.check_login()
    percent = auto_codex.check_quota()
    print(f"ChatGPT で認証済み。使用率が最も高い枠は {percent:g}% です。")


def check_drafts(drafts):
    """Parse new text only. Do not execute a project's build, hooks or tests."""
    errors = []
    for item in drafts.glob("*.json"):
        draft = json.loads(item.read_text(encoding="utf-8"))
        name, text = draft["path"], draft["text"]
        try:
            if name.endswith(".py"):
                compile(text, name, "exec", dont_inherit=True)
            elif name.endswith(".json"):
                json.loads(text)
        except (SyntaxError, ValueError, RecursionError) as exc:
            errors.append(f"{name} ({getattr(exc, 'lineno', '?')} 行目)")
    return errors


class Queue:
    def __init__(self):
        self.base = Path.home() / ".local/share/aurora-auto"
        self.base.mkdir(mode=0o700, parents=True, exist_ok=True)
        if self.base.resolve() != self.base:
            raise Notice("自律モードの保存先にシンボリックリンクがあります。")
        self.base.chmod(0o700)
        self.db = sqlite3.connect(self.base / "queue.sqlite3", timeout=5)
        self.db.row_factory = sqlite3.Row
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS jobs (
              id INTEGER PRIMARY KEY, name TEXT, identity TEXT, prompt TEXT, state TEXT,
              result TEXT DEFAULT '', attempt INTEGER DEFAULT 0);
            CREATE TABLE IF NOT EXISTS worker (
              id INTEGER PRIMARY KEY, mode TEXT, last_check INTEGER, note TEXT);
            INSERT OR IGNORE INTO worker VALUES (1,'',0,'');
        """)
        self.stopping = self.base / "stop"
        self.interrupted = False

    @contextmanager
    def lock(self, name):
        with (self.base / name).open("a") as handle:
            try:
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                yield False
            else:
                yield True

    def active(self):
        with self.lock("worker.lock") as free:
            return not free

    def add(self, name, prompt, expected_identity=None):
        root, identity = folder(name, create=expected_identity is None)
        if expected_identity is not None and identity != expected_identity:
            raise Notice("Telegram の対象フォルダが変わりました。登録し直してください。")
        prompt = prompt.strip()
        if not prompt or len(prompt) > 4000 or plain(prompt) != prompt:
            raise Notice("依頼は制御文字を含まない 1〜4000 文字で入力してください。")
        with self.db:
            cur = self.db.execute("INSERT INTO jobs(name,identity,prompt,state) VALUES(?,?,?,'queued')",
                                  (name, identity, prompt))
        print(f"#{cur.lastrowid} を登録しました。対象は {root} です。")
        if not self.active():
            print("停止中です。開始は aurora auto start、1件だけ試すには aurora auto once を使います。")

    def show(self, detail=False):
        # Never poll a model to display local state.
        active = self.active()
        row = self.db.execute("SELECT * FROM worker").fetchone()
        print(f"稼働中（{row['mode']}）" if active else "停止中")
        if row["last_check"]:
            print("最終確認", time.strftime("%m/%d %H:%M %Z", time.localtime(row["last_check"])))
        if row["note"]:
            print(plain(row["note"]))
        if auto_telegram.enabled(self):
            print("Telegram 連携中" if not (self.base / "offline").exists() else "Telegram の受信を確認できません。")
        count = 0
        for job in self.db.execute("SELECT * FROM jobs ORDER BY id DESC"):
            state = job["state"]
            if not detail and state in ("cancelled", "reviewed"):
                continue
            if state == "running" and not active:
                state = "paused"
            title = plain(job["prompt"]).replace("\n", " ")[:48]
            print(f"#{job['id']}  {LABEL[state]}  {job['name']}  {title}")
            if state == "paused":
                print("  ", plain(job["result"] or INTERRUPTED))
            count += 1
        if not count:
            print("未処理の依頼はありません。aurora auto add で登録できます。")

    def change(self, action, number):
        if not number:
            self.show(True)
            number = input("依頼番号 > ").strip()
        if not number.isascii() or not number.isdigit() or len(number) > 16:
            raise Notice("依頼番号を数字で指定してください。")
        job = self.db.execute("SELECT * FROM jobs WHERE id=?", (number,)).fetchone()
        if not job:
            raise Notice("その番号の依頼はありません。")
        if action == "review":
            return self.review(job)
        new, allowed = ("queued", ["paused"]) if action == "retry" else ("cancelled", ["queued", "paused"])
        with self.lock("worker.lock") as free:
            if free:
                allowed.append("running")  # interrupted by Android
            if job["state"] not in allowed:
                raise Notice("待機中の取消、保留中の取消・再登録だけが可能です。作業中なら先に停止してください。")
            with self.db:
                changed = self.db.execute("UPDATE jobs SET state=?, result='' WHERE id=? AND state=?",
                                          (new, number, job["state"])).rowcount
            if not changed:
                raise Notice("状態が変わりました。一覧を確認してください。")
        print(f"#{number}  {LABEL[new]}")
        if new == "queued" and not self.active():
            print("再登録しました。aurora auto start で再開します。")

    def drafts(self, job):
        return self.base / f"drafts-{job['id']}-{job['attempt']}"

    def review(self, job):
        print(plain(job["prompt"]))
        print(plain(job["result"]))
        if job["state"] != "ready":
            print("新たに反映できる変更案はありません。")
            return
        if not (sys.stdin.isatty() and sys.stdout.isatty()):
            raise Notice("変更の確認は Termux の対話画面で行ってください。")
        with self.lock("review.lock") as free:
            if not free or self.db.execute("SELECT state FROM jobs WHERE id=?", (job["id"],)).fetchone()[0] != "ready":
                raise Notice("別の画面で確認中、または確認済みです。")
            root = self.project(job)
            drafts = self.drafts(job)
            if not drafts.is_dir() or drafts.is_symlink():
                raise Notice("変更案のフォルダを確認できません。")
            project = Project(root, drafts)
            if any(drafts.glob("*.json")):
                print("対象", root)
                if input("差分を確認しますか？ [y/N] ").strip().lower() != "y":
                    return
                print("保存した変更案", project.review(), "件")
                if project.failed_saves:
                    raise Notice("保存できなかった変更案があります。確認待ちのまま残します。")
            if input("この依頼を確認済みにしますか？ [y/N] ").strip().lower() == "y":
                with self.db:
                    self.db.execute("UPDATE jobs SET state='reviewed' WHERE id=?", (job["id"],))

    @staticmethod
    def project(job):
        root, identity = folder(job["name"])
        if identity != job["identity"]:
            raise Notice("登録時からフォルダが変わりました。対象を確認し、別の依頼として登録してください。")
        return root

    def stopped(self):
        return self.interrupted or self.stopping.exists()

    def stop(self):
        if not self.active():
            print("停止中です。")
            return
        self.stopping.touch()
        for _ in range(60):
            if not self.active():
                print("停止しました。")
                return
            time.sleep(.2)
        raise Notice("停止を要求しました。aurora auto status で再確認してください。")

    def tick(self):
        if self.stopped():
            return
        if auto_telegram.enabled(self):
            if auto_telegram.poll(self):
                (self.base / "offline").unlink(missing_ok=True)
            else:
                (self.base / "offline").touch()
            if self.stopped():
                return
        with self.db:
            self.db.execute("UPDATE worker SET last_check=?", (int(time.time()),))
            job = self.db.execute("""
                UPDATE jobs SET state='running', attempt=attempt+1 WHERE id=(
                  SELECT MIN(id) FROM jobs WHERE state='queued'
                ) RETURNING *""").fetchone()
        if not job:
            return
        try:
            root = self.project(job)
            drafts = self.drafts(job)
            drafts.mkdir(mode=0o700)
            answer = auto_codex.run(root, drafts, job["prompt"], self.stopped)
            errors = check_drafts(drafts)
            if errors and not self.stopped():
                # Keep the first set separate. A failed retry must never
                # promote an incomplete proposal to the review queue.
                drafts.rename(drafts.with_suffix(".invalid"))
                drafts.mkdir(mode=0o700)
                prompt = job["prompt"] + "\n前の提案に構文エラーがありました。" + "、".join(errors)
                answer = auto_codex.run(root, drafts, prompt + "。元のファイルから全変更案を作り直してください。", self.stopped)
                if not any(drafts.glob("*.json")) or check_drafts(drafts):
                    raise Notice("変更案を作り直しましたが、構文検査を通った変更案がありません。")
            if self.stopped():
                raise Notice(INTERRUPTED)
            count = len(list(drafts.glob("*.json")))
            self.finish(job, "ready", f"変更案 {count} 件。元のファイルは未変更です。\n" + plain(answer))
        except (Notice, auto_codex.RunError) as exc:
            self.finish(job, "paused", INTERRUPTED if self.stopped() else str(exc))
            raise
        except (OSError, ValueError, sqlite3.Error):
            self.finish(job, "paused", "読み書きに失敗しました。保存先と空き容量を確認してください。")
            raise

    def finish(self, job, state, result):
        with self.db:
            self.db.execute("UPDATE jobs SET state=?,result=? WHERE id=?", (state, result, job["id"]))

        if not self.stopped():
            auto_telegram.notify(self, job["id"], state)

    def work(self, action):
        mode = {"run": "5分ごと", "once": "1件", "run-hermes": "Hermes 起動中"}[action]
        with self.lock("worker.lock") as free:
            if not free:
                raise Notice("すでに自律モードが動いています。")
            self.stopping.unlink(missing_ok=True)
            with self.db:
                self.db.execute("UPDATE jobs SET state='paused', result=? WHERE state='running'", (INTERRUPTED,))
                self.db.execute("UPDATE worker SET mode=?,note='',last_check=0", (mode,))
            try:
                if action == "run-hermes":
                    def hermes_tick():
                        with self.db:
                            self.db.execute("UPDATE worker SET mode='Hermes 5分ごと'")
                        self.tick()
                    auto_hermes.run(hermes_tick, self.stopped)
                else:
                    while not self.stopped():
                        self.tick()
                        if action == "once":
                            break
                        until = time.monotonic() + INTERVAL
                        while not self.stopped() and time.monotonic() < until:
                            time.sleep(1)
            except (Notice, auto_codex.RunError, auto_hermes.HermesError) as exc:
                with self.db:
                    self.db.execute("UPDATE worker SET note=?", (str(exc),))
                raise
            finally:
                with self.db:
                    self.db.execute("UPDATE jobs SET state='paused',result=? WHERE state='running'", (INTERRUPTED,))


# Pin both the bootstrap bytes and the source revision installed by it.
REVISION = "94ad1bda538da6bf2e58b0865f19103a9dcab420"
DIGEST = "80750f93ed5cf7a78ebebb58626dae41cc443f75d63feceb2f0051d10d15873e"


def install_hermes(queue):
    if queue.active():
        raise Notice("先に aurora auto stop で停止してください。")
    print("Debian に Hermes Agent の定期実行機能と専用の Python 環境を導入します。")
    print("実験版です。通信と空き容量が必要です。通常の開始には不要です。")
    if not sys.stdin.isatty() or input("実行しますか？ [y/N] ").strip().lower() != "y":
        return
    home = queue.base / "hermes-install"
    home.mkdir(mode=0o700, exist_ok=True)
    if home.is_symlink():
        raise Notice("導入先を確認してください。")
    env = dict(HOME=str(home), HERMES_HOME=str(home), LANG="C.UTF-8", SHELL="/bin/bash",
               PATH=f"{home}/.local/bin:/usr/local/bin:/usr/bin:/bin")
    url = f"https://raw.githubusercontent.com/NousResearch/hermes-agent/{REVISION}/scripts/install.sh"
    with tempfile.TemporaryDirectory() as tmp:
        script = Path(tmp) / "install.sh"
        subprocess.run(["curl", "-fsSL", "--proto", "=https", "--max-time", "90", "-o", script, url],
                       cwd=tmp, env=env, check=True)
        if hashlib.sha256(script.read_bytes()).hexdigest() != DIGEST:
            raise Notice("インストーラーを確認できなかったため実行しませんでした。")
        # Avoid downloading the full Git history, browser, web UI, voice
        # tools or gateway services. Only use the pinned Python scheduler.
        src = home / "hermes-agent"
        runtime = home / "cron-runtime"
        if src.is_symlink() or runtime.is_symlink():
            raise Notice("Hermes の導入先を確認してください。")
        subprocess.run(["git", "init", "-q", src], cwd=home, env=env, check=True)
        subprocess.run(["git", "fetch", "--depth=1", "--no-tags",
                        "https://github.com/NousResearch/hermes-agent.git", REVISION],
                       cwd=src, env=env, check=True)
        subprocess.run(["git", "checkout", "--detach", REVISION], cwd=src, env=env, check=True)
        subprocess.run(["/bin/bash", script, "--non-interactive", "--stage", "venv",
                        "--hermes-home", home, "--commit", REVISION], cwd=home, env=env, check=True)
        tools = list((home / "tools").glob("uv-0.13.5-linux-*/uv"))
        if len(tools) != 1:
            raise Notice("Hermes の Python 導入ツールを確認できません。")
        env.update(UV_PROJECT_ENVIRONMENT=str(runtime), UV_LINK_MODE="copy")
        subprocess.run([tools[0], "sync", "--frozen", "--python", "3.14", "--no-dev",
                        "--no-install-project", "--no-build"], cwd=src, env=env, check=True)
    auto_hermes.check()
    print("導入を確認しました。aurora auto hermes で開始します。")


def main(args):
    os.umask(0o077)
    if not args:
        raise Notice("Termux で aurora auto を実行してください。")
    action, *values = args
    q = Queue()
    try:
        if action == "add" and len(values) <= 2:
            name = values[0] if values else choose_project()
            if len(values) == 2:
                prompt = values[1]
            else:
                print("指定したフォルダのテキストを Codex に共有します。機密情報は入れないでください。")
                prompt = input("依頼内容 > ")
            q.add(name, prompt)
        elif action in ("cancel", "retry", "review") and len(values) <= 1:
            q.change(action, values[0] if values else "")
        elif values:
            return 2
        elif action in ("status", "list"):
            q.show(action == "list")
        elif action == "active":
            return 0 if q.active() else 1
        elif action == "stop":
            q.stop()
        elif action in ("check", "check-hermes"):
            check(action == "check-hermes")
        elif action in ("run", "run-hermes", "once"):
            def interrupt(*unused):
                q.interrupted = True
            for sig in (signal.SIGHUP, signal.SIGTERM, signal.SIGINT):
                signal.signal(sig, interrupt)
            q.work(action)
            if action == "once":
                q.show()
        elif action == "telegram-on":
            auto_telegram.configure(q, choose_project, folder)
        elif action == "telegram-off":
            auto_telegram.disable(q)
        elif action == "install-hermes":
            install_hermes(q)
        else:
            return 2
        return 0
    finally:
        q.db.close()


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except (Notice, auto_codex.RunError, auto_hermes.HermesError, auto_telegram.TelegramError) as error:
        sys.exit(str(error))
    except (EOFError, KeyboardInterrupt):
        sys.exit(130)
    except subprocess.CalledProcessError:
        sys.exit("Hermes の導入に失敗しました。通常の開始は aurora auto start です。")
    except (OSError, ValueError, sqlite3.Error):
        sys.exit("自律モードを実行できません。保存先と空き容量、導入状態を確認してください。")
