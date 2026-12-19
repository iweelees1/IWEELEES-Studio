"""Opt-in Windows runner test. Never uses a personal Ollama or Studio data directory."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import socket
import sqlite3
import subprocess
import sys
import tempfile
import time
import urllib.request
from unittest.mock import patch
import zipfile

if (os.environ.get("GITHUB_ACTIONS") != "true" or os.environ.get("RUNNER_ENVIRONMENT") != "github-hosted"
        or sys.platform != "win32"):
    raise SystemExit("Run this test only on a disposable GitHub-hosted Windows runner.")

TAG = "v0.40.24"
ASSET = "ollama-windows-amd64.zip"
HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE / "studio-alpha"))
sys.argv.append("--self-test")
import IWEELEES_Studio as studio
from PySide6.QtWidgets import QApplication, QMessageBox
from studio_logic import MODEL

OLD = """
        PRAGMA foreign_keys=ON;
        CREATE TABLE IF NOT EXISTS track(
          id INTEGER PRIMARY KEY, title TEXT NOT NULL, stage INTEGER NOT NULL DEFAULT 0,
          bpm INTEGER DEFAULT 0, ton TEXT DEFAULT '', genre TEXT DEFAULT '', flp TEXT DEFAULT '',
          cover TEXT DEFAULT '', lyrics TEXT DEFAULT '', notes TEXT DEFAULT '', isrc TEXT DEFAULT '',
          pub TEXT DEFAULT '', archived INTEGER DEFAULT 0, updated TEXT DEFAULT CURRENT_TIMESTAMP);
        CREATE TABLE IF NOT EXISTS audio(
          id INTEGER PRIMARY KEY, tid INTEGER NOT NULL REFERENCES track(id), path TEXT NOT NULL, UNIQUE(tid,path));
        CREATE TABLE IF NOT EXISTS event(
          id INTEGER PRIMARY KEY, tid INTEGER NOT NULL REFERENCES track(id), due TEXT NOT NULL,
          channel TEXT NOT NULL, target TEXT DEFAULT '', body TEXT NOT NULL, done INTEGER DEFAULT 0);
        CREATE TABLE IF NOT EXISTS report(
          id INTEGER PRIMARY KEY, batch TEXT, period TEXT, title TEXT, platform TEXT, plays INTEGER,
          amount TEXT, currency TEXT, UNIQUE(batch,period,title,platform,currency));
        CREATE TABLE IF NOT EXISTS setting(k TEXT PRIMARY KEY,v TEXT);
        CREATE TABLE IF NOT EXISTS revision(
          id INTEGER PRIMARY KEY, tid INTEGER REFERENCES track(id), saved TEXT DEFAULT CURRENT_TIMESTAMP,
          lyrics TEXT, notes TEXT);
        PRAGMA user_version=1;
        """


def release_binary(root):
    url = f"https://api.github.com/repos/ollama/ollama/releases/tags/{TAG}"
    req = urllib.request.Request(url, headers={"User-Agent":"IWEELEES-Studio-integration-test"})
    with urllib.request.urlopen(req, timeout=30) as response:
        metadata = json.load(response)
    asset = next(a for a in metadata["assets"] if a["name"] == ASSET)
    source = f"https://github.com/ollama/ollama/releases/download/{TAG}/{ASSET}"
    if asset["browser_download_url"] != source or not asset.get("digest", "").startswith("sha256:"):
        raise RuntimeError("Unverified Ollama release metadata")
    archive = root / ASSET
    print("Fetching official Windows CPU runtime", TAG, asset["size"])
    with urllib.request.urlopen(source, timeout=100) as response, archive.open("xb") as out:
        shutil.copyfileobj(response, out, 1024*1024)
    with archive.open("rb") as f:
        digest = "sha256:" + hashlib.file_digest(f, "sha256").hexdigest()
    if digest != asset["digest"] or archive.stat().st_size != asset["size"]:
        raise RuntimeError("Incorrect Ollama archive")
    with zipfile.ZipFile(archive) as z:
        for item in z.infolist():
            name = item.filename.replace("\\", "/")
            if item.is_dir() or name.startswith("/") or ":" in name or ".." in name.split("/"):
                continue
            if name == "ollama.exe" or (name.startswith("lib/ollama/") and
                    not any(part in name.lower() for part in ("cuda", "rocm", "vulkan", "mlx", "hipblas"))):
                z.extract(item, root)
    archive.unlink()
    exe = root / "ollama.exe"
    if not exe.exists():
        raise RuntimeError("CLI executable missing")
    print("Verified", digest)
    return exe


def open_project(root):
    data = root / "test-library"
    data.mkdir()
    db = sqlite3.connect(data / "studio.sqlite3")
    db.executescript(OLD)
    db.execute("INSERT INTO track(id,title,lyrics,bpm,flp) VALUES(1,'Demo','Тест',120,'fake.flp')")
    db.execute("INSERT INTO audio(tid,path) VALUES(1,'fake.wav')")
    db.execute("INSERT INTO revision(tid,lyrics,notes) VALUES(1,'Earlier','v1')")
    db.execute("INSERT INTO event(tid,due,channel,body) VALUES(1,'2030-01-01 10:00','VK','Demo')")
    db.execute("INSERT INTO setting VALUES('model','qwen3')")
    db.commit()
    db.close()
    store = studio.Store(data)
    window = studio.Studio(store)
    assert window.song()["lyrics"] == "Тест" and window.song()["bpm"] == 120
    assert store.one("SELECT path FROM audio WHERE tid=1")[0] == "fake.wav"
    assert store.one("SELECT lyrics FROM revision WHERE tid=1")[0] == "Earlier"
    assert store.one("SELECT channel FROM event WHERE tid=1")[0] == "VK"
    assert store.get("model") == "qwen3"
    assert store.one("PRAGMA integrity_check")[0] == "ok"
    assert store.rows("PRAGMA foreign_key_check") == []
    print("0.1.0 project, audio links, event, history and preferences preserved")
    return window


def run(panel):
    def finish(seconds):
        studio.wait_until(lambda:panel.client.op is None, seconds*1000)
        print(panel.status.text(), panel.detail.text()[:300])
    panel.probe()
    finish(12)
    assert panel.connected and not panel.names, "Empty local Ollama expected"
    print("Requesting", MODEL, "via the Nova panel")
    with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes):
        panel.confirm_pull()
    finish(500)
    assert MODEL in panel.names and panel.send.isEnabled(), "Model is unavailable"
    panel.remember.setChecked(True)
    panel.ask.setPlainText("Ответь только одним словом по-русски. Как называется человек, который пишет музыку?")
    panel.submit()
    finish(225)
    assert panel.last_answer.strip() and not panel.ask.toPlainText(), "Missing response"
    assert panel.memory.history(1)[0][1] == panel.last_answer
    print("Successful local response and memory write. Answer length:", len(panel.last_answer))


def main():
    with tempfile.TemporaryDirectory(dir=os.environ["RUNNER_TEMP"], ignore_cleanup_errors=True) as td:
        root = Path(td)
        os.environ["LOCALAPPDATA"] = str(root)
        app = QApplication([])
        window = open_project(root)
        with socket.socket() as check:
            check.bind(("127.0.0.1", 11434))
        binary = release_binary(root)
        env = dict(os.environ, OLLAMA_HOST="127.0.0.1:11434", OLLAMA_NO_CLOUD="1",
                   OLLAMA_MODELS=str(root/"weights"), OLLAMA_NUM_PARALLEL="1")
        with (root/"ollama.log").open("wb") as log:
            proc = subprocess.Popen([str(binary), "serve"], env=env, cwd=root,
                                    stdout=log, stderr=subprocess.STDOUT)
            try:
                for _ in range(45):
                    if proc.poll() is not None:
                        raise RuntimeError("Ollama did not start")
                    try:
                        with urllib.request.urlopen("http://127.0.0.1:11434/api/version", timeout=2) as response:
                            version = json.load(response)["version"]
                        assert version == TAG[1:], version
                        print("Ollama", version, "listening on loopback")
                        break
                    except OSError:
                        time.sleep(1)
                else:
                    raise TimeoutError("Ollama did not become ready")
                run(window.nova_panel)
            finally:
                window.nova_panel.cancel()
                proc.terminate()
                proc.wait(timeout=15)
                window.close()
                window.s.db.close()
                app.processEvents()


if __name__ == "__main__":
    main()
