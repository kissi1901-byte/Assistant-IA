"""Retrouver et gérer les fichiers de la personne (Word, Excel, PDF, photos, dossiers...).

Recherche, sur TOUS les disques et clés USB (seuls les dossiers des autres utilisateurs
du PC sont exclus) :
  1. l'index de recherche de Windows pour le dossier personnel (cherche aussi DANS les
     documents : « facture EDF » trouve « scan0042.pdf ») ;
  2. l'index des noms de fichiers de l'assistant (fileindex.py) pour tout le reste ;
  3. tant que cet index n'est pas prêt (tout premier démarrage), un parcours rapide.
Les documents passent avant les fichiers de programmes, de jeux ou de programmation.

Actions : ouvrir, montrer dans son dossier, imprimer, envoyer, renommer, mettre à la
corbeille (avec « Annuler »). Elles ne se font que sur un fichier affiché, après un clic de
la personne. Renommer et supprimer restent impossibles dans Windows, les programmes et
AppData, sur les racines de disque et sur les grands dossiers (Documents, Bureau...).
"""
import ctypes
import ctypes.wintypes as wt
import datetime
import glob
import logging
import os
import re
import shutil
import subprocess
import time
import unicodedata
import urllib.parse

from . import fileindex

log = logging.getLogger("files")

HOME = os.path.expanduser("~")

KINDS = {
    "word": {".doc", ".docx", ".odt", ".rtf"},
    "excel": {".xls", ".xlsx", ".xlsm", ".ods", ".csv"},
    "pdf": {".pdf"},
    "image": {".jpg", ".jpeg", ".png", ".heic", ".gif", ".bmp", ".webp", ".tif", ".tiff"},
    "powerpoint": {".ppt", ".pptx", ".odp"},
    "texte": {".txt"},
    "audio": {".mp3", ".wav", ".m4a", ".wma", ".flac"},
    "video": {".mp4", ".avi", ".mov", ".mkv", ".wmv"},
}
ICONS = {"word": "📝", "excel": "📊", "pdf": "📕", "image": "🖼️", "powerpoint": "📽️",
         "texte": "📄", "audio": "🎵", "video": "🎬", "dossier": "📁", "autre": "📄"}

# Parcours de secours (avant que l'index soit prêt) : dossiers sautés pour aller vite
NOISE = re.compile(r"[\\/](appdata|\.venv|venv|site-packages|node_modules|\.git|__pycache__|\$recycle\.bin"
                   r"|\.cache|\.vscode|\.idea|program files|program files \(x86\)|programdata|windows"
                   r"|system volume information|steamlibrary|steamapps|riot games|epic games|gog galaxy"
                   r"|battle\.net|bluestacks[^\\/]*|\$winreagent|recovery|perflogs|msocache"
                   r"|inetpub|xboxgames|intel|amd|nvidia|drivers|esd|onedrivetemp|python\d*)[\\/]"
                   r"|[\\/]\.[^\\/]+[\\/]", re.I)

# ---------------------------------------------------- disques et clés USB ---

DRIVE_REMOVABLE, DRIVE_FIXED = 2, 3


def drives():
    """Disques internes et clés USB / disques externes (pas les lecteurs réseau ni CD)."""
    out = []
    mask = ctypes.windll.kernel32.GetLogicalDrives()
    for i in range(26):
        if mask & (1 << i):
            root = f"{chr(65 + i)}:\\"
            kind = ctypes.windll.kernel32.GetDriveTypeW(root)
            if kind in (DRIVE_FIXED, DRIVE_REMOVABLE) and os.path.exists(root):
                out.append({"root": root, "usb": kind == DRIVE_REMOVABLE})
    return out


SYSTEM_DRIVE = (os.environ.get("SystemDrive", "C:") + "\\").upper()


def _drive_of(path):
    return (os.path.splitdrive(path)[0] + "\\").upper()


def is_removable(path):
    return ctypes.windll.kernel32.GetDriveTypeW(_drive_of(path)) == DRIVE_REMOVABLE


# ------------------------------------------------------------- sécurité ---

