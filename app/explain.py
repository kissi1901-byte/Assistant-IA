"""« Expliquer l'écran » : lit la fenêtre ouverte et explique, avec des mots
simples, ce qui s'y trouve, un mot ou une phrase que la personne ne comprend pas.

La lecture de l'écran est gardée en mémoire : la personne peut poser plusieurs
questions de suite sur la même fenêtre, comme une petite conversation.
"""
import logging

from . import llm, scam, screen
from .fiches import norm_tokens

log = logging.getLogger("explain")

PROMPT = """On te donne le texte affiché dans une fenêtre de l'ordinateur de la personne,
et sa question. Explique-lui avec des mots très simples, comme à quelqu'un qui n'a jamais
utilisé d'ordinateur.
Réponds UNIQUEMENT en JSON :
{"reponse": "3 à 5 phrases courtes et simples",
 "termes": [{"terme": "mot difficile vu à l'écran", "definition": "une phrase simple, avec un exemple de la vie courante si possible"}]}
Règles :
- Sans question précise : dis ce qu'est cette fenêtre, à quoi elle sert, et ce que la personne peut y faire.
- Si la question porte sur un mot ou une phrase : explique-le d'abord, puis dis ce qu'il veut dire ici, dans cette fenêtre.
- "termes" : 0 à 3 mots techniques ou anglais présents à l'écran que la personne risque de ne pas comprendre. Liste vide si aucun.
- Appuie-toi sur le texte de l'écran. Si tu ne sais pas, dis-le simplement, n'invente pas.
- Ne dis jamais de cliquer sur un lien, d'appeler un numéro, ni de donner un code ou un mot de passe.
- Ne propose jamais de supprimer, déplacer, renommer ou modifier quoi que ce soit. Si la fenêtre
  concerne le système (dossiers de Windows, réglages avancés), dis à la personne de ne rien changer
  sans son informaticien.
- Les "termes" viennent du texte affiché, jamais du nom technique du logiciel (comme "explorer.exe")."""

MAX_TURNS = 4  # questions gardées en mémoire sur la même fenêtre


class Explainer:
    def __init__(self, tracker):
        self.tracker = tracker
        self.ctx = None  # {"hwnd", "titre", "app", "texte", "danger", "historique"}

    def read(self):
        hwnd = self.tracker.target()
        if not hwnd:
            self.ctx = None
            return None
        title, app = screen.window_title(hwnd), screen.process_name(hwnd)
        text = screen.read_text(hwnd, max_chars=3500) or ""
        score, _, trusted = scam.red_flags(f"{title}\n{text}")
        self.ctx = {"hwnd": hwnd, "titre": title, "app": app, "texte": text,
                    "danger": score >= 4 and not trusted, "historique": []}
        log.info("Écran lu : %s, %d caractères", app, len(text))  # pas le titre : données personnelles
        return self.ctx

    def ask(self, question, reread=False):
        if reread or self.ctx is None or self.ctx["hwnd"] != self.tracker.target():
            if not self.read():
                return None
        c = self.ctx
        q = (question or "").strip() or "Explique-moi ce que je vois dans cette fenêtre."
        history = "".join(f"\nQuestion précédente : {h['q']}\nTa réponse : {h['r']}"
                          for h in c["historique"][-MAX_TURNS:])
        # Le mot demandé est-il vraiment à l'écran ? Sinon l'IA invente un contexte.
        asked = norm_tokens(question or "")
        if asked and not (asked & norm_tokens(c["titre"] + " " + c["texte"])):
            history += ("\nATTENTION : les mots de la question N'APPARAISSENT PAS dans cette fenêtre. "
                        "Explique leur sens en général, et dis simplement que tu ne les vois pas à l'écran. "
                        "N'invente aucun lien avec cette fenêtre.")
        data = llm.chat_json(
            PROMPT,
            f"Logiciel : {c['app']}\nTitre de la fenêtre : {c['titre']}\n"
            f"Texte affiché :\n{c['texte'] or '(aucun texte lisible)'}\n"
            f"{history}\n\nQuestion de la personne : {q}",
            max_tokens=500, temperature=0.3,
        )
        reponse = (data.get("reponse") or "").strip()
        termes = [t for t in data.get("termes", []) if isinstance(t, dict)
                  and t.get("terme") and t.get("definition")
                  and ".exe" not in t["terme"].lower()
                  # le mot de la question est déjà expliqué dans la réponse : pas de doublon
                  and not (norm_tokens(t["terme"]) and norm_tokens(t["terme"]) <= asked)][:3]
        c["historique"].append({"q": q, "r": reponse})
        return {"reponse": reponse, "termes": termes, "fenetre": c["titre"],
                "danger": c["danger"], "vide": not c["texte"]}
