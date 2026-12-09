"""Mise à jour automatique depuis les « Releases » GitHub.

1. Au démarrage (après 2 minutes) puis une fois par jour, on regarde s'il existe une
   version plus récente (Release « vX.Y.Z » avec un .zip « MonAssistant... »).
2. On la télécharge en arrière-plan dans %LOCALAPPDATA%\\MonAssistant\\maj, on vérifie sa
   taille et son contenu.
3. On l'installe sans rien demander, à un moment où personne n'utilise le PC
   (20 minutes sans souris ni clavier), ou au prochain démarrage de l'assistant :
   l'installateur ferme l'assistant, remplace le programme en gardant les réglages du
   client, puis le relance (moins d'une minute).

Uniquement pour la version installée (le .exe), jamais en développement.
Désactivable dans config.json : "mise_a_jour": {"actif": false}.
"""
import ctypes
import json
import logging
import os
import shutil
import subprocess
import sys
import threading
import time
import urllib.request
import zipfile

from .version import DEPOT, VERSION, as_tuple

log = logging.getLogger("maj")

FOLDER = os.path.join(os.environ.get("LOCALAPPDATA", ""), "MonAssistant", "maj")
READY = os.path.join(FOLDER, "pret.json")
INSTALLER = "Installer Mon Assistant.exe"
FIRST_CHECK = 120          # secondes après le démarrage
EVERY = 24 * 3600          # puis une fois par jour
IDLE_TO_APPLY = 20 * 60    # PC inutilisé depuis 20 minutes : on peut mettre à jour
MAX_TRIES = 2              # si l'installation échoue deux fois, on attend la version suivante
NO_WINDOW = 0x08000000
DETACHED = 0x00000008
UA = {"User-Agent": "MonAssistant-maj", "Accept": "application/vnd.github+json"}


def enabled(cfg):
    return getattr(sys, "frozen", False) and cfg.get("mise_a_jour", {}).get("actif", True)


def _repo(cfg):
    return cfg.get("mise_a_jour", {}).get("depot") or DEPOT


# ------------------------------------------------------------- recherche ---

def latest(cfg):
    """(version, url du zip, taille) de la version la plus récente publiée, ou None."""
    url = f"https://api.github.com/repos/{_repo(cfg)}/releases?per_page=15"
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30) as r:
        releases = json.load(r)
    tests = cfg.get("mise_a_jour", {}).get("versions_de_test", True)
    best = None
    for rel in releases:
        if rel.get("draft") or (rel.get("prerelease") and not tests):
            continue
        zips = [a for a in rel.get("assets", [])
                if a.get("name", "").lower().endswith(".zip") and "monassistant" in a["name"].lower()]
        if not zips:
            continue
        v = rel.get("tag_name", "").lstrip("vV")
        if best is None or as_tuple(v) > as_tuple(best[0]):
            best = (v, zips[0]["browser_download_url"], zips[0].get("size", 0))
    return best


def _read_ready():
    try:
        with open(READY, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None


def _write_ready(data):
    with open(READY, "w", encoding="utf-8") as f:
        json.dump(data, f)


def download(version, url, size):
    """Télécharge et décompresse ; renvoie le dossier prêt, ou None."""
    os.makedirs(FOLDER, exist_ok=True)
    target = os.path.join(FOLDER, version)
    zpath = target + ".zip"
    part = zpath + ".part"
    log.info("Téléchargement de la version %s", version)
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA["User-Agent"]}),
                                timeout=60) as r, open(part, "wb") as f:
        shutil.copyfileobj(r, f, 1 << 20)
    if size and os.path.getsize(part) != size:
        log.warning("Téléchargement incomplet (%d / %d octets)", os.path.getsize(part), size)
        os.remove(part)
        return None
    os.replace(part, zpath)
    shutil.rmtree(target, ignore_errors=True)
    with zipfile.ZipFile(zpath) as z:
        if z.testzip() is not None:
            log.warning("Archive abîmée")
            return None
        z.extractall(target)
    os.remove(zpath)
    # le zip peut contenir directement les fichiers, ou un dossier qui les contient
    for root in (target, *[os.path.join(target, d) for d in os.listdir(target)]):
        if (os.path.isfile(os.path.join(root, INSTALLER))
                and os.path.isfile(os.path.join(root, "Mon Assistant", "Mon Assistant.exe"))):
            return root
    log.warning("Archive sans installateur : ignorée")
    return None


