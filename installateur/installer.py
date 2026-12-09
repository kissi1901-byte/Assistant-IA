"""Installateur de Mon Assistant (pour l'informaticien), sans droits administrateur.

Sur la clé USB :
    Installer Mon Assistant.exe
    Mon Assistant\\          le programme
    hors-ligne\\             (facultatif) OllamaSetup.exe, ollama-models\\, huggingface\\
                            pour installer sans Internet

Étapes : copie dans %LOCALAPPDATA%\\Programs\\Mon Assistant, composant d'affichage WebView2
si absent, Ollama + IA adaptée à la puissance du PC, raccourcis (Bureau, menu Démarrer,
démarrage de Windows), entrée « Applications installées » de Windows, puis configuration
(numéro de client, voix...) et lancement.

Désinstaller :  « Désinstaller Mon Assistant.exe » (copie de ce programme) ou
                Paramètres Windows > Applications.

Mise à jour automatique : l'assistant télécharge la nouvelle version puis lance
« Installer Mon Assistant.exe --maj » : sans fenêtre, il remplace le programme en gardant
les réglages du client, rafraîchit les raccourcis existants et relance l'assistant.
"""
import ctypes
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import tkinter as tk
import urllib.request
import winreg
from tkinter import messagebox, ttk

if getattr(sys, "frozen", False):
    HERE = os.path.dirname(os.path.abspath(sys.executable))
else:
    HERE = os.path.dirname(os.path.abspath(__file__))
    sys.path.insert(0, os.path.dirname(HERE))

from app import setup_ai, tier  # noqa: E402
from app.version import VERSION  # noqa: E402

APP_NAME = "Mon Assistant"
EXE = "Mon Assistant.exe"
DEST = os.path.join(os.environ["LOCALAPPDATA"], "Programs", APP_NAME)
DATA = os.path.join(os.environ["LOCALAPPDATA"], "MonAssistant")  # index des fichiers
UNINSTALL_KEY = r"Software\Microsoft\Windows\CurrentVersion\Uninstall\MonAssistant"
START_MENU = os.path.join(os.environ["APPDATA"], r"Microsoft\Windows\Start Menu\Programs", APP_NAME)
STARTUP = os.path.join(os.environ["APPDATA"], r"Microsoft\Windows\Start Menu\Programs\Startup")
WEBVIEW2_URL = "https://go.microsoft.com/fwlink/p/?LinkId=2124703"
NO_WINDOW = 0x08000000
KEEP = {"config.json"}  # réglages du client gardés lors d'une mise à jour

try:
    ctypes.windll.shcore.SetProcessDpiAwareness(2)
except Exception:
    pass


# ------------------------------------------------------------------ outils ---

def desktop_dir():
    buf = ctypes.create_unicode_buffer(260)
    ctypes.windll.shell32.SHGetFolderPathW(None, 0x10, None, 0, buf)  # CSIDL_DESKTOPDIRECTORY
    return buf.value


def shortcut(path, target, args="", icon="", workdir=""):
    """Crée un raccourci .lnk (via PowerShell : les chemins passent par l'environnement)."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    ps = ("$s=(New-Object -ComObject WScript.Shell).CreateShortcut($env:L_PATH);"
          "$s.TargetPath=$env:L_TARGET;$s.Arguments=$env:L_ARGS;$s.WorkingDirectory=$env:L_DIR;"
          "if($env:L_ICON){$s.IconLocation=$env:L_ICON};$s.Save()")
    env = {**os.environ, "L_PATH": path, "L_TARGET": target, "L_ARGS": args,
           "L_DIR": workdir or os.path.dirname(target), "L_ICON": icon}
    subprocess.run(["powershell", "-NoProfile", "-Command", ps], env=env, check=True,
                   timeout=60, creationflags=NO_WINDOW)


def stop_running():
    """Ferme Mon Assistant s'il tourne (mise à jour ou désinstallation)."""
    subprocess.run(["taskkill", "/F", "/IM", EXE], capture_output=True, creationflags=NO_WINDOW)
    time.sleep(1)


