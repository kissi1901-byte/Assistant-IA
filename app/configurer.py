"""Configuration à l'installation (pour l'informaticien).

Fenêtre :          Configurer.bat
Sans fenêtre :     Configurer.bat --numero 12345 --nom "Dupont SPRL" --langue nl
                                  --voix-fr "Julie" --voix-nl "Bart" --vitesse lente
                   (pratique pour déployer sur plusieurs PC)

Écrit le numéro de client, le nom, la langue et la voix dans config.json, sans
toucher au reste des réglages.
"""
import argparse
import json
import os
import subprocess
import sys
import threading

from app import i18n, tier

from app.config import BASE  # dossier du programme (celui de Mon Assistant.exe une fois installé)

CONFIG = os.path.join(BASE, "config.json")
_win = i18n.windows_lang()
LANGUES = {"auto": f"Automatique (langue de Windows : {i18n.NAMES.get(_win, _win + ' → Français')})",
           **i18n.NAMES}
VITESSES = {"lente": "Lente", "normale": "Normale", "rapide": "Rapide"}
RATE_OF = {"lente": -3, "normale": -1, "rapide": 1}
AUTO = "Automatique"


def sample(lang):
    """Phrase d'essai pour « Écouter » : l'accueil de l'assistant dans cette langue."""
    return i18n.T["ui.welcome"].get(lang, i18n.T["ui.welcome"]["fr"])


def read():
    try:
        with open(CONFIG, encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return {}


def speed_name(rate):
    return min(RATE_OF, key=lambda k: abs(RATE_OF[k] - int(rate)))


def level_names():
    """Choix proposés pour le niveau, avec le niveau conseillé pour ce PC."""
    ram = tier.ram_gb()
    reco = tier.recommended(read().get("ia", {}).get("url", "http://localhost:11434"), ram)
    return {
        "auto": f"Automatique (conseillé ici : {NIVEAU_LABEL[reco]} — {ram:.0f} Go de mémoire)",
        "complet": f"{NIVEAU_LABEL['complet']} — IA {tier.DEFAULT_MODELS['complet']}, PC de 16 Go",
        "leger": f"{NIVEAU_LABEL['leger']} — IA {tier.DEFAULT_MODELS['leger']}, PC de 8 Go",
        "sans_ia": f"{NIVEAU_LABEL['sans_ia']} — fiches, flèche, anti-arnaque, fichiers",
    }


NIVEAU_LABEL = {"complet": "Complet", "leger": "Léger", "sans_ia": "Sans IA"}


def model_for(level):
    """Modèle d'IA nécessaire pour un niveau ("auto" = niveau conseillé), ou "" sans IA."""
    cfg = read()
    url = cfg.get("ia", {}).get("url", "http://localhost:11434")
    lvl = tier.recommended(url) if level == "auto" else level
    models = {**tier.DEFAULT_MODELS, **cfg.get("ia", {}).get("modeles", {})}
    return models.get(lvl, "")


def model_status(level):
    """Texte d'état du modèle : installé, absent (avec la commande), ou Ollama absent."""
    model = model_for(level)
    if not model:
        return "ok", "Aucune IA à installer pour ce niveau."
    found = tier.installed_models(read().get("ia", {}).get("url", "http://localhost:11434"))
    if found is None:
        return "ollama", "⚠ Ollama n'est pas installé (https://ollama.com), nécessaire pour l'IA."
    if model in found or f"{model}:latest" in found:
        return "ok", f"✔ IA {model} installée."
    size = tier.MODEL_SIZE_GB.get(model)
    return "absent", f"⚠ IA {model} pas encore installée" + (f" ({size:.1f} Go à télécharger)." if size else ".")


def save(numero=None, nom=None, langue=None, voix_fr=None, voix_nl=None, vitesse=None, voix=None,
         niveau=None):
    """N'écrit que ce qui est donné ; le reste de config.json est conservé.
    voix = {"pt": "Helia", ...} pour les autres langues."""
    cfg = read()
    if niveau in ("auto", *tier.LEVELS):
        cfg["niveau"] = niveau
    client = cfg.setdefault("client", {"numero": "", "nom": ""})
    if numero is not None:
        client["numero"] = numero.strip()
    if nom is not None:
        client["nom"] = nom.strip()
    if langue in LANGUES:
        cfg["langue"] = langue
    v = cfg.setdefault("voix", {})
    if voix_fr is not None:
        v["voix_fr"] = "" if voix_fr == AUTO else voix_fr
    if voix_nl is not None:
        v["voix_nl"] = "" if voix_nl == AUTO else voix_nl
    for lang, name in (voix or {}).items():
        v[f"voix_{lang}"] = "" if name == AUTO else name
    if vitesse in RATE_OF:
        v["vitesse_lecture"] = RATE_OF[vitesse]
    tmp = CONFIG + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)
    os.replace(tmp, CONFIG)


