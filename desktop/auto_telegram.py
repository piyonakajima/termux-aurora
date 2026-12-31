"""Dedicated, opt-in Telegram bot. No remote review, credentials or file sharing."""
from contextlib import closing, redirect_stdout
import getpass
import http.client
import io
import json
import os
import re
import secrets
import sqlite3
import stat
import sys
import tempfile
import warnings


class TelegramError(Exception):
    """Fixed diagnostics only. Telegram URLs contain the token."""


TOKEN = re.compile(r"[0-9]{1,18}:[A-Za-z0-9_-]{20,128}")
FAILED = "Telegram に接続できません。専用ボットへの /start、本人の ID、通信を確認してください。"
BUSY = "Telegram の処理中です。数秒待って再試行してください。"
PROBLEMS = (OSError, http.client.HTTPException, ValueError, TypeError, KeyError,
            RecursionError, sqlite3.Error, TelegramError)


def _api(token, method, **body):
    # Fixed TLS host, no proxy inheritance, redirects, retries or URL logging.
    try:
        with closing(http.client.HTTPSConnection("api.telegram.org", timeout=4)) as conn:
            conn.request("POST", "/bot" + token + "/" + method, json.dumps(body).encode(),
                         {"Content-Type": "application/json"})
            response = conn.getresponse()
            if response.status == 200:
                result = json.loads(response.read(1024 * 1024))
                if isinstance(result, dict) and result.get("ok") is True:
                    return result["result"]
    except PROBLEMS:
        pass
    raise TelegramError(FAILED)


def _updates(token, offset):
    values = _api(token, "getUpdates", offset=offset, limit=1 if offset < 0 else 20,
                  timeout=1, allowed_updates=["message"])
    if not isinstance(values, list) or any(not isinstance(u, dict) or
           type(u.get("update_id")) is not int or u["update_id"] < 0 for u in values):
        raise TelegramError(FAILED)
    return values


def _file(queue):
    return queue.base / "telegram.json"


def enabled(queue):
    return _file(queue).is_file()


