"""Mon Assistant : point d'entrée. Lancer avec :  pythonw -m app.main"""
import ctypes
import ctypes.wintypes

try:
    ctypes.windll.shcore.SetProcessDpiAwareness(2)
except Exception:
    pass

import logging
import os
import re
import shutil
import subprocess
import threading
import time
import urllib.parse

import uiautomation as auto
import webview

from app import config

config.setup_logging()

from app import defaults, files, i18n, llm, maj, mailcheck, scam, screen, tier, voice  # noqa: E402
from app.version import VERSION  # noqa: E402
from app.config import BASE, CFG  # noqa: E402
from app.explain import Explainer  # noqa: E402
from app.guide import Guide, _n  # noqa: E402
from app.i18n import t  # noqa: E402

log = logging.getLogger("main")
user32 = ctypes.windll.user32
CREATE_NO_WINDOW = 0x08000000


def _work_area():
    r = ctypes.wintypes.RECT()
    user32.SystemParametersInfoW(0x30, 0, ctypes.byref(r), 0)
    return r.left, r.top, r.right, r.bottom


def _client_number():
    return (CFG.get("client", {}).get("numero") or "").strip()


def _uia(fn):
    """Chaque appel de l'interface arrive dans un fil d'exécution à part :
    l'accessibilité Windows doit y être initialisée."""
    def wrapper(self, *a):
        try:
            with auto.UIAutomationInitializerInThread():
                return fn(self, *a)
        except Exception as e:
            log.exception("Erreur dans %s", fn.__name__)
            msg = t("e.ia") if "connect" in str(e).lower() else t("e.generic")
            self._say(msg)
            return {"erreur": msg}
    wrapper.__name__ = fn.__name__
    return wrapper


