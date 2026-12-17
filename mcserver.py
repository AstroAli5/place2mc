"""Mojang's own Minecraft servers, run from Python: download them (Java's checked against Mojang's SHA-1), start
them, send them console commands and read their answers. Used by earth.py (place2mc Earth) and tests/game_server.py.

The console's lines are kept in Server.log; anyone can wait for a line from any point on (wait_for, run), so a
chat reader and a command sender never take each other's lines."""
import hashlib
import json
import os
import re
import subprocess
import threading
import time
import urllib.request
from pathlib import Path

MANIFEST = "https://piston-meta.mojang.com/mc/game/version_manifest_v2.json"


def _get(url, agent="place2mc"):
    req = urllib.request.Request(url, headers={"User-Agent": agent})
    with urllib.request.urlopen(req, timeout=120) as r:
        return r.read()


def fetch(version, out):
    """The official server for version ("latest": the newest release) as out/server.jar, checked against Mojang's
    SHA-1. Returns (version id, Java major version it needs)."""
    manifest = json.loads(_get(MANIFEST))
    vid = manifest["latest"]["release"] if version == "latest" else version
    entry = next((v for v in manifest["versions"] if v["id"] == vid), None)
    if entry is None:
        raise ValueError(f"Minecraft has no version {vid}")
    meta = json.loads(_get(entry["url"]))
    server = meta["downloads"]["server"]
    jar = _get(server["url"])
    if hashlib.sha1(jar).hexdigest() != server["sha1"]:
        raise ValueError(f"server.jar for {vid}: SHA-1 does not match Mojang's")
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "server.jar").write_bytes(jar)
    (out / "version.txt").write_text(vid)
    return vid, int(meta.get("javaVersion", {}).get("majorVersion", 21))


BEDROCK_LINKS = "https://net-secondary.web.minecraft-services.net/api/v1.0/download/links"


def fetch_bedrock(out):
    """Mojang's Bedrock Dedicated Server for this computer (Linux or Windows), unpacked in out, from the links
    minecraft.net's download page uses. Returns its version."""
    import io
    import platform
    import zipfile
    kind = "serverBedrockWindows" if platform.system() == "Windows" else "serverBedrockLinux"
    links = json.loads(_get(BEDROCK_LINKS))["result"]["links"]
    url = next(l["downloadUrl"] for l in links if l["downloadType"] == kind)
    version = re.search(r"bedrock-server-([\d.]+)\.zip", url).group(1)
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    keep = {"server.properties", "allowlist.json", "permissions.json"}       # an update keeps the owner's settings
    with zipfile.ZipFile(io.BytesIO(_get(url, "Mozilla/5.0 (X11; Linux x86_64) place2mc"))) as z:   # as a browser
        for info in z.infolist():
            if Path(info.filename).name in keep and (out / info.filename).exists():
                continue
            z.extract(info, out)
    server = out / ("bedrock_server.exe" if kind.endswith("Windows") else "bedrock_server")
    server.chmod(0o755)
    (out / "version.txt").write_text(version)
    return version


class Server:
    """The server as a child process. PLACE2MC_SERVER_CMD (a command line) replaces java -jar, for tests; cmd
    replaces it for another server (Bedrock's)."""

    def __init__(self, jar, run_dir, memory="3G", cmd=None, env=None):
        cmd = os.environ.get("PLACE2MC_SERVER_CMD", "").split() or cmd or ["java", f"-Xmx{memory}", "-jar", str(jar), "nogui"]
        self.log, self.cond, self.lock = [], threading.Condition(), threading.Lock()
        self.proc = subprocess.Popen(cmd, cwd=run_dir, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                     stderr=subprocess.STDOUT, text=True, bufsize=1, encoding="utf-8", errors="replace",
                                     env={**os.environ, **(env or {})})
        threading.Thread(target=self._read, daemon=True).start()

    def _read(self):
        for line in self.proc.stdout:
            with self.cond:
                self.log.append(line.rstrip("\n"))
                self.cond.notify_all()
        with self.cond:
            self.log.append(None)                                  # the server stopped
            self.cond.notify_all()

    def wait_for(self, pattern, timeout, start=0):
        """The first console line from log[start] on that matches pattern (a regex): its match, or None after
        timeout seconds or when the server has stopped."""
        end, i = time.time() + timeout, start
        with self.cond:
            while True:
                while i < len(self.log):
                    line = self.log[i]
                    i += 1
                    if line is None:
                        return None
                    m = re.search(pattern, line)
                    if m:
                        return m
                left = end - time.time()
                if left <= 0:
                    return None
                self.cond.wait(left)

    def send(self, command):
        with self.lock:
            self.proc.stdin.write(command + "\n")
            self.proc.stdin.flush()

    def run(self, command, pattern, timeout=30):
        """Send a command and wait for its answer (a line matching pattern after it was sent)."""
        start = len(self.log)
        self.send(command)
        return self.wait_for(pattern, timeout, start)

    def alive(self):
        return self.proc.poll() is None

    def stop(self, timeout=120):
        try:
            self.send("stop")
            self.proc.wait(timeout=timeout)
        except Exception:
            self.proc.kill()
