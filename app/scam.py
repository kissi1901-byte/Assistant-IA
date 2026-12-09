"""« C'est quoi ce message ? » : explique une fenêtre ou un e-mail et repère les arnaques.

Deux niveaux de protection :
1. des règles fixes (numéro à appeler, « virus détecté », carte cadeau...) qu'un
   petit modèle ne peut pas oublier, en français et en néerlandais ;
2. l'IA locale, qui explique le message avec des mots simples.
Le niveau retenu est toujours le plus prudent des deux.
"""
import logging
import re

from . import llm
from .config import CFG
from .i18n import t

log = logging.getLogger("scam")

LEVELS = ["ok", "prudence", "danger"]
REMOTE = "remote"

# (identifiant, poids, expression). La raison affichée est le texte « rule.<identifiant> »
# dans la langue de la personne. Les expressions couvrent français, néerlandais,
# portugais, russe et arabe : une arnaque peut arriver dans n'importe quelle langue.
RULES = [
    ("virus", 2, r"(virus|vírus|infect|besmet|pirat|gehackt|hacker|cheval de troie|trojan|logiciel espion|spyware|malware"
                 r"|вирус|заражен|взлом|хакер|فيروس|اختراق|مخترق|برنامج ضار)"),
    ("call", 3, r"(appele[rz]?|contacte[rz]?|composez|bel |bel ons|contacteer|neem contact|ligue|ligar para|liga para"
                r"|позвоните|звоните|позвонить|اتصل|اتصلوا).{0,60}(\+\d{1,3}|0[1-9]|8[\s-]?\(?\d)[\s./()-]?\d"),
    ("support", 2, r"((support|assistance|service) (technique|microsoft|windows|apple)|technische (ondersteuning|dienst)"
                   r"|microsoft[- ](support|ondersteuning)|suporte técnico|assistência técnica|техническ\w* поддержк"
                   r"|служба поддержки|الدعم الفني|دعم مايكروسوفت)"),
    ("shutdown", 2, r"(ne (pas )?(eteindre|éteindre|redemarrer|redémarrer|fermer)|niet (uitschakelen|afsluiten|herstarten|uitzetten)"
                    r"|não (desligue|reinicie|feche)|не выключа|не перезагружа|لا تغلق|لا تطفئ|لا تعيد تشغيل)"),
    ("giftcard", 3, r"(carte cadeau|cadeaukaart|cadeaubon|paysafecard|transcash|neosurf|bitcoin|crypto|google play card|itunes"
                    r"|cartão (de )?presente|vale[- ]presente|подарочн|биткоин|криптовалют|بطاقة (هدايا|هدية)|بيتكوين|عملة رقمية)"),
    ("secret", 2, r"(mot de passe|wachtwoord|code (de )?(verification|vérification|confirmation|secret|sms)|verificatiecode|pincode"
                  r"|code pin|identifiant bancaire|numero de carte|numéro de carte|kaartnummer|cryptogramme"
                  r"|senha|palavra-passe|código (de )?(verificação|confirmação|segurança)|número do cartão"
                  r"|пароль|код (подтверждения|из смс|из sms)|номер карты|cvv|كلمة (المرور|السر)|رمز التحقق|رقم البطاقة)"),
    ("blocked", 2, r"(compte (a ete |a été )?(suspendu|bloque|bloqué|desactive|désactivé)|acc[eè]s (bloque|bloqué)"
                   r"|(account|rekening) (is |werd )?(geblokkeerd|opgeschort|gedeactiveerd)|conta (foi )?(bloqueada|suspensa)"
                   r"|(аккаунт|счёт|счет|карта) (был[аи]? )?(заблокирован|приостановлен)|حساب\w*.{0,20}(محظور|موقوف|معلق))"),
    ("parcel", 2, r"((colis|livraison|bpost|pakket|zending|encomenda|entrega|ctt|посылк|доставк|طرد|شحنة)"
                  r".{0,80}(frais|payer|paiement|regler|régler|kosten|betalen|betaling|pagar|taxa|pagamento|оплат|плат|دفع|رسوم))"),
    ("refund", 2, r"((remboursement|vous avez droit|trop[- ]per[cç]u|terugbetaling|u hebt recht|reembolso|возврат|компенсац|استرداد|استرجاع)"
                  r".{0,80}(impots|impôts|ameli|caf|carte vitale|urssaf|spf finances|myminfin|mutuelle|belasting|fod financi"
                  r"|ziekenfonds|mutualiteit|finanças|impostos|segurança social|налог|госуслуг|الضرائب|الضريبة))"),
    ("official", 2, r"((ameli|carte vitale|antai|amende|impots|impôts|spf finances|myminfin|fod financi|boete|verkeersboete|itsme"
                    r"|portal das finanças|multa|госуслуг|штраф|غرامة|مخالفة).{0,80}(cliquez|lien|payer|mettre a jour|mettre à jour"
                    r"|klik|link|betaal|bijwerken|bevestig|clique|pague|atualize|нажмите|ссылк|оплат|اضغط|رابط|ادفع))"),
    ("urgent", 1, r"(urgent|immediatement|immédiatement|dans les 24 ?h|sous 48 ?h|derniere chance|dernière chance|expire|dringend"
                  r"|onmiddellijk|binnen 24 ?uur|laatste kans|verloopt|urgente|imediatamente|última oportunidade"
                  r"|срочно|немедленно|в течение 24|عاجل|فورا|فورًا|خلال 24)"),
    ("prize", 2, r"(felicitations|félicitations|vous avez gagne|vous avez gagné|gagnant|gefeliciteerd|u hebt gewonnen|winnaar"
                 r"|parabéns|você ganhou|ganhou um|поздравляем|вы выиграли|مبروك|لقد فزت|ربحت)"),
    (REMOTE, 2, r"(anydesk|teamviewer|supremo|ultraviewer|quick ?assist|assistance rapide|snelle hulp|assistência rápida"
                r"|быстрая помощь|المساعدة السريعة)"),
]

