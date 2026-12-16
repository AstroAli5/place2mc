"""The rooms for playing together, without a browser: a small WebSocket client (standard library) talks to the app.
Checks the handshake, positions, chat, building (and that someone who comes later gets it), leaving, and the rules:
frames that are not masked or too big, pages from another website, a full room.

    python tests/room_check.py"""
import base64
import json
import os
import socket
import struct
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
PORT = 8951
fails = []


def check(ok, what):
    print(("ok   " if ok else "FAIL ") + what, flush=True)
    if not ok:
        fails.append(what)


class Client:
    def __init__(self, room="/p/Test", origin=f"http://127.0.0.1:{PORT}", host=f"127.0.0.1:{PORT}"):
        self.s = socket.create_connection(("127.0.0.1", PORT), timeout=5)
        key = base64.b64encode(os.urandom(16)).decode()
        req = (f"GET /ws?room={room} HTTP/1.1\r\nHost: {host}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
               f"Sec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\nOrigin: {origin}\r\n\r\n")
        self.s.sendall(req.encode())
        head = b""
        while b"\r\n\r\n" not in head:
            chunk = self.s.recv(1)
            if not chunk:
                break
            head += chunk
        self.status = head.split(b"\r\n")[0].decode()
        import hashlib
        want = base64.b64encode(hashlib.sha1((key + "258EAFA5-E914-47DA-95CA-C5AB0DC85B11").encode()).digest()).decode()
        self.accept_ok = f"Sec-WebSocket-Accept: {want}".encode() in head
        self.inbox = []

    def send(self, obj=None, raw=None, op=1, masked=True):
        data = raw if raw is not None else json.dumps(obj).encode()
        n, mask = len(data), os.urandom(4)
        head = bytes([0x80 | op]) + (bytes([(0x80 if masked else 0) | n]) if n < 126 else
                                     bytes([(0x80 if masked else 0) | 126]) + struct.pack(">H", n))
        body = bytes(b ^ mask[i & 3] for i, b in enumerate(data)) if masked else data
        self.s.sendall(head + (mask if masked else b"") + body)

    def read(self, timeout=2.0):
        """Messages until quiet; returns them (also kept in inbox)."""
        out, end = [], time.time() + timeout
        self.s.settimeout(timeout)
        try:
            while time.time() < end:
                h = self._exact(2)
                n = h[1] & 0x7F
                if n == 126:
                    n = struct.unpack(">H", self._exact(2))[0]
                elif n == 127:
                    n = struct.unpack(">Q", self._exact(8))[0]
                body = self._exact(n)
                if h[0] & 0x0F == 1:
                    out.append(json.loads(body))
                elif h[0] & 0x0F == 8:
                    out.append({"t": "_closed"})
                    break
                self.s.settimeout(max(0.05, end - time.time()))
        except (socket.timeout, ConnectionError, OSError):
            pass
        self.inbox += out
        return out

    def _exact(self, n):
        b = b""
        while len(b) < n:
            c = self.s.recv(n - len(b))
            if not c:
                raise ConnectionError
            b += c
        return b

    def closed(self):
        """The server ends it: hangs up, or says goodbye with a close frame (it then waits for ours)."""
        self.s.settimeout(4)
        try:
            while True:
                data = self.s.recv(4096)
                if not data or b"\x88" in data:
                    return True
        except (socket.timeout, OSError):
            return False