def is_personal(path):
    """Vrai si l'assistant peut montrer ce fichier : n'importe où sur les disques et clés
    USB du PC, SAUF dans les dossiers des autres utilisateurs (et la corbeille)."""
    try:
        real = os.path.realpath(path)
    except OSError:
        return False
    if _drive_of(real) not in {d["root"].upper() for d in drives()}:
        return False  # lecteur réseau, CD...
    if re.search(r"\\(\$recycle\.bin|system volume information)(\\|$)", real, re.I):
        return False
    return not fileindex.in_other_user(real)


# Zones où l'on peut chercher et ouvrir, mais jamais renommer ni supprimer
SYSTEM_AREA = re.compile(r"^[a-z]:\\(windows|program files|program files \(x86\)|programdata)(\\|$)"
                         r"|\\appdata(\\|$)", re.I)


CODE_EXTS = {".py", ".pyc", ".pyi", ".js", ".mjs", ".mts", ".ts", ".map", ".lua", ".php", ".json", ".vim",
             ".md", ".def", ".dll", ".exe", ".h", ".c", ".cpp", ".cs", ".java", ".xml", ".yml", ".yaml",
             ".ini", ".cfg", ".toml", ".bundle", ".pak", ".dat", ".bin", ".log", ".css", ".html", ".sys"}


def is_tech(path, flagged=False):
    """Fichier de programme, de jeu ou de programmation : montré, mais après les documents."""
    return (flagged or bool(fileindex.TECH_PATH.search(path + "\\")) or bool(NOISE.search(path + os.sep))
            or os.path.splitext(path)[1].lower() in CODE_EXTS)


def kind_of(path):
    if os.path.isdir(path):
        return "dossier"
    ext = os.path.splitext(path)[1].lower()
    return next((k for k, exts in KINDS.items() if ext in exts), "autre")


def _norm(text):
    text = unicodedata.normalize("NFD", (text or "").lower())
    return "".join(ch for ch in text if unicodedata.category(ch) != "Mn")


def _hit(word, name):
    """Le mot commence un mot du nom : « facture » trouve « Factures 2026 », mais « resto »
    ne trouve pas « restore » au milieu de « face_restore »... ni « menu » dans « NodeMenu »."""
    return re.search(r"(?:^|[^\w]|_)" + re.escape(word), name) is not None


# Fichiers typiques d'un projet de programmation : on n'entre pas dans ces dossiers
CODE_MARKERS = {"package.json", "pyproject.toml", "setup.py", "requirements.txt", "cargo.toml",
                "pom.xml", "build.gradle", "makefile", "cmakelists.txt", "__init__.py", ".gitignore"}


# ------------------------------------------------------------ recherche ---

def _index_query(words, kinds, since, until, any_word=False, top=120):
    import comtypes.client

    def q(s):  # échappe les apostrophes pour le SQL de Windows Search
        return s.replace("'", "''")

    # dossier personnel + autres disques (s'ils ont été ajoutés à l'index de Windows)
    scopes = [HOME] + [d["root"] for d in drives() if d["root"].upper() != SYSTEM_DRIVE]
    where = ["(" + " OR ".join(f"SCOPE='file:{q(s.replace(chr(92), '/'))}'" for s in scopes) + ")"]
    conds = []
    names_only = bool(kinds) and set(kinds) == {"dossier"}  # un dossier n'a pas de contenu à lire
    for w in words:
        w = q(w.replace('"', ""))
        conds.append(f"System.FileName LIKE '%{w}%'" if names_only
                     else f"(System.FileName LIKE '%{w}%' OR CONTAINS(*, '\"{w}*\"'))")
    if conds:
        where.append("(" + (" OR " if any_word else " AND ").join(conds) + ")")
    if kinds:
        parts = []
        for k in kinds:
            if k == "dossier":
                parts.append("System.Kind = 'folder'")
            else:
                parts += [f"System.FileExtension = '{e}'" for e in sorted(KINDS.get(k, ()))]
        if parts:
            where.append("(" + " OR ".join(parts) + ")")
    if since:
        where.append(f"System.DateModified >= '{since} 00:00:00'")
    if until:
        where.append(f"System.DateModified <= '{until} 23:59:59'")
    sql = (f"SELECT TOP {top} System.ItemUrl, System.DateModified, System.Size FROM SYSTEMINDEX "
           f"WHERE {' AND '.join(where)} ORDER BY System.DateModified DESC")
    conn = comtypes.client.CreateObject("ADODB.Connection", dynamic=True)
    conn.Open("Provider=Search.CollatorDSO;Extended Properties='Application=Windows';")
    rs = comtypes.client.CreateObject("ADODB.Recordset", dynamic=True)
    rs.Open(sql, conn)
    out = []
    while not rs.EOF:
        url = rs.Fields.Item(0).Value or ""
        if url.lower().startswith("file:"):
            out.append(urllib.parse.unquote(url[5:]).replace("/", "\\"))
        rs.MoveNext()
    rs.Close()
    conn.Close()
    return out


