"""Installation d'Ollama et téléchargement de l'IA (utilisé par l'installateur et par
l'outil de configuration). Rien d'administrateur : Ollama s'installe pour l'utilisateur."""
import json
import logging
import os
import subprocess
import tempfile
import time
import urllib.request

from . import tier

log = logging.getLogger("setup_ai")
OLLAMA_URL = "https://ollama.com/download/OllamaSetup.exe"
NO_WINDOW = 0x08000000


def _download(url, dest, progress):
    with urllib.request.urlopen(url, timeout=60) as r, open(dest, "wb") as f:
        total = int(r.headers.get("Content-Length") or 0)
        done = 0
        while True:
            chunk = r.read(1 << 20)
            if not chunk:
                break
            f.write(chunk)
            done += len(chunk)
            if total:
                progress(done / total, f"{done / 1e6:.0f} / {total / 1e6:.0f} Mo")


def install_ollama(progress=lambda p, msg: None, local_setup=""):
    """Installe Ollama sans fenêtre. local_setup : OllamaSetup.exe copié sur la clé USB."""
    if tier.ollama_exe():
        return True
    setup = local_setup if local_setup and os.path.exists(local_setup) else ""
    if not setup:
        setup = os.path.join(tempfile.gettempdir(), "OllamaSetup.exe")
        progress(0, "Téléchargement d'Ollama…")
        _download(OLLAMA_URL, setup, lambda p, m: progress(p * 0.8, "Téléchargement d'Ollama : " + m))
    progress(0.85, "Installation d'Ollama…")
    subprocess.run([setup, "/VERYSILENT", "/NORESTART", "/SUPPRESSMSGBOXES"], timeout=900)
    ok = bool(tier.ollama_exe())
    progress(1.0, "Ollama installé." if ok else "Échec de l'installation d'Ollama.")
    return ok


def ensure_running(url="http://localhost:11434", timeout=40):
    if tier.installed_models(url) is not None and _up(url):
        return True
    exe = tier.ollama_exe()
    if not exe:
        return False
    subprocess.Popen([exe, "serve"], creationflags=NO_WINDOW)
    deadline = time.time() + timeout
    while time.time() < deadline:
        if _up(url):
            return True
        time.sleep(1)
    return False


def _up(url):
    try:
        with urllib.request.urlopen(url.rstrip("/") + "/api/tags", timeout=3):
            return True
    except Exception:
        return False


def pull_model(model, progress=lambda p, msg: None, url="http://localhost:11434"):
    """Télécharge le modèle d'IA via Ollama, avec la progression."""
    if not ensure_running(url):
        progress(0, "Ollama ne démarre pas.")
        return False
    req = urllib.request.Request(url.rstrip("/") + "/api/pull", method="POST",
                                 data=json.dumps({"model": model, "stream": True}).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=3600) as r:
        for line in r:
            try:
                ev = json.loads(line)
            except ValueError:
                continue
            if ev.get("error"):
                progress(0, "Erreur : " + ev["error"])
                return False
            total, done = ev.get("total") or 0, ev.get("completed") or 0
            if total:
                progress(done / total, f"IA {model} : {done / 1e9:.2f} / {total / 1e9:.2f} Go")
            elif ev.get("status"):
                progress(None, f"IA {model} : {ev['status']}")
    found = tier.installed_models(url) or set()
    ok = model in found or f"{model}:latest" in found
    progress(1.0, f"IA {model} installée." if ok else f"IA {model} : échec.")
    return ok
