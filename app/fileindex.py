"""Index des noms de fichiers de TOUS les disques (sur le principe du logiciel « Everything »).

L'index de Windows ne couvre en général que le dossier personnel. Pour retrouver un
fichier « perdu » n'importe où (autre disque, clé USB, dossier à la racine...), l'assistant
parcourt une fois tous les disques en arrière-plan et garde la liste des noms dans une
petite base SQLite. La recherche y est ensuite complète et quasi instantanée.

- Construit au démarrage, puis refait toutes les 6 heures (et à chaque nouvelle clé USB).
- Seuls les dossiers des AUTRES utilisateurs du PC sont exclus (vie privée), ainsi que la
  corbeille et les dossiers internes de Windows sans intérêt (WinSxS...).
- Les dossiers de programmes, jeux et projets de programmation sont gardés, mais marqués
  « techniques » pour passer après les documents dans les résultats.
"""
import logging
import os
import re
import sqlite3
import threading
import time
import unicodedata

log = logging.getLogger("fileindex")

DB_DIR = os.path.join(os.environ.get("LOCALAPPDATA", os.path.expanduser("~")), "MonAssistant")
DB = os.path.join(DB_DIR, "fichiers.db")
REFRESH = 6 * 3600
HOME = os.path.expanduser("~")

SKIP_NAMES = {"$recycle.bin", "system volume information", "winsxs", "$winreagent", "$sysreset",
              "$windows.~bt", "$windows.~ws", "config.msi"}
TECH_PATH = re.compile(r"^[a-z]:\\(windows|program files|program files \(x86\)|programdata)(\\|$)"
                       r"|\\appdata\\|\\(steamapps|node_modules|site-packages|\.venv|venv|\.git|__pycache__)(\\|$)", re.I)
CODE_MARKERS = {"package.json", "pyproject.toml", "setup.py", "requirements.txt", "cargo.toml",
                "pom.xml", "build.gradle", "makefile", "cmakelists.txt", "__init__.py", ".gitignore"}


def norm(text):
    text = unicodedata.normalize("NFD", (text or "").lower())
    return "".join(ch for ch in text if unicodedata.category(ch) != "Mn")


def other_users_dirs():
    """Profils des autres utilisateurs du PC : jamais parcourus ni montrés."""
    users = os.path.dirname(os.path.realpath(HOME))
    out = set()
    try:
        for name in os.listdir(users):
            p = os.path.join(users, name)
            if os.path.isdir(p) and os.path.normcase(p) != os.path.normcase(os.path.realpath(HOME)) \
                    and name.lower() != "public":
                out.add(os.path.normcase(p))
    except OSError:
        pass
    return out


def in_other_user(path, others=None):
    p = os.path.normcase(os.path.realpath(path))
    return any(p == o or p.startswith(o + os.sep) for o in (others or other_users_dirs()))


class FileIndex:
    def __init__(self, drives_fn):
        self._drives_fn = drives_fn  # renvoie [{"root": "D:\\", "usb": bool}, ...]
        self.ready = os.path.exists(DB)
        self.building = False
        self.count = 0
        self._lock = threading.Lock()
        self._known_drives = set()

    # ------------------------------------------------------------ construction ---
    def start(self):
        threading.Thread(target=self._loop, daemon=True, name="index-fichiers").start()

    def _loop(self):
        while True:
            drives = {d["root"] for d in self._drives_fn()}
            age = time.time() - os.path.getmtime(DB) if os.path.exists(DB) else REFRESH
            if age >= REFRESH or drives != self._known_drives and self._known_drives:
                self.build()
            else:
                self.ready = True
            self._known_drives = drives
            # vérifie toutes les minutes si une clé USB a été branchée
            for _ in range(60):
                time.sleep(60 if self.ready else 5)
                if {d["root"] for d in self._drives_fn()} != self._known_drives:
                    break

    def build(self):
        if self.building:
            return
        self.building = True
        t0 = time.time()
        os.makedirs(DB_DIR, exist_ok=True)
        tmp = DB + ".tmp"
        if os.path.exists(tmp):
            os.remove(tmp)
        con = sqlite3.connect(tmp)
        con.execute("PRAGMA journal_mode=OFF")
        con.execute("PRAGMA synchronous=OFF")
        con.execute("CREATE TABLE f (path TEXT, nom TEXT, dossier INTEGER, mtime REAL, tech INTEGER)")
        others = other_users_dirs()
        batch, n = [], 0
        for d in self._drives_fn():
            for row in self._crawl(d["root"], others):
                batch.append(row)
                if len(batch) >= 5000:
                    con.executemany("INSERT INTO f VALUES (?,?,?,?,?)", batch)
                    n += len(batch)
                    batch = []
                    time.sleep(0.005)  # laisse respirer le PC (G8)
        if batch:
            con.executemany("INSERT INTO f VALUES (?,?,?,?,?)", batch)
            n += len(batch)
        con.commit()
        con.close()
        with self._lock:
            os.replace(tmp, DB)
        self.count, self.ready, self.building = n, True, False
        log.info("Index des fichiers : %d éléments en %.0f s", n, time.time() - t0)

    @staticmethod
    def _crawl(root, others):
        stack = [(root, bool(TECH_PATH.search(root)))]
        while stack:
            folder, tech = stack.pop()
            try:
                entries = list(os.scandir(folder))
            except (PermissionError, FileNotFoundError, OSError):
                continue
            names = {e.name.lower() for e in entries}
            if not tech and (names & CODE_MARKERS or any(x.endswith(".dll") for x in names)):
                tech = True  # programme, jeu ou projet de programmation
            for e in entries:
                low = e.name.lower()
                try:
                    is_dir = e.is_dir(follow_symlinks=False)
                    if e.is_symlink() or (is_dir and os.path.isjunction(e.path)):
                        continue  # liens : évite les boucles et les doublons
                    mtime = e.stat(follow_symlinks=False).st_mtime
                except OSError:
                    continue
                if is_dir:
                    if low in SKIP_NAMES or os.path.normcase(e.path) in others:
                        continue
                    stack.append((e.path, tech or bool(TECH_PATH.search(e.path + "\\"))))
                yield (e.path, norm(e.name), int(is_dir), mtime, int(tech))

    # -------------------------------------------------------------- recherche ---
    def search(self, words, exts=(), want_dirs=True, files_ok=True, since=0, until=0, limit=400):
        """Noms contenant tous les mots (déjà normalisés). Documents d'abord, puis les plus récents."""
        if not self.ready or not os.path.exists(DB):
            return []
        sql, args = ["SELECT path, dossier, mtime, tech FROM f WHERE 1"], []
        for w in words:
            sql.append("AND nom LIKE ?")
            args.append(f"%{w}%")
        kinds = []
        if files_ok:
            if exts:
                kinds.append("(dossier = 0 AND (" + " OR ".join("nom LIKE ?" for _ in exts) + "))")
                args += [f"%{e}" for e in exts]
            else:
                kinds.append("dossier = 0")
        if want_dirs:
            kinds.append("dossier = 1")
        if kinds:
            sql.append("AND (" + " OR ".join(kinds) + ")")
        if since:
            sql.append("AND mtime >= ?")
            args.append(since)
        if until:
            sql.append("AND mtime <= ?")
            args.append(until)
        sql.append("ORDER BY tech, mtime DESC LIMIT ?")
        args.append(limit)
        with self._lock:
            con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
            try:
                return con.execute(" ".join(sql), args).fetchall()
            finally:
                con.close()
