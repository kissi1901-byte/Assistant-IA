"""Lecture de l'écran via l'accessibilité de Windows (UI Automation).

On ne prend pas de capture d'écran : on lit la liste des boutons, menus et
textes que Windows expose pour les lecteurs d'écran. C'est léger et précis.
"""
import ctypes
import ctypes.wintypes as wt
import logging
import os
import threading
import time

import psutil
import uiautomation as auto

log = logging.getLogger("screen")
user32 = ctypes.windll.user32

CT = auto.ControlType
CLICKABLE = {
    CT.ButtonControl: "Bouton",
    CT.SplitButtonControl: "Bouton",
    CT.MenuItemControl: "Menu",
    CT.TabItemControl: "Onglet",
    CT.HyperlinkControl: "Lien",
    CT.ListItemControl: "Élément",
    CT.TreeItemControl: "Élément",
    CT.DataItemControl: "Élément",
    CT.EditControl: "Zone de saisie",
    CT.ComboBoxControl: "Liste déroulante",
    CT.CheckBoxControl: "Case à cocher",
    CT.RadioButtonControl: "Option",
}
# On n'entre pas dans les barres de défilement ni dans les lignes de liste
# (sinon chaque fichier ajoute 4 « zones de saisie » Nom/Date/Type/Taille).
NO_DESCEND = {CT.ScrollBarControl, CT.ListItemControl, CT.DataItemControl}


def clean(text):
    """Retire les caractères d'icônes (zone Unicode privée) et les espaces en trop."""
    text = "".join(ch for ch in (text or "")
                   if not 0xE000 <= ord(ch) <= 0xF8FF and ch != "￼")
    return " ".join(text.split())


TEXTUAL = {CT.TextControl, CT.EditControl, CT.DocumentControl, CT.HyperlinkControl,
           CT.ButtonControl, CT.WindowControl}


# ------------------------------------------------------- fenêtre active ---

def _pid_of(hwnd):
    pid = wt.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return pid.value


def window_title(hwnd):
    n = user32.GetWindowTextLengthW(hwnd)
    buf = ctypes.create_unicode_buffer(n + 1)
    user32.GetWindowTextW(hwnd, buf, n + 1)
    return buf.value


def process_name(hwnd):
    try:
        return psutil.Process(_pid_of(hwnd)).name()
    except Exception:
        return ""


def window_rect(hwnd):
    r = wt.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(r))
    return (r.left, r.top, r.right, r.bottom)


IGNORED_TITLES = {"MonAssistant-Fleche", "tk", "Mon Assistant", "Mijn Assistent"}


class ForegroundTracker(threading.Thread):
    """Retient la dernière fenêtre utilisée qui n'est pas l'assistant lui-même.

    Quand la personne clique dans l'assistant, c'est lui qui passe au premier
    plan : il faut donc se souvenir de la fenêtre d'avant pour la guider dedans.
    """

    def __init__(self):
        super().__init__(daemon=True)
        self.excluded_pids = {os.getpid()}
        self.last = None

    def run(self):
        while True:
            hwnd = user32.GetForegroundWindow()
            title = window_title(hwnd) if hwnd else ""
            # on ignore l'assistant et sa flèche (lancée par un autre processus Python)
            if title and title not in IGNORED_TITLES and _pid_of(hwnd) not in self.excluded_pids:
                self.last = hwnd
            time.sleep(0.25)

    def target(self):
        if self.last and user32.IsWindow(self.last) and user32.IsWindowVisible(self.last):
            return self.last
        return None


# ---------------------------------------------------------- parcours UIA ---

def _walk(root, budget, max_nodes=4000):
    """Parcours en profondeur ; on n'entre pas dans ce qui est invisible."""
    deadline = time.time() + budget
    screen = (user32.GetSystemMetrics(76), user32.GetSystemMetrics(77),
              user32.GetSystemMetrics(76) + user32.GetSystemMetrics(78),
              user32.GetSystemMetrics(77) + user32.GetSystemMetrics(79))
    stack = [root.GetFirstChildControl()]
    seen = 0
    while stack and time.time() < deadline and seen < max_nodes:
        c = stack.pop()
        while c is not None and time.time() < deadline:
            seen += 1
            try:
                r = c.BoundingRectangle
                visible = (r.width() > 0 and r.height() > 0 and r.right > screen[0]
                           and r.bottom > screen[1] and r.left < screen[2] and r.top < screen[3])
            except Exception:
                visible = False
            if visible:
                yield c, r
                if c.ControlType in NO_DESCEND:
                    c = c.GetNextSiblingControl()
                    continue
                child = c.GetFirstChildControl()
                if child is not None:
                    stack.append(c.GetNextSiblingControl())
                    c = child
                    continue
            c = c.GetNextSiblingControl()


def scan_elements(hwnd, zone="", max_elems=150, budget=2.5):
    """Liste des éléments cliquables visibles d'une fenêtre."""
    out = []
    seen = set()
    try:
        root = auto.ControlFromHandle(hwnd)
    except Exception:
        log.exception("Fenêtre illisible")
        return out
    for c, r in _walk(root, budget):
        kind = CLICKABLE.get(c.ControlType)
        if not kind:
            continue
        name = clean(c.Name)
        if not name and kind == "Zone de saisie":
            name = clean(c.HelpText or c.AutomationId or "zone de texte")
        if not name:
            continue
        key = (kind, name, r.left // 20, r.top // 20)
        if key in seen:
            continue
        seen.add(key)
        out.append({"type": kind, "nom": name[:80], "zone": zone,
                    "rect": (r.left, r.top, r.right, r.bottom)})
        if len(out) >= max_elems:
            break
    return out


def scan_with_taskbar(hwnd):
    elems = scan_elements(hwnd, zone="fenêtre") if hwnd else []
    tray = user32.FindWindowW("Shell_TrayWnd", None)
    if tray:
        elems += scan_elements(tray, zone="barre des tâches", max_elems=40, budget=1.0)
    for i, e in enumerate(elems):
        e["id"] = i
    return elems


BROWSERS = {"chrome.exe", "msedge.exe", "firefox.exe", "brave.exe", "opera.exe", "vivaldi.exe"}


def read_text(hwnd, max_chars=4000, budget=3.0):
    """Le texte visible d'une fenêtre (pour « C'est quoi ce message ? »).

    Dans un navigateur, on ne garde que l'adresse et la page affichée : les
    onglets et les favoris de la personne fausseraient l'analyse."""
    is_browser = process_name(hwnd).lower() in BROWSERS
    parts, page = [], []
    total = 0
    try:
        root = auto.ControlFromHandle(hwnd)
    except Exception:
        return ""
    for c, _ in _walk(root, budget):
        if c.ControlType not in TEXTUAL:
            continue
        txt = ""
        try:
            if c.ControlType == CT.DocumentControl:
                txt = c.GetTextPattern().DocumentRange.GetText(max_chars)
            elif c.ControlType == CT.EditControl:
                txt = c.GetValuePattern().Value or c.Name
            else:
                txt = c.Name
        except Exception:
            txt = c.Name or ""
        txt = clean(txt)
        if not txt or txt in parts or txt in page:
            continue
        if is_browser:
            is_address = c.ControlType == CT.EditControl and "." in txt and " " not in txt
            if c.ControlType == CT.DocumentControl or is_address:
                page.append(("Adresse : " if is_address else "") + txt)
            continue
        parts.append(txt)
        total += len(txt)
        if total > max_chars:
            break
    return "\n".join(page if is_browser else parts)[:max_chars]
