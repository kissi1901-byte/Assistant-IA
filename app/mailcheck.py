"""« Ce mail est-il fiable ? » : vérifie un e-mail ouvert, dans une application
(Outlook, nouvel Outlook, Thunderbird, Courrier) ou dans un webmail
(Gmail, Outlook.com, Outlook sur le web, Yahoo, Proximus, Telenet...).

On lit le mail via l'accessibilité de Windows (comme les lecteurs d'écran) :
- l'expéditeur réel (l'adresse entre < >) et le nom affiché ;
- la vraie destination de chaque lien (pas seulement le texte affiché) ;
- les pièces jointes dangereuses.
Puis on combine ces contrôles avec les règles anti-arnaque et l'avis de l'IA :
le niveau retenu est toujours le plus prudent.
"""
import logging
import re
import time
from urllib.parse import urlsplit, parse_qs, unquote

import uiautomation as auto

from . import llm, scam, screen
from .i18n import t

log = logging.getLogger("mailcheck")

MAIL_APPS = {"outlook.exe", "olk.exe", "thunderbird.exe", "hxoutlook.exe", "hxmail.exe"}
WEBMAIL_HOSTS = ("mail.google.com", "outlook.live.com", "outlook.office.com", "outlook.office365.com",
                 "mail.yahoo.com", "mail.proximus.be", "webmail.proximus.be", "mail.telenet.be",
                 "webmail.telenet.be", "webmail.voo.be", "mail.orange.be", "webmail.", "mail.")
# liens propres au webmail (menus, aide, compte) : on ne les juge pas
WEBMAIL_UI = {"mail.google.com", "accounts.google.com", "myaccount.google.com", "support.google.com",
              "contacts.google.com", "calendar.google.com", "drive.google.com", "policies.google.com",
              "outlook.live.com", "outlook.office.com", "outlook.office365.com", "account.microsoft.com",
              "go.microsoft.com", "support.microsoft.com", "login.live.com", "login.yahoo.com",
              "help.yahoo.com", "mail.yahoo.com"}

FREE_MAIL = {"gmail.com", "googlemail.com", "hotmail.com", "hotmail.be", "hotmail.fr", "outlook.com",
             "outlook.be", "outlook.fr", "live.com", "live.be", "live.fr", "msn.com", "yahoo.com", "yahoo.fr",
             "yahoo.be", "icloud.com", "me.com", "aol.com", "gmx.com", "gmx.net", "gmx.fr", "mail.com",
             "skynet.be", "telenet.be", "proximus.be", "voo.be", "scarlet.be", "orange.fr", "free.fr",
             "laposte.net", "sfr.fr", "wanadoo.fr", "mail.ru", "yandex.ru", "yandex.com", "protonmail.com",
             "proton.me", "zoho.com", "web.de"}

