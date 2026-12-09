"""Niveau de l'assistant selon la puissance du PC.

    complet : IA qwen3.5:4b (3,1 Go)  + reconnaissance vocale « small »   -> 14 Go de mémoire ou plus
    leger   : IA qwen3.5:2b (2,5 Go)  + reconnaissance vocale « base »    -> 7 à 14 Go
    sans_ia : pas d'IA                + reconnaissance vocale « tiny »    -> moins de 7 Go

En mode sans IA, tout ce qui ne demande pas de « réfléchir » reste disponible : fiches pas à
pas avec la flèche, anti-arnaque par règles, Internet, e-mail, helpdesk, recherche de fichiers
par mots-clés. Si l'IA tourne sur un serveur du bureau (adresse autre que localhost), le PC
n'a pas besoin d'être puissant : niveau complet.

Dans config.json : "niveau": "auto" (par défaut), "complet", "leger" ou "sans_ia".
"""
import ctypes
import ctypes.wintypes as wt
import os
import urllib.parse

LEVELS = ("complet", "leger", "sans_ia")
DEFAULT_MODELS = {"complet": "qwen3.5:4b", "leger": "qwen3.5:2b"}
WHISPER = {"complet": "small", "leger": "base", "sans_ia": "tiny"}
MIN_RAM_GB = {"complet": 14, "leger": 7}  # Windows annonce ~15,7 Go pour 16 Go


class _MEMORYSTATUSEX(ctypes.Structure):
    _fields_ = [("dwLength", wt.DWORD), ("dwMemoryLoad", wt.DWORD),
                ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]


def ram_gb():
    st = _MEMORYSTATUSEX(dwLength=ctypes.sizeof(_MEMORYSTATUSEX))
    ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(st))
    return st.ullTotalPhys / 1024 ** 3


def remote_ai(url):
    host = (urllib.parse.urlparse(url).hostname or "").lower()
    return host not in ("", "localhost", "127.0.0.1", "::1")


def recommended(url="http://localhost:11434", ram=None):
    """Niveau conseillé pour ce PC."""
    if remote_ai(url):
        return "complet"
    ram = ram_gb() if ram is None else ram
    if ram >= MIN_RAM_GB["complet"]:
        return "complet"
    if ram >= MIN_RAM_GB["leger"]:
        return "leger"
    return "sans_ia"


MODEL_SIZE_GB = {"qwen3.5:4b": 3.1, "qwen3.5:2b": 2.5}


def ollama_exe():
    import shutil
    exe = shutil.which("ollama") or os.path.expandvars(r"%LOCALAPPDATA%\Programs\Ollama\ollama.exe")
    return exe if os.path.exists(exe) else ""


def installed_models(url="http://localhost:11434"):
    """Modèles présents dans Ollama, ou None si Ollama n'est pas installé / ne répond pas."""
    import json
    import subprocess
    import urllib.request
    try:
        with urllib.request.urlopen(url.rstrip("/") + "/api/tags", timeout=3) as r:
            return {m["name"] for m in json.load(r).get("models", [])}
    except Exception:
        pass
    exe = ollama_exe()
    if not exe:
        return None
    try:
        out = subprocess.run([exe, "list"], capture_output=True, text=True, timeout=20,
                             creationflags=0x08000000).stdout
        return {line.split()[0] for line in out.splitlines()[1:] if line.strip()}
    except Exception:
        return None


def apply(cfg):
    """Fixe le modèle d'IA et la reconnaissance vocale selon le niveau (choisi ou détecté)."""
    wanted = (cfg.get("niveau") or "auto").lower()
    level = wanted if wanted in LEVELS else recommended(cfg["ia"]["url"])
    cfg["niveau_effectif"] = level
    cfg["ia"]["actif"] = level != "sans_ia"
    models = {**DEFAULT_MODELS, **cfg["ia"].get("modeles", {})}
    if level in models:
        cfg["ia"]["modele"] = models[level]
    if level == "leger":
        cfg["ia"]["contexte"] = min(cfg["ia"].get("contexte", 6144), 4096)  # moins de mémoire
    if not cfg["voix"].get("reconnaissance_imposee"):
        cfg["voix"]["reconnaissance_modele"] = WHISPER[level]
    return level


if __name__ == "__main__":
    r = ram_gb()
    print(f"Mémoire : {r:.1f} Go -> niveau conseillé : {recommended(ram=r)} "
          f"(processeurs logiques : {os.cpu_count()})")