app = subprocess.Popen([sys.executable, str(HERE / "place2mc_app.py"), "--no-browser", "--port", str(PORT),
                        "--library", tempfile.mkdtemp()], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
time.sleep(1.5)
try:
    a = Client()
    check(a.status.startswith("HTTP/1.1 101") and a.accept_ok, f"handshake ({a.status}, accept key right: {a.accept_ok})")
    a.send({"t": "hi", "n": "Ali\x07", "c": "#3fa34d"})
    w = [m for m in a.read(1) if m["t"] == "welcome"]
    check(w and w[0]["players"] == [] and w[0]["edits"] == [], "the first one in gets welcome, nobody else there")
    a.send({"t": "b", "e": [10, 70, 12, "stone{}"]})
    b = Client()
    b.send({"t": "hi", "n": "Sam", "c": "javascript:"})
    wb = [m for m in b.read(1) if m["t"] == "welcome"]
    check(wb and wb[0]["players"] == [[w[0]["id"], "Ali", "#3fa34d"]], f"the next one sees who is there, name cleaned ({wb and wb[0]['players']})")
    check(wb and wb[0]["edits"] == [[10, 70, 12, "stone{}"]], "and gets the building done before they came")
    check(any(m["t"] == "join" and m["n"] == "Sam" and m["c"] == "#d9483b" for m in a.read(1)), "the first is told who joined (bad colour replaced)")
    a.send({"t": "p", "v": [100.5, 64, 200.25, 1.5, -0.2, 1]})
    snaps = [m for m in b.read(0.6) if m["t"] == "s"]
    check(snaps and snaps[-1]["p"] == [[w[0]["id"], 100.5, 64, 200.25, 1.5, -0.2, 1]], f"positions arrive within 0.1 s ({snaps[-1:]})")
    a.send({"t": "p", "v": [1, 2, "x", 0, 0, 0]})                # not numbers: dropped
    a.send({"t": "say", "x": "  hello\nthere  "})
    got = [m for m in b.read(0.6) if m["t"] == "say"]
    check(got and got[0]["x"] == "hello there" and got[0]["n"] == "Ali", f"chat arrives, cleaned ({got})")
    check(not any(m["t"] == "say" for m in a.read(0.3)), "your own chat does not come back to you")
    b.send({"t": "b", "e": [-1, 70, 12, "stone{}"]})
    b.send({"t": "b", "e": [11, 70, 12, "glass{}"]})
    got = [m["e"] for m in a.read(0.5) if m["t"] == "b"]
    check(got == [[11, 70, 12, "glass{}"]], f"building arrives; a block off the map is dropped ({got})")
    b.send({"t": "name", "n": "Samir"})
    check(any(m["t"] == "name" and m["n"] == "Samir" and m["was"] == "Sam" for m in a.read(0.5)), "a new name is told to everyone")
    b.send(raw=b"x" * 5000)
    check(b.closed(), "a message over 4 KB ends the connection")
    check(any(m["t"] == "bye" and m["n"] == "Samir" for m in a.read(1)), "the others are told who left")
    c = Client()
    c.send({"t": "hi", "n": "C"}, masked=False)
    check(c.closed(), "an unmasked frame ends the connection")
    d = Client(origin="https://example.com")
    check(d.status.startswith("HTTP/1.0 403") or " 403 " in d.status, f"a page from another website is refused ({d.status})")
    e = Client(host="evil.example:80")
    check(" 403 " in e.status, f"a page with another host name is refused ({e.status})")
    a.send(raw=b"", op=9)                                    # ping
    a.s.settimeout(2)
    check(a._exact(2)[0] & 0x0F == 10, "a ping gets a pong")
    many = []
    for i in range(33):
        k = Client(room="/p/Full")
        k.send({"t": "hi", "n": f"p{i}"})
        many.append(k)
    last = many[-1].read(1)
    check(any(m["t"] == "full" for m in last), "the 33rd player in a room is told it is full")
    for k in many:
        k.s.close()
    watcher = Client(room="/p/Flood")
    watcher.send({"t": "hi", "n": "W"})
    watcher.read(0.3)
    flood = Client(room="/p/Flood")
    flood.send({"t": "hi", "n": "F"})
    t0 = time.time()
    for _ in range(300):
        flood.send({"t": "say", "x": "spam"})
    spam = [m for m in watcher.read(1.5) if m["t"] == "say"]
    seconds = int(time.time()) - int(t0) + 1
    check(0 < len(spam) <= 40 * seconds, f"300 messages at once: at most 40 a second get through ({len(spam)} in {seconds} s)")
    check(app.poll() is None, "the app still runs after all that")
finally:
    app.terminate()
    app.communicate(timeout=10)
print("room_check:", "all OK" if not fails else f"{len(fails)} FAILED")
sys.exit(1 if fails else 0)