# marque -> domaines officiels (le domaine « enregistré », sans www ni sous-domaine)
BRANDS = {
    "bpost": {"bpost.be", "bpost.com", "bpost2.be"},
    "itsme": {"itsme-id.com", "itsme.be"},
    "belfius": {"belfius.be", "belfius.com"},
    "ing": {"ing.be", "ing.com", "ing.nl"},
    "kbc": {"kbc.be", "kbc.com", "cbc.be"},
    "cbc": {"cbc.be", "kbc.be"},
    "bnp paribas fortis": {"bnpparibasfortis.be", "bnpparibas.com", "fortis.be"},
    "fortis": {"bnpparibasfortis.be", "fortis.be"},
    "argenta": {"argenta.be"},
    "crelan": {"crelan.be"},
    "beobank": {"beobank.be"},
    "keytrade": {"keytradebank.be", "keytrade.be"},
    "payconiq": {"payconiq.be", "payconiq.com"},
    "spf finances": {"fgov.be", "belgium.be", "myminfin.be"},
    "fod financiën": {"fgov.be", "belgium.be", "myminfin.be"},
    "myminfin": {"fgov.be", "belgium.be", "myminfin.be"},
    "proximus": {"proximus.be", "proximus.com"},
    "telenet": {"telenet.be"},
    "orange": {"orange.be", "orange.fr", "orange.com"},
    "voo": {"voo.be"},
    "engie": {"engie.be", "engie.com"},
    "luminus": {"luminus.be"},
    "sncb": {"belgiantrain.be", "sncb.be"},
    "nmbs": {"belgiantrain.be", "nmbs.be"},
    "microsoft": {"microsoft.com", "office.com", "live.com", "outlook.com", "microsoftonline.com",
                  "office365.com", "sharepoint.com", "onmicrosoft.com", "microsoft365.com"},
    "office 365": {"microsoft.com", "office.com", "office365.com", "microsoftonline.com", "microsoft365.com"},
    "apple": {"apple.com", "icloud.com"},
    "icloud": {"apple.com", "icloud.com"},
    "netflix": {"netflix.com"},
    "amazon": {"amazon.com", "amazon.fr", "amazon.de", "amazon.nl", "amazon.co.uk", "amazon.com.be"},
    "paypal": {"paypal.com", "paypal.be", "paypal.fr"},
    "dhl": {"dhl.com", "dhl.be", "dhl.de", "dhl.fr", "dhl.nl"},
    "postnl": {"postnl.nl", "postnl.be"},
    "dpd": {"dpd.com", "dpd.be", "dpd.fr", "dpdgroup.com"},
    "gls": {"gls-group.eu", "gls-group.com", "gls-belgium.com", "gls-pakete.de"},
    "ups": {"ups.com"},
    "fedex": {"fedex.com"},
    "la poste": {"laposte.fr", "laposte.net"},
    "colissimo": {"laposte.fr", "colissimo.fr"},
    "chronopost": {"chronopost.fr"},
    "ameli": {"ameli.fr", "assurance-maladie.fr"},
    "google": {"google.com", "gmail.com", "youtube.com", "google.be", "google.fr"},
    "facebook": {"facebook.com", "facebookmail.com", "meta.com", "fb.com"},
    "instagram": {"instagram.com", "facebookmail.com", "mail.instagram.com"},
    "whatsapp": {"whatsapp.com", "facebookmail.com"},
    "spotify": {"spotify.com"},
    "disney": {"disneyplus.com", "disney.com"},
    "docusign": {"docusign.com", "docusign.net"},
    "bol.com": {"bol.com"},
    "coolblue": {"coolblue.be", "coolblue.nl"},
    "ebay": {"ebay.com", "ebay.be", "ebay.fr", "ebay.nl"},
    "vinted": {"vinted.be", "vinted.fr", "vinted.com", "vinted.nl"},
    "police": {"police.be", "politie.be", "fgov.be", "belgium.be", "interieur.gouv.fr"},
    "politie": {"politie.be", "police.be", "fgov.be", "belgium.be"},
    "mutualité": {"solidaris.be", "mc.be", "partenamut.be", "helan.be", "mloz.be", "lamutuellelibre.be",
                  "freemut.be", "mutualite-neutre.be", "mutualites-libres.be"},
    "ziekenfonds": {"cm.be", "solidaris.be", "helan.be", "mloz.be", "vnz.be", "liberalemutualiteit.be"},
}

NICE = {"ing": "ING", "kbc": "KBC", "cbc": "CBC", "spf finances": "SPF Finances", "bpost": "bpost", "dhl": "DHL",
        "ups": "UPS", "dpd": "DPD", "gls": "GLS", "sncb": "SNCB", "nmbs": "NMBS", "voo": "VOO",
        "bnp paribas fortis": "BNP Paribas Fortis", "fod financiën": "FOD Financiën", "postnl": "PostNL",
        "paypal": "PayPal", "docusign": "DocuSign", "myminfin": "MyMinfin", "icloud": "iCloud", "ebay": "eBay",
        "fedex": "FedEx", "itsme": "itsme", "office 365": "Office 365", "bol.com": "bol.com"}