class Api:
    def __init__(self):
        self._tracker = screen.ForegroundTracker()
        self._tracker.start()
        self._guide = Guide(self._tracker)
        self._guide.on_target = self._avoid
        self._explainer = Explainer(self._tracker)
        self._speaker = voice.Speaker()
        self._speaker.start()
        self._listener = voice.Listener()
        self._ia_ready = False
        self._me = None
        self._window = None
        threading.Thread(target=self._boot, daemon=True).start()

    # ----------------------------------------------------------- démarrage ---
    def _boot(self):
        files.start_index()  # liste des fichiers de tous les disques, en arrière-plan
        maj.Updater(CFG).start()  # mise à jour automatique (version installée seulement)
        log.info("Mon Assistant %s", VERSION)
        log.info("Niveau : %s (IA %s, voix %s)", CFG["niveau_effectif"],
                 CFG["ia"]["modele"] if llm.enabled() else "aucune", CFG["voix"]["reconnaissance_modele"])
        if not llm.enabled():  # PC peu puissant : pas d'IA à lancer
            self._ia_ready = True
            self._preload_voice()
            return
        if not llm.is_up():
            exe = shutil.which("ollama") or os.path.expandvars(
                r"%LOCALAPPDATA%\Programs\Ollama\ollama.exe")
            if os.path.exists(exe):
                log.info("Démarrage d'Ollama")
                subprocess.Popen([exe, "serve"], creationflags=CREATE_NO_WINDOW)
                for _ in range(30):
                    if llm.is_up():
                        break
                    time.sleep(1)
        self._check_model()
        if not llm.enabled():
            self._ia_ready = True
            self._preload_voice()
            return
        self._ia_ready = llm.warmup()
        self._preload_voice()

    def _check_model(self):
        """Le modèle du niveau choisi est-il installé ? Sinon un autre modèle disponible,
        sinon le mode simple (sans IA) plutôt que des erreurs."""
        found = tier.installed_models(CFG["ia"]["url"])
        if found is None:
            log.warning("Ollama ne répond pas : mode simple")
            CFG["ia"]["actif"], CFG["niveau_effectif"] = False, "sans_ia"
            return
        wanted = CFG["ia"]["modele"]
        if wanted in found or f"{wanted}:latest" in found:
            return
        models = {**tier.DEFAULT_MODELS, **CFG["ia"].get("modeles", {})}
        for level in ("leger", "complet") if CFG["niveau_effectif"] == "leger" else ("complet", "leger"):
            if models[level] in found:
                log.warning("IA %s absente : %s utilisée à la place", wanted, models[level])
                CFG["ia"]["modele"], CFG["niveau_effectif"] = models[level], level
                return
        log.warning("Aucune IA installée (%s manquante) : mode simple", wanted)
        CFG["ia"]["actif"], CFG["niveau_effectif"] = False, "sans_ia"

    def _preload_voice(self):
        try:
            self._listener.preload()
        except Exception:
            log.exception("Reconnaissance vocale indisponible")

    def _say(self, text):
        if CFG["voix"]["lecture_automatique"] and text:
            self._speaker.say(text)

    def _hwnd(self):
        if self._me and user32.IsWindow(self._me):
            return self._me
        for title in set(i18n.T["ui.title"].values()):
            h = user32.FindWindowW(None, title)
            if h:
                self._me = h
                return h
        return None

    def _avoid(self, rect):
        """Si l'assistant cache le bouton montré, on le pousse de l'autre côté de l'écran."""
        me = self._hwnd()
        if not me:
            return
        r = ctypes.wintypes.RECT()
        user32.GetWindowRect(me, ctypes.byref(r))
        overlap = not (rect[2] < r.left or rect[0] > r.right or rect[3] < r.top or rect[1] > r.bottom)
        if not overlap:
            return
        wl, wt_, wr, wb = _work_area()
        w = r.right - r.left
        x = wl + 12 if r.left > (wl + wr) / 2 else wr - w - 12
        user32.SetWindowPos(me, 0, x, r.top, 0, 0, 0x1 | 0x4 | 0x10)

    def place_window(self):
        me = None
        for _ in range(50):
            me = self._hwnd()
            if me:
                break
            time.sleep(0.1)
        if not me:
            return
        # taille raisonnable selon l'écran (portable 15" compris) : collée à droite, centrée en hauteur,
        # pour laisser visible ce que la flèche montre
        try:
            scale = user32.GetDpiForWindow(me) / 96 or 1
        except Exception:
            scale = 1
        wl, wt_, wr, wb = _work_area()
        aw, ah = wr - wl, wb - wt_
        w = min(int(WIN_W * scale), int(aw * 0.40))
        h = min(int(WIN_H * scale), int(ah * 0.94))
        user32.SetWindowPos(me, 0, wr - w - 10, wt_ + (ah - h) // 2, w, h, 0x4 | 0x10)

    # ------------------------------------------------- appelé par la page ---
    def etat(self):
        return {"version": VERSION, "ia": self._ia_ready, "voix": self._listener.ready, "langue": i18n.LANG,
                "langues": i18n.NAMES, "sens": "rtl" if i18n.LANG in i18n.RTL else "ltr",
                "niveau": CFG["niveau_effectif"], "ia_active": llm.enabled(),
                "exemples": [f.titre for f in self._guide.fiches],
                "client": _client_number(), "textes": i18n.ui_texts()}

    def changer_langue(self, lang):
        i18n.set_lang(lang)
        self._speaker.stop()
        self._guide.stop()
        if self._window:
            self._window.set_title(t("ui.title"))
        return self.etat()

    @_uia
    def demander(self, question):
        question = (question or "").strip()
        if not question:
            return {"erreur": t("e.empty")}
        res = self._guide.start(question)
        self._say(" ".join(x for x in (res.get("intro"), res.get("texte")) if x))
        return res

    @_uia
    def suivant(self):
        res = self._guide.next()
        self._say(res.get("texte") or res.get("intro"))
        return res

    @_uia
    def pas_trouve(self):
        res = self._guide.retry()
        self._say(" ".join(x for x in (res.get("indice"), res.get("texte")) if x)
                  if not res.get("fini") else res.get("intro"))
        return res

    def arreter(self):
        self._speaker.stop()
        return self._guide.stop()

    def repeter(self, text):
        self._speaker.say(text)

    def se_taire(self):
        self._speaker.stop()

    def ecouter(self):
        self._speaker.stop()
        try:
            return {"texte": self._listener.listen()}
        except Exception:
            log.exception("Micro")
            return {"erreur": t("e.mic")}

    def arreter_ecoute(self):
        self._listener.stop()

    @_uia
    def quest_ce_message(self):
        hwnd = self._tracker.target()
        if not hwnd:
            msg = t("e.no_window")
            self._say(msg)
            return {"erreur": msg}
        title, app = screen.window_title(hwnd), screen.process_name(hwnd)
        text = screen.read_text(hwnd) or title
        res = scam.analyse(title, app, text)
        res["fenetre"] = title
        self._say(f"{res['titre']}. {res['explication']} {res['conseil']}")
        return res

    # ------------------------------------------- ce mail est-il fiable ? ---
    @_uia
    def verifier_mail(self):
        hwnd = self._tracker.target()
        info = mailcheck.collect(hwnd) if hwnd else None
        if not info or info["kind"] == "autre":
            msg = t("mc.not_mail")
            self._say(msg)
            return {"erreur": msg}
        res = mailcheck.analyse(info)
        res["fenetre"] = info["title"]
        self._say(f"{res['titre']}. {res['explication']} {res['conseil']}")
        return res

    # ------------------------------------------------ expliquer l'écran ---
    @_uia
    def expliquer(self, question="", relire=False):
        if not llm.enabled():
            return {"erreur": t("e.no_ai")}
        res = self._explainer.ask(question, reread=bool(relire))
        if res is None:
            msg = t("e.no_window")
            self._say(msg)
            return {"erreur": msg}
        spoken = res["reponse"]
        if res["danger"]:
            spoken = f"{t('ui.explain_warn')} {spoken}"
        self._say(spoken)
        return res

    # ------------------------------------------------- retrouver un fichier ---
    def chercher_fichier(self, question):
        q = (question or "").strip()
        if not q:
            return {"erreur": t("e.empty")}
        try:
            crit = files.parse_request(q)
        except Exception:
            # IA indisponible : on cherche quand même, avec les mots de la phrase
            log.exception("Analyse de la demande de fichier : repli sans IA")
            crit = files.simple_parse(q)
        if not crit["mots"] and not crit["types"]:
            crit["mots"] = [w for w in re.findall(r"\w+", q) if len(w) > 2][:3]
        results = files.search(crit["mots"], crit["types"], crit["depuis"], crit["jusqua"])
        for r in results:
            if r["dossier"] == "—":
                r["dossier"] = t("ui.f_folder_home")
            if r["kind"] == "dossier":
                try:
                    r["contenu"] = len(os.listdir(r["chemin"]))
                except OSError:
                    r["contenu"] = 0
        # l'assistant n'agira que sur les fichiers qu'il vient de montrer
        self._shown_files = {r["chemin"] for r in results}
        if results:
            self._say(t("ui.files_found", n=str(len(results))) + " " + results[0]["nom"])
        else:
            self._say(t("ui.files_none"))
        # tout premier démarrage : l'analyse des disques n'est pas finie, on prévient
        indexing = files.INDEX is not None and not files.INDEX.ready
        return {"resultats": results, "criteres": crit, "analyse_en_cours": indexing}

    def fichier_action(self, path, action, new_name=""):
        """Action demandée par un clic de la personne, sur un fichier affiché."""
        allowed = getattr(self, "_shown_files", set()) | getattr(self, "_trashed", set())
        if path not in allowed:
            log.warning("Action %s refusée : fichier non affiché (%s)", action, path)
            return {"erreur": t("ui.f_error")}
        name = os.path.basename(path)
        try:
            if action == "ouvrir":
                files.open_file(path)
                msg = t("ui.f_opened", nom=name)
            elif action == "montrer":
                files.reveal(path)
                msg = t("ui.f_shown", nom=name)
            elif action == "imprimer":
                files.print_file(path)
                msg = t("ui.f_printing", nom=name)
            elif action == "renommer":
                new = files.rename(path, new_name)
                self._shown_files.discard(path)
                self._shown_files.add(new)
                msg = t("ui.f_renamed", nom=os.path.basename(new))
                self._say(msg)
                return {"ok": True, "message": msg, "fichier": files.describe(new)}
            elif action == "envoyer":
                if os.path.isdir(path):
                    return {"erreur": t("ui.f_error")}
                size = os.path.getsize(path)
                if size > defaults.MAX_ATTACHMENT:
                    return {"erreur": t("ui.f_too_big", taille=f"{size / 1048576:.0f}")}
                with auto.UIAutomationInitializerInThread():
                    return self._start_mail(attachment=path)  # guidage pas à pas
            elif action == "supprimer":
                files.to_recycle_bin(path)
                self._trashed = getattr(self, "_trashed", set()) | {path}
                msg = t("ui.f_deleted", nom=name)
            elif action == "annuler":
                files.restore_from_recycle_bin(path)
                self._trashed.discard(path)
                msg = t("ui.f_restored", nom=name)
            else:
                return {"erreur": t("ui.f_error")}
        except files.NoRecycleBin:
            return {"erreur": t("ui.f_usb_no_delete")}
        except ValueError:
            return {"erreur": t("ui.f_bad_name")}
        except FileExistsError:
            return {"erreur": t("ui.f_exists")}
        except PermissionError:
            log.exception("Action %s refusée sur %s", action, path)
            return {"erreur": t("ui.f_protected") if files.is_protected(path) else t("ui.f_error")}
        except Exception:
            log.exception("Action %s impossible sur %s", action, path)
            return {"erreur": t("ui.f_error")}
        log.info("Fichier : %s -> %s", action, path)
        self._say(msg)
        return {"ok": True, "message": msg}

    # ------------------------------------------------ recherche Internet ---
    def chercher(self, query):
        """Ouvre la recherche dans le navigateur par défaut (Chrome, Edge ou Firefox)."""
        q = (query or "").strip()
        # dictée : « cherche la météo à Namur » -> « la météo à Namur »
        q = re.sub(r"^(je (veux|voudrais) )?(re)?cherche[rz]?( sur internet)?\s*:?\s*|^zoek( op)?\s*:?\s*",
                   "", q, flags=re.I).strip(" .?!")
        if not q:
            msg = t("search.empty")
            self._say(msg)
            return {"erreur": msg}
        url = CFG["recherche"].format(q=urllib.parse.quote_plus(q), langue=i18n.LANG)
        log.info("Recherche : %r", q)
        os.startfile(url)
        nav = defaults.describe()["navigateur_nom"]
        msg = t("search.opened", q=q, nav=nav)
        self._say(f"{msg} {t('search.tip')}")
        return {"fini": True, "intro": msg, "astuce": t("search.tip")}

    # --------------------------------------------------------- e-mail ---
    def _wait_process(self, names, timeout=25):
        deadline = time.time() + timeout
        while time.time() < deadline:
            fg = user32.GetForegroundWindow()
            if fg and screen.process_name(fg).lower() in names and screen.window_title(fg):
                return fg
            time.sleep(0.5)
        return None

    @_uia
    def ecrire_email(self):
        """Ouvre un nouveau message dans la messagerie par défaut, puis guide."""
        return self._start_mail()

    def _start_mail(self, attachment=None):
        """Nouveau message (avec ou sans pièce jointe) dans la messagerie par défaut, puis guidage.

        Pièce jointe : Outlook de la suite Office et Thunderbird la reçoivent directement ;
        le nouvel Outlook ne le permet pas, alors le fichier est copié et la personne est
        guidée pour le coller dans le message (Ctrl+V)."""
        d = defaults.describe()
        log.info("Nouvel e-mail avec %s%s", d["messagerie"], " + pièce jointe" if attachment else "")
        mode = None
        if attachment:
            mode = defaults.open_mail_with_attachment(attachment)
            compose_open = mode == "joint" or d["messagerie"] not in i18n.MAIL_NEW
        else:
            compose_open = defaults.open_mail_compose()
        hwnd = self._wait_process({"olk.exe", "outlook.exe", "thunderbird.exe", "hxoutlook.exe"})
        if not hwnd:
            msg = t("mail.slow")
            self._say(msg)
            return {"fini": True, "intro": msg}
        time.sleep(3)  # le temps que la fenêtre s'affiche entièrement
        self._tracker.last = user32.GetForegroundWindow() or hwnd
        steps = list(i18n.per_lang(i18n.MAIL_STEPS.get(d["messagerie"], i18n.MAIL_STEPS["autre"])))
        name = os.path.basename(attachment) if attachment else ""
        if mode == "coller":
            steps[2] = t("mail.paste_step", nom=name)  # « cliquez dans le message, puis Ctrl+V »
        if not compose_open and d["messagerie"] in i18n.MAIL_NEW:
            steps.insert(0, i18n.per_lang(i18n.MAIL_NEW[d["messagerie"]]))
        intro = (t("mail.attach_intro", nom=name) if mode == "joint"
                 else t("mail.paste_intro", nom=name) if mode == "coller"
                 else t("mail.intro", app=d["messagerie_nom"]))
        res = self._guide.start_steps(steps, intro)
        self._say(f"{res['intro']} {res.get('texte', '')}")
        return res

    # ------------------------------------------------------- helpdesk ---
    def _wait_browser(self, title_part, link_name, timeout=25):
        """Attend que le navigateur affiche la page du helpdesk, et que le lien
        de téléchargement soit visible (la page peut mettre un moment à charger)."""
        deadline = time.time() + timeout
        hwnd = None
        while time.time() < deadline:
            fg = user32.GetForegroundWindow()
            if (fg and title_part.lower() in screen.window_title(fg).lower()
                    and "teamviewer" not in screen.process_name(fg).lower()):
                hwnd = fg
                names = [_n(e["nom"]) for e in screen.scan_elements(fg, budget=1.5)]
                if any(n.startswith(_n(link_name)) for n in names):
                    return hwnd
            time.sleep(0.5)
        return hwnd

    @_uia
    def appeler_technicien(self):
        tc = CFG["technicien"]
        lang = i18n.LANG
        tel, nom = tc.get("telephone", ""), tc.get("nom", "")
        url = tc.get("site", {}).get(lang) or tc.get("site", {}).get("fr")
        # numéro de client : affiché seulement (la personne le lit au téléphone)
        base = {"telephone": tel, "label_tel": t("ui.call_number"),
                "client": _client_number(), "label_client": t("ui.client_number")}
        if not url:
            msg = t("tech.call", nom=nom, tel=tel)
            self._say(msg)
            return {"fini": True, "intro": msg, **base}

        lien = tc.get("lien_windows", {}).get(lang) or tc.get("lien_windows", {}).get("fr", "")
        log.info("Ouverture du site du helpdesk : %s", url)
        os.startfile(url)  # navigateur par défaut du client
        hwnd = self._wait_browser(tc.get("titre_page") or "TeamViewer", lien)
        if not hwnd:
            msg = t("tech.no_browser", nom=nom, tel=tel)
            self._say(msg)
            return {"fini": True, "intro": msg, **base}

        self._tracker.last = hwnd
        steps = [
            "?! " + t("tech.s_cookies"),
            "! " + t("tech.s_download", lien=lien),
            "! " + t("tech.s_open", fichier=tc.get("fichier_telecharge") or "TeamViewerQS"),
            "! " + t("tech.s_id", tel=tel),
        ]
        res = self._guide.start_steps(steps, t("tech.intro"))
        res.update(base)
        self._say(f"{res['intro']} {res.get('texte', '')}")
        return res


WIN_W, WIN_H = 400, 640  # en pixels « logiques » (avant l'agrandissement de Windows)


def main():
    if maj.apply_at_startup(CFG):
        return  # une mise à jour attendait : l'installateur la pose puis relance l'assistant
    api = Api()
    window = webview.create_window(
        t("ui.title"), url=os.path.join(os.path.dirname(os.path.abspath(__file__)), "ui", "index.html"), js_api=api,
        width=WIN_W, height=WIN_H, min_size=(340, 480), on_top=True, background_color="#FFF9F0",
    )
    api._window = window
    window.events.closed += lambda: api._guide.hide_arrow()
    webview.start(api.place_window, private_mode=True)


if __name__ == "__main__":
    main()
