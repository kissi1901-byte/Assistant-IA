"""Client du modèle local (Ollama). Rien ne sort de l'ordinateur."""
import difflib
import json
import logging
import re
import threading

import requests

from . import i18n
from .config import CFG

log = logging.getLogger("llm")
_lock = threading.Lock()

PERSONA = (
    "Tu es « Mon Assistant », un guide patient et bienveillant qui aide des personnes "
    "âgées ou débutantes à utiliser leur ordinateur Windows 11 en français. "
    "Tu parles simplement, avec des phrases courtes, sans jargon technique. "
    "Tu vouvoies la personne. Tu ne fais jamais les actions à sa place : tu expliques où cliquer."
)


class NoAI(Exception):
    """Mode sans IA (PC trop peu puissant) : chaque fonction a sa solution de repli."""


def enabled():
    return bool(CFG["ia"].get("actif", True))


def _url(path):
    return CFG["ia"]["url"].rstrip("/") + path


def is_up():
    try:
        return requests.get(_url("/api/tags"), timeout=2).ok
    except requests.RequestException:
        return False


def warmup():
    """Charge le modèle en mémoire pour que la première question soit rapide."""
    try:
        requests.post(
            _url("/api/generate"),
            json={"model": CFG["ia"]["modele"], "keep_alive": CFG["ia"]["garder_en_memoire"]},
            timeout=300,
        )
        return True
    except requests.RequestException:
        log.exception("Préchargement du modèle impossible")
        return False


def _parse_json(text):
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        m = re.search(r"\{.*\}", text, re.S)
        if m:
            return json.loads(m.group(0))
        raise


def _fix_keys(data, system, exclude=frozenset()):
    """Un petit modèle traduit parfois les clés (« etapes » -> « etapas », « reponse » ->
    « resposta »). On retrouve les clés attendues dans le modèle JSON de la consigne et on
    remet le bon nom sur la clé la plus proche."""
    if not isinstance(data, dict):
        return data
    expected = [k for k in dict.fromkeys(re.findall(r'"(\w+)"\s*:', system)) if k not in exclude]
    for key in expected:
        if key in data:
            continue
        unknown = [k for k in data if k not in expected]
        close = difflib.get_close_matches(key, unknown, n=1, cutoff=0.5)
        if close:
            log.info("Clé %r traduite en %r : corrigée", key, close[0])
            data[key] = data.pop(close[0])
    for value in data.values():  # listes d'objets, ex. « termes » : [{"terme", "definition"}]
        if isinstance(value, list):
            for item in value:  # les clés du niveau au-dessus ne sont pas candidates
                _fix_keys(item, system, exclude | set(data))
    return data


def chat_json(system, user, max_tokens=700, temperature=0.2):
    if not enabled():
        raise NoAI()
    cfg = CFG["ia"]
    body = {
        "model": cfg["modele"],
        "stream": False,
        "think": False,
        "format": "json",
        "keep_alive": cfg["garder_en_memoire"],
        "options": {
            "temperature": temperature,
            "num_predict": max_tokens,
            "num_ctx": cfg["contexte"],
        },
        "messages": [
            {"role": "system", "content": f"{PERSONA}\n\n{system}\n\n{i18n.per_lang(i18n.LLM_LANG)}\n"
                                          "IMPORTANT : les noms des clés du JSON restent EXACTEMENT ceux demandés "
                                          "(en français, sans les traduire). Seules les valeurs sont dans la langue demandée."},
            {"role": "user", "content": user},
        ],
    }
    with _lock:
        r = requests.post(_url("/api/chat"), json=body, timeout=240)
    r.raise_for_status()
    content = r.json()["message"]["content"]
    # Pas de contenu dans le journal : il peut contenir des données personnelles
    # (noms, adresses vus à l'écran). Seulement la taille, pour le dépannage.
    log.info("IA : réponse de %d caractères", len(content))
    log.debug("IA -> %s", content[:500])
    return _fix_keys(_parse_json(content), system)