def nice(brand):
    return NICE.get(brand, brand.title())


SHORTENERS = {"bit.ly", "tinyurl.com", "t.co", "is.gd", "cutt.ly", "rb.gy", "shorturl.at", "ow.ly", "tiny.cc",
              "buff.ly", "rebrand.ly", "t.ly", "s.id", "v.gd", "goo.su", "qrco.de", "linktr.ee"}
ODD_TLDS = {"xyz", "top", "click", "zip", "mov", "icu", "buzz", "rest", "cyou", "cfd", "sbs", "monster",
            "quest", "lol", "gq", "tk", "ml", "cf", "ga", "su", "work", "support", "help", "live"}

# (pas de « .com » : on le confondrait avec les adresses de sites)
DANGER_EXT = r"exe|scr|js|jse|vbs|vbe|bat|cmd|lnk|hta|msi|jar|ps1|wsf|cpl|html?|shtml|svg"
CHECK_EXT = r"zip|rar|7z|iso|img|vhdx?|docm|xlsm|pptm|one|cab|gz|tar"
ATTACH_RE = re.compile(
    r"(?<![/\w.@-])([\w\-()' ]{1,60}?(?:\.(?:pdf|docx?|xlsx?|jpe?g|png|txt))?\.(" + DANGER_EXT + "|" + CHECK_EXT + r"))\b",
    re.IGNORECASE)
EMAIL_RE = re.compile(r"[\w.+'-]+@[\w-]+(?:\.[\w-]+)+", re.UNICODE)

TWO_LEVEL = {"co", "com", "org", "net", "gov", "ac", "edu", "gouv"}


def registered(host):
    """sous.domaine.exemple.co.uk -> exemple.co.uk ; www.bpost.be -> bpost.be"""
    host = (host or "").lower().strip(".")
    if re.fullmatch(r"[\d.]+", host):
        return host  # adresse IP : on la garde entière
    parts = host.split(".")
    if len(parts) >= 3 and parts[-2] in TWO_LEVEL and len(parts[-1]) == 2:
        return ".".join(parts[-3:])
    return ".".join(parts[-2:])


def real_url(url):
    """Enlève les « coquilles » de sécurité qui cachent la vraie adresse :
    Safe Links de Microsoft, redirection Google, etc."""
    for _ in range(3):
        try:
            p = urlsplit(url)
        except ValueError:
            return url
        host = (p.hostname or "").lower()
        q = parse_qs(p.query)
        inner = None
        if host.endswith("safelinks.protection.outlook.com"):
            inner = q.get("url")
        elif host in ("www.google.com", "google.com") and p.path == "/url":
            inner = q.get("q") or q.get("url")
        if not inner:
            return url
        url = unquote(inner[0])
    return url


def _host(url):
    try:
        return (urlsplit(url).hostname or "").lower()
    except ValueError:
        return ""


# vrais services des marques dont le nom contient celui de la marque (pas des imitations)
REAL_SERVICES = {"amazonaws.com", "amazonses.com", "amazon-adsystem.com", "googleusercontent.com", "googleapis.com",
                 "googlemail.com", "googleadservices.com", "googletagmanager.com", "googlesyndication.com",
                 "paypalobjects.com", "paypal-communication.com", "microsoftonline.com", "microsoftstore.com",
                 "applemusic.com", "disneystore.com", "disneyplus.com", "netflixmail.com", "facebookmail.com",
                 "dhl-news.com", "instagramstatic.com", "spotifycdn.com", "docusign.net"}
LOOKALIKE = str.maketrans({"0": "o", "1": "l", "3": "e", "4": "a", "5": "s", "7": "t", "-": "", "_": ""})


def imitated_brand(dom):
    """La marque qu'un domaine imite (micros0ft-login.top -> microsoft), sinon None."""
    if dom in REAL_SERVICES:
        return None
    flat = dom.lower().translate(LOOKALIKE).replace("rn", "m").replace("vv", "w")
    for b, doms in BRANDS.items():
        key = b.replace(" ", "")
        if len(key) >= 5 and key in flat and dom not in doms:
            return b
    return None


