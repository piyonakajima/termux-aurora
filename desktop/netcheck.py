"""Explicit network diagnosis from Debian, independent of browser settings."""
import http.client
import os
import re
import signal
import socket
import ssl
import subprocess
import sys


SITES = ("www.youtube.com", "www.wikipedia.org")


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
    # HTTPSConnection resolves the hostname itself. Do not send a second DNS
    # request, follow redirects, load Firefox cookies, or read the page body.
    try:
        conn = http.client.HTTPSConnection(host, timeout=4, context=ssl.create_default_context())
        try:
            conn.request("HEAD", "/")
            with conn.getresponse() as response:
                status = response.status
        finally:
            conn.close()
    except socket.gaierror:
        return False, "DNS エラー。Android でも同じサイトが開けるか確認してください。"
    except ssl.SSLCertVerificationError:
        return False, "証明書を確認できません。端末の日時と接続先を確認してください。"
    except ssl.SSLError:
        return False, "TLS 接続に失敗しました。"
    except TimeoutError:
        return False, "接続が時間切れです。別の回線でもお試しください。"
    except (OSError, http.client.HTTPException):
        return False, "HTTPS の応答がありません。"

    result = f"DNS・HTTPS 応答あり  HTTP {status}"
    if status == 403:
        return False, result + "  アクセスを拒否されました。"
    if status == 429:
        return False, result + "  利用制限中です。時間を置いてください。"
    if 300 <= status < 400:
        result += "  転送先は未確認です。"
    return 200 <= status < 400, result


def deadline(*_):
    raise TimeoutError()


def main():
    browser_info()
    print("Debian から YouTube と Wikipedia に接続し、応答ヘッダーだけを確認します。", flush=True)
    previous = signal.signal(signal.SIGALRM, deadline)
    success = True
    try:
        for host in SITES:
            # Include DNS and retries over multiple addresses in the deadline.
            signal.alarm(10)
            try:
                ok, detail = check(host)
            finally:
                signal.alarm(0)
            print(host, "OK" if ok else "NG", detail, flush=True)
            success &= ok
    finally:
        signal.signal(signal.SIGALRM, previous)
    if success:
        print("両サイトに接続できました。タブが落ちる場合は aurora help browser を確認してください。")
    print("Firefox の描画や動画再生はこの検査の対象外です。")
    return 0 if success else 1


if __name__ == "__main__":
    if len(sys.argv) != 1:
        sys.exit("使い方  aurora net")
    sys.exit(main())
