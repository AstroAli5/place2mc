"""--share: friends on the same Wi-Fi. The app is reached from this computer's own network address, so it treats the
requests as a guest's. A guest can open your places and join their rooms, and /go to a place you have, but cannot
make new places, convert, or open folders; the app's own computer still can.

    python tests/share_check.py WALK.html"""
import json
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
PORT = 8971
fails = []


def check(ok, what):
    print(("ok   " if ok else "FAIL ") + what, flush=True)
    if not ok:
        fails.append(what)


def call(host, path, body=None):
    req = urllib.request.Request(f"http://{host}:{PORT}{path}", data=None if body is None else json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json", "Origin": f"http://{host}:{PORT}"},
                                 method="GET" if body is None else "POST")
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
    s.connect(("10.255.255.255", 1))
    lan = s.getsockname()[0]
lib = Path(tempfile.mkdtemp())
(lib / "Home").mkdir()
shutil.copy(sys.argv[1], lib / "Home" / "Walk around Home.html")
(lib / "Home" / "place.json").write_text(json.dumps({"name": "Home", "lat": 10, "lon": 20, "radius": 400, "made": 1}))
app = subprocess.Popen([sys.executable, str(HERE / "place2mc_app.py"), "--no-browser", "--share", "--port", str(PORT),
                        "--library", str(lib)], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
time.sleep(1.5)
try:
    code, info = call(lan, "/api/info")
    info = json.loads(info)
    check(code == 200 and info["guest"] and info["share"] == f"http://{lan}:{PORT}/", f"a guest at {lan} reaches the app ({info})")
    code, page = call(lan, "/p/Home")
    check(code == 200 and b"WALK_DATA" in page, "a guest opens your place")
    code, places = call(lan, "/api/places")
    check(code == 200 and len(json.loads(places)) == 1, "and sees your places")
    code, ans = call(lan, "/api/go", {"q": "10.001, 20.001"})
    check(code == 200 and "/p/Home" in json.loads(ans)["url"], "/go to a place you have works for a guest")
    code, ans = call(lan, "/api/go", {"q": "48.85, 2.35"})
    check(code == 403 and "Only the computer running place2mc" in json.loads(ans)["error"], f"but a guest cannot make a new place ({code})")
    for path, body in (("/api/convert", {"lat": 1, "lon": 2}), ("/api/open-folder", {"which": "world"}), ("/api/cancel", {})):
        code, _ = call(lan, path, body)
        check(code == 403, f"a guest cannot use {path} ({code})")
    # a friend's page joins the room from the Wi-Fi address
    import base64, os
    ws = socket.create_connection((lan, PORT), timeout=5)
    key = base64.b64encode(os.urandom(16)).decode()
    ws.sendall((f"GET /ws?room=/p/Home HTTP/1.1\r\nHost: {lan}:{PORT}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                f"Sec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\nOrigin: http://{lan}:{PORT}\r\n\r\n").encode())
    reply = ws.recv(200).decode(errors="replace")
    check(reply.startswith("HTTP/1.1 101"), f"a friend's page joins the room over the Wi-Fi ({reply.splitlines()[0]})")
    ws.close()
    code, info = call("127.0.0.1", "/api/info")
    check(code == 200 and not json.loads(info)["guest"], "the app's own computer is not a guest")
    code, _ = call("127.0.0.1", "/api/cancel", {})
    check(code == 200, "and may still do everything")
    out = app.stdout.readline() + app.stdout.readline()
    check(f"http://{lan}:{PORT}/" in out, f"the window says where friends go ({out.strip()[-90:]!r})")
finally:
    app.terminate()
    app.communicate(timeout=10)
print("share_check:", "all OK" if not fails else f"{len(fails)} FAILED")
sys.exit(1 if fails else 0)
