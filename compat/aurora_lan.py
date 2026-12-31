"""Opt-in Termux worker for fixed, verified GPU batches on a private IPv4 LAN."""
from contextlib import suppress
import fcntl
import hashlib
import hmac
import ipaddress
import json
import os
from pathlib import Path
import re
import secrets
import select
import socket
import ssl
import subprocess
import sys
import tempfile
from time import monotonic

PORT = 48821
STATE = Path.home() / ".local/state/aurora/worker"
LAN = tuple(map(ipaddress.IPv4Network, ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")))
FIELDS = ("model", "gpu", "vendor", "gl")
DENIED = "登録を確認できません。子機をもう一度登録してください。"
OFFLINE = "子機と通信できません。同じ Wi-Fi、IP と子機の待機状態を確認してください。"
INVALID = "子機からの応答が正しくありません。両端末の Aurora を更新してください。"
ERRORS = {"auth": DENIED, "code": "確認番号が違うか、入力時間を過ぎました。",
          "gpu": "子機の GPU を利用できません。子機の Termux を確認してください。"}


class LanError(RuntimeError):
    pass


def private_ip(value):
    try:
        ip = ipaddress.IPv4Address(value) if isinstance(value, str) else None
        if ip and any(ip in net for net in LAN):
            return str(ip)
    except ValueError:
        pass
    raise LanError("自宅の Wi-Fi に接続し、子機のプライベート IPv4 アドレスを指定してください。")


def _local_ip():
    # Ask the kernel which interface it would use. No datagram is sent.
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.connect(("192.0.2.1", 9))
            return private_ip(sock.getsockname()[0])
    except (OSError, LanError):
        raise LanError("子機の IP が不明です。worker の後に Wi-Fi の IPv4 アドレスを指定してください。") from None


def _hex(text, n=64):
    return isinstance(text, str) and len(text) == n and re.fullmatch("[0-9a-f]+", text) is not None


def local_worker_id():
    try:
        key = (STATE / "id").read_text(encoding="ascii")
        return key if _hex(key, 32) else ""
    except (OSError, UnicodeError):
        return ""


def _save(name, data):
    fd, path = tempfile.mkstemp(dir=STATE)
    try:
        with os.fdopen(fd, "wb") as dst:
            dst.write(data)
        os.replace(path, STATE / name)
    finally:
        Path(path).unlink(missing_ok=True)


def _server_context():
    # One private PEM, published atomically so an interrupted first launch
    # cannot leave a key that belongs to a different certificate.
    pem = STATE / "worker.pem"
    if not pem.exists():
        try:
            with tempfile.TemporaryDirectory(dir=STATE) as work:
                key, cert = Path(work) / "key", Path(work) / "cert"
                subprocess.run(["openssl", "req", "-x509", "-newkey", "ec",
                                "-pkeyopt", "ec_paramgen_curve:prime256v1", "-nodes",
                                "-days", "3650", "-subj", "/CN=AuroraCluster",
                                "-keyout", key, "-out", cert], timeout=15, check=True,
                               stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                               stderr=subprocess.DEVNULL)
                _save("worker.pem", key.read_bytes() + cert.read_bytes())
        except (OSError, subprocess.SubprocessError):
            raise LanError("子機で pkg install openssl-tool を実行し、空き容量を確認してください。") from None
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    ctx.load_cert_chain(pem)
    if not local_worker_id():
        _save("id", secrets.token_hex(16).encode())
    return ctx


def _code(sock):
    # Both terminals independently derive the same short number for this
    # specific TLS session. Never transmit the number in an application message.
    binding = sock.get_channel_binding()
    if not binding:
        raise LanError("この TLS 接続では登録できません。Termux の Python を更新してください。")
    value = int.from_bytes(hashlib.sha256(binding).digest()[:8], "big")
    return f"{value % 100000000:08d}"


def _send(sock, **message):
    sock.settimeout(5)
    sock.sendall(json.dumps(message, ensure_ascii=False, separators=(",", ":")).encode() + b"\n")


def _flat(items):
    # No nesting or duplicate keys in any command or reply.
    data = dict(items)
    if len(data) != len(items) or any(type(value) not in (str, int) for value in data.values()):
        raise LanError(INVALID)
    return data


def _read(sock, timeout):
    # One request in flight. Limit both frame size and total read time.
    deadline = monotonic() + timeout
    data = bytearray()
    while b"\n" not in data:
        left = deadline - monotonic()
        if left <= 0:
            raise TimeoutError
        sock.settimeout(left)
        part = sock.recv(4097 - len(data))
        if not part:
            raise LanError(OFFLINE)
        data.extend(part)
        if len(data) > 4096:
            raise LanError(INVALID)
    if data.find(b"\n") != len(data) - 1:
        raise LanError(INVALID)
    try:
        msg = json.loads(data.decode("utf-8"), object_pairs_hook=_flat)
    except (ValueError, RecursionError):
        raise LanError(INVALID) from None
    if not isinstance(msg, dict):
        raise LanError(INVALID)
    return msg


def _approve(sock, ip):
    expected = _code(sock)
    _send(sock, status="confirm")
    print(f"\n{ip} から登録リクエストが届きました。承認すると以前の登録は無効になります。")
    print("親機の8桁の番号を60秒以内に入力して Enter（空で拒否）", flush=True)
    readers, _, _ = select.select([sys.stdin, sock], [], [], 60)
    if sock in readers or sys.stdin not in readers:
        return False
    return sys.stdin.readline(32).strip() == expected


def _session(sock, ip, info):
    msg = _read(sock, 5)
    if msg == {"op": "pair-v1"}:
        if not _approve(sock, ip):
            print("登録を中止しました。次の接続を待ちます。", flush=True)
            _send(sock, error="code")
            return
        token = secrets.token_hex(32)
        _save("auth", hashlib.sha256(token.encode()).hexdigest().encode())
        _send(sock, token=token, id=local_worker_id(), **info)
        print(f"{ip} を登録しました。この画面のまま親機で比較を開始してください。", flush=True)
        return
    token = msg.get("token")
    if set(msg) != {"op", "token"} or msg["op"] != "auth-v1" or not _hex(token):
        raise LanError(INVALID)
    auth = STATE / "auth"
    fingerprint = hashlib.sha256(token.encode()).hexdigest().encode()
    if not auth.exists() or not hmac.compare_digest(auth.read_bytes(), fingerprint):
        _send(sock, error="auth")
        return
    _send(sock, id=local_worker_id(), **info)
    if _read(sock, 75) != {"op": "prepare"}:
        raise LanError(INVALID)
    from aurora_batch import BatchError, Engine
    try:
        with Engine() as engine:
            _send(sock, status="ready")
            # The coordinator may run its solo pass before assigning any work.
            stop = monotonic() + 300
            while monotonic() < stop:
                job = _read(sock, 75)
                if set(job) != {"start", "count"} or not _valid_job(job["start"], job["count"]):
                    raise LanError(INVALID)
                _send(sock, digest=engine.batch(job["start"], job["count"]))
    except BatchError as exc:
        print(f"GPU 測定を停止しました。{exc}", file=sys.stderr)
        _send(sock, error="gpu")


def _valid_job(start, count):
    return type(start) is int and 0 <= start <= 1000000 and type(count) is int and count == 32


def _worker_info():
    from aurora_cluster import device, monitor
    probe = monitor("probe", lambda _: None, None)
    if probe.get("status") != "ready":
        raise LanError(probe.get("error") or "子機の GPU を確認できません。")
    probe["model"] = device()["model"]
    return {k: "".join(c for c in probe[k] if c.isprintable())[:160] for k in FIELDS}


def worker(ip=None, reset=False):
    ip = _local_ip() if ip is None else private_ip(ip)
    try:
        STATE.mkdir(mode=0o700, exist_ok=True, parents=True)
        with (STATE / "lock").open("a") as lock, socket.socket(socket.AF_INET) as listener:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                raise LanError("この端末ではすでに子機が待機中です。") from None
            if reset:
                (STATE / "auth").unlink(missing_ok=True)
                print("以前の登録を解除しました。")
            ctx = _server_context()
            info = _worker_info()
            listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            listener.bind((ip, PORT))
            listener.listen(4)
            print(f"{info['model']}  {info['gpu']}\n子機の IP  {ip}")
            print("親機のクラスタ管理でこの IP を登録してください。待機を終了するには Ctrl+C。", flush=True)
            while True:
                client, address = listener.accept()
                with client:
                    try:
                        peer_ip = private_ip(address[0])
                        client.settimeout(5)
                        client.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
                        with ctx.wrap_socket(client, server_side=True) as tls:
                            _session(tls, peer_ip, info)
                    except (LanError, OSError, ValueError):
                        # Disconnects and malformed frames end this session only.
                        continue
    except KeyboardInterrupt:
        print("\n子機の待機を終了しました。")
        return 0
    except (OSError, ValueError, subprocess.SubprocessError):
        raise LanError(f"子機を起動できません。Wi-Fi の IP、ポート {PORT}、空き容量を確認してください。") from None


def _info(reply):
    data = {key: reply.get(key) for key in FIELDS}
    if not all(isinstance(x, str) and 0 < len(x) <= 160 and x.isprintable() for x in data.values()):
        raise LanError(INVALID)
    return data


class Remote:
    """One blocking, cancellable TLS session per registered worker."""

    def __init__(self, peer):
        self.peer = peer
        self.sock = None
        self.closed = False
        self.info = {}

    def _connect(self):
        ip = private_ip(self.peer.get("ip"))
        # First use requires an out-of-band code on the worker. Reconnects pin
        # its exact certificate before any credentials are sent to the network.
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        ctx.minimum_version = ssl.TLSVersion.TLSv1_2
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        with socket.socket(socket.AF_INET) as raw:
            raw.settimeout(5)
            raw.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            raw.connect((ip, PORT))
            self.sock = ctx.wrap_socket(raw, do_handshake_on_connect=False)
        if self.closed:
            raise LanError(OFFLINE)
        self.sock.do_handshake()
        self.pin = hashlib.sha256(self.sock.getpeercert(binary_form=True)).hexdigest()

    def _reply(self, timeout=15):
        reply = _read(self.sock, timeout)
        if "error" in reply:
            err = reply["error"]
            raise LanError(ERRORS.get(err, INVALID) if isinstance(err, str) else INVALID)
        return reply

    def __enter__(self):
        try:
            self._connect()
            if (not _hex(self.peer.get("pin")) or not _hex(self.peer.get("token"))
                    or not _hex(self.peer.get("id"), 32) or not hmac.compare_digest(self.pin, self.peer["pin"])):
                raise LanError(DENIED)
            _send(self.sock, op="auth-v1", token=self.peer["token"])
            data = self._reply(6)
            if data.get("id") != self.peer["id"]:
                raise LanError(DENIED)
            self.info = _info(data)
            return self
        except BaseException as exc:
            self.close()
            if isinstance(exc, (OSError, ValueError)):
                raise LanError(OFFLINE) from None
            raise

    def prepare(self):
        try:
            _send(self.sock, op="prepare")
            if self._reply(22) != {"status": "ready"}:
                raise LanError(INVALID)
            return self.info
        except (OSError, ValueError):
            raise LanError(OFFLINE) from None

    def batch(self, start, count):
        if not _valid_job(start, count):
            raise LanError("分散計算の単位が正しくありません。")
        try:
            _send(self.sock, start=start, count=count)
            data = self._reply()
            if set(data) != {"digest"} or not _hex(data["digest"]):
                raise LanError(INVALID)
            return data["digest"]
        except (OSError, ValueError):
            raise LanError(OFFLINE) from None

    def close(self):
        self.closed = True
        if self.sock is not None:
            with suppress(OSError):
                self.sock.shutdown(socket.SHUT_RDWR)
            self.sock.close()

    def __exit__(self, *_):
        self.close()


def pair(ip, show):
    link = Remote({"ip": ip})
    try:
        link._connect()
        _send(link.sock, op="pair-v1")
        if link._reply(6) != {"status": "confirm"}:
            raise LanError(INVALID)
        show(_code(link.sock))
        reply = link._reply(65)
        if not _hex(reply.get("token")) or not _hex(reply.get("id"), 32):
            raise LanError(INVALID)
        info = _info(reply)
        return dict(ip=ip, pin=link.pin, token=reply["token"], id=reply["id"],
                    model=info["model"], gpu=info["gpu"])
    except (OSError, ValueError):
        raise LanError(OFFLINE) from None
    finally:
        link.close()