def restart_assistant():
    """Version installée : relance l'assistant s'il tournait, pour qu'il prenne les réglages.
    (Version de développement : Configurer.bat s'en charge.)"""
    if not getattr(sys, "frozen", False):
        return
    import psutil
    me = os.path.normcase(os.path.abspath(sys.executable))
    running = False
    for p in psutil.process_iter(["pid", "exe", "cmdline"]):
        try:
            if p.pid != os.getpid() and os.path.normcase(p.info["exe"] or "") == me \
                    and not set(p.info["cmdline"] or []) & {"--configurer", "--fleche"}:
                p.kill()
                running = True
        except (psutil.Error, TypeError):
            continue
    if running:
        subprocess.Popen([sys.executable], close_fds=True)


def gui():
    import ctypes
    import tkinter as tk
    from tkinter import messagebox, ttk

    from app import voice

    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        pass
    cfg = read()
    client = cfg.get("client", {})
    vcfg = cfg.get("voix", {})
    try:
        voices = voice.list_voices()
    except Exception:
        voices = {}

    root = tk.Tk()
    root.title("Mon Assistant — configuration")
    root.resizable(False, False)
    font, big = ("Segoe UI", 12), ("Segoe UI", 16, "bold")
    sub = ("Segoe UI", 13, "bold")
    frm = tk.Frame(root, padx=24, pady=20)
    frm.pack()
    row = 0

    def label(text, f=font, **kw):
        nonlocal row
        tk.Label(frm, text=text, font=f).grid(row=row, column=0, sticky="w", pady=6, **kw)

    tk.Label(frm, text="Configuration du client", font=big).grid(row=row, column=0, columnspan=3,
                                                                  sticky="w", pady=(0, 10))
    row += 1
    label("Numéro de client :")
    numero = tk.Entry(frm, font=("Segoe UI", 14), width=24)
    numero.insert(0, client.get("numero", ""))
    numero.grid(row=row, column=1, columnspan=2, sticky="w", pady=6)
    row += 1
    label("Nom (facultatif) :")
    nom = tk.Entry(frm, font=("Segoe UI", 14), width=24)
    nom.insert(0, client.get("nom", ""))
    nom.grid(row=row, column=1, columnspan=2, sticky="w", pady=6)
    row += 1
    label("Langue :")
    langue = ttk.Combobox(frm, values=list(LANGUES.values()), state="readonly", font=font, width=32)
    langue.set(LANGUES.get(cfg.get("langue", "auto"), LANGUES["auto"]))
    langue.grid(row=row, column=1, columnspan=2, sticky="w", pady=6)
    row += 1

    # -------------------------------------------------------------- niveau ---
    tk.Label(frm, text="Puissance de l'assistant", font=sub).grid(row=row, column=0, columnspan=3,
                                                                 sticky="w", pady=(16, 2))
    row += 1
    levels = level_names()
    label("Niveau :")
    niveau = ttk.Combobox(frm, values=list(levels.values()), state="readonly", font=font, width=52)
    niveau.set(levels.get(cfg.get("niveau", "auto"), levels["auto"]))
    niveau.grid(row=row, column=1, columnspan=2, sticky="w", pady=6)
    row += 1
    status = tk.Label(frm, font=("Segoe UI", 11), justify="left")
    status.grid(row=row, column=0, columnspan=2, sticky="w")
    dl = tk.Button(frm, text="⬇ Télécharger l'IA", font=font)
    dl.grid(row=row, column=2, padx=(8, 0))
    row += 1

    def level_code():
        return next(k for k, v in levels.items() if v == niveau.get())

    def refresh_status(event=None):
        state, text = model_status(level_code())
        status.configure(text=text, fg={"ok": "#1E8A3C"}.get(state, "#C26A00"))
        if state in ("absent", "ollama"):
            dl.configure(text="⬇ Installer Ollama et l'IA" if state == "ollama" else "⬇ Télécharger l'IA",
                         state="normal")
            dl.grid()
        else:
            dl.grid_remove()

    def download():
        """Installe Ollama si besoin, puis télécharge l'IA ; progression affichée ici."""
        from app import setup_ai

        model = model_for(level_code())
        dl.configure(state="disabled")

        def show(p, msg):
            pct = "" if p is None else f" ({p * 100:.0f} %)"
            root.after(0, lambda: status.configure(text=msg + pct, fg="#1F5FBF"))

        def work():
            ok = setup_ai.install_ollama(show) and setup_ai.pull_model(model, show)
            root.after(0, refresh_status if ok else lambda: dl.configure(state="normal"))

        threading.Thread(target=work, daemon=True).start()

    dl.configure(command=download)
    niveau.bind("<<ComboboxSelected>>", refresh_status)
    refresh_status()

    # ---------------------------------------------------------------- voix ---
    tk.Label(frm, text="Voix de l'assistant", font=sub).grid(row=row, column=0, columnspan=3,
                                                            sticky="w", pady=(16, 2))
    row += 1
    combos = {}
    for lang, lang_name in i18n.NAMES.items():
        label(f"Voix ({lang_name}) :")
        names = voices.get(lang, [])
        if names:
            cb = ttk.Combobox(frm, values=[AUTO] + names, state="readonly", font=font, width=24)
            current = vcfg.get(f"voix_{lang}", "")
            cb.set(next((n for n in names if current and current.lower() in n.lower()), AUTO))
            cb.grid(row=row, column=1, sticky="w", pady=6)
            combos[lang] = cb
            tk.Button(frm, text="▶ Écouter", font=font,
                      command=lambda l=lang: listen(l)).grid(row=row, column=2, padx=(8, 0))
        else:
            tk.Label(frm, text="Aucune voix installée", font=font, fg="#C26A00").grid(
                row=row, column=1, columnspan=2, sticky="w")
        row += 1
    if any(not voices.get(lang) for lang in i18n.NAMES):
        tk.Label(frm, font=("Segoe UI", 10), fg="#5A5A5A", justify="left",
                 text="Pour ajouter une voix : Paramètres > Heure et langue > Voix > Ajouter des voix,\n"
                      "puis relancez cette fenêtre. Sans voix, l'assistant affiche le texte sans le lire.").grid(
            row=row, column=0, columnspan=3, sticky="w")
        row += 1
    label("Vitesse de lecture :")
    vitesse = ttk.Combobox(frm, values=list(VITESSES.values()), state="readonly", font=font, width=24)
    vitesse.set(VITESSES[speed_name(vcfg.get("vitesse_lecture", -1))])
    vitesse.grid(row=row, column=1, sticky="w", pady=6)
    row += 1

    def speed_code():
        return next(k for k, v in VITESSES.items() if v == vitesse.get())

    def listen(lang):
        name = combos[lang].get()
        threading.Thread(target=voice.preview, daemon=True,
                         args=("" if name == AUTO else name, lang, speed_code(), sample(lang))).start()

    def ok(event=None):
        if not numero.get().strip():
            messagebox.showwarning("Numéro manquant", "Indiquez le numéro de client.", parent=root)
            return
        code = next(k for k, v in LANGUES.items() if v == langue.get())
        save(numero.get(), nom.get(), code, vitesse=speed_code(),
             voix={lang: cb.get() for lang, cb in combos.items()}, niveau=level_code())
        state, text = model_status(level_code())
        extra = "" if state == "ok" else f"\n\n{text}\nSans elle, l'assistant fonctionnera en mode simple."
        messagebox.showinfo("Enregistré", f"Numéro de client « {numero.get().strip()} », niveau et voix "
                                          f"enregistrés.{extra}", parent=root)
        restart_assistant()
        root.destroy()

    tk.Button(frm, text="Enregistrer", font=big, bg="#1F5FBF", fg="white", padx=20, pady=6,
              command=ok).grid(row=row, column=0, columnspan=3, pady=(18, 0))
    root.bind("<Return>", ok)
    numero.focus_set()
    root.mainloop()