def walk_roots(include_home=False):
    """Où chercher en parcourant les dossiers (l'index de Windows ne couvre en général
    que le dossier personnel) : les autres disques, les clés USB, et les dossiers créés
    à la racine du disque de Windows (ex. C:\\Factures)."""
    roots = [HOME] if include_home else []
    for d in drives():
        if d["root"].upper() != SYSTEM_DRIVE:
            roots.append(d["root"])
            continue
        try:
            for name in os.listdir(d["root"]):
                p = os.path.join(d["root"], name)
                if os.path.isdir(p) and is_personal(p):
                    roots.append(p)
        except OSError:
            pass
    return roots


def _walk_one(root, nw, kinds, since_ts, until_ts, deadline, cap=400):
    """Parcourt un disque ou un dossier, noms seulement. Les dossiers de programmes et de
    jeux (qui contiennent des .dll) et les dossiers techniques sont ignorés."""
    exts = set().union(*(KINDS.get(k, set()) for k in kinds)) if kinds else set()
    want_dirs = not kinds or "dossier" in kinds
    out = []
    for cur, dirs, fnames in os.walk(root):
        if time.time() > deadline or len(out) >= cap:
            break
        low_names = {f.lower() for f in fnames}
        if any(f.endswith(".dll") for f in low_names) or low_names & CODE_MARKERS:
            dirs[:] = []  # un programme, un jeu ou un projet de programmation : on n'y entre pas
            continue
        dirs[:] = [d for d in dirs if not d.startswith((".", "$"))
                   and not NOISE.search(os.path.join(cur, d) + os.sep)]
        names = [(f, False) for f in fnames] + ([(d, True) for d in dirs] if want_dirs else [])
        for name, is_dir in names:
            n = _norm(name)
            hits = sum(1 for w in nw if _hit(w, n))
            if nw and not hits:
                continue
            if not is_dir and exts and os.path.splitext(name)[1].lower() not in exts:
                continue
            if is_dir and kinds and "dossier" not in kinds:
                continue
            p = os.path.join(cur, name)
            if since_ts or until_ts:
                try:
                    m = os.path.getmtime(p)
                except OSError:
                    continue
                if (since_ts and m < since_ts) or (until_ts and m > until_ts):
                    continue
            out.append((hits, p))
    return out


def _walk_query(words, kinds, since, until, roots, budget=5.0):
    """Parcourt plusieurs disques en même temps, dans un temps limité."""
    from concurrent.futures import ThreadPoolExecutor

    def ts(day, end=False):
        if not day:
            return 0
        d = datetime.datetime.fromisoformat(day)
        return (d + datetime.timedelta(days=1)).timestamp() if end else d.timestamp()

    nw = [_norm(w) for w in words]
    deadline = time.time() + budget
    found = []
    with ThreadPoolExecutor(max_workers=max(1, min(8, len(roots)))) as pool:
        for part in pool.map(lambda r: _walk_one(r, nw, kinds, ts(since), ts(until, True), deadline), roots):
            found += part
    full = [p for h, p in found if h == len(nw)]  # tous les mots dans le nom
    return full or [p for h, p in sorted(found, key=lambda x: -x[0])]


# Mots qui décrivent le TYPE de fichier (déjà pris en compte par « types ») : s'ils restaient
# dans les mots-clés, « Budget.xlsx » ne serait pas trouvé pour « tableau budget ».
TYPE_WORDS = {_norm(w) for w in """fichier fichiers document documents dossier dossiers tableau tableaux
photo photos image images pdf word excel powerpoint texte video videos musique feuille classeur
bestand bestanden map mappen foto fotos afbeelding tabel ficheiro ficheiros arquivo pasta pastas
imagem imagens planilha folha файл файлы папка папки фото фотография документ таблица
ملف ملفات مجلد صورة صور مستند جدول""".split()}