def cleanup():
    """Supprime les anciens téléchargements (déjà installés ou dépassés)."""
    ready = _read_ready()
    if not os.path.isdir(FOLDER):
        return
    keep = ready["version"] if ready and as_tuple(ready["version"]) > as_tuple(VERSION) else None
    for name in os.listdir(FOLDER):
        if name == "pret.json" or (keep and name.startswith(keep)):
            continue
        p = os.path.join(FOLDER, name)
        shutil.rmtree(p, ignore_errors=True) if os.path.isdir(p) else _silent_remove(p)
    if ready and not keep:
        _silent_remove(READY)


def _silent_remove(p):
    try:
        os.remove(p)
    except OSError:
        pass


# ---------------------------------------------------------- installation ---

def pending():
    """La mise à jour téléchargée et pas encore installée, ou None."""
    ready = _read_ready()
    if (ready and as_tuple(ready.get("version", "0")) > as_tuple(VERSION)
            and ready.get("essais", 0) < MAX_TRIES
            and os.path.isfile(os.path.join(ready.get("dossier", ""), INSTALLER))):
        return ready
    return None


def apply(ready):
    """Lance l'installateur en mode silencieux ; il ferme l'assistant et le relance."""
    ready["essais"] = ready.get("essais", 0) + 1
    _write_ready(ready)
    log.info("Installation de la version %s (essai %d)", ready["version"], ready["essais"])
    subprocess.Popen([os.path.join(ready["dossier"], INSTALLER), "--maj"], cwd=ready["dossier"],
                     creationflags=DETACHED | NO_WINDOW, close_fds=True)


def apply_at_startup(cfg):
    """Au lancement : si une mise à jour attend, on l'installe tout de suite (True = quitter)."""
    if not enabled(cfg):
        return False
    try:
        cleanup()
        ready = pending()
        if ready:
            apply(ready)
            return True
    except Exception:
        log.exception("Mise à jour au démarrage impossible")
    return False


class _LASTINPUTINFO(ctypes.Structure):
    _fields_ = [("cbSize", ctypes.c_uint), ("dwTime", ctypes.c_uint)]


def idle_seconds():
    info = _LASTINPUTINFO(ctypes.sizeof(_LASTINPUTINFO), 0)
    if not ctypes.windll.user32.GetLastInputInfo(ctypes.byref(info)):
        return 0
    return (ctypes.windll.kernel32.GetTickCount() - info.dwTime) / 1000


class Updater(threading.Thread):
    """Vérifie, télécharge, puis installe quand le PC n'est pas utilisé."""

    def __init__(self, cfg, busy=lambda: False):
        super().__init__(daemon=True)
        self.cfg, self.busy = cfg, busy

    def run(self):
        if not enabled(self.cfg):
            return
        time.sleep(FIRST_CHECK)
        next_check = 0
        while True:
            if time.time() >= next_check:
                next_check = time.time() + EVERY
                try:
                    self.check()
                except Exception as e:  # pas d'Internet, GitHub indisponible... on réessaiera demain
                    log.info("Vérification des mises à jour impossible : %s", e)
            ready = pending()
            if ready and idle_seconds() >= IDLE_TO_APPLY and not self.busy():
                apply(ready)
                return
            time.sleep(60)

    def check(self):
        found = latest(self.cfg)
        if not found or as_tuple(found[0]) <= as_tuple(VERSION):
            log.info("Mon Assistant %s est à jour", VERSION)
            return
        version, url, size = found
        ready = _read_ready()
        if ready and ready.get("version") == version:
            return  # déjà téléchargée
        folder = download(version, url, size)
        if folder:
            _write_ready({"version": version, "dossier": folder, "essais": 0})
            log.info("Version %s prête : installation dès que le PC sera inutilisé", version)
            cleanup()
