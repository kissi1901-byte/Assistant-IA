"""Navigateur et messagerie par défaut du client.

On ne force rien : la recherche s'ouvre dans le navigateur habituel (Chrome, Edge,
Firefox) et l'e-mail dans la messagerie habituelle (nouvel Outlook, Outlook de la
suite Office, Thunderbird). Windows note ce choix dans le registre.
"""
import logging
import os
import subprocess
import urllib.parse
import winreg

log = logging.getLogger("defaults")

ASSOC = r"Software\Microsoft\Windows\Shell\Associations\UrlAssociations\{}\UserChoice"

BROWSERS = {"chrome": "Google Chrome", "edge": "Microsoft Edge", "firefox": "Mozilla Firefox"}
MAILERS = {
    "outlook_new": "Outlook (nouveau)",
    "outlook_classic": "Outlook (Office)",
    "thunderbird": "Thunderbird",
    "courrier": "Courrier de Windows",
}


def _read(root, path, name=""):
    try:
        with winreg.OpenKey(root, path) as k:
            return str(winreg.QueryValueEx(k, name)[0])
    except OSError:
        return ""


def _progid(protocol):
    return _read(winreg.HKEY_CURRENT_USER, ASSOC.format(protocol), "ProgId")


def browser():
    """'chrome', 'edge', 'firefox' ou 'autre'."""
    p = _progid("https").lower()
    if "chrome" in p:
        return "chrome"
    if "msedge" in p:
        return "edge"
    if "firefox" in p:
        return "firefox"
    return "autre" if p else "edge"  # rien de choisi : Windows utilise Edge


def mailer():
    """'outlook_new', 'outlook_classic', 'thunderbird', 'courrier' ou 'autre'."""
    p = _progid("mailto")
    low = p.lower()
    if "thunderbird" in low:
        return "thunderbird"
    if low.startswith("outlook.url"):
        return "outlook_classic"
    if low.startswith("appx"):
        app = (_read(winreg.HKEY_CLASSES_ROOT, rf"{p}\Application", "AppUserModelID") + " "
               + _read(winreg.HKEY_CLASSES_ROOT, rf"{p}\Application", "ApplicationName")).lower()
        if "outlookforwindows" in app:
            return "outlook_new"
        if "windowscommunicationsapps" in app or "courrier" in app or "mail" in app:
            return "courrier"
        if "outlook" in app:
            return "outlook_new"
    return "autre" if p else "outlook_new"


def _app_path(exe):
    """Chemin d'un programme installé (Windows le note dans « App Paths »)."""
    for root in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
        p = _read(root, rf"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\{exe}").strip('"')
        if p and os.path.exists(p):
            return p
    return ""


def _mail_aumid():
    p = _progid("mailto")
    return _read(winreg.HKEY_CLASSES_ROOT, rf"{p}\Application", "AppUserModelID") if p else ""


def open_mail_compose():
    """Ouvre la messagerie par défaut, avec un nouveau message si possible.

    On évite le lien « mailto: » : Windows affiche parfois à la place une fenêtre
    « Sélectionner une application » (quand un nouveau navigateur ou Thunderbird
    vient d'être installé), qui perdrait la personne.
    Renvoie True si un nouveau message est déjà ouvert, False s'il faut encore
    cliquer sur « Nouveau message ».
    """
    kind = mailer()
    if kind == "outlook_classic":
        exe = _app_path("OUTLOOK.EXE")
        if exe:
            subprocess.Popen([exe, "/c", "ipm.note"])
            return True
    elif kind == "thunderbird":
        exe = _app_path("thunderbird.exe")
        if exe:
            subprocess.Popen([exe, "-compose"])
            return True
    aumid = _mail_aumid()
    if aumid:  # nouvel Outlook, Courrier : applications du Store
        subprocess.Popen(["explorer.exe", rf"shell:AppsFolder\{aumid}"])
        return False
    log.warning("Messagerie introuvable (%s), repli sur mailto:", kind)
    os.startfile("mailto:")
    return True


MAX_ATTACHMENT = 20 * 1024 * 1024  # au-delà, la plupart des messageries refusent l'envoi


def copy_file_to_clipboard(path):
    """Met le fichier dans le presse-papiers, comme un « Copier » dans l'Explorateur :
    un Ctrl+V dans le message l'ajoute en pièce jointe."""
    # Le chemin passe par une variable d'environnement : aucun souci d'apostrophe ni d'accent.
    script = ("Add-Type -AssemblyName System.Windows.Forms; "
              "$c = New-Object System.Collections.Specialized.StringCollection; "
              "[void]$c.Add($env:MA_FICHIER); "
              "[System.Windows.Forms.Clipboard]::SetFileDropList($c); "
              "if ([System.Windows.Forms.Clipboard]::GetFileDropList().Count -ne 1) { exit 1 }")
    subprocess.run(["powershell", "-NoProfile", "-STA", "-Command", script], check=True, timeout=15,
                   env={**os.environ, "MA_FICHIER": path}, creationflags=0x08000000)


def open_mail_with_attachment(path):
    """Ouvre un nouveau message avec le fichier joint, dans la messagerie par défaut.
    Renvoie "joint" (déjà attaché) ou "coller" (fichier copié : il faudra Ctrl+V)."""
    kind = mailer()
    if kind == "outlook_classic":
        exe = _app_path("OUTLOOK.EXE")
        if exe:
            subprocess.Popen([exe, "/a", path])
            return "joint"
    elif kind == "thunderbird":
        exe = _app_path("thunderbird.exe")
        if exe:
            uri = "file:///" + urllib.parse.quote(path.replace("\\", "/"), safe="/:")
            subprocess.Popen([exe, "-compose", f"attachment='{uri}'"])
            return "joint"
    # nouvel Outlook (et autres) : pas de pièce jointe possible de l'extérieur
    copy_file_to_clipboard(path)
    open_mail_compose()
    return "coller"


def describe():
    b, m = browser(), mailer()
    return {"navigateur": b, "navigateur_nom": BROWSERS.get(b, "navigateur Internet"),
            "messagerie": m, "messagerie_nom": MAILERS.get(m, "messagerie")}


if __name__ == "__main__":
    print(describe())
