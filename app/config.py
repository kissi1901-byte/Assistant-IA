"""Chargement de la configuration (config.json à la racine du projet)."""
import json
import logging
import os

import sys

# Dossier du programme : config.json, fiches\ et logs\ s'y trouvent (modifiables par
# l'informaticien). Version installée (.exe) : le dossier de Mon Assistant.exe.
if getattr(sys, "frozen", False):
    BASE = os.path.dirname(os.path.abspath(sys.executable))
else:
    BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FICHES_DIR = os.path.join(BASE, "fiches")
LOG_DIR = os.path.join(BASE, "logs")

DEFAULTS = {
    "langue": "auto",  # "fr", "nl" ou "auto" (langue de Windows)
    # "auto" = selon la mémoire du PC ; ou "complet", "leger", "sans_ia" (voir app/tier.py)
    "niveau": "auto",
    "client": {"numero": "", "nom": ""},  # saisi à l'installation (Configurer.bat)
    # mise à jour automatique depuis les Releases GitHub (version installée seulement)
    "mise_a_jour": {"actif": True, "depot": "", "versions_de_test": True},
    # page de recherche ouverte dans le navigateur par défaut ({q} = recherche, {langue} = fr/nl)
    "recherche": "https://www.google.com/search?q={q}&hl={langue}",
    "ia": {
        "url": "http://localhost:11434",
        "modeles": {"complet": "qwen3.5:4b", "leger": "qwen3.5:2b"},
        "modele": "qwen3.5:4b",  # fixé au démarrage selon le niveau
        "garder_en_memoire": "15m",
        "contexte": 6144,
    },
    "voix": {
        "reconnaissance_modele": "small",
        "lecture_automatique": True,
        "vitesse_lecture": -1,  # -3 lente, -1 normale, 1 rapide
        "voix_fr": "",  # ex. « Microsoft Julie » ; vide = première voix française installée
        "voix_nl": "",
    },
    "technicien": {
        "nom": "Votre informaticien",
        "telephone": "",
        "site": {},
        "lien_windows": {},
        "titre_page": "",
        "fichier_telecharge": "",
        "sites_de_confiance": [],
    },
}


def _merge(base, extra):
    out = dict(base)
    for k, v in extra.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _merge(out[k], v)
        else:
            out[k] = v
    return out


def load():
    path = os.path.join(BASE, "config.json")
    try:
        with open(path, encoding="utf-8") as f:
            cfg = _merge(DEFAULTS, json.load(f))
    except FileNotFoundError:
        cfg = _merge(DEFAULTS, {})
    except Exception:
        logging.exception("config.json illisible, valeurs par défaut utilisées")
        cfg = _merge(DEFAULTS, {})
    from . import tier
    tier.apply(cfg)  # modèle d'IA et reconnaissance vocale selon la puissance du PC
    return cfg


CFG = load()


def setup_logging():
    os.makedirs(LOG_DIR, exist_ok=True)
    logging.basicConfig(
        filename=os.path.join(LOG_DIR, "assistant.log"),
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        encoding="utf-8",
    )