def webview2_installed():
    guid = r"{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}"
    for root, path in ((winreg.HKEY_LOCAL_MACHINE, rf"SOFTWARE\WOW6432Node\Microsoft\EdgeUpdate\Clients\{guid}"),
                       (winreg.HKEY_LOCAL_MACHINE, rf"SOFTWARE\Microsoft\EdgeUpdate\Clients\{guid}"),
                       (winreg.HKEY_CURRENT_USER, rf"Software\Microsoft\EdgeUpdate\Clients\{guid}")):
        try:
            with winreg.OpenKey(root, path) as k:
                if winreg.QueryValueEx(k, "pv")[0] not in ("", "0.0.0.0"):
                    return True
        except OSError:
            continue
    return False


def copy_tree(src, dst, progress):
    files = [os.path.join(r, f) for r, _, fs in os.walk(src) for f in fs]
    total = sum(os.path.getsize(f) for f in files) or 1
    done = 0
    for f in files:
        rel = os.path.relpath(f, src)
        target = os.path.join(dst, rel)
        if rel in KEEP and os.path.exists(target):
            continue  # garde la configuration du client (mise à jour)
        os.makedirs(os.path.dirname(target), exist_ok=True)
        shutil.copy2(f, target)
        done += os.path.getsize(f)
        progress(done / total, f"Copie : {rel}")


def merge_dir(src, dst):
    """Copie un dossier dans un autre sans rien effacer (modèles d'IA, voix hors ligne)."""
    for r, _, fs in os.walk(src):
        for f in fs:
            target = os.path.join(dst, os.path.relpath(os.path.join(r, f), src))
            if not os.path.exists(target):
                os.makedirs(os.path.dirname(target), exist_ok=True)
                shutil.copy2(os.path.join(r, f), target)


def package_config():
    try:
        with open(os.path.join(HERE, APP_NAME, "config.json"), encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def register_uninstall(size_kb):
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, UNINSTALL_KEY) as k:
        un = os.path.join(DEST, "Désinstaller Mon Assistant.exe")
        for name, val in (("DisplayName", APP_NAME), ("DisplayVersion", VERSION),
                          ("Publisher", "Votre service informatique"),
                          ("DisplayIcon", os.path.join(DEST, EXE)), ("InstallLocation", DEST),
                          ("UninstallString", f'"{un}" --desinstaller')):
            winreg.SetValueEx(k, name, 0, winreg.REG_SZ, val)
        winreg.SetValueEx(k, "EstimatedSize", 0, winreg.REG_DWORD, int(size_kb))
        winreg.SetValueEx(k, "NoModify", 0, winreg.REG_DWORD, 1)
        winreg.SetValueEx(k, "NoRepair", 0, winreg.REG_DWORD, 1)


# ------------------------------------------------------------ installation ---