def _looks_like_address(text):
    text = text.strip().lower()
    return bool(re.fullmatch(r"(https?://)?(www\.)?[\w-]+(\.[\w-]+)+(/\S*)?", text))


# ----------------------------------------------------------- lecture ---

def _links(root, budget=4.0, limit=300):
    """Tous les liens (texte affiché, vraie adresse) d'une fenêtre, en une seule
    requête à Windows : rapide même dans Gmail."""
    out = []
    deadline = time.time() + budget
    try:
        uia = auto.uiautomation._AutomationClient.instance().IUIAutomation
        cond = uia.CreatePropertyCondition(auto.PropertyId.ControlTypeProperty, auto.ControlType.HyperlinkControl)
        found = root.Element.FindAll(4, cond)
        n = found.Length if found else 0
    except Exception:
        log.exception("Liens illisibles")
        return out
    for i in range(min(n, limit)):
        if time.time() > deadline:
            break
        try:
            c = auto.Control.CreateControlFromElement(found.GetElement(i))
            name = screen.clean(c.Name)
            url = ""
            try:
                url = c.GetValuePattern().Value
            except Exception:
                try:
                    url = c.GetLegacyIAccessiblePattern().Value
                except Exception:
                    url = ""
            if url and url.lower().startswith(("http://", "https://")):
                out.append((name, url))
        except Exception:
            continue
    return out


def _find_all(root, control_type):
    uia = auto.uiautomation._AutomationClient.instance().IUIAutomation
    cond = uia.CreatePropertyCondition(auto.PropertyId.ControlTypeProperty, control_type)
    found = root.Element.FindAll(4, cond)  # 4 = tous les descendants
    return [auto.Control.CreateControlFromElement(found.GetElement(i)) for i in range(found.Length if found else 0)]


def _doc_text(root, max_chars=8000):
    """Texte de la page web (le plus long document de la fenêtre) : marche même si
    une partie du mail est cachée plus bas, ou si Gmail a des milliers d'éléments."""
    best = ""
    try:
        for doc in _find_all(root, auto.ControlType.DocumentControl)[:8]:
            try:
                txt = doc.GetTextPattern().DocumentRange.GetText(max_chars)
            except Exception:
                continue
            if len(txt or "") > len(best):
                best = txt
    except Exception:
        log.exception("Page illisible")
    return best


def _address_bar(root):
    try:
        uia = auto.uiautomation._AutomationClient.instance().IUIAutomation
        cond = uia.CreatePropertyCondition(auto.PropertyId.ControlTypeProperty, auto.ControlType.EditControl)
        found = root.Element.FindAll(4, cond)
        for i in range(min(found.Length if found else 0, 10)):
            c = auto.Control.CreateControlFromElement(found.GetElement(i))
            try:
                v = c.GetValuePattern().Value or ""
            except Exception:
                continue
            if "." in v and " " not in v.strip():
                return v.strip()
    except Exception:
        pass
    return ""


def collect(hwnd):
    """Ce qu'on peut lire du mail ouvert. kind = app | webmail | autre."""
    app = screen.process_name(hwnd).lower()
    title = screen.window_title(hwnd)
    try:
        root = auto.ControlFromHandle(hwnd)
    except Exception:
        return None
    kind, host = "autre", ""
    if app in MAIL_APPS:
        kind = "app"
    elif app in screen.BROWSERS:
        bar = _address_bar(root)
        host = _host(bar if "://" in bar else "https://" + bar)
        if host and any(host == h or (h.endswith(".") and host.startswith(h)) for h in WEBMAIL_HOSTS):
            kind = "webmail"
    text = (_doc_text(root) if app in screen.BROWSERS else "") or screen.read_text(hwnd, max_chars=8000, budget=4.0)
    if kind == "autre" and app in screen.BROWSERS and re.search(r"<\s*" + EMAIL_RE.pattern + r"\s*>", text):
        kind = "webmail"  # webmail d'un hébergeur inconnu (Roundcube, OVH...) : un expéditeur « <adresse> » est visible
    links = _links(root)
    return {"app": app, "title": title, "kind": kind, "host": host, "text": text, "links": links}


