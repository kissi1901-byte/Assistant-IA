"""Fiches de procédures rédigées par l'informaticien (dossier fiches/*.md).

Format d'une fiche :
    # Titre
    mots-clés: photo, mail, envoyer
    1. Première étape, avec les noms des boutons entre « guillemets ».
    2. ...

Quand une question correspond à une fiche, l'assistant suit la fiche à la
lettre au lieu d'inventer : c'est vous qui gardez la main sur ce qui est dit.
"""
import glob
import logging
import os
import re
import unicodedata

from .config import FICHES_DIR

log = logging.getLogger("fiches")

STOP = set("""le la les un une des de du d l au aux et ou a à en pour par sur dans avec
je j me m mon ma mes ce cet cette ces comment faire fait est c qu que qui quoi
veux voudrais peux pouvez vous nous il elle on ne pas plus mais si y ai as avez
bonjour merci svp stp aide aider aidez moi veut dire signifie mot ca cela explique expliquer
explication comprends comprendre
de het een en of van voor met op in aan naar ik mijn mij me je jij u uw wil wilt
kan kunt hoe wat waar moet doen dat dit die er niet geen hallo dank help helpen
betekent betekenis woord uitleg uitleggen begrijp begrijpen""".split())


def norm_tokens(text):
    text = unicodedata.normalize("NFD", text.lower())
    text = "".join(ch for ch in text if unicodedata.category(ch) != "Mn")
    words = re.findall(r"\w+", text)  # toutes les écritures (latin, cyrillique, arabe...)
    # racine grossière : « imprimer », « imprimante », « impression » -> « impr »
    return {w[:5] for w in words if len(w) > 2 and w not in STOP}


class Fiche:
    def __init__(self, path):
        self.path = path
        self.titre = os.path.splitext(os.path.basename(path))[0]
        self.mots = ""
        self.logiciels = set()  # vide = fiche valable partout
        self.etapes = []
        with open(path, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line.startswith("# "):
                    self.titre = line[2:].strip()
                elif line.lower().startswith(("mots-clés:", "mots-cles:", "mots clés:")):
                    self.mots = line.split(":", 1)[1]
                elif line.lower().startswith(("logiciel:", "logiciels:")):
                    self.logiciels = {w.strip().lower() for w in line.split(":", 1)[1].split(",") if w.strip()}
                else:
                    m = re.match(r"^\d+[.)]\s+(.*)", line)
                    if m:
                        self.etapes.append(m.group(1).strip())
        self.tokens = norm_tokens(self.titre + " " + self.mots)


def load_all(lang="fr", installed=None):
    """Fiches de la langue demandée (fiches/fr ou fiches/nl), en ne gardant que
    celles écrites pour les logiciels du client (ligne « logiciel: »)."""
    out = []
    for p in sorted(glob.glob(os.path.join(FICHES_DIR, lang, "*.md"))):
        try:
            f = Fiche(p)
            if installed is not None and f.logiciels and not (f.logiciels & installed):
                continue
            if f.etapes:
                out.append(f)
        except Exception:
            log.exception("Fiche illisible : %s", p)
    return out


def find(question, fiches):
    q = norm_tokens(question)
    best, best_score = None, 0
    for f in fiches:
        score = len(q & f.tokens)
        if score > best_score:
            best, best_score = f, score
    # question courte (« imprimer ? ») : un seul mot commun suffit
    if best and (best_score >= 2 or (best_score == 1 and len(q) <= 2)):
        log.info("Fiche trouvée : %s (score %d)", best.titre, best_score)
        return best
    return None
