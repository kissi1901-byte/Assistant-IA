"""Guidage pas à pas : une étape à la fois, avec une flèche sur le bon bouton.

Une étape peut commencer par des marqueurs (invisibles pour la personne) :
  ?  étape facultative : si le bouton n'est pas à l'écran, on passe à la suivante
  !  pas d'IA : flèche seulement si le nom entre guillemets est trouvé à l'écran
"""
import ctypes
import logging
import os
import re
import subprocess
import sys
import unicodedata

from . import fiches as fiches_mod
from . import defaults, i18n, llm, screen
from .i18n import t

log = logging.getLogger("guide")
OVERLAY = os.path.join(os.path.dirname(os.path.abspath(__file__)), "overlay.py")
PYTHONW = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")

STEPS_PROMPT = """La personne te pose une question. Réponds UNIQUEMENT en JSON :
{"reponse": "une ou deux phrases rassurantes qui résument ce qu'on va faire",
 "etapes": ["étape 1", "étape 2", ...]}
Règles pour les étapes :
- 2 à 7 étapes, UNE seule action par étape (cliquer, taper, choisir).
- Écris le nom exact du bouton ou du menu entre « guillemets », tel qu'il apparaît à l'écran.
- Pars de ce qui est ouvert actuellement à l'écran.
- Si la question ne concerne pas l'ordinateur, ou si c'est une simple question, réponds dans "reponse" et mets "etapes": [].
- Si la demande est risquée (donner un mot de passe, un code bancaire, installer un programme inconnu, appeler un numéro affiché), explique gentiment le danger dans "reponse" et mets "etapes": []."""

PICK_PROMPT = """Tu dois montrer à la personne où cliquer pour réaliser une étape.
On te donne l'étape et la liste numérotée des éléments visibles à l'écran.
Réponds UNIQUEMENT en JSON : {"id": numéro de l'élément à montrer, ou null si aucun ne convient,
 "indice": "phrase courte qui dit où se trouve l'élément sur l'écran (en haut à gauche, dans la barre en bas...)"}
Choisis l'élément dont le nom correspond le mieux à l'étape. Ne choisis jamais un élément qui n'est pas dans la liste."""


def _n(text):
    text = unicodedata.normalize("NFD", (text or "").lower())
    return "".join(ch for ch in text if unicodedata.category(ch) != "Mn").strip(" .:!?…")


QUOTED = re.compile(r"[«“\"]\s*([^»”\"]+?)\s*[»”\"]")


def _split_flags(step):
    m = re.match(r"^([?!]+)\s*", step)
    flags = m.group(1) if m else ""
    return step[len(m.group(0)):] if m else step, "?" in flags, "!" in flags


def _where(rect):
    w, h = ctypes.windll.user32.GetSystemMetrics(0), ctypes.windll.user32.GetSystemMetrics(1)
    cx, cy = (rect[0] + rect[2]) / 2, (rect[1] + rect[3]) / 2
    v = t("g.top") if cy < h / 3 else (t("g.bottom") if cy > 2 * h / 3 else t("g.middle"))
    hz = t("g.left") if cx < w / 3 else (t("g.right") if cx > 2 * w / 3 else "")
    return f"{v} {hz}".strip() + " " + t("g.of_screen")


def _find_quoted(step, elems):
    """Trouve à l'écran le bouton dont le nom est écrit entre guillemets dans l'étape."""
    for q in QUOTED.findall(step):
        nq = _n(q)
        matches = [e for e in elems if _n(e["nom"]) == nq]
        # « Explorateur de fichiers » = « Explorateur de fichiers - 1 fenêtre ouverte »
        # « TeamViewerQS » = « TeamViewerQS_x64.exe »
        matches = matches or [e for e in elems
                              if re.match(re.escape(nq) + r"(\s|$|[-–(,_.])", _n(e["nom"]))]
        if matches:
            return matches[0], q
    return None, None


