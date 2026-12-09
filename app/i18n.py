"""Langues de l'assistant.

Le français et le néerlandais sont écrits ici. Les autres langues (portugais,
russe, arabe...) sont des fichiers app/langues/xx.json : pour en ajouter une,
copiez un fichier existant, traduisez-le et nommez-le avec le code de la langue
(en.json, es.json...). Rien d'autre à changer.

La langue vient de config.json : "auto" = langue de Windows (par défaut), ou un
code ("fr", "nl", "pt"...). Une langue sans traduction retombe sur le français.
"""
import ctypes
import glob
import json
import locale
import logging
import os

from .config import CFG

log = logging.getLogger("i18n")
LANG_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "langues")

NAMES = {"fr": "Français", "nl": "Nederlands"}  # complété par les fichiers .json
RTL = set()  # langues écrites de droite à gauche (arabe...)


def lang_of_lcid(lcid):
    """Code Windows (0x0813...) -> code de langue ("nl")."""
    name = locale.windows_locale.get(lcid & 0xFFFF, "")
    if not name:  # langue seule (ex. 0x13) : on cherche une variante connue
        name = next((v for k, v in locale.windows_locale.items() if k & 0x3FF == lcid & 0x3FF), "")
    return name.split("_")[0].lower()


def windows_lang():
    try:
        return lang_of_lcid(ctypes.windll.kernel32.GetUserDefaultUILanguage())
    except Exception:
        return "fr"


def detect():
    pref = (CFG.get("langue") or "auto").lower()
    if pref in NAMES:
        return pref
    lang = windows_lang()
    return lang if lang in NAMES else "fr"


def set_lang(lang):
    global LANG
    if lang in NAMES:
        LANG = lang


def t(key, **kw):
    entry = T[key]
    return entry.get(LANG, entry["fr"]).format(**kw)


def per_lang(table):
    """Valeur d'un petit tableau {langue: texte} dans la langue courante."""
    return table.get(LANG, table["fr"])


