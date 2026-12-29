"""Explicit network diagnosis from Debian, independent of browser settings."""
import http.client
import os
import re
import signal
import socket
import ssl
import subprocess
import sys
import threading


SITES = ("www.youtube.com", "www.wikipedia.org")
DNS_SITES = ("www.youtube.com", "i.ytimg.com", "www.wikipedia.org")
DNS_TIMEOUT = 5
USER_AGENT = "Termux-Aurora-NetCheck/1.0 (https://github.com/piyonakajima/termux-aurora)"


def browser_info():
    try:
        version = subprocess.check_output(
            ["/usr/bin/dpkg-query", "-W", "-f=${Version}", "firefox-esr"],
            timeout=3, text=True, stderr=subprocess.DEVNULL).strip()
    except (OSError, subprocess.SubprocessError, UnicodeError):
        version = ""
    if not re.fullmatch(r"[0-9][0-9a-zA-Z.+:~-]{0,60}", version):
        version = "バージョン不明"
    print("Firefox ESR ", version)
    shm = os.path.isdir("/dev/shm") and os.access("/dev/shm", os.W_OK | os.X_OK)
    print("/dev/shm ", "書き込み権限あり" if shm else "書き込み権限を確認できません")


def check(host):
    """Return an HTTP status (None without a response) and a safe explanation."""
    # HTTPSConnection resolves the hostname itself. Do not send a second DNS
    # request, follow redirects, load Firefox cookies, or read the page body.
    try:
        conn = http.client.HTTPSConnection(host, timeout=4, context=ssl.create_default_context())
        try:
            conn.request("HEAD", "/", headers={"User-Agent": USER_AGENT})
            with conn.getresponse() as response:
                status = response.status
        finally:
            conn.close()
    except socket.gaierror:
        return None, "DNS エラー。Android でも同じサイトが開けるか確認してください。"
    except ssl.SSLCertVerificationError:
        return None, "証明書を確認できません。端末の日時と接続先を確認してください。"
    except ssl.SSLError:
        return None, "TLS 接続に失敗しました。"
    except TimeoutError:
        return None, "接続が時間切れです。別の回線でもお試しください。"
    except (OSError, http.client.HTTPException):
        return None, "HTTPS の応答がありません。"

    result = f"HTTP {status}"
    if status == 403:
        result += "  サイトが検査用のリクエストを拒否しました。"
    elif status == 429:
        result += "  利用制限中です。時間を置いてください。"
    elif 500 <= status < 600:
        result += "  サーバー側のエラーです。"
    elif 400 <= status < 500:
        result += "  検査用のリクエストでエラーが返りました。"
    elif 300 <= status < 400:
        result += "  転送先は未確認です。"
    return status, result


def deadline(*_):
    raise TimeoutError()


def check_dns(host):
    # libc can keep retrying getaddrinfo after a signal. A daemon thread
    # lets the next check and process exit proceed even if the resolver stalls.
    resolved = False

    def lookup():
        nonlocal resolved
        try:
            resolved = bool(socket.getaddrinfo(host, None, type=socket.SOCK_STREAM))
        except OSError:
            pass

    worker = threading.Thread(target=lookup, daemon=True)
    try:
        worker.start()
    except RuntimeError:
        return False
    worker.join(timeout=DNS_TIMEOUT)
    return not worker.is_alive() and resolved


def dns_only():
    print("Debian で名前解決（DNS）だけを確認します。", flush=True)
    success = True
    for host in DNS_SITES:
        ok = check_dns(host)
        print(host, "DNS OK" if ok else "DNS NG", flush=True)
        success &= ok
    print("動画配信サーバー（CDN）への接続や Firefox での再生は確認していません。")
    return 0 if success else 1


def main(args=()):
    if tuple(args) == ("--dns",):
        return dns_only()
    if args:
        sys.exit("使い方  netcheck.py [--dns]")
    browser_info()
    print("応答ヘッダーだけを確認します（HEAD）。", flush=True)
    previous = signal.signal(signal.SIGALRM, deadline)
    success = True
    reachable = True
    try:
        for host in SITES:
            # Include DNS and retries over multiple addresses in the deadline.
            signal.alarm(10)
            try:
                status, detail = check(host)
            finally:
                signal.alarm(0)
            if status is None:
                label = "NG"
                reachable = False
                success = False
            elif 200 <= status < 400:
                label = "OK"
            else:
                label = "応答あり"
                success = False
            print(host, label, detail, flush=True)
    finally:
        signal.signal(signal.SIGALRM, previous)
    if reachable:
        print("両サイトで名前解決（DNS）と HTTPS 接続に成功しました。")
        print("タブが落ちる場合は aurora help browser を確認してください。")
    print("Firefox の描画や動画再生はこの検査の対象外です。")
    return 0 if success else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