def _settings(queue):
    fd = os.open(_file(queue), os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_mode & 0o077:
            raise TelegramError(FAILED)
        cfg = json.loads(stream.read(8192))
    if (not isinstance(cfg, dict) or not TOKEN.fullmatch(cfg["token"])
            or type(cfg["owner"]) is not int or cfg["owner"] <= 0):
        raise TelegramError(FAILED)
    return cfg


def configure(queue, choose_project, folder):
    if not (sys.stdin.isatty() and sys.stdout.isatty()):
        raise TelegramError("Telegram の設定は Termux の対話画面で行ってください。")
    print("専用ボットに本人のアカウントから /start を送ってください。")
    print("このボットの未読分を破棄します。依頼文は Telegram と Codex に送られます。")
    print("本人の個別チャットで /add 依頼文、/status、/stop を受け付けます。")
    name = choose_project()
    _, identity = folder(name)
    owner = input("本人の Telegram ユーザー ID（数字）> ").strip()
    if not re.fullmatch(r"[1-9][0-9]{0,15}", owner):
        raise TelegramError("ユーザー ID を数字で入力してください。")
    owner = int(owner)
    if input("このフォルダで依頼の受付と通知を有効にしますか？ [y/N] ").lower().strip() != "y":
        return
    with warnings.catch_warnings():
        warnings.simplefilter("error", getpass.GetPassWarning)
        try:
            token = getpass.getpass("専用ボットのトークン（非表示）> ").strip()
        except getpass.GetPassWarning:
            raise TelegramError("トークンを非表示で入力できないため中止しました。") from None
    if not TOKEN.fullmatch(token):
        raise TelegramError("トークンの形式を確認してください。")
    with queue.lock("telegram.lock") as free:
        if not free:
            raise TelegramError(BUSY)
        chat = _api(token, "getChat", chat_id=owner)
        if not isinstance(chat, dict) or chat.get("type") != "private" or chat.get("id") != owner:
            raise TelegramError(FAILED)
        backlog = _updates(token, -1)
        offset = max((u["update_id"] + 1 for u in backlog), default=0)
        sid = secrets.token_hex(16)
        config = dict(token=token, owner=owner, name=name, identity=identity, sid=sid)
        with tempfile.NamedTemporaryFile(dir=queue.base, mode="w", delete=False) as stream:
            tmp = stream.name
            try:
                json.dump(config, stream)
                stream.close()
                with queue.db:
                    queue.db.execute("CREATE TABLE IF NOT EXISTS bot_cursor (sid TEXT PRIMARY KEY, offset INTEGER)")
                    queue.db.execute("DELETE FROM bot_cursor")
                    queue.db.execute("INSERT INTO bot_cursor VALUES (?,?)", (sid, offset))
                    os.replace(tmp, _file(queue))
            finally:
                if os.path.exists(tmp):
                    os.unlink(tmp)
    print("Telegram を設定しました。待機中の確認時にメッセージを読みます。")


def disable(queue):
    with queue.lock("telegram.lock") as free:
        if not free:
            raise TelegramError(BUSY)
        _file(queue).unlink(missing_ok=True)
        with queue.db:
            queue.db.execute("DROP TABLE IF EXISTS bot_cursor")
    print("Telegram の設定を削除しました。登録済みの依頼は残ります。")


def _command(update, owner):
    message = update.get("message")
    if not isinstance(message, dict) or any(k in message for k in
            ("edit_date", "forward_origin", "via_bot", "sender_chat", "business_connection_id")):
        return ""
    chat, sender = message.get("chat"), message.get("from")
    if not isinstance(chat, dict) or not isinstance(sender, dict):
        return ""
    if (chat.get("type") != "private" or sender.get("is_bot") is not False
            or chat.get("id") != owner or sender.get("id") != owner):
        return ""
    text = message.get("text")
    return text.strip() if isinstance(text, str) else ""


def _reply(cfg, text):
    _api(cfg["token"], "sendMessage", chat_id=cfg["owner"], text=text)


def _poll(queue, cfg):
    db = queue.db
    row = db.execute("SELECT offset FROM bot_cursor WHERE sid=?", (cfg["sid"],)).fetchone()
    if not row:
        return False
    offset = row[0]
    reply = False
    for update in _updates(cfg["token"], offset):
        if queue.stopped():
            break
        if update["update_id"] < offset:
            continue
        offset = update["update_id"] + 1
        text = _command(update, cfg["owner"])
        # Queue.add commits its INSERT and this cursor advance together. A
        # failed delivery must never cause a second charge for the same task.
        with db:
            db.execute("UPDATE bot_cursor SET offset=? WHERE sid=?", (offset, cfg["sid"]))
            if text == "/stop":
                queue.stopping.touch()
            elif text.startswith("/add "):
                try:
                    with redirect_stdout(io.StringIO()):
                        queue.add(cfg["name"], text[5:], expected_identity=cfg["identity"])
                except ValueError:
                    # Stale project or rejected prompt. Do not replay it later.
                    pass
                reply = True
            elif text == "/status":
                reply = True
    if reply and not queue.stopped():
        counts = dict(db.execute("SELECT state, count(*) FROM jobs WHERE name=? AND identity=? GROUP BY state",
                                 (cfg["name"], cfg["identity"])))
        _reply(cfg, f"待機 {counts.get('queued', 0)}  確認待ち {counts.get('ready', 0)}  保留 {counts.get('paused', 0)}")
    return True


def poll(queue):
    try:
        if not enabled(queue):
            return True
        with queue.lock("telegram.lock") as free:
            return not free or _poll(queue, _settings(queue))
    except PROBLEMS:
        return False


def notify(queue, job_id, state):
    try:
        if state not in ("ready", "paused") or not enabled(queue):
            return
        with queue.lock("telegram.lock") as free:
            if free:
                cfg = _settings(queue)
                if queue.db.execute("SELECT 1 FROM jobs WHERE id=? AND state=? AND name=? AND identity=?",
                                    (job_id, state, cfg["name"], cfg["identity"])).fetchone():
                    _reply(cfg, f"#{job_id} " + ("確認待ち" if state == "ready" else "保留"))
    except PROBLEMS:
        pass