class Installer:
    def __init__(self):
        self.src = os.path.join(HERE, APP_NAME)
        self.offline = os.path.join(HERE, "hors-ligne")
        cfg = package_config()
        url = cfg.get("ia", {}).get("url", "http://localhost:11434")
        self.ram = tier.ram_gb()
        self.level = tier.recommended(url, self.ram)
        models = {**tier.DEFAULT_MODELS, **cfg.get("ia", {}).get("modeles", {})}
        self.model = models.get(self.level, "")
        self.remote = tier.remote_ai(url)

        self.root = tk.Tk()
        self.root.title(f"Installation de {APP_NAME}")
        self.root.resizable(False, False)
        try:
            self.root.iconbitmap(os.path.join(getattr(sys, "_MEIPASS", HERE), "icone.ico"))
        except Exception:
            pass
        f, big = ("Segoe UI", 11), ("Segoe UI", 16, "bold")
        frm = tk.Frame(self.root, padx=24, pady=18)
        frm.pack()
        tk.Label(frm, text=f"Installation de {APP_NAME}", font=big).pack(anchor="w")
        lvl = {"complet": "Complet (IA complète)", "leger": "Léger (petite IA)", "sans_ia": "Sans IA (mode simple)"}
        info = (f"Dossier : {DEST}\n"
                f"Mémoire de ce PC : {self.ram:.1f} Go  →  niveau conseillé : {lvl[self.level]}"
                + (f"\nIA : {self.model} (serveur du bureau)" if self.remote else
                   f"\nIA à installer : {self.model}" if self.model else ""))
        tk.Label(frm, text=info, font=f, justify="left").pack(anchor="w", pady=(8, 10))
        self.v_ai = tk.BooleanVar(value=bool(self.model) and not self.remote)
        self.v_desk = tk.BooleanVar(value=True)
        self.v_boot = tk.BooleanVar(value=True)
        cb_ai = tk.Checkbutton(frm, text="Installer Ollama et l'IA (Internet ou dossier hors-ligne)",
                               variable=self.v_ai, font=f)
        cb_ai.pack(anchor="w")
        if not self.model or self.remote:
            cb_ai.configure(state="disabled")
        tk.Checkbutton(frm, text="Raccourci sur le Bureau", variable=self.v_desk, font=f).pack(anchor="w")
        tk.Checkbutton(frm, text="Lancer l'assistant au démarrage de Windows", variable=self.v_boot,
                       font=f).pack(anchor="w")
        self.bar = ttk.Progressbar(frm, length=560, mode="determinate", maximum=1.0)
        self.bar.pack(pady=(14, 4))
        self.msg = tk.Label(frm, text="", font=("Segoe UI", 10), fg="#5A5A5A", width=70, anchor="w")
        self.msg.pack(anchor="w")
        self.steps = tk.Label(frm, text="", font=f, justify="left", anchor="w")
        self.steps.pack(anchor="w", pady=(6, 0))
        self.btn = tk.Button(frm, text="Installer", font=("Segoe UI", 13, "bold"), bg="#1F5FBF",
                             fg="white", padx=24, pady=4, command=self.start)
        self.btn.pack(pady=(12, 0))
        self.done_steps = []
        if not os.path.isdir(self.src):
            messagebox.showerror(APP_NAME, f"Dossier « {APP_NAME} » introuvable à côté de l'installateur :\n{self.src}")
            self.btn.configure(state="disabled")

    # interface (toujours depuis le fil principal)
    def ui(self, fn):
        self.root.after(0, fn)

    def progress(self, p, text):
        def f():
            if p is None:
                self.bar.configure(mode="indeterminate")
                self.bar.step(0.02)
            else:
                self.bar.configure(mode="determinate", value=p)
            self.msg.configure(text=text[:90])
        self.ui(f)

    def step(self, text, ok=True):
        self.done_steps.append(("✔ " if ok else "⚠ ") + text)
        self.ui(lambda: self.steps.configure(text="\n".join(self.done_steps)))

    def start(self):
        self.btn.configure(state="disabled")
        threading.Thread(target=self.run, daemon=True).start()

    def run(self):
        try:
            self._run()
        except Exception as e:
            self.ui(lambda: messagebox.showerror(APP_NAME, f"L'installation a échoué :\n{e}"))
            self.ui(lambda: self.btn.configure(state="normal"))

    def _run(self):
        stop_running()
        copy_tree(self.src, DEST, self.progress)
        shutil.copy2(sys.executable if getattr(sys, "frozen", False) else __file__,
                     os.path.join(DEST, "Désinstaller Mon Assistant.exe"
                                  if getattr(sys, "frozen", False) else "installer.py"))
        self.step(f"Programme copié dans {DEST}")

        if not webview2_installed():
            self.progress(0, "Installation du composant d'affichage WebView2…")
            setup = os.path.join(tempfile.gettempdir(), "MicrosoftEdgeWebview2Setup.exe")
            urllib.request.urlretrieve(WEBVIEW2_URL, setup)
            subprocess.run([setup, "/silent", "/install"], timeout=900)
            self.step("Composant d'affichage WebView2 installé", webview2_installed())
        else:
            self.step("Composant d'affichage WebView2 déjà présent")

        if self.v_ai.get():
            local = os.path.join(self.offline, "OllamaSetup.exe")
            ok = setup_ai.install_ollama(self.progress, local)
            self.step("Ollama installé" if ok else "Ollama n'a pas pu être installé", ok)
            if ok:
                offline_models = os.path.join(self.offline, "ollama-models")
                if os.path.isdir(offline_models):
                    self.progress(None, "Copie de l'IA depuis la clé USB…")
                    merge_dir(offline_models, os.path.join(os.path.expanduser("~"), ".ollama", "models"))
                    self.step("IA copiée depuis la clé USB")
                found = tier.installed_models() or set()
                if self.model not in found:
                    ok = setup_ai.pull_model(self.model, self.progress)
                self.step(f"IA {self.model} installée" if ok else f"IA {self.model} : échec (mode simple)", ok)
        offline_voice = os.path.join(self.offline, "huggingface")
        if os.path.isdir(offline_voice):
            merge_dir(offline_voice, os.path.join(os.path.expanduser("~"), ".cache", "huggingface"))
            self.step("Reconnaissance vocale copiée depuis la clé USB")

        exe, icon = os.path.join(DEST, EXE), os.path.join(DEST, EXE) + ",0"
        shortcut(os.path.join(START_MENU, f"{APP_NAME}.lnk"), exe, icon=icon)
        shortcut(os.path.join(START_MENU, f"Configurer {APP_NAME}.lnk"), exe, "--configurer", icon)
        shortcut(os.path.join(START_MENU, f"Désinstaller {APP_NAME}.lnk"),
                 os.path.join(DEST, "Désinstaller Mon Assistant.exe"), "--desinstaller", icon)
        if self.v_desk.get():
            shortcut(os.path.join(desktop_dir(), f"{APP_NAME}.lnk"), exe, icon=icon)
        if self.v_boot.get():
            shortcut(os.path.join(STARTUP, f"{APP_NAME}.lnk"), exe, icon=icon)
        size = sum(os.path.getsize(os.path.join(r, f)) for r, _, fs in os.walk(DEST) for f in fs) // 1024
        register_uninstall(size)
        self.step("Raccourcis créés, entrée ajoutée dans « Applications installées »")
        self.progress(1.0, "Installation terminée. Ouverture de la configuration…")

        subprocess.run([exe, "--configurer"], cwd=DEST)  # numéro de client, voix, niveau
        subprocess.Popen([exe], cwd=DEST, close_fds=True)
        self.ui(lambda: (messagebox.showinfo(APP_NAME, "Mon Assistant est installé et lancé.\n\n"
                                             "La première fois, il prépare la voix et la liste des "
                                             "fichiers en arrière-plan (quelques minutes)."),
                         self.root.destroy()))