# ----------------------------------------------------------- analyse ---

def _sender(text):
    """(nom affiché, adresse) de l'expéditeur : la première adresse écrite « <...> »,
    sinon la première adresse du texte."""
    m = re.search(r"([^\n<>]{0,60})<\s*(" + EMAIL_RE.pattern + r")\s*>", text)
    if m:
        name = re.split(r"[\n:|]", m.group(1))[-1].strip(" \"'")
        return name, m.group(2).lower()
    m = EMAIL_RE.search(text)
    return ("", m.group(0).lower()) if m else ("", "")


def _brands_in(text):
    low = f" {text.lower()} "
    return [b for b in BRANDS if re.search(r"(?<![\w.@-])" + re.escape(b) + r"(?![\w@-])", low)]


def check(info):
    """Contrôles propres aux e-mails. Renvoie (score, raisons, faits pour l'IA, expéditeur)."""
    text = info["text"]
    score, reasons, facts = 0, [], []

    def flag(weight, key, **kw):
        nonlocal score
        msg = t(key, **kw)
        if msg not in reasons:
            score += weight
            reasons.append(msg)

    name, addr = _sender(text)
    sender_dom = registered(addr.split("@")[-1]) if addr else ""
    if addr:
        facts.append(f"Expéditeur : {name or '?'} <{addr}>")
    # 1. le nom affiché cite une marque, mais l'adresse ne vient pas de chez elle
    named = _brands_in(name) if name else []
    if addr and not named:
        # le nom de l'adresse elle-même (ex. « bpost-suivi@xyz ») compte aussi
        named = [b for b in _brands_in(addr.split("@")[0].replace("-", " ").replace(".", " ").replace("_", " "))]
    for b in named:
        if sender_dom and sender_dom not in BRANDS[b]:
            if sender_dom in FREE_MAIL:
                flag(3, "rule.m_free", marque=nice(b))
            else:
                flag(3, "rule.m_brand", marque=nice(b), site=sender_dom)
            break
    # adresse qui contient le nom d'une marque dans le domaine sans être le sien (bpost-colis.xyz)
    fake = imitated_brand(sender_dom) if sender_dom else None
    if fake:
        flag(3, "rule.m_brand", marque=nice(fake), site=sender_dom)

    # 2. liens
    # seulement la marque citée par l'expéditeur : le texte d'un webmail contient
    # « Outlook », « Gmail »… et ferait douter de tous les liens
    brands = named
    official = set().union(*(BRANDS[b] for b in brands)) if brands else set()
    seen = set()
    for shown, url in info["links"]:
        url = real_url(url)
        host = _host(url)
        if not host or host in WEBMAIL_UI or (info["host"] and host == info["host"]):
            continue
        dom = registered(host)
        if (shown, dom) in seen:
            continue
        seen.add((shown, dom))
        facts.append(f"Lien « {shown[:50]} » -> {dom}")
        # texte du lien = une adresse, mais le lien va ailleurs
        if _looks_like_address(shown):
            shown_dom = registered(_host(shown if "://" in shown else "https://" + shown))
            if shown_dom and shown_dom != dom:
                flag(3, "rule.m_link_mismatch", affiche=shown_dom, site=dom)
                continue
        fake = imitated_brand(dom)
        if fake and dom != sender_dom:
            flag(3, "rule.m_link_fake", marque=nice(fake), site=dom)
        elif re.fullmatch(r"[\d.]+|\[[0-9a-f:]+\]", host):
            flag(3, "rule.m_link_odd", site=host)
        elif dom in SHORTENERS:
            flag(2, "rule.m_link_short", site=dom)
        elif "xn--" in host or dom.rsplit(".", 1)[-1] in ODD_TLDS:
            flag(2, "rule.m_link_odd", site=dom)
        elif official and sender_dom not in official and dom not in official and dom != sender_dom:
            # (si l'adresse est bien celle de la marque, ses liens de suivi — Mailchimp, Sendgrid… — sont normaux)
            flag(2, "rule.m_link_brand", marque=nice(brands[0]), site=dom)

    # 3. pièces jointes
    for m in ATTACH_RE.finditer(text):
        # on n'affiche que le dernier mot (« ...le fichier vacances.zip » -> « vacances.zip »)
        fname, ext = m.group(1).split()[-1], m.group(2).lower()
        if re.fullmatch(DANGER_EXT, ext):
            # « page.html » dans une phrase sans pièce jointe : on reste prudent mais on le signale
            flag(3, "rule.m_attach_danger", nom=fname[-50:])
        else:
            flag(1, "rule.m_attach_check", nom=fname[-50:])
        facts.append(f"Pièce jointe : {fname[-50:]}")
    return score, reasons, facts, (name, addr)