T = {
    # ------------------------------------------------------------- interface ---
    "ui.title": {"fr": "Mon Assistant", "nl": "Mijn Assistent"},
    "ui.preparing": {"fr": "Je me prépare…", "nl": "Even geduld…"},
    "ui.ready": {"fr": "Prêt", "nl": "Klaar"},
    "ui.ready_novoice": {"fr": "Prêt (voix en préparation)", "nl": "Klaar (stem wordt geladen)"},
    "ui.ready_simple": {"fr": "Prêt (mode simple)", "nl": "Klaar (eenvoudige modus)"},
    "ui.mic": {"fr": "🎤 Appuyez et parlez", "nl": "🎤 Druk en spreek"},
    "ui.mic_on": {"fr": "🔴 Je vous écoute… (appuyez pour finir)", "nl": "🔴 Ik luister… (druk om te stoppen)"},
    "ui.placeholder": {"fr": "Ou écrivez ici…", "nl": "Of typ hier…"},
    "ui.send": {"fr": "Demander", "nl": "Vragen"},
    "ui.thinking": {"fr": "Je réfléchis…", "nl": "Even nadenken…"},
    "ui.looking": {"fr": "Je regarde l'écran…", "nl": "Ik kijk naar het scherm…"},
    "ui.searching": {"fr": "Je cherche mieux…", "nl": "Ik zoek beter…"},
    "ui.reading": {"fr": "Je lis le message…", "nl": "Ik lees het bericht…"},
    "ui.listening": {"fr": "Je vous écoute…", "nl": "Ik luister…"},
    "ui.opening": {"fr": "J'ouvre le site de prise en main à distance…",
                   "nl": "Ik open de website voor hulp op afstand…"},
    "ui.what": {"fr": "❓ C'est quoi ce message ?", "nl": "❓ Wat is dit bericht?"},
    "ui.tech": {"fr": "📞 Appeler mon informaticien", "nl": "📞 Mijn informaticus bellen"},
    "ui.welcome": {"fr": "Bonjour ! Dites-moi ce que vous voulez faire sur l'ordinateur, je vous montre où cliquer, étape par étape.",
                   "nl": "Hallo! Zeg me wat u op de computer wilt doen, dan toon ik u stap voor stap waar u moet klikken."},
    "ui.welcome_tip": {"fr": "Un message bizarre à l'écran ? Cliquez dessus, puis sur « C'est quoi ce message ? ».",
                       "nl": "Een vreemd bericht op het scherm? Klik erop en daarna op « Wat is dit bericht? »."},
    "ui.step_of": {"fr": "Étape {n} sur {total}", "nl": "Stap {n} van {total}"},
    "ui.arrow_tip": {"fr": "👉 La flèche rouge vous montre où cliquer. ", "nl": "👉 De rode pijl toont waar u moet klikken. "},
    "ui.done": {"fr": "✅ C'est fait", "nl": "✅ Gedaan"},
    "ui.lost": {"fr": "🤔 Je ne trouve pas", "nl": "🤔 Ik vind het niet"},
    "ui.repeat": {"fr": "🔊 Répéter", "nl": "🔊 Herhalen"},
    "ui.stop": {"fr": "✖ Arrêter", "nl": "✖ Stoppen"},
    "ui.another": {"fr": "Poser une autre question", "nl": "Een andere vraag stellen"},
    "ui.problem": {"fr": "😕 Un souci", "nl": "😕 Een probleem"},
    "ui.oops": {"fr": "Oups, quelque chose n'a pas marché. Réessayez.", "nl": "Oeps, er ging iets mis. Probeer opnieuw."},
    "ui.nothing_heard": {"fr": "Je n'ai rien entendu. Appuyez sur le bouton, puis parlez.",
                         "nl": "Ik heb niets gehoord. Druk op de knop en spreek dan."},
    "ui.signs": {"fr": "Signes repérés", "nl": "Opgemerkte signalen"},
    "ui.window_seen": {"fr": "Fenêtre regardée", "nl": "Bekeken venster"},
    "ui.call_number": {"fr": "Numéro du helpdesk", "nl": "Nummer van de helpdesk"},
    "ui.client_number": {"fr": "Votre n° de client", "nl": "Uw klantnummer"},
    "ui.search": {"fr": "🔎 Chercher sur Internet", "nl": "🔎 Zoeken op internet"},
    # trait d'union insécable : « e-mail » ne doit pas être coupé en fin de ligne
    "ui.mail": {"fr": "✉️ Écrire un e‑mail", "nl": "✉️ E‑mail schrijven"},
    "ui.search_q": {"fr": "Que voulez-vous chercher ?", "nl": "Wat wilt u zoeken?"},
    "ui.search_ph": {"fr": "Par exemple : la météo à Namur", "nl": "Bijvoorbeeld: het weer in Gent"},
    "ui.search_go": {"fr": "🔎 Lancer la recherche", "nl": "🔎 Zoeken"},
    "ui.dictate": {"fr": "🎤 Dicter", "nl": "🎤 Inspreken"},
    "ui.cancel": {"fr": "Annuler", "nl": "Annuleren"},
    "ui.opening_search": {"fr": "J'ouvre votre navigateur…", "nl": "Ik open uw browser…"},
    "ui.opening_mail": {"fr": "J'ouvre votre messagerie…", "nl": "Ik open uw e-mailprogramma…"},
    "ui.home": {"fr": "Retour à l'accueil", "nl": "Terug naar het begin"},
    "ui.explain": {"fr": "📖 Expliquer ce que je vois à l'écran", "nl": "📖 Uitleggen wat ik op het scherm zie"},
    "ui.explain_q": {"fr": "Qu'est-ce que vous ne comprenez pas ?", "nl": "Wat begrijpt u niet?"},
    "ui.explain_ph": {"fr": "Un mot, une phrase… ou laissez vide pour tout expliquer",
                      "nl": "Een woord, een zin… of laat leeg voor uitleg van alles"},
    "ui.explain_go": {"fr": "📖 Expliquer", "nl": "📖 Uitleggen"},
    "ui.explain_more": {"fr": "❓ Autre question", "nl": "❓ Andere vraag"},
    "ui.explain_reread": {"fr": "🔄 Relire l'écran", "nl": "🔄 Scherm opnieuw lezen"},
    "ui.explain_tip": {"fr": "Je lis la dernière fenêtre sur laquelle vous avez cliqué.",
                       "nl": "Ik lees het laatste venster waarop u hebt geklikt."},
    "ui.reading_screen": {"fr": "Je lis l'écran…", "nl": "Ik lees het scherm…"},
    "ui.words": {"fr": "Les mots difficiles", "nl": "Moeilijke woorden"},
    "ui.explain_warn": {"fr": "Attention : cette fenêtre ressemble à une arnaque. Ne donnez rien et cliquez sur « C'est quoi ce message ? ».",
                        "nl": "Opgelet: dit venster lijkt op oplichting. Geef niets door en klik op « Wat is dit bericht? »."},
    "ui.explain_empty": {"fr": "Je ne peux pas lire le texte de cette fenêtre : je vous explique d'après son titre.",
                         "nl": "Ik kan de tekst van dit venster niet lezen: ik leg het uit aan de hand van de titel."},
    "ui.client_tip": {"fr": "Donnez ce numéro quand vous appelez.", "nl": "Geef dit nummer door als u belt."},
    # ------------------------------------------------- retrouver un fichier ---
    "ui.files": {"fr": "📁 Retrouver un fichier", "nl": "📁 Een bestand terugvinden"},
    "ui.files_q": {"fr": "Quel fichier cherchez-vous ?", "nl": "Welk bestand zoekt u?"},
    "ui.files_ph": {"fr": "Par exemple : ma facture EDF de mars", "nl": "Bijvoorbeeld: mijn factuur van Proximus"},
    "ui.files_go": {"fr": "🔎 Chercher", "nl": "🔎 Zoeken"},
    "ui.files_searching": {"fr": "Je cherche dans vos fichiers…", "nl": "Ik zoek in uw bestanden…"},
    "ui.files_none": {"fr": "Je n'ai rien trouvé. Essayez avec d'autres mots, ou un seul mot du nom du fichier.",
                      "nl": "Ik heb niets gevonden. Probeer met andere woorden, of één woord uit de bestandsnaam."},
    "ui.files_found": {"fr": "J'ai trouvé {n} résultat(s). Le plus probable est en premier :",
                       "nl": "Ik heb {n} resultaat/resultaten gevonden. Het meest waarschijnlijke staat bovenaan:"},
    "ui.f_open": {"fr": "📂 Ouvrir", "nl": "📂 Openen"},
    "ui.f_reveal": {"fr": "📍 Où est-il ?", "nl": "📍 Waar staat het?"},
    "ui.f_more": {"fr": "⋯ Plus", "nl": "⋯ Meer"},
    "ui.f_print": {"fr": "🖨️ Imprimer", "nl": "🖨️ Afdrukken"},
    "ui.f_rename": {"fr": "✏️ Renommer", "nl": "✏️ Naam wijzigen"},
    "ui.f_delete": {"fr": "🗑️ Supprimer", "nl": "🗑️ Verwijderen"},
    "ui.f_new_name": {"fr": "Nouveau nom :", "nl": "Nieuwe naam:"},
    "ui.f_confirm_delete": {"fr": "Mettre « {nom} » à la corbeille ?", "nl": "« {nom} » naar de prullenbak verplaatsen?"},
    "ui.f_folder_items": {"fr": "Ce dossier contient {n} élément(s), qui partiront aussi à la corbeille.",
                          "nl": "Deze map bevat {n} item(s), die ook naar de prullenbak gaan."},
    "ui.f_confirm_tip": {"fr": "Vous pourrez le récupérer dans la Corbeille, ou tout de suite avec le bouton « Annuler ».",
                         "nl": "U kunt het terughalen uit de Prullenbak, of meteen met de knop « Ongedaan maken »."},
    "ui.f_yes_delete": {"fr": "🗑️ Oui, supprimer", "nl": "🗑️ Ja, verwijderen"},
    "ui.f_no": {"fr": "Non, garder", "nl": "Nee, behouden"},
    "ui.f_deleted": {"fr": "« {nom} » est dans la corbeille.", "nl": "« {nom} » staat in de prullenbak."},
    "ui.f_undo": {"fr": "↩️ Annuler", "nl": "↩️ Ongedaan maken"},
    "ui.f_restored": {"fr": "« {nom} » est revenu à sa place.", "nl": "« {nom} » staat weer op zijn plaats."},
    "ui.f_renamed": {"fr": "Le fichier s'appelle maintenant « {nom} ».", "nl": "Het bestand heet nu « {nom} »."},
    "ui.f_opened": {"fr": "J'ouvre « {nom} ».", "nl": "Ik open « {nom} »."},
    "ui.f_printing": {"fr": "J'envoie « {nom} » à l'imprimante.", "nl": "Ik stuur « {nom} » naar de printer."},
    "ui.f_shown": {"fr": "Je vous montre où se trouve « {nom} ».", "nl": "Ik toon u waar « {nom} » staat."},
    "ui.f_protected": {"fr": "Ce dossier principal ne peut être ni renommé ni supprimé.",
                       "nl": "Deze hoofdmap kan niet hernoemd of verwijderd worden."},
    "ui.f_error": {"fr": "Je n'ai pas pu le faire. Le fichier est peut-être ouvert : fermez-le et réessayez.",
                   "nl": "Dat is niet gelukt. Het bestand is misschien open: sluit het en probeer opnieuw."},
    "ui.f_bad_name": {"fr": "Ce nom n'est pas possible : évitez les signes / \\ : * ? \" < > |",
                      "nl": "Deze naam kan niet: vermijd de tekens / \\ : * ? \" < > |"},
    "ui.f_exists": {"fr": "Un fichier porte déjà ce nom.", "nl": "Er bestaat al een bestand met deze naam."},
    "ui.f_folder_home": {"fr": "Dossier personnel", "nl": "Persoonlijke map"},
    "ui.f_modified": {"fr": "modifié le", "nl": "gewijzigd op"},
    "ui.f_back": {"fr": "← Retour aux résultats", "nl": "← Terug naar de resultaten"},
    "ui.f_new_search": {"fr": "🔎 Nouvelle recherche", "nl": "🔎 Nieuwe zoekopdracht"},
    "ui.files_indexing": {"fr": "Je découvre encore vos disques (premier démarrage) : certains fichiers peuvent manquer. Réessayez dans quelques minutes.",
                          "nl": "Ik verken uw schijven nog (eerste start): sommige bestanden kunnen ontbreken. Probeer over enkele minuten opnieuw."},
    "ui.f_email": {"fr": "✉️ Envoyer par e‑mail", "nl": "✉️ Per e‑mail versturen"},
    "ui.f_too_big": {"fr": "Ce fichier est trop lourd pour un e-mail ({taille} Mo). Appelez votre informaticien pour l'envoyer autrement.",
                     "nl": "Dit bestand is te groot voor een e-mail ({taille} MB). Bel uw informaticus om het anders te versturen."},
    "ui.f_usb_no_delete": {"fr": "Sur une clé USB, un fichier supprimé ne va pas dans la corbeille : il serait perdu. Je ne le supprime donc pas.",
                           "nl": "Op een USB-stick gaat een verwijderd bestand niet naar de prullenbak: het zou verloren zijn. Ik verwijder het dus niet."},

    # ---------------------------------------------------------------- guide ---
    "g.click_here": {"fr": "Cliquez ici", "nl": "Klik hier"},
    "g.type_here": {"fr": "Écrivez ici", "nl": "Typ hier"},
    "g.intro_fiche": {"fr": "D'accord, je vous guide : {titre}. Il y a {n} étapes.",
                      "nl": "Goed, ik help u: {titre}. Er zijn {n} stappen."},
    "g.not_understood": {"fr": "Je n'ai pas bien compris, pouvez-vous reformuler ?",
                         "nl": "Ik heb het niet goed begrepen, kunt u het anders zeggen?"},
    "g.no_fiche": {"fr": "Je n'ai pas encore de guide pour cette question. Choisissez un des guides ci-dessous, ou appelez votre informaticien.",
                   "nl": "Ik heb nog geen gids voor deze vraag. Kies een van de gidsen hieronder, of bel uw informaticus."},
    "g.ask_first": {"fr": "Posez-moi d'abord une question.", "nl": "Stel me eerst een vraag."},
    "g.done": {"fr": "Bravo, c'est terminé ! 👏", "nl": "Goed zo, het is klaar! 👏"},
    "g.stopped": {"fr": "D'accord, j'arrête.", "nl": "Goed, ik stop."},
    "g.top": {"fr": "en haut", "nl": "bovenaan"},
    "g.bottom": {"fr": "en bas", "nl": "onderaan"},
    "g.middle": {"fr": "au milieu", "nl": "in het midden"},
    "g.left": {"fr": "à gauche", "nl": "links"},
    "g.right": {"fr": "à droite", "nl": "rechts"},
    "g.of_screen": {"fr": "de l'écran", "nl": "van het scherm"},
    "type.Bouton": {"fr": "Bouton", "nl": "Knop"},
    "type.Menu": {"fr": "Menu", "nl": "Menu"},
    "type.Onglet": {"fr": "Onglet", "nl": "Tabblad"},
    "type.Lien": {"fr": "Lien", "nl": "Link"},
    "type.Élément": {"fr": "Élément", "nl": "Item"},
    "type.Zone de saisie": {"fr": "Zone de saisie", "nl": "Invoerveld"},
    "type.Liste déroulante": {"fr": "Liste déroulante", "nl": "Keuzelijst"},
    "type.Case à cocher": {"fr": "Case à cocher", "nl": "Selectievakje"},
    "type.Option": {"fr": "Option", "nl": "Optie"},

    # ----------------------------------------------------------- technicien ---
    "tech.intro": {"fr": "J'ouvre le site de votre helpdesk pour qu'il puisse prendre la main sur votre ordinateur. Je vous guide.",
                   "nl": "Ik open de website van uw helpdesk, zodat die uw computer op afstand kan overnemen. Ik help u."},
    "tech.no_browser": {"fr": "Le site met du temps à s'ouvrir. Appelez {nom} au {tel}.",
                        "nl": "De website opent traag. Bel {nom} op {tel}."},
    "tech.call": {"fr": "Appelez {nom} au {tel}.", "nl": "Bel {nom} op {tel}."},
    "tech.s_cookies": {"fr": "Si un bandeau sur les cookies apparaît, cliquez sur « Tout refuser ».",
                       "nl": "Als er een balk over cookies verschijnt, klik op « Alles weigeren »."},
    "tech.s_download": {"fr": "Cliquez sur « {lien} » pour télécharger le programme pour Windows.",
                        "nl": "Klik op « {lien} » om het programma voor Windows te downloaden."},
    "tech.s_open": {"fr": "Quand le téléchargement est fini, cliquez sur le fichier « {fichier} » en haut à droite pour l'ouvrir.",
                    "nl": "Als de download klaar is, klik op het bestand « {fichier} » rechtsboven om het te openen."},
    "tech.s_id": {"fr": "Une fenêtre TeamViewer s'ouvre. Appelez le helpdesk au {tel} et donnez-lui le numéro « Votre ID » qui s'affiche.",
                  "nl": "Er opent een TeamViewer-venster. Bel de helpdesk op {tel} en geef het nummer bij « Uw ID » door."},

    # ------------------------------------------------------ Internet / e-mail ---
    "search.opened": {"fr": "J'ai lancé la recherche « {q} » dans {nav}.",
                      "nl": "Ik heb « {q} » opgezocht in {nav}."},
    "search.tip": {"fr": "Attention : les premiers résultats marqués « Sponsorisé » sont des publicités.",
                   "nl": "Let op: de eerste resultaten met « Gesponsord » zijn advertenties."},
    "search.empty": {"fr": "Dites-moi ce que vous voulez chercher.", "nl": "Zeg me wat u wilt zoeken."},
    "mail.intro": {"fr": "J'ouvre votre messagerie ({app}). Je vous guide pour écrire un nouveau message.",
                   "nl": "Ik open uw e-mailprogramma ({app}). Ik help u een nieuw bericht te schrijven."},
    "mail.attach_intro": {"fr": "J'ouvre un nouveau message avec « {nom} » en pièce jointe. Je vous guide.",
                          "nl": "Ik open een nieuw bericht met « {nom} » als bijlage. Ik help u."},
    "mail.paste_intro": {"fr": "J'ouvre votre messagerie et je copie « {nom} » pour l'ajouter au message. Je vous guide.",
                         "nl": "Ik open uw e-mailprogramma en kopieer « {nom} » om het aan het bericht toe te voegen. Ik help u."},
    "mail.paste_step": {"fr": "Cliquez dans la grande zone blanche du message, puis appuyez en même temps sur les touches Ctrl et V : « {nom} » s'ajoute en pièce jointe. Écrivez ensuite votre message.",
                        "nl": "Klik in het grote witte vak van het bericht en druk tegelijk op de toetsen Ctrl en V: « {nom} » wordt als bijlage toegevoegd. Typ daarna uw bericht."},
    "mail.slow": {"fr": "Votre messagerie met du temps à s'ouvrir. Attendez qu'elle apparaisse, puis réessayez.",
                  "nl": "Uw e-mailprogramma opent traag. Wacht tot het verschijnt en probeer opnieuw."},

    # -------------------------------------------------------------- erreurs ---
    "e.ia": {"fr": "Je n'arrive pas à joindre mon intelligence artificielle. Elle est peut-être en train de démarrer : réessayez dans une minute.",
             "nl": "Ik kan mijn kunstmatige intelligentie niet bereiken. Misschien start ze nog op: probeer over een minuut opnieuw."},
    "e.generic": {"fr": "Oups, quelque chose n'a pas marché. Réessayez, ou appelez votre informaticien.",
                  "nl": "Oeps, er ging iets mis. Probeer opnieuw of bel uw informaticus."},
    "e.no_ai": {"fr": "Cet ordinateur n'est pas assez puissant pour cette fonction. Appelez votre informaticien si vous avez besoin d'aide.",
                "nl": "Deze computer is niet krachtig genoeg voor deze functie. Bel uw informaticus als u hulp nodig hebt."},
    "e.empty": {"fr": "Dites-moi ce que vous voulez faire.", "nl": "Zeg me wat u wilt doen."},
    "e.mic": {"fr": "Je n'arrive pas à utiliser le micro. Vous pouvez écrire votre question.",
              "nl": "Ik kan de microfoon niet gebruiken. U kunt uw vraag typen."},
    "e.no_window": {"fr": "Je ne vois aucune fenêtre. Cliquez d'abord sur le message, puis sur ce bouton.",
                    "nl": "Ik zie geen venster. Klik eerst op het bericht en daarna op deze knop."},

    # ------------------------------------------------------ « Ce mail est-il fiable ? » ---
    "ui.mailcheck": {"fr": "🛡️ Ce mail est-il fiable ?",
        "nl": "🛡️ Is deze e-mail betrouwbaar?"},
    "ui.mailcheck_reading": {"fr": "Je vérifie le mail…",
        "nl": "Ik controleer de e-mail…"},
    "ui.sender": {"fr": "Expéditeur",
        "nl": "Afzender"},
    "mc.not_mail": {"fr": "Je ne vois pas de mail ouvert. Ouvrez le mail à vérifier (cliquez dessus pour l'afficher en entier), puis cliquez de nouveau sur « Ce mail est-il fiable ? ».",
        "nl": "Ik zie geen geopende e-mail. Open de e-mail die u wilt controleren (klik erop zodat hij volledig zichtbaar is) en klik dan opnieuw op « Is deze e-mail betrouwbaar? »."},
    "mc.ok": {"fr": "Rien de suspect trouvé",
        "nl": "Niets verdachts gevonden"},
    "mc.prudence": {"fr": "Méfiez-vous de ce mail",
        "nl": "Wees voorzichtig met deze e-mail"},
    "mc.danger": {"fr": "Attention : faux mail probable",
        "nl": "Opgelet: waarschijnlijk een valse e-mail"},
    "mc.ok_expl": {"fr": "L'expéditeur, les liens et les pièces jointes ne montrent pas de signe d'arnaque.",
        "nl": "De afzender, de links en de bijlagen tonen geen teken van oplichting."},
    "mc.ok_advice": {"fr": "Ce mail semble correct. Si on vous demande de l'argent, un code ou un mot de passe, ne répondez pas et appelez votre informaticien.",
        "nl": "Deze e-mail lijkt in orde. Vraagt men u om geld, een code of een wachtwoord? Antwoord dan niet en bel uw informaticus."},
    "mc.danger_advice": {"fr": "Ne cliquez sur aucun lien, n'ouvrez pas la pièce jointe et ne répondez pas. Vous pouvez supprimer ce mail. En cas de doute, appelez votre informaticien.",
        "nl": "Klik op geen enkele link, open de bijlage niet en antwoord niet. U mag deze e-mail verwijderen. Twijfelt u? Bel uw informaticus."},
    "rule.m_free": {"fr": "se présente comme {marque} mais vient d'une adresse e-mail gratuite (Gmail, Hotmail…)",
        "nl": "doet zich voor als {marque} maar komt van een gratis e-mailadres (Gmail, Hotmail…)"},
    "rule.m_brand": {"fr": "se présente comme {marque} mais l'adresse vient de « {site} », qui n'est pas {marque}",
        "nl": "doet zich voor als {marque} maar het adres komt van « {site} », en dat is niet {marque}"},
    "rule.m_link_mismatch": {"fr": "un lien affiche « {affiche} » mais mène en réalité vers « {site} »",
        "nl": "een link toont « {affiche} » maar leidt in werkelijkheid naar « {site} »"},
    "rule.m_link_fake": {"fr": "un lien imite le site de {marque} : « {site} »",
        "nl": "een link bootst de website van {marque} na: « {site} »"},
    "rule.m_link_odd": {"fr": "un lien mène vers une adresse bizarre : « {site} »",
        "nl": "een link leidt naar een vreemd adres: « {site} »"},
    "rule.m_link_short": {"fr": "un lien cache sa vraie destination (« {site} »)",
        "nl": "een link verbergt zijn echte bestemming (« {site} »)"},
    "rule.m_link_brand": {"fr": "les liens mènent vers « {site} », pas vers le site de {marque}",
        "nl": "de links leiden naar « {site} », niet naar de website van {marque}"},
    "rule.m_attach_danger": {"fr": "pièce jointe dangereuse : « {nom} »",
        "nl": "gevaarlijke bijlage: « {nom} »"},
    "rule.m_attach_check": {"fr": "pièce jointe à ne pas ouvrir sans vérifier : « {nom} »",
        "nl": "bijlage die u niet zonder controle opent: « {nom} »"},
    # ------------------------------------------------------------- arnaques ---
    "s.ok": {"fr": "Message normal", "nl": "Normaal bericht"},
    "s.prudence": {"fr": "Soyez prudent", "nl": "Wees voorzichtig"},
    "s.danger": {"fr": "Attention : arnaque probable", "nl": "Opgelet: waarschijnlijk oplichting"},
    "s.danger_advice": {"fr": "Ne cliquez sur rien, n'appelez aucun numéro et ne donnez aucun code. Fermez la fenêtre. Si elle ne se ferme pas, appelez votre informaticien.",
                        "nl": "Klik nergens op, bel geen enkel nummer en geef geen enkele code. Sluit het venster. Als het niet sluit, bel uw informaticus."},
    # raisons affichées par l'anti-arnaque
    "rule.virus": {"fr": "parle de virus ou de piratage", "nl": "spreekt over een virus of hacking"},
    "rule.call": {"fr": "demande d'appeler un numéro de téléphone", "nl": "vraagt om een telefoonnummer te bellen"},
    "rule.support": {"fr": "se présente comme un support technique", "nl": "doet zich voor als technische ondersteuning"},
    "rule.shutdown": {"fr": "vous interdit d'éteindre l'ordinateur", "nl": "verbiedt u de computer uit te zetten"},
    "rule.giftcard": {"fr": "demande un paiement par carte cadeau ou cryptomonnaie",
                      "nl": "vraagt betaling met een cadeaukaart of crypto"},
    "rule.secret": {"fr": "demande un mot de passe, un code ou des informations bancaires",
                    "nl": "vraagt een wachtwoord, een code of bankgegevens"},
    "rule.blocked": {"fr": "dit que votre compte est bloqué", "nl": "zegt dat uw account geblokkeerd is"},
    "rule.parcel": {"fr": "réclame des frais pour un colis", "nl": "vraagt kosten voor een pakket"},
    "rule.refund": {"fr": "promet un remboursement d'un organisme officiel",
                    "nl": "belooft een terugbetaling van een officiële instelling"},
    "rule.official": {"fr": "imite un organisme officiel et demande de cliquer",
                      "nl": "doet zich voor als een officiële instelling en vraagt te klikken"},
    "rule.urgent": {"fr": "vous presse d'agir vite", "nl": "zet u onder druk om snel te handelen"},
    "rule.prize": {"fr": "annonce un gain inattendu", "nl": "meldt een onverwachte prijs"},
    "rule.remote": {"fr": "demande d'installer un logiciel de prise en main à distance",
                    "nl": "vraagt een programma voor hulp op afstand te installeren"},
}