INDEX = None  # index des noms de fichiers de tous les disques (fileindex.FileIndex)


def start_index():
    """Lance (une fois) la construction de l'index des noms de fichiers en arrière-plan."""
    global INDEX
    if INDEX is None:
        INDEX = fileindex.FileIndex(drives)
        INDEX.start()
    return INDEX


def _ts(day, end=False):
    if not day:
        return 0
    d = datetime.datetime.fromisoformat(day)
    return (d + datetime.timedelta(days=1)).timestamp() if end else d.timestamp()


def _from_names(words, kinds, since, until, any_word):
    """Recherche dans l'index des noms de fichiers de tous les disques."""
    exts = sorted(set().union(*(KINDS.get(k, set()) for k in kinds))) if kinds else []
    want_dirs = not kinds or "dossier" in kinds
    files_ok = not kinds or any(k != "dossier" for k in kinds)
    nw = [_norm(w) for w in words]
    groups = [[w] for w in nw] if any_word and len(nw) > 1 else [nw]
    out = []
    for g in groups:
        for path, _, _, tech in INDEX.search(g, exts, want_dirs, files_ok, _ts(since), _ts(until, True)):
            if tech:
                _TECH_SEEN.add(path.lower())
            out.append(path)
    return out


_TECH_SEEN = set()  # chemins marqués « techniques » par l'index (dossier de programme, de jeu...)


def _penalty(path, tech):
    """Recul dans les résultats : fort pour le code et les fichiers inconnus des dossiers
    techniques ; léger pour une photo ou un document rangé dans un tel dossier (ex. une
    image dans le dossier d'un logiciel : c'est quand même un fichier de la personne)."""
    ext = os.path.splitext(path)[1].lower()
    if ext in CODE_EXTS:
        return 4
    if not tech:
        return 0
    known = any(ext in exts for exts in KINDS.values())
    return 1 if known else 4


def search(words, kinds=(), since="", until="", limit=20):
    """Renvoie les fichiers trouvés, les plus pertinents d'abord.

    Si rien n'est trouvé, on élargit pas à pas : un seul des mots suffit, puis sans la
    date (une facture de mars peut avoir été enregistrée en avril), puis seulement le
    type et la date (les photos s'appellent souvent « IMG_1234.jpg »)."""
    words = [w for w in (words or []) if w and len(w) > 1 and _norm(w) not in TYPE_WORDS][:5]
    kinds = [k for k in (kinds or []) if k in KINDS or k == "dossier"]
    attempts = [(words, since, until, False)]
    if len(words) > 1:
        attempts.append((words, since, until, True))
    if since or until:
        attempts.append((words, "", "", len(words) > 1))
        if kinds and words:
            attempts.append(([], since, until, False))
    from concurrent.futures import ThreadPoolExecutor

    index_ok = True

    def from_index():
        nonlocal index_ok
        try:
            for w, s, u, any_word in attempts:
                found = _index_query(w, kinds, s, u, any_word=any_word)
                if found:
                    return found
        except Exception:
            log.exception("Index de recherche Windows indisponible, parcours des dossiers")
            index_ok = False
        return []

    names_ready = INDEX is not None and INDEX.ready

    def from_drives(include_home):
        if names_ready:  # index des noms de tous les disques : complet et rapide
            for w, s, u, any_word in attempts:
                found = _from_names(w, kinds, s, u, any_word)
                if found:
                    return found
            return []
        roots = walk_roots(include_home)  # tout premier démarrage : parcours rapide
        for w, s, u, _ in attempts:
            found = _walk_query(w, kinds, s, u, roots)
            if found:
                return found
        return []

    # l'index de Windows (contenu du dossier personnel) et les noms de tous les disques en même temps
    with ThreadPoolExecutor(max_workers=2) as pool:
        f_index = pool.submit(from_index)
        f_drives = pool.submit(from_drives, False)
        by_content, by_name = f_index.result(), f_drives.result()
    if not index_ok and not names_ready:  # ni index Windows ni index des noms
        by_name += from_drives(True)
    source = ("Windows" if index_ok else "") + (" + noms" if names_ready else " + parcours")
    content_only = {p.lower() for p in by_content}

    # 1) tri rapide sur le nom seul, 2) détails (taille, dossier lisible) pour les meilleurs
    nw = [_norm(w) for w in words]
    cands, seen = [], set()
    for p in by_content + by_name:
        key = p.lower()
        if key in seen:
            continue
        seen.add(key)
        name = _norm(os.path.basename(p))
        hits = sum(1 for w in nw if _hit(w, name))
        if nw and not hits and key not in content_only:
            continue  # le mot est au milieu d'un autre mot (« resto » dans « face_restore »)
        tech = is_tech(p, key in _TECH_SEEN)
        cands.append((3 * hits - _penalty(p, tech), p, hits, tech))
    cands.sort(key=lambda c: -c[0])
    results = []
    for _, p, hits, tech in cands:
        if len(results) >= limit:
            break
        if not os.path.exists(p) or not is_personal(p):
            continue
        info = describe(p)
        if nw and not hits and (info["kind"] in ("autre", "audio", "video", "dossier") or tech
                                or len(_rel_parts(p)) > 5):
            continue  # trouvé seulement « dedans » un fichier technique ou rangé très loin
        info["tech"] = _penalty(p, tech) >= 4
        info["score"] = 3 * hits + (1 if info["kind"] != "autre" else 0) - _penalty(p, tech)
        results.append(info)
    results.sort(key=lambda r: (-r["score"], -r["mtime"]))
    log.info("Recherche de fichiers (%s) : %d résultats", source, len(results))  # pas les mots cherchés
    return results