PROMPT = """On te donne le texte d'une fenêtre ou d'un message affiché sur l'ordinateur de la personne.
Explique-lui avec des mots très simples ce que c'est et ce qu'elle doit faire.
Réponds UNIQUEMENT en JSON :
{"niveau": "ok" | "prudence" | "danger",
 "titre": "en 6 mots maximum : ce que c'est",
 "explication": "2 phrases simples maximum",
 "conseil": "1 phrase : ce qu'il faut faire maintenant"}
"ok" = message normal de Windows ou d'un logiciel connu. "prudence" = on ne sait pas, ne rien donner.
"danger" = arnaque probable (faux support, faux virus, demande de paiement, de code ou de mot de passe, faux organisme).
Ne demande jamais à la personne de cliquer sur un lien ni d'appeler un numéro trouvé dans le message."""


def _trusted(low):
    return [d for d in CFG["technicien"].get("sites_de_confiance", []) if d.lower() in low]


def red_flags(text):
    low = text.lower()
    trusted = _trusted(low)
    score, reasons = 0, []
    for rule_id, weight, pattern in RULES:
        if trusted and rule_id == REMOTE:
            continue  # TeamViewer sur le site de votre helpdesk : normal
        if re.search(pattern, low):
            score += weight
            reasons.append(t("rule." + rule_id))
    return score, reasons, trusted


def analyse(title, app, text):
    full = f"{title}\n{text}"
    score, reasons, trusted = red_flags(full)
    rule_level = "danger" if score >= 4 else ("prudence" if score >= 2 else "ok")
    note = (f"\nCe message vient du site officiel du helpdesk de la personne ({', '.join(trusted)}) : "
            "c'est un site de confiance." if trusted else "")
    try:
        data = llm.chat_json(
            PROMPT,
            f"Logiciel : {app}\nTitre de la fenêtre : {title}{note}\n"
            f"Signaux repérés automatiquement : {', '.join(reasons) or 'aucun'}\n\nTexte :\n{text[:3500]}",
            max_tokens=300,
        )
    except llm.NoAI:
        data = {}
    except Exception:
        log.exception("Analyse IA impossible")
        data = {}
    llm_level = data.get("niveau") if data.get("niveau") in LEVELS else "prudence"
    if not llm.enabled():
        llm_level = rule_level  # mode sans IA : seules les règles décident
    if trusted and rule_level == "ok":
        llm_level = "ok"  # site de confiance sans autre signal : on ne fait pas peur pour rien
    level = max(rule_level, llm_level, key=LEVELS.index)
    res = {
        "niveau": level,
        "titre": data.get("titre") or t("s." + level),
        # repli : si l'IA n'a rien expliqué, on liste ce que les règles ont repéré
        "explication": data.get("explication") or (" ; ".join(reasons).capitalize() + "." if reasons else ""),
        "conseil": data.get("conseil", ""),
        "raisons": reasons,
    }
    if level == "danger":
        res["conseil"] = t("s.danger_advice")
        if llm_level != "danger":
            res["titre"] = t("s.danger")
    log.info("Analyse (%s) -> %s (règles %d, confiance %s)", app, level, score, trusted)
    return res