# Écrire un e-mail : étapes selon la messagerie du client (noms des boutons entre « »).
_BODY = {"fr": "Cliquez dans la grande zone blanche en dessous et écrivez votre message.",
         "nl": "Klik in het grote witte vak eronder en typ uw bericht."}
MAIL_STEPS = {
    "outlook_new": {
        "fr": ["Cliquez dans la case « À » et écrivez l'adresse e-mail de la personne.",
               "Cliquez dans « Ajouter un objet » et écrivez en quelques mots le sujet du message.",
               _BODY["fr"], "Quand vous avez fini, cliquez sur « Envoyer »."],
        "nl": ["Klik in het vak « Aan » en typ het e-mailadres van de persoon.",
               "Klik op « Onderwerp toevoegen » en typ in een paar woorden waarover het gaat.",
               _BODY["nl"], "Als u klaar bent, klik op « Verzenden »."],
    },
    "outlook_classic": {
        "fr": ["Cliquez dans la case « À » et écrivez l'adresse e-mail de la personne.",
               "Cliquez dans la case « Objet » et écrivez en quelques mots le sujet du message.",
               _BODY["fr"], "Quand vous avez fini, cliquez sur « Envoyer »."],
        "nl": ["Klik in het vak « Aan » en typ het e-mailadres van de persoon.",
               "Klik in het vak « Onderwerp » en typ in een paar woorden waarover het gaat.",
               _BODY["nl"], "Als u klaar bent, klik op « Verzenden »."],
    },
    "thunderbird": {
        "fr": ["Cliquez dans la case « Pour » et écrivez l'adresse e-mail de la personne.",
               "Cliquez dans la case « Sujet » et écrivez en quelques mots le sujet du message.",
               _BODY["fr"], "Quand vous avez fini, cliquez sur « Envoyer »."],
        "nl": ["Klik in het vak « Aan » en typ het e-mailadres van de persoon.",
               "Klik in het vak « Onderwerp » en typ in een paar woorden waarover het gaat.",
               _BODY["nl"], "Als u klaar bent, klik op « Verzenden »."],
    },
}
# Quand la messagerie s'ouvre sans nouveau message (nouvel Outlook), on commence par là.
MAIL_NEW = {
    "outlook_new": {"fr": "Cliquez sur « Nouveau message » en haut à gauche.",
                    "nl": "Klik linksboven op « Nieuwe e-mail »."},
    "courrier": {"fr": "Cliquez sur « Nouveau courrier » en haut à gauche.",
                 "nl": "Klik linksboven op « Nieuwe e-mail »."},
}
MAIL_STEPS["courrier"] = MAIL_STEPS["outlook_classic"]
MAIL_STEPS["autre"] = MAIL_STEPS["outlook_classic"]