# ------------------------------------------- comprendre la demande (IA) ---

PARSE_PROMPT = """La personne cherche un fichier ou un dossier sur son ordinateur. Transforme sa
demande en critères de recherche. Réponds UNIQUEMENT en JSON :
{"mots": ["mots importants du nom ou du contenu du fichier"],
 "types": ["word" | "excel" | "pdf" | "image" | "powerpoint" | "texte" | "audio" | "video" | "dossier"],
 "depuis": "AAAA-MM-JJ ou vide", "jusqua": "AAAA-MM-JJ ou vide"}
Règles :
- "mots" : 1 à 4 mots-clés, dans la langue de la personne, sans les mots inutiles
  (fichier, document, mon, retrouve, cherche, ordinateur...). Garde les noms propres (EDF, Proximus...).
- "types" : seulement si la personne le précise (Word, Excel, tableau, PDF, photo, dossier...). Sinon [].
- "depuis"/"jusqua" : seulement si une date ou une période est donnée. Aujourd'hui : {today}.
Exemple : « ma facture EDF de mars » -> {"mots": ["facture", "EDF"], "types": [], "depuis": "{year}-03-01", "jusqua": "{year}-03-31"}"""


KIND_WORDS = {  # mots qui désignent un type de fichier, dans les 5 langues
    "word": "word docx lettre brief carta письмо رسالة",
    "excel": "excel tableau tabel planilha folha таблица جدول classeur",
    "pdf": "pdf",
    "image": "photo photos image images foto fotos afbeelding imagem imagens фото фотография صورة صور",
    "dossier": "dossier dossiers map mappen pasta pastas папка папки مجلد",
    "video": "video videos vidéo vidéos filmpje видео فيديو",
}
FILLER = {_norm(w) for w in """retrouve retrouver cherche chercher trouve trouver ouvre ouvrir mon ma mes
le la les un une des de du d ou est sont ordinateur pc fichier fichiers document documents ou est
zoek zoeken vind vinden waar mijn het de een bestand bestanden computer van is in op voor met
procura procurar encontra encontrar onde meu minha o a os as um uma ficheiro arquivo computador esta em do da
найди найти где мой моя мои файл файлы компьютер
ابحث أين ملفي ملف ملفات الكمبيوتر عن في""".split()}


def simple_parse(question):
    """Sans IA : mots-clés = les mots de la phrase, moins les mots inutiles ; types
    reconnus par quelques mots (photo, Excel, dossier...). Pas de dates."""
    toks = re.findall(r"\w+", _norm(question))
    kinds = [k for k, ws in KIND_WORDS.items() if any(t in _norm(ws).split() for t in toks)]
    words = [t for t in toks if len(t) > 2 and t not in FILLER and t not in TYPE_WORDS
             and not any(t in _norm(ws).split() for ws in KIND_WORDS.values())]
    return {"mots": words[:4], "types": kinds, "depuis": "", "jusqua": ""}