# ------------------------------------------------ mise à jour silencieuse ---

def silent_update():
    """Appelé par l'assistant lui-même (--maj) : aucune question, aucune fenêtre."""
    os.makedirs(DATA, exist_ok=True)
    logf = open(os.path.join(DATA, "maj.log"), "a", encoding="utf-8")

    def note(msg):
        logf.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {msg}\n")
        logf.flush()

    note(f"Mise à jour vers {VERSION} depuis {HERE}")
    exe = os.path.join(DEST, EXE)
    try:
        src = os.path.join(HERE, APP_NAME)
        if not os.path.isfile(os.path.join(src, EXE)):
            raise RuntimeError(f"programme introuvable dans {src}")
        # l'assistant vient de lancer la mise à jour et se ferme : on lui laisse le temps
        time.sleep(3)
        stop_running()
        for attempt in range(5):  # un fichier peut rester bloqué quelques secondes
            try:
                copy_tree(src, DEST, lambda p, m: None)
                break
            except PermissionError:
                if attempt == 4:
                    raise
                time.sleep(3)
                stop_running()
        if getattr(sys, "frozen", False):
            shutil.copy2(sys.executable, os.path.join(DEST, "Désinstaller Mon Assistant.exe"))
        icon = exe + ",0"
        # raccourcis : on rafraîchit ceux qui existent (nouvelle icône), sans en ajouter
        shortcut(os.path.join(START_MENU, f"{APP_NAME}.lnk"), exe, icon=icon)
        shortcut(os.path.join(START_MENU, f"Configurer {APP_NAME}.lnk"), exe, "--configurer", icon)
        shortcut(os.path.join(START_MENU, f"Désinstaller {APP_NAME}.lnk"),
                 os.path.join(DEST, "Désinstaller Mon Assistant.exe"), "--desinstaller", icon)
        for p in (os.path.join(desktop_dir(), f"{APP_NAME}.lnk"), os.path.join(STARTUP, f"{APP_NAME}.lnk")):
            if os.path.exists(p):
                shortcut(p, exe, icon=icon)
        size = sum(os.path.getsize(os.path.join(r, f)) for r, _, fs in os.walk(DEST) for f in fs) // 1024
        register_uninstall(size)
        note("Mise à jour terminée")
    except Exception as e:
        note(f"Échec : {e!r}")
    finally:
        # dans tous les cas, l'assistant est relancé (nouvelle ou ancienne version)
        if os.path.isfile(exe):
            subprocess.Popen([exe], cwd=DEST, close_fds=True)
        logf.close()


