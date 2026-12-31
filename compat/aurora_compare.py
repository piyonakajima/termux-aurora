"""Single-coordinator, fixed-work comparisons using Aurora's verified FP32 kernel."""
from concurrent.futures import ThreadPoolExecutor, wait, FIRST_EXCEPTION
from contextlib import ExitStack
import datetime
import fcntl
from ipaddress import IPv4Address, IPv4Network
import json
import os
from pathlib import Path
import re
import tempfile
import threading
from time import monotonic

from aurora_batch import Engine, BatchError
from aurora_lan import Remote, LanError, local_worker_id, pair

STATE = Path.home() / ".local/state/aurora"
MAX_PEERS = 7
BATCH = 32
GFLOP = 2 * 512**3 / 1e9
NETWORKS = tuple(IPv4Network(net) for net in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16"))


class CompareError(RuntimeError):
    pass


def check_ip(text):
    try:
        if isinstance(text, str) and any(IPv4Address(text) in net for net in NETWORKS):
            return text
    except ValueError:
        pass
    raise CompareError("子機の Wi-Fi の IPv4 アドレスを入力してください。")


def label(text, limit):
    if not isinstance(text, str) or not text.strip():
        raise CompareError("端末情報を確認できません。")
    return "".join(c for c in text.strip() if c.isprintable())[:limit]


def checked(row):
    if not isinstance(row, dict) or not all(isinstance(row.get(k), str)
            and re.fullmatch(pattern, row[k]) for k, pattern in (
                ("id", "[a-f0-9]{32}"), ("token", "[a-f0-9]{64}"), ("pin", "[a-f0-9]{64}"))):
        raise CompareError("子機の登録情報が不正です。")
    return dict(id=row["id"], pin=row["pin"], token=row["token"], ip=check_ip(row.get("ip")),
                model=label(row.get("model"), 20), gpu=label(row.get("gpu"), 31))


def read_state():
    file = STATE / "cluster-v1.json"
    try:
        with file.open(encoding="utf-8") as f:
            data = json.loads(f.read(32768))
        slots = set()
        peers = []
        for row in data["peers"]:
            slot = row["slot"]
            if type(slot) is not int or not 1 <= slot <= MAX_PEERS or slot in slots:
                raise ValueError
            slots.add(slot)
            peers.append(dict(checked(row), slot=slot))
        if any(len({p[k] for p in peers}) != len(peers) for k in ("ip", "id", "pin")):
            raise ValueError
        last = data.get("last")
        if last is not None:
            # Whitelist what may cross the PRoot boundary. Never send credentials.
            last = dict(date=label(last["date"], 16), total=int(last["total"]),
                        solo=float(last["solo"]), team=float(last["team"]),
                        speedup=float(last["speedup"]),
                        rows=[dict(model=label(r["model"], 20), gpu=label(r["gpu"], 31),
                                   ip=check_ip(r["ip"]) if i else "", gflops=float(r["gflops"]),
                                   count=int(r["count"])) for i, r in enumerate(last["rows"])])
            if ([r["ip"] for r in last["rows"]] != ["", *[p["ip"] for p in peers]]
                    or not peers or not 0 < last["total"] <= 1000000
                    or not all(0 < last[k] < 1e6 for k in ("solo", "team", "speedup"))
                    or not all(0 < r["gflops"] < 1e12 and 0 < r["count"] <= last["total"]
                               for r in last["rows"])):
                raise ValueError
        return peers, last
    except FileNotFoundError:
        return [], None
    except (KeyError, TypeError, ValueError, OverflowError, RecursionError):
        raise CompareError("端末一覧を読み取れません。Termux の cluster-v1.json を確認してください。") from None


def save_state(peers, last):
    fd, name = tempfile.mkstemp(dir=STATE)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(dict(peers=peers, last=last), f, allow_nan=False, ensure_ascii=False)
        os.replace(name, STATE / "cluster-v1.json")
    finally:
        Path(name).unlink(missing_ok=True)


def public(peers, last):
    rates = {r["ip"]: r["gflops"] for r in last["rows"]} if last else {}
    return dict(status="nodes", last=last, nodes=[
        dict(ip=p["ip"], model=p["model"], gpu=p["gpu"], slot=p["slot"],
             gflops=rates.get(p["ip"], 0)) for p in peers])


def register(peers, new):
    item = checked(new)
    if item["id"] == local_worker_id():
        raise CompareError("この端末は親機として参加します。別の端末を登録してください。")
    existing = next((p for p in peers if p["id"] == item["id"]), None)
    if any(p is not existing and (p["ip"] == item["ip"] or p["pin"] == item["pin"]) for p in peers):
        raise CompareError("この IP は登録済みです。以前の登録を削除してから追加してください。")
    slots = set(range(1, MAX_PEERS + 1)) - {p["slot"] for p in peers}
    if not existing and not slots:
        raise CompareError("子機は7台まで登録できます。")
    item["slot"] = existing["slot"] if existing else min(slots)
    updated = [p for p in peers if p is not existing] + [item]
    return sorted(updated, key=lambda p: p["slot"])


def calibrated(node):
    # The ready handshake, initial upload and one untimed batch are excluded
    # for every node. This estimate sizes the trial, never the speedup.
    node.batch(0, BATCH)
    start = monotonic()
    for i in range(1, 49):
        node.batch(i * BATCH, BATCH)
        elapsed = monotonic() - start
        if elapsed >= .4:
            break
    return BATCH * i / max(elapsed, 1e-6)


def trial(nodes, batches, phase, report, reference=None):
    # A chunk is the same numbered range in both trials. Give every machine
    # one range, then the first available machine pulls the next one.
    stop = threading.Event()
    gate = threading.Event()
    lock = threading.Lock()
    results = [None] * batches
    counts = [0] * len(nodes)
    cursor = len(nodes)
    if batches < cursor or reference is not None and len(reference) != batches:
        raise CompareError("比較する仕事量が一致しません。")

    def consume(index, node):
        nonlocal cursor
        at = index
        gate.wait()
        while not stop.is_set():
            try:
                digest = node.batch(at * BATCH, BATCH)
                if (not isinstance(digest, str) or not re.fullmatch("[0-9a-f]{64}", digest)
                        or reference is not None and digest != reference[at]):
                    raise CompareError(f"{index + 1}台目の検算結果が単体測定と一致しません。")
                results[at] = digest
                with lock:
                    counts[index] += BATCH
                    if cursor == batches:
                        return
                    at = cursor
                    cursor += 1
            except Exception:
                stop.set()
                raise

    report(phase, 0, batches * BATCH, 0)
    with ThreadPoolExecutor(max_workers=len(nodes)) as pool:
        jobs = [pool.submit(consume, i, n) for i, n in enumerate(nodes)]
        start = monotonic()
        gate.set()
        try:
            while True:
                done, pending = wait(jobs, timeout=.45, return_when=FIRST_EXCEPTION)
                for job in done:
                    job.result()
                elapsed = monotonic() - start
                if not pending:
                    break
                if elapsed > 45:
                    raise CompareError("計算が制限時間を超えました。各端末の状態を確認してください。")
                report(phase, sum(counts), batches * BATCH, elapsed)
        except BaseException:
            stop.set()
            for n in nodes:
                n.close()
            raise
    if not all(results) or not all(counts) or sum(counts) != BATCH * batches or elapsed <= 0:
        raise CompareError("作業量を検証できません。もう一度測定してください。")
    return elapsed, results, counts


def compare(peers, model, emit):
    if not peers:
        raise CompareError("先に子機を1台以上登録してください。")

    def report(phase, completed, total, elapsed):
        emit(dict(status="comparing", phase=phase, completed=completed,
                  total=total, elapsed=round(elapsed, 3)))

    nodes = [Engine(), *[Remote(p) for p in peers]]
    addresses = [""] + [p["ip"] for p in peers]

    def prepare(i, node):
        try:
            node.__enter__()
            if i:
                node.prepare()
            rate = calibrated(node)
            return rate, dict(model=label(node.info["model"] if i else model, 20),
                              gpu=label(node.info["gpu"], 31), ip=addresses[i],
                              gflops=round(rate * GFLOP, 3))
        except (LanError, BatchError, OSError) as exc:
            raise CompareError(f"{addresses[i] or 'この端末'}  {exc}") from None

    start = monotonic()
    report("prepare", 0, len(nodes), 0)
    with ExitStack() as stack:
        for node in nodes:
            stack.callback(node.close)
        with ThreadPoolExecutor(max_workers=len(nodes)) as pool:
            jobs = [pool.submit(prepare, i, n) for i, n in enumerate(nodes)]
            while True:
                done, pending = wait(jobs, timeout=.5, return_when=FIRST_EXCEPTION)
                for job in done:
                    job.result()
                if not pending:
                    break
                report("prepare", len(done), len(nodes), monotonic() - start)
            measured = [job.result() for job in jobs]
        batches = max(len(nodes), min(1024, round(8 * measured[0][0] / BATCH)))
        solo, reference, _ = trial(nodes[:1], batches, "solo", report)
        team, _, counts = trial(nodes, batches, "team", report, reference)
        rows = [dict(row, count=count) for (_, row), count in zip(measured, counts)]
    return dict(date=datetime.datetime.now().strftime("%Y-%m-%d %H:%M"),
                solo=solo, team=team, speedup=solo / team, total=batches * BATCH, rows=rows)


def execute(action, model, emit):
    STATE.mkdir(mode=0o700, parents=True, exist_ok=True)
    with (STATE / "compare.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise CompareError("別の画面で登録または比較を実行中です。") from None
        peers, last = read_state()
        if action == "nodes":
            return public(peers, last)
        if action == "compare":
            result = compare(peers, model, emit)
            save_state(peers, result)
            return dict(status="compared", result=result)
        if action.startswith("pair "):
            ip = check_ip(action[5:])
            new = pair(ip, lambda code: emit(dict(status="pairing", code=code)))
            peers = register(peers, new)
        elif re.fullmatch(r"remove [1-7]", action):
            slot = int(action[-1])
            if not any(p["slot"] == slot for p in peers):
                raise CompareError("選択した端末が見つかりません。一覧を更新してください。")
            peers = [p for p in peers if p["slot"] != slot]
        else:
            raise CompareError("クラスタ管理の操作を確認してください。")
        save_state(peers, None)
        return public(peers, None)
