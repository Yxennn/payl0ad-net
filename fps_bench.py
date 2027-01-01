import os
import socket
import subprocess
import sys
import time

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
from common import T_CMD, T_SCREEN, recv_frame, send_frame

PORT = 6774
srv = socket.socket()
srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
srv.bind(("127.0.0.1", PORT))
srv.listen(1)
p = subprocess.Popen(
    [sys.executable, os.path.join(BASE, "client.py"), "--host", "127.0.0.1", "--port", str(PORT)],
    stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
    env={**os.environ, "PAYL0AD_NO_PERSIST": "1"})
c, _ = srv.accept()
c.settimeout(2)
time.sleep(0.8)
send_frame(c, T_CMD, "view")
count = 0
bytes_total = 0
warm = time.time()
while time.time() - warm < 0.5:
    try:
        recv_frame(c)
    except socket.timeout:
        pass
t0 = time.time()
while time.time() - t0 < 3.0:
    try:
        fr = recv_frame(c)
    except socket.timeout:
        continue
    if fr is None:
        break
    tag, payload = fr
    if tag == T_SCREEN:
        count += 1
        bytes_total += len(payload)
dt = time.time() - t0
send_frame(c, T_CMD, "view stop")
time.sleep(0.4)
send_frame(c, T_CMD, "exit")
time.sleep(0.3)
p.terminate()
try:
    p.communicate(timeout=3)
except Exception:
    p.kill()
print(f"frames={count} seconds={dt:.2f} fps={count/dt:.1f} avg_kb={bytes_total/max(count,1)/1024:.0f}")