# --------------------------------------------------------- désinstallation ---

def uninstall():
    root = tk.Tk()
    root.withdraw()
    if not messagebox.askyesno(APP_NAME, "Désinstaller Mon Assistant de cet ordinateur ?"):
        return
    also_ai = messagebox.askyesno(APP_NAME, "Supprimer aussi Ollama et l'IA téléchargée ?\n\n"
                                  "(Répondez Non si un autre programme utilise Ollama.)")
    stop_running()
    for p in (os.path.join(desktop_dir(), f"{APP_NAME}.lnk"), os.path.join(STARTUP, f"{APP_NAME}.lnk")):
        if os.path.exists(p):
            os.remove(p)
    shutil.rmtree(START_MENU, ignore_errors=True)
    shutil.rmtree(DATA, ignore_errors=True)
    try:
        winreg.DeleteKey(winreg.HKEY_CURRENT_USER, UNINSTALL_KEY)
    except OSError:
        pass
    if also_ai:
        subprocess.run(["taskkill", "/F", "/IM", "ollama.exe"], capture_output=True, creationflags=NO_WINDOW)
        subprocess.run(["taskkill", "/F", "/IM", "ollama app.exe"], capture_output=True, creationflags=NO_WINDOW)
        un = os.path.join(os.environ["LOCALAPPDATA"], "Programs", "Ollama", "unins000.exe")
        if os.path.exists(un):
            subprocess.run([un, "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART"], timeout=600)
        shutil.rmtree(os.path.join(os.path.expanduser("~"), ".ollama"), ignore_errors=True)
    # le désinstallateur est dans le dossier à supprimer : on termine depuis le dossier temporaire
    # commande passée telle quelle (une liste ajouterait des \" que cmd ne comprend pas)
    cmd = f'cmd /c ping -n 3 127.0.0.1 >nul & rmdir /s /q "{DEST}"'
    subprocess.Popen(cmd, creationflags=NO_WINDOW, cwd=tempfile.gettempdir())
    messagebox.showinfo(APP_NAME, "Mon Assistant a été désinstallé.")


if __name__ == "__main__":
    if "--desinstaller" in sys.argv:
        uninstall()
    elif "--maj" in sys.argv:
        silent_update()
    else:
        app = Installer()
        app.root.mainloop()