PROMPT = """On te donne un e-mail ouvert sur l'ordinateur de la personne, et des contrôles automatiques
(expéditeur réel, vraie destination des liens, pièces jointes).
Dis-lui avec des mots très simples si ce mail semble fiable ou si c'est une arnaque (hameçonnage).
Réponds UNIQUEMENT en JSON :
{"niveau": "ok" | "prudence" | "danger",
 "titre": "en 6 mots maximum",
 "explication": "2 phrases simples maximum",
 "conseil": "1 phrase : ce qu'il faut faire maintenant"}
"ok" = mail normal (personne connue, newsletter, facture attendue) sans demande d'argent, de code ni de mot de passe.
"prudence" = on ne peut pas être sûr. "danger" = arnaque probable : fausse banque, faux colis, faux organisme,
fausse facture, demande de paiement, de code, de mot de passe ou de cliquer d'urgence.
Ne demande jamais à la personne de cliquer sur un lien, d'ouvrir une pièce jointe ni d'appeler un numéro du mail."""


def analyse(info):
    score, reasons, facts, (name, addr) = check(info)
    r_score, r_reasons, trusted = scam.red_flags(info["title"] + "\n" + info["text"])
    total = score + r_score
    reasons += [r for r in r_reasons if r not in reasons]
    rule_level = "danger" if (score >= 3 or total >= 4) else ("prudence" if total >= 2 else "ok")
    data = {}
    try:
        data = llm.chat_json(
            PROMPT,
            f"Logiciel : {info['app']} ({info['kind']})\nTitre : {info['title']}\n"
            + "\n".join(facts[:25])
            + f"\nSignaux repérés automatiquement : {', '.join(reasons) or 'aucun'}\n\nTexte du mail :\n{info['text'][:3500]}",
            max_tokens=300,
        )
    except llm.NoAI:
        pass
    except Exception:
        log.exception("Analyse IA impossible")
    llm_level = data.get("niveau") if data.get("niveau") in scam.LEVELS else "prudence"
    if not llm.enabled():
        llm_level = rule_level
    level = max(rule_level, llm_level, key=scam.LEVELS.index)
    res = {
        "niveau": level,
        "titre": data.get("titre") or t("mc." + level),
        "explication": data.get("explication") or (" ; ".join(reasons).capitalize() + "." if reasons else t("mc.ok_expl")),
        "conseil": data.get("conseil") or t("mc.ok_advice"),
        "raisons": reasons,
        "expediteur": f"{name} <{addr}>".strip() if addr else "",
    }
    if level == "danger":
        res["conseil"] = t("mc.danger_advice")
        if llm_level != "danger":
            res["titre"] = t("mc.danger")
    elif level == "ok":
        res["conseil"] = t("mc.ok_advice")  # jamais de certitude absolue
    log.info("Mail (%s, %s) -> %s (mail %d, règles %d, %d liens)",
             info["app"], info["kind"], level, score, r_score, len(info["links"]))
    return res
