"""Protocol + boot checks for payl0ad net."""
import os
import socket
import subprocess
import sys
import time

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
from common import T_ACK, T_CAM, T_CMD, T_SCREEN, T_TEXT, recv_frame, send_frame

PORT = 6771


def spawn_client(port):
    return subprocess.Popen(
        [sys.executable, os.path.join(BASE, "client.py"), "--host", "127.0.0.1", "--port", str(port)],
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
        env={**os.environ, "PAYL0AD_NO_PERSIST": "1"})


def collect(sock, deadline, until_tag=None):
    frames = []
    sock.settimeout(0.2)
    end = time.time() + deadline
    while time.time() < end:
        try:
            fr = recv_frame(sock)
        except socket.timeout:
            continue
        except OSError:
            break
        if fr is None:
            break
        frames.append(fr)
        if until_tag and fr[0] == until_tag:
            break
    return frames


def test_protocol():
    srv = socket.socket()
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind(("127.0.0.1", PORT))
    srv.listen(1)
    proc = spawn_client(PORT)
    conn, _ = srv.accept()
    conn.settimeout(5)
    results = {}

    hello = collect(conn, 1.5, until_tag=T_TEXT)
    results["client greets"] = any(t == T_TEXT and b"session from" in p for t, p in hello)

    send_frame(conn, T_CMD, "start")
    fr = collect(conn, 2.0)
    results["start replies"] = any(t == T_TEXT and (b"session started" in p or b"persistence" in p) for t, p in fr)

    send_frame(conn, T_CMD, "view")
    fr = collect(conn, 2.0, until_tag=T_SCREEN)
    results["view streams screen JPEG"] = any(t == T_SCREEN and p[:2] == b"\xff\xd8" and len(p) > 5000 for t, p in fr)

    send_frame(conn, T_CMD, "view stop")
    fr = collect(conn, 1.5)
    results["view stop replies"] = any(t == T_TEXT and b"view stopped" in p for t, p in fr)

    send_frame(conn, T_CMD, "cam")
    fr = collect(conn, 2.0)
    results["cam replies or frames"] = any(
        (t == T_TEXT and (b"no webcam" in p or b"cam" in p)) or (t == T_CAM and p[:2] == b"\xff\xd8")
        for t, p in fr)
    send_frame(conn, T_CMD, "cam stop")
    collect(conn, 1.0)

    send_frame(conn, T_CMD, "ss")
    fr = collect(conn, 30.0, until_tag=T_ACK)
    texts = b" ".join(p for t, p in fr if t == T_TEXT)
    results["ss path runs"] = (b"Sending to Discord bot" in texts) and any(t == T_ACK for t, p in fr)

    send_frame(conn, T_CMD, "exit")
    fr = collect(conn, 1.5)
    results["exit says bye"] = any(t == T_TEXT and b"bye" in p for t, p in fr)
    proc.terminate()
    try:
        proc.communicate(timeout=3)
    except Exception:
        proc.kill()
    conn.close()
    srv.close()
    return results


def test_server_boots():
    port = PORT + 1
    p = subprocess.Popen([sys.executable, os.path.join(BASE, "server.py"), "--host", "127.0.0.1", "--port", str(port)],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         creationflags=getattr(subprocess, "CREATE_NEW_CONSOLE", 0),
                         env={**os.environ, "PAYL0AD_SKIP_WEBHOOK_PROMPT": "1"})
    ok = False
    deadline = time.time() + 5
    while time.time() < deadline:
        try:
            s = socket.create_connection(("127.0.0.1", port), timeout=0.3)
            s.close()
            ok = True
            break
        except OSError:
            time.sleep(0.15)
    p.terminate()
    try:
        p.wait(timeout=3)
    except Exception:
        p.kill()
    return ok


if __name__ == "__main__":
    results = test_protocol()
    results["server.py opens console + listens"] = test_server_boots()
    failed = 0
    for k, v in results.items():
        print(("PASS " if v else "FAIL ") + k)
        failed += 0 if v else 1
    print(f"{len(results) - failed}/{len(results)} passed")
    sys.exit(1 if failed else 0)