def main():
    p = argparse.ArgumentParser(description="Configuration de Mon Assistant")
    p.add_argument("--numero", help="numéro de client")
    p.add_argument("--nom", default=None, help="nom du client (facultatif)")
    p.add_argument("--langue", choices=list(LANGUES), default=None)
    p.add_argument("--voix-fr", default=None, help="nom (ou partie du nom) de la voix française, ex. Julie")
    p.add_argument("--voix-nl", default=None, help="nom (ou partie du nom) de la voix néerlandaise, ex. Bart")
    p.add_argument("--voix", action="append", default=None, metavar="LANGUE=NOM",
                   help="voix d'une autre langue, ex. --voix pt=Helia --voix ru=Irina")
    p.add_argument("--vitesse", choices=list(VITESSES), default=None)
    p.add_argument("--lister-voix", action="store_true", help="affiche les voix installées")
    p.add_argument("--niveau", choices=["auto", *tier.LEVELS], default=None,
                   help="puissance : auto (selon la mémoire du PC), complet, leger ou sans_ia")
    p.add_argument("--diagnostic", action="store_true", help="affiche la mémoire, le niveau conseillé et l'état de l'IA")
    a = p.parse_args()
    if a.diagnostic:
        lvl = read().get("niveau", "auto")
        print(f"Mémoire : {tier.ram_gb():.1f} Go | niveau conseillé : {tier.recommended()} | "
              f"niveau choisi : {lvl} | {model_status(lvl)[1]}")
        return
    if a.lister_voix:
        from app import voice
        for lang, names in voice.list_voices().items():
            print(f"{lang}: {', '.join(names) or '(aucune)'}")
        return
    if all(v is None for v in (a.numero, a.nom, a.langue, a.voix_fr, a.voix_nl, a.vitesse, a.voix, a.niveau)):
        gui()
        return
    other = dict(x.split("=", 1) for x in (a.voix or []) if "=" in x)
    save(a.numero, a.nom, a.langue, a.voix_fr, a.voix_nl, a.vitesse, other, niveau=a.niveau)
    restart_assistant()
    print(f"Configuration enregistrée dans {CONFIG}")
    if a.niveau:
        state, text = model_status(a.niveau)
        print(text + (f"  ->  ollama pull {model_for(a.niveau)}" if state == "absent" else ""))


if __name__ == "__main__":
    sys.exit(main())