class Guide:
    def __init__(self, tracker):
        self.tracker = tracker
        self._fiches = {}
        self.steps = []
        self.idx = 0
        self._overlay = None
        self.on_target = None  # rappel : rectangle visé (pour déplacer l'assistant)

    @property
    def fiches(self):
        lang = i18n.LANG
        if lang not in self._fiches:
            d = defaults.describe()
            self._fiches[lang] = fiches_mod.load_all(lang, {d["navigateur"], d["messagerie"]})
        return self._fiches[lang]

    # ------------------------------------------------------------ flèche ---
    def hide_arrow(self):
        if self._overlay and self._overlay.poll() is None:
            self._overlay.kill()
        self._overlay = None

    def show_arrow(self, rect, label):
        self.hide_arrow()
        if getattr(sys, "frozen", False):  # version installée : Mon Assistant.exe --fleche ...
            cmd = [sys.executable, "--fleche"]
        else:
            cmd = [PYTHONW if os.path.exists(PYTHONW) else sys.executable, OVERLAY]
        self._overlay = subprocess.Popen(cmd + [*map(str, rect), label, "120"])
        self.tracker.excluded_pids.add(self._overlay.pid)

    # ------------------------------------------------------------ étapes ---
    def start(self, question):
        hwnd = self.tracker.target()
        ctx = f"{screen.window_title(hwnd)} ({screen.process_name(hwnd)})" if hwnd else "le bureau Windows"
        fiche = fiches_mod.find(question, self.fiches)
        if fiche:
            return self.start_steps(fiche.etapes, t("g.intro_fiche", titre=fiche.titre, n=len(fiche.etapes)))
        if not llm.enabled():
            # mode sans IA : seules les fiches répondent ; on propose celles qui existent
            self.stop()
            return {"fini": True, "intro": t("g.no_fiche"), "exemples": [f.titre for f in self.fiches]}
        d = defaults.describe()
        data = llm.chat_json(
            STEPS_PROMPT,
            f"Fenêtre ouverte actuellement : {ctx}\n"
            f"Navigateur Internet de la personne : {d['navigateur_nom']}. "
            f"Messagerie e-mail de la personne : {d['messagerie_nom']}. "
            "Donne les étapes pour CES logiciels-là, pas pour d'autres.\n"
            f"Question de la personne : {question}",
        )
        steps = [s for s in data.get("etapes", []) if isinstance(s, str) and s.strip()][:7]
        intro = (data.get("reponse") or "").strip()
        if not steps:
            self.stop()
            return {"fini": True, "intro": intro or t("g.not_understood")}
        return self.start_steps(steps, intro)

    def start_steps(self, steps, intro=""):
        """Démarre un parcours tout prêt (fiche, helpdesk...)."""
        self.hide_arrow()
        self.steps = list(steps)
        self.idx = 0
        res = self.show_step()
        res["intro"] = intro
        return res

    def show_step(self, retry=False):
        while True:
            text, optional, exact_only = _split_flags(self.steps[self.idx])
            hwnd = self.tracker.target()
            elems = screen.scan_with_taskbar(hwnd)
            el, indice = self._pick(text, elems, retry, exact_only)
            if el or not optional or self.idx + 1 >= len(self.steps):
                break
            log.info("Étape facultative passée : %s", text)
            self.idx += 1
        res = {"fini": False, "etape": self.idx + 1, "total": len(self.steps), "texte": text,
               "indice": indice, "fleche": bool(el)}
        if el:
            self.show_arrow(el["rect"], t("g.type_here") if el["type"] == "Zone de saisie" else t("g.click_here"))
            if self.on_target:
                self.on_target(el["rect"])
        else:
            self.hide_arrow()
        return res

    def _pick(self, step, elems, retry, exact_only=False):
        if not elems:
            return None, ""
        # 1) le nom entre guillemets est à l'écran : pas besoin de l'IA
        if not retry or exact_only:
            m, q = _find_quoted(step, elems)
            if m:
                return m, f"{t('type.' + m['type'])} « {q} », {_where(m['rect'])}."
        if exact_only:
            return None, ""
        # 2) sinon l'IA choisit parmi les éléments les plus proches de l'étape
        words = {w for w in re.findall(r"\w+", _n(step)) if len(w) > 2}

        def score(e):
            return len(words & set(re.findall(r"\w+", _n(e["nom"]))))

        ranked = sorted(elems, key=score, reverse=True)[:45]
        if not llm.enabled():
            # mode sans IA : l'élément dont le nom partage le plus de mots avec l'étape
            best = ranked[0] if ranked and score(ranked[0]) > 0 else None
            if best:
                return best, f"{t('type.' + best['type'])} « {best['nom']} », {_where(best['rect'])}."
            return None, ""
        listing ="\n".join(f"[{e['id']}] {e['type']} « {e['nom']} » ({e['zone']})" for e in ranked)
        hint = "\nATTENTION : la personne ne trouve pas, choisis avec soin." if retry else ""
        try:
            data = llm.chat_json(PICK_PROMPT, f"Étape : {step}{hint}\n\nÉléments visibles :\n{listing}",
                                 max_tokens=150)
        except Exception:
            log.exception("Choix de l'élément impossible")
            return None, ""
        ids = {e["id"]: e for e in ranked}
        el = ids.get(data.get("id")) if isinstance(data.get("id"), int) else None
        indice = (data.get("indice") or "").strip()
        if el and not indice:
            indice = f"{t('type.' + el['type'])} « {el['nom']} », {_where(el['rect'])}."
        return el, indice

    def next(self):
        self.idx += 1
        if self.idx >= len(self.steps):
            return self.stop(done=True)
        return self.show_step()

    def retry(self):
        if not self.steps:
            return {"fini": True, "intro": t("g.ask_first")}
        return self.show_step(retry=True)

    def stop(self, done=False):
        self.hide_arrow()
        self.steps = []
        return {"fini": True, "intro": t("g.done") if done else t("g.stopped")}