def parse_request(question):
    from . import llm

    if not llm.enabled():
        return simple_parse(question)

    today = datetime.date.today()
    prompt = PARSE_PROMPT.replace("{today}", today.isoformat()).replace("{year}", str(today.year))
    data = llm.chat_json(prompt, f"Demande de la personne : {question}", max_tokens=200, temperature=0.1)
    words = [str(w) for w in data.get("mots", []) if isinstance(w, (str, int))]
    kinds = [k for k in data.get("types", []) if k in KINDS or k == "dossier"]

    def day(v):
        return v if isinstance(v, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", v) else ""

    return {"mots": words, "types": kinds, "depuis": day(data.get("depuis")), "jusqua": day(data.get("jusqua"))}


# ------------------------------------------------------- présentation ---

class _SHFILEINFOW(ctypes.Structure):
    _fields_ = [("hIcon", wt.HANDLE), ("iIcon", ctypes.c_int), ("dwAttributes", wt.DWORD),
                ("szDisplayName", wt.WCHAR * 260), ("szTypeName", wt.WCHAR * 80)]


def _display_name(path):
    """Nom affiché par Windows : « Pictures » -> « Images », « Downloads » -> « Téléchargements »."""
    info = _SHFILEINFOW()
    if ctypes.windll.shell32.SHGetFileInfoW(path, 0, ctypes.byref(info), ctypes.sizeof(info), 0x200):
        return info.szDisplayName
    return os.path.basename(path)


def _in_home(path):
    home = os.path.realpath(HOME).lower()
    try:
        return os.path.commonpath([os.path.realpath(path).lower(), home]) == home
    except ValueError:  # autre disque
        return False


def _rel_parts(path):
    """Morceaux du chemin à partir du dossier personnel, ou de la racine du disque."""
    base = HOME if _in_home(path) else _drive_of(path)
    return [p for p in os.path.relpath(path, base).split(os.sep) if p and p != "."]


def _friendly_folder(path):
    """« C:\\Users\\Marie\\Pictures\\Vacances » -> « Images › Vacances » ;
    « D:\\Photos\\2025 » -> « Stockage (D:) › Photos » (noms vus dans Windows)."""
    parent = os.path.dirname(path)
    parts = _rel_parts(parent)
    if _in_home(path):
        if not parts:
            return "—"
        parts[0] = _display_name(os.path.join(HOME, parts[0]))
        return " › ".join(parts)
    drive = _display_name(_drive_of(path))  # ex. « Stockage (D:) », « Clé USB (F:) »
    return " › ".join([("🔌 " if is_removable(path) else "") + drive] + parts)


def describe(path):
    st = os.stat(path)
    k = kind_of(path)
    return {"chemin": path, "nom": os.path.basename(path), "kind": k, "icone": ICONS.get(k, "📄"),
            "protege": is_protected(path), "usb": is_removable(path),
            "dossier": _friendly_folder(path), "mtime": st.st_mtime,
            "date": datetime.date.fromtimestamp(st.st_mtime).isoformat(),
            "taille": "" if k == "dossier" else _size(st.st_size)}


def _size(n):
    for unit in ("octets", "Ko", "Mo", "Go"):
        if n < 1024 or unit == "Go":
            return f"{n:.0f} {unit}" if unit == "octets" else f"{n:.1f} {unit}".replace(".", ",")
        n /= 1024


# ---------------------------------------------------------- actions ---

def is_protected(path):
    """Les grands dossiers personnels (Documents, Bureau, Images, Téléchargements, OneDrive...)
    peuvent s'ouvrir, mais jamais être renommés ni supprimés."""
    real = os.path.realpath(path)
    parent = os.path.dirname(real).lower()
    home = os.path.realpath(HOME).lower()
    is_drive_root = real.rstrip("\\").lower() + "\\" == _drive_of(real).lower()
    users_dir = os.path.dirname(home)
    return (parent == home or real.lower() in (home, users_dir) or is_drive_root
            or bool(SYSTEM_AREA.search(real)))


def _check(path, change=False):
    if not path or not os.path.exists(path):
        raise FileNotFoundError(path)
    if not is_personal(path):
        raise PermissionError(f"Hors des dossiers personnels : {path}")
    if change and (is_protected(path) or SYSTEM_AREA.search(os.path.realpath(path))):
        raise PermissionError(f"Dossier principal ou système protégé : {path}")


def open_file(path):
    _check(path)
    os.startfile(path)


def reveal(path):
    """Ouvre l'Explorateur sur le dossier, avec le fichier sélectionné."""
    _check(path)
    subprocess.Popen(["explorer.exe", "/select,", path])


def print_file(path):
    _check(path)
    os.startfile(path, "print")


def rename(path, new_name):
    """Renomme en gardant l'extension ; refuse les caractères interdits et les doublons."""
    _check(path, change=True)
    new_name = (new_name or "").strip().strip(".")
    if not new_name or re.search(r'[\\/:*?"<>|]', new_name):
        raise ValueError("nom invalide")
    ext = "" if os.path.isdir(path) else os.path.splitext(path)[1]
    if ext and not new_name.lower().endswith(ext.lower()):
        new_name += ext
    target = os.path.join(os.path.dirname(path), new_name)
    if os.path.exists(target):
        raise FileExistsError(target)
    os.rename(path, target)
    return target


# --- corbeille : SHFileOperation avec FOF_ALLOWUNDO (comme la touche Suppr) ---

class _SHFILEOPSTRUCTW(ctypes.Structure):
    _fields_ = [("hwnd", wt.HWND), ("wFunc", wt.UINT), ("pFrom", wt.LPCWSTR), ("pTo", wt.LPCWSTR),
                ("fFlags", ctypes.c_ushort), ("fAnyOperationsAborted", wt.BOOL),
                ("hNameMappings", ctypes.c_void_p), ("lpszProgressTitle", wt.LPCWSTR)]


class NoRecycleBin(Exception):
    """Suppression refusée : pas de corbeille sur ce support (clé USB, carte SD)."""


FO_DELETE = 3
FOF_SILENT, FOF_NOCONFIRMATION, FOF_ALLOWUNDO, FOF_NOERRORUI = 0x4, 0x10, 0x40, 0x400


def to_recycle_bin(path):
    """Met à la corbeille (récupérable), jamais de suppression définitive."""
    _check(path, change=True)
    if is_removable(path):
        # une clé USB n'a pas de corbeille : Windows effacerait définitivement
        raise NoRecycleBin(path)
    op = _SHFILEOPSTRUCTW(wFunc=FO_DELETE, pFrom=os.path.abspath(path) + "\0\0",
                          fFlags=FOF_ALLOWUNDO | FOF_NOCONFIRMATION | FOF_SILENT | FOF_NOERRORUI)
    rc = ctypes.windll.shell32.SHFileOperationW(ctypes.byref(op))
    if rc != 0 or op.fAnyOperationsAborted or os.path.exists(path):
        raise OSError(f"Mise à la corbeille impossible (code {rc})")
    log.info("Mis à la corbeille : %s", path)


def restore_from_recycle_bin(original):
    """« Annuler » : remet en place le dernier élément supprimé à cet endroit.
    La corbeille garde chaque élément sous deux fichiers : $I... (infos : chemin
    d'origine) et $R... (le contenu). On remet $R à sa place et on efface $I."""
    if os.path.exists(original):
        raise FileExistsError(original)
    drive = os.path.splitdrive(os.path.abspath(original))[0] or "C:"
    best = None
    for info in glob.glob(os.path.join(drive + "\\", "$Recycle.Bin", "*", "$I*")):
        try:
            with open(info, "rb") as f:
                data = f.read()
            version = int.from_bytes(data[0:8], "little")
            deleted = int.from_bytes(data[16:24], "little")
            if version == 2:
                n = int.from_bytes(data[24:28], "little")
                name = data[28:28 + 2 * n].decode("utf-16-le").rstrip("\0")
            else:
                name = data[24:24 + 520].decode("utf-16-le").split("\0")[0]
        except Exception:
            continue
        if os.path.normcase(name) == os.path.normcase(os.path.abspath(original)):
            if best is None or deleted > best[0]:
                best = (deleted, info)
    if not best:
        raise FileNotFoundError(f"Introuvable dans la corbeille : {original}")
    info = best[1]
    content = os.path.join(os.path.dirname(info), "$R" + os.path.basename(info)[2:])
    shutil.move(content, original)
    os.remove(info)
    log.info("Restauré depuis la corbeille : %s", original)