# Langue imposée aux réponses de l'IA (les consignes restent en français).
LLM_LANG = {
    "fr": "Réponds en français.",
    "nl": ("LANGUE DE RÉPONSE OBLIGATOIRE : néerlandais de Belgique (Vlaams), en vouvoyant avec « u ». "
           "Les noms de boutons doivent être ceux de Windows en néerlandais."),
}

WHISPER_HINT = {
    "fr": "Question sur l'ordinateur : e-mail, imprimer, photo, Internet, fichier.",
    "nl": "Vraag over de computer: e-mail, afdrukken, foto, internet, bestand.",
}


def ui_texts():
    # textes bruts : l'interface remplit elle-même {n} et {total}
    return {k[3:]: v.get(LANG, v["fr"]) for k, v in T.items() if k.startswith("ui.")}


def _load_extra_languages():
    """Charge app/langues/*.json (portugais, russe, arabe...)."""
    for path in sorted(glob.glob(os.path.join(LANG_DIR, "*.json"))):
        code = os.path.splitext(os.path.basename(path))[0].lower()
        try:
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
        except Exception:
            log.exception("Fichier de langue illisible : %s", path)
            continue
        NAMES[code] = data.get("nom", code)
        if data.get("sens") == "rtl":
            RTL.add(code)
        for key, text in data.get("textes", {}).items():
            if key in T:
                T[key][code] = text
        for client, steps in data.get("email_etapes", {}).items():
            if client in MAIL_STEPS:
                MAIL_STEPS[client][code] = steps
        for client, step in data.get("email_nouveau", {}).items():
            if client in MAIL_NEW:
                MAIL_NEW[client][code] = step
        if data.get("ia"):
            LLM_LANG[code] = data["ia"]
        if data.get("dictee"):
            WHISPER_HINT[code] = data["dictee"]
        missing = [k for k in T if code not in T[k]]
        if missing:
            log.info("Langue %s : %d textes non traduits (repli en français)", code, len(missing))


_load_extra_languages()
LANG = detect()
