# -*- coding: utf-8 -*-
"""`harnais repetitions` — ce qu'un agent refait d'une session à l'autre, et qui
pourrait devenir un outil rangé dans son projet.

POURQUOI (mesuré le 16/12/2026 sur un poste, 70 dossiers de transcripts, 30 jours) :
9 124 scripts écrits à la volée, environ 3,4 M de jetons écrits ; 43 % d'entre eux
refont ce que fait l'outil Edit. Chaque session repart de zéro : la répétition ne
se voit qu'entre les sessions, donc aucune session ne la voit.

CE QU'IL LIT : les transcripts (`~/.claude/projects/<clé>/*.jsonl`), en lecture
seule. Il n'écrit rien.

CE QU'IL MONTRE : la FORME d'un geste, jamais son contenu — les modules importés,
les fonctions et méthodes connues qu'il appelle, les commandes et leurs options.
Les chaînes, chemins, nombres et noms propres au projet n'en sortent pas.
`--extrait` ajoute le début du script, chaînes et nombres remplacés : réservé à un
seul dossier, pour l'agent qui relit ses propres gestes.

CINQ FAMILLES DE GESTES :
  script       le même script (aux chaînes et nombres près), réécrit
  famille      des scripts qui diffèrent, mais appellent les mêmes choses dans le même
               ordre, sur le même type de fichier
  commande     une commande à plusieurs étapes, refaite
  outil        un connecteur appelé encore et encore, une capture d'écran relue
  enchainement trois gestes qui se suivent, dans le même ordre, plusieurs fois

Chaque geste dit sur quoi il porte : le type du fichier (`*.json`, `visual.json`,
`*.tmdl`, « capture d'écran »), jamais son nom ni son chemin.

Un geste devient candidat quand il revient dans `--sessions` sessions (3), ou
`--fois` fois (10) : un agent qui tient une seule longue session se répète sans
jamais changer de session.
La décision d'en faire un outil revient à l'agent et à son humain : le veilleur ne
range rien.

    harnais repetitions                    ce dossier, 30 jours
    harnais repetitions DOSSIER --jours 14
    harnais repetitions --tous             tous les dossiers de transcripts du poste
    harnais repetitions --sessions 5 --fois 20 --max 20
    harnais repetitions --json             la même lecture, pour un programme
    harnais repetitions --extrait          le début de chaque script (un dossier seul)
"""
import collections
import datetime
import glob
import hashlib
import json
import os
import re

import socle

JOURS = 30
SESSIONS = 3
MAX = 15
FOIS = 10
# Une image versée au contexte coûte environ 1 600 jetons, quelle que soit sa taille encodée.
IMAGE_JETONS = 1600
# Un caractère vaut à peu près 0,29 jeton sur ce genre de texte (code, commandes).
CAR_PAR_JETON = 3.5

# ── la forme d'un script ────────────────────────────────────────────────────────

_HEREDOC = re.compile(
    r"\b(python[\w.]*|py|node|deno|ruby|perl)\b[^\n]*?<<-?\s*['\"]?(\w+)['\"]?[^\n]*\n(.*?)\n\s*\2\b",
    re.S)
_MOINS_C = re.compile(r"\b(python[\w.]*|py)\s+(?:-\w+\s+)*-c\s+(\"(?:[^\"\\]|\\.)*\"|'[^']*')", re.S)
_CHAINES = re.compile(
    r"[rbfuRBFU]{0,2}(\"\"\"[\s\S]*?\"\"\"|'''[\s\S]*?'''|\"(?:[^\"\\\n]|\\.)*\"|'(?:[^'\\\n]|\\.)*')")
_COMMENTAIRE = re.compile(r"(?m)^\s*#.*$|\s#\s.*$")
_NOMBRES = re.compile(r"\b\d+(?:\.\d+)?\b")
_APPEL = re.compile(r"(\.?[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*)\s*\(")
_IMPORT = re.compile(r"(?m)^\s*(?:from\s+([\w.]+)\s+import|import\s+([\w., ]+))")

# Méthodes assez génériques pour dire ce que fait un script sans rien dire du projet.
METHODES = {
    "read", "read_text", "read_bytes", "write", "write_text", "write_bytes", "readlines",
    "replace", "sub", "subn", "search", "findall", "finditer", "match", "fullmatch",
    "split", "rsplit", "splitlines", "join", "strip", "load", "loads", "dump", "dumps",
    "get", "items", "keys", "values", "append", "extend", "update", "sort", "glob",
    "rglob", "walk", "listdir", "scandir", "exists", "is_file", "is_dir", "mkdir",
    "makedirs", "run", "check_output", "Popen", "urlopen", "Request", "connect",
    "execute", "fetchall", "fetchone", "copy", "copy2", "copytree", "move", "rmtree",
    "remove", "unlink", "rename", "getmtime", "stat", "startswith", "endswith", "count",
    "most_common", "Counter", "defaultdict", "loads", "DictReader", "reader", "writer",
    "writerow", "writerows", "read_csv", "read_excel", "to_csv", "to_excel",
    "load_workbook", "iter_rows", "decode", "encode", "hexdigest", "sha1", "sha256",
    "md5", "now", "strftime", "strptime", "fromisoformat", "relpath", "abspath",
    "dirname", "basename", "expanduser", "getenv",
}
# Fonctions de base qu'on garde : elles disent le geste. Les autres (print, len…) non.
BASES = {"open", "sorted", "exec", "eval", "compile", "input", "__import__"}

ECRIT = {".write", ".write_text", ".write_bytes", "json.dump", "shutil.copy",
         "shutil.copy2", "shutil.move", "os.replace", "os.rename", ".writerow",
         ".writerows", ".to_csv", ".to_excel", ".rename", ".mkdir", "os.makedirs",
         ".copy", ".copy2", ".move"}
LIT = {"open", ".read", ".read_text", ".readlines", "json.load", ".load"}
MODIFIE = {".replace", ".sub", ".subn", "re.sub", "re.subn"}
INVENTAIRE = {"glob.glob", "os.walk", "os.listdir", "os.scandir", ".glob", ".rglob",
              ".walk", ".listdir", ".scandir", "glob.iglob"}
APPEL_EXTERNE = {"subprocess.run", "subprocess.check_output", "subprocess.Popen",
                 "urllib.request.urlopen", ".urlopen", ".connect", ".execute", ".run",
                 ".check_output", ".Popen", "requests.get", "requests.post"}
CHERCHE = {"re.search", "re.findall", "re.finditer", "re.match", ".search", ".findall",
           ".finditer"}


def sans_chaines(code):
    """Le code, chaînes remplacées par S, commentaires ôtés, lignes gardées."""
    code = _CHAINES.sub("S", code)
    return _COMMENTAIRE.sub("", code)


def normalise(code):
    """La forme comparée : sans chaînes ni nombres, blancs fondus."""
    return re.sub(r"\s+", " ", _NOMBRES.sub("N", sans_chaines(code))).strip()


def signature(code):
    """(modules importés, appels connus dans l'ordre) — rien de propre au projet."""
    nu = sans_chaines(code)
    modules = []
    for de, imp in _IMPORT.findall(nu):
        for m in ([de] if de else imp.split(",")):
            m = m.strip().split(" ")[0].split(".")[0]
            if m and m not in modules:
                modules.append(m)
    appels = []
    for nom in _APPEL.findall(nu):
        parts = nom.split(".")
        if parts[0] == "":  # une méthode enchaînée : `open(p).read()`
            parts = parts[1:]
            if parts[-1] in METHODES:
                vu = "." + parts[-1]
                if vu not in appels:
                    appels.append(vu)
            continue
        if len(parts) > 1 and parts[0] in modules:
            vu = parts[0] + "." + parts[-1]
        elif len(parts) > 1 and parts[-1] in METHODES:
            vu = "." + parts[-1]
        elif len(parts) == 1 and (nom in BASES or nom in METHODES and nom[0].isupper()):
            vu = nom
        else:
            continue
        if vu not in appels:
            appels.append(vu)
    return modules, appels


def categorie(appels):
    a = set(appels)
    if a & MODIFIE and a & ECRIT:
        return "retouche de fichier (le travail de l'outil Edit)"
    if a & ECRIT:
        return "écriture de fichiers"
    if a & APPEL_EXTERNE:
        return "appel d'un programme ou d'un service"
    if a & INVENTAIRE:
        return "inventaire de fichiers"
    if a & {"json.load", "json.loads", ".load", ".loads"}:
        return "lecture de JSON"
    if a & CHERCHE:
        return "recherche dans du texte"
    if a & LIT:
        return "lecture de fichiers"
    return "calcul"


def scripts_de(commande):
    """[(langage, corps)] des scripts écrits dans une commande, et la commande sans eux."""
    trouves = []

    def _garde(m):
        trouves.append((m.group(1).split(".")[0], m.group(3)))
        return m.group(1) + " <<S"

    reste = _HEREDOC.sub(_garde, commande)

    def _garde_c(m):
        corps = m.group(2)[1:-1]
        if len(corps) >= 40:  # une ligne courte n'est pas un script qu'on range
            trouves.append(("python", corps))
        return m.group(1) + " -c S"

    reste = _MOINS_C.sub(_garde_c, reste)
    return trouves, reste


# ── la forme d'une commande ─────────────────────────────────────────────────────

SOUS = {"git", "npm", "pnpm", "npx", "yarn", "harnais", "gh", "glab", "docker", "uv",
        "pip", "claude", "dotnet", "kubectl", "aws", "az", "gcloud", "bq", "terraform",
        "cargo", "go", "make", "winget", "brew"}
_CORPS = re.compile(r"<<-?\s*['\"]?(\w+)['\"]?([^\n]*)\n.*?\n\s*\1\b", re.S)
_SAUTE = re.compile(r"^(cd|pushd|popd|Set-Location|export|set|unset|#|\$\w+\s*=|\w+=\S)")


def _etape(texte):
    mots = texte.split()
    if not mots:
        return ""
    t = os.path.basename(mots[0].strip("\"'&")).replace(".exe", "")
    garde = [t]
    if t in SOUS and len(mots) > 1 and not mots[1].startswith("-") and mots[1] != "S":
        garde.append(mots[1])
    for m in mots[1:]:
        if re.match(r"^--?[A-Za-z][\w-]*", m):
            o = re.match(r"^--?[A-Za-z][\w-]*", m).group(0)
            if o not in garde:
                garde.append(o)
    return " ".join(garde)


def forme_commande(commande):
    """La forme d'une commande à plusieurs étapes, ou None pour un geste simple."""
    # Le corps d'un heredoc (message de commit, fichier écrit) n'est pas une étape.
    nu = _CORPS.sub(r"<<S\2", commande)
    # Une chaîne de commande peut tenir sur plusieurs lignes (un message de commit).
    nu = re.sub(r"\"(?:[^\"\\]|\\.)*\"|'[^']*'", "S", nu)
    segments = []
    for seg in re.split(r"&&|\|\||;|\n", nu):
        seg = seg.strip()
        if not seg or _SAUTE.match(seg):
            continue
        etapes = [e for e in (_etape(x) for x in seg.split("|")) if e]
        if etapes:
            segments.append(" | ".join(etapes))
    if len(segments) < 2 and not any("|" in s for s in segments):
        return None
    return " ; ".join(segments)


# ── la lecture des transcripts ──────────────────────────────────────────────────

def racine_transcripts():
    return os.environ.get("HARNAIS_TRANSCRIPTS") or os.path.join(
        socle.maison(), ".claude", "projects")


def dossiers(dossier=None, tous=False):
    r = racine_transcripts()
    if tous:
        return sorted(d for d in glob.glob(os.path.join(r, "*")) if os.path.isdir(d))
    return [os.path.join(r, socle.cle_memoire(os.path.realpath(dossier or os.getcwd())))]


def noms_courts(cles):
    """{clé: nom lisible} — le plus long début de clé (coupé à un tiret) que portent
    les trois cinquièmes des dossiers est ôté : il ne dit que le chemin commun."""
    if len(cles) < 2:
        return {c: c for c in cles}
    meilleur = ""
    for c in cles:
        for i, ch in enumerate(c):
            p = c[:i + 1]
            if ch == "-" and len(p) > len(meilleur) and \
                    sum(1 for x in cles if x.startswith(p)) >= 0.6 * len(cles):
                meilleur = p
    return {c: (c[len(meilleur):] if c.startswith(meilleur) and c[len(meilleur):] else c)
            for c in cles}


def _geste():
    return {"fois": 0, "sessions": set(), "agents": set(), "ecrit": 0, "lu": 0,
            "categorie": "", "forme": "", "extrait": []}


# ── sur quoi porte un geste : le type du fichier, jamais son nom ────────────────

# Les noms que fixe un format public : ils disent l'objet sans rien dire du projet.
NOMS_DE_FORMAT = {
    "visual.json", "page.json", "pages.json", "report.json", "definition.pbir",
    "definition.pbism", "model.tmdl", "database.tmdl", "relationships.tmdl",
    "expressions.tmdl", "item.metadata.json", "diagramlayout.json", "package.json",
    "settings.json", "settings.local.json", "pyproject.toml", "dockerfile", "makefile",
    "claude.md", "skill.md", "plugin.json", "hooks.json",
}
IMAGES = (".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp")
EXTENSIONS = {
    "json", "jsonl", "md", "txt", "csv", "tsv", "xlsx", "xls", "py", "js", "mjs", "ts",
    "tsx", "jsx", "html", "css", "yml", "yaml", "toml", "ini", "cfg", "xml", "sql", "dax",
    "tmdl", "pbir", "pbip", "pbix", "pbism", "ps1", "sh", "png", "jpg", "jpeg", "svg",
    "pdf", "docx", "pptx", "log", "rs", "go", "java", "kt", "swift", "vue", "parquet",
}
_CHEMIN = re.compile(r"[\w.\-/\\:~$]*[\w\-]\.([A-Za-z][A-Za-z0-9]{0,6})\b")
# Ce que les gestes de l'app coûtent sans rien dire du travail : ni geste ni enchaînement.
APP = ("mcp__ccd_", "ToolSearch", "TaskCreate", "TaskUpdate", "TaskList", "TaskGet",
       "TodoWrite", "ListAgents")


def objet(chemin):
    """Le type d'un fichier : un nom fixé par son format, ou son extension."""
    p = str(chemin).replace("\\", "/")
    bas = p.rsplit("/", 1)[-1].lower()
    if bas in NOMS_DE_FORMAT:
        return bas
    if ".report/" in p.lower():
        return "rapport Power BI (" + (os.path.splitext(bas)[1] or bas) + ")"
    if ".semanticmodel/" in p.lower():
        return "modèle Power BI (" + (os.path.splitext(bas)[1] or bas) + ")"
    if bas.endswith(IMAGES):
        return "capture d'écran"
    ext = os.path.splitext(bas)[1]
    return "*" + ext if ext else ""


def objets_dans(texte):
    """Les types des fichiers que nomme un texte (une commande, un script) : 3 au plus."""
    vus = []
    for m in _CHEMIN.finditer(texte):
        o = objet(m.group(0))
        # `os.path` ou `json.load` ne sont pas des fichiers : seules comptent les
        # extensions connues et les noms de format.
        if o.startswith("*.") and o[2:].lower() not in EXTENSIONS:
            continue
        if o and o not in vus:
            vus.append(o)
    return sorted(vus)[:3]


def _sur(objets):
    return (" sur " + ", ".join(objets)) if objets else ""


def lit(liste, jours=JOURS):
    """{(famille, clé): geste} et les totaux, sur `jours` jours."""
    depuis = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=jours)
    borne = depuis.strftime("%Y-%m-%dT%H:%M:%S")
    gestes = collections.defaultdict(_geste)
    totaux = collections.Counter()
    noms = noms_courts([os.path.basename(d) for d in liste])
    deja = set()
    for d in liste:
        agent = noms[os.path.basename(d)]
        for f in glob.glob(os.path.join(d, "*.jsonl")):
            try:
                if os.path.getmtime(f) < depuis.timestamp():
                    continue
                session = os.path.basename(f)
                ids, fil = {}, []
                with open(f, encoding="utf-8", errors="replace") as h:
                    for ligne in h:
                        if '"tool_use"' not in ligne and '"tool_result"' not in ligne:
                            continue
                        try:
                            e = json.loads(ligne)
                        except ValueError:
                            continue
                        if not isinstance(e, dict) or str(e.get("timestamp", "")) < borne:
                            continue
                        m = e.get("message")
                        for b in (m.get("content") if isinstance(m, dict) else None) or []:
                            if not isinstance(b, dict):
                                continue
                            if b.get("type") == "tool_use":
                                # Une session ouverte depuis une autre recopie son
                                # historique (mesuré : 38 % des appels d'un poste) :
                                # un appel ne compte qu'une fois, sous son identifiant.
                                if b.get("id") in deja:
                                    totaux["copies"] += 1
                                    continue
                                if b.get("id"):
                                    deja.add(b.get("id"))
                                cles = _un_appel(b, gestes, totaux, session, agent, fil)
                                if cles:
                                    ids[b.get("id")] = cles
                            elif b.get("type") == "tool_result" and b.get("tool_use_id") in ids:
                                n = _taille_lue(b.get("content"))
                                for c in ids[b.get("tool_use_id")]:
                                    gestes[c]["lu"] += n
            except OSError:
                continue
    return gestes, totaux


def _compte(g, session, agent, taille):
    g["fois"] += 1
    g["sessions"].add(session)
    g["agents"].add(agent)
    g["ecrit"] += taille


def _taille_lue(t):
    """Ce qu'un résultat verse au contexte, en caractères. Une image ne se compte pas
    à la longueur de son encodage : environ IMAGE_JETONS jetons chacune."""
    if t is None:
        return 0
    if isinstance(t, list):
        images = sum(1 for x in t if isinstance(x, dict) and x.get("type") == "image")
        texte = [x for x in t if not (isinstance(x, dict) and x.get("type") == "image")]
        return int(images * IMAGE_JETONS * CAR_PAR_JETON) + len(json.dumps(texte, ensure_ascii=False))
    return len(json.dumps(t, ensure_ascii=False))


def _connecteur(nom, entree):
    """`mcp__serveur__outil` → « serveur : outil (opération) ». Un serveur nommé par un
    identifiant opaque devient « connecteur »."""
    parts = nom.split("__")
    serveur = parts[1] if len(parts) > 2 else nom
    if re.match(r"^[0-9a-f]{8}-", serveur):
        serveur = "connecteur"
    outil = parts[-1] if len(parts) > 2 else ""
    op = entree.get("operation") if isinstance(entree.get("operation"), str) else ""
    return serveur + " : " + outil + (" (" + op + ")" if op else "")


def _un_appel(b, gestes, totaux, session, agent, fil=None):
    nom, entree = b.get("name", ""), b.get("input") or {}
    if nom.startswith(APP):
        return []
    scripts, reste, cles, etiquette = [], None, [], None
    if nom in ("Bash", "PowerShell") and isinstance(entree.get("command"), str):
        scripts, reste = scripts_de(entree["command"])
    elif nom == "Write" and isinstance(entree.get("content"), str):
        chemin = str(entree.get("file_path", "")).replace("\\", "/").lower()
        # Un script jetable : écrit dans un dossier temporaire, pas dans le projet.
        if chemin.endswith((".py", ".js", ".mjs", ".ps1")) and re.search(
                r"/(scratchpad|temp|tmp)/", chemin):
            scripts = [("script", entree["content"])]
        else:
            etiquette = "Write " + (objet(entree.get("file_path", "")) or "fichier")
    elif nom.startswith("mcp__"):
        # Un connecteur appelé encore et encore : un outil, ou un lot, à ranger.
        etiquette = "connecteur " + _connecteur(nom, entree)
        k = ("outil", etiquette)
        g = gestes[k]
        if not g["fois"]:
            g["categorie"], g["forme"] = "appel d'un connecteur", _connecteur(nom, entree)
        _compte(g, session, agent, len(json.dumps(entree, ensure_ascii=False)))
        cles.append(k)
        totaux["connecteurs"] += 1
    elif nom == "Read" and objet(entree.get("file_path", "")) == "capture d'écran":
        etiquette = "lecture d'une capture d'écran"
        k = ("outil", etiquette)
        g = gestes[k]
        if not g["fois"]:
            g["categorie"] = g["forme"] = etiquette
        _compte(g, session, agent, 0)
        cles.append(k)
        totaux["captures"] += 1
    elif nom in ("Read", "Edit", "MultiEdit", "Glob", "Grep"):
        cible = entree.get("file_path") or entree.get("path") or entree.get("pattern") or ""
        etiquette = nom + " " + (objet(cible) or "fichier")
    else:
        etiquette = nom
    for _lang, corps in scripts:
        totaux["scripts"] += 1
        totaux["car_scripts"] += len(corps)
        n = normalise(corps)
        modules, appels = signature(corps)
        cat = categorie(appels)
        sur = objets_dans(corps)
        totaux["cat:" + cat] += 1
        totaux["car:" + cat] += len(corps)
        k = ("script", hashlib.sha1(n.encode("utf-8")).hexdigest())
        g = gestes[k]
        if g["fois"]:
            totaux["reecrits"] += 1
            totaux["car_reecrits"] += len(corps)
        else:
            g["categorie"] = cat + _sur(sur)
            g["forme"] = _forme_script(modules, appels)
            g["extrait"] = [l.rstrip()[:100] for l in _NOMBRES.sub("N", sans_chaines(corps)).splitlines()
                            if l.strip()][:6]
        _compte(g, session, agent, len(corps))
        cles.append(k)
        if len(appels) >= 2:
            # Le même geste sur un autre objet est un autre geste : lire des visuels
            # de rapport n'est pas lire un fichier de réglages.
            kf = ("famille", " ".join(modules) + "|" + " ".join(appels[:14]) + "|" + " ".join(sur))
            gf = gestes[kf]
            if not gf["fois"]:
                gf["categorie"], gf["forme"] = cat + _sur(sur), _forme_script(modules, appels)
            _compte(gf, session, agent, len(corps))
            cles.append(kf)
        etiquette = "script " + cat.split(" (")[0] + _sur(sur)
    if reste is not None:
        totaux["commandes"] += 1
        forme = forme_commande(reste)
        sur = objets_dans(_CORPS.sub("", entree["command"])) if not scripts else []
        if forme:
            k = ("commande", forme + _sur(sur))
            g = gestes[k]
            if not g["fois"]:
                g["categorie"], g["forme"] = "commande à plusieurs étapes" + _sur(sur), forme
            _compte(g, session, agent, len(entree.get("command", "")))
            cles.append(k)
        if not scripts:
            premier = (forme or _etape(_CHAINES.sub("S", reste).split("\n")[0])).split(" ; ")[0]
            etiquette = "commande " + " ".join(premier.split()[:2]) + _sur(sur)
    if fil is not None and etiquette:
        fil.append(etiquette)
        trio = fil[-3:]
        # Un enchaînement ne compte que s'il porte un geste qu'un outil pourrait faire :
        # trois lectures de suite ne sont qu'une lecture.
        if len(trio) == 3 and any(t.startswith(("script", "commande", "connecteur", "lecture d'une"))
                                  for t in trio):
            k = ("enchainement", " → ".join(trio))
            g = gestes[k]
            if not g["fois"]:
                g["categorie"], g["forme"] = "trois gestes de suite", " → ".join(trio)
            _compte(g, session, agent, 0)
            cles.append(k)
    return cles


def _forme_script(modules, appels):
    m = ", ".join(modules) or "aucun module"
    a = " → ".join(appels[:14]) or "aucun appel connu"
    return "importe " + m + " ; appelle " + a


# ── le rapport ──────────────────────────────────────────────────────────────────

def candidats(gestes, sessions=SESSIONS, fois=FOIS):
    """Les gestes revenus dans `sessions` sessions, ou `fois` fois dans une même suite de
    sessions (un agent qui tient une seule longue session répète sans jamais changer de
    session), du plus coûteux au moins.
    Le coût : ce qui a été réécrit (toutes les fois sauf la première), plus ce que
    les résultats ont versé au contexte."""
    out = []
    for (famille, cle), g in gestes.items():
        if len(g["sessions"]) < sessions and g["fois"] < fois:
            continue
        moyenne = g["ecrit"] / g["fois"] if g["fois"] else 0
        reecrit = g["ecrit"] - moyenne
        out.append({
            "famille": famille, "categorie": g["categorie"], "forme": g["forme"],
            "fois": g["fois"], "sessions": len(g["sessions"]),
            "agents": sorted(g["agents"]),
            "jetons_reecrits": int(reecrit / CAR_PAR_JETON),
            "jetons_lus": int(g["lu"] / CAR_PAR_JETON),
            "extrait": g["extrait"],
        })
    out.sort(key=lambda c: (-(c["jetons_reecrits"] + c["jetons_lus"] // 5), -c["sessions"]))
    return out


def _texte(cands, totaux, n_dossiers, jours, sessions, maxi, extrait, fois=FOIS):
    l = []
    s, r = totaux["scripts"], totaux["reecrits"]
    l.append("Veilleur de répétitions — %d jours, %d dossier(s) de transcripts" % (jours, n_dossiers))
    l.append("  scripts écrits à la volée : %d (~%d k jetons écrits), dont %d réécrits à l'identique"
             " aux chaînes près (~%d k jetons)" % (
                 s, totaux["car_scripts"] / CAR_PAR_JETON / 1000, r,
                 totaux["car_reecrits"] / CAR_PAR_JETON / 1000))
    cats = sorted(((k[4:], v) for k, v in totaux.items() if k.startswith("cat:")), key=lambda x: -x[1])
    if s:
        l.append("  ce qu'ils font :")
        for k, v in cats[:7]:
            l.append("    %-50s %5d scripts (%2d %%), ~%d k jetons écrits" % (
                k, v, round(100 * v / s), totaux["car:" + k] / CAR_PAR_JETON / 1000))
    l.append("  commandes : %d · appels de connecteurs : %d · captures d'écran lues : %d" % (
        totaux["commandes"], totaux["connecteurs"], totaux["captures"]))
    if totaux["copies"]:
        l.append("  appels recopiés d'une session à l'autre, comptés une fois : %d" % totaux["copies"])
    l.append("")
    if not cands:
        l.append("Aucun geste revenu dans %d sessions, ni %d fois." % (sessions, fois))
        return "\n".join(l)
    l.append("Candidats à devenir un outil : revenus dans %d sessions, ou %d fois (%d en tout)." % (
        sessions, fois, len(cands)))
    titres = [("script", "LE MÊME SCRIPT, RÉÉCRIT"),
              ("famille", "DES SCRIPTS DE MÊME FORME (mêmes appels, même ordre)"),
              ("commande", "DES COMMANDES À PLUSIEURS ÉTAPES"),
              ("outil", "DES APPELS RÉPÉTÉS (connecteurs, captures d'écran)"),
              ("enchainement", "DES ENCHAÎNEMENTS DE TROIS GESTES")]
    for famille, titre in titres:
        du = [c for c in cands if c["famille"] == famille]
        l.append("")
        l.append("── %s — %d sur %d" % (titre, min(maxi, len(du)), len(du)))
        l.extend(_candidats_texte(du[:maxi], n_dossiers, extrait))
    return "\n".join(l)


def _candidats_texte(cands, n_dossiers, extrait):
    l = []
    for i, c in enumerate(cands, 1):
        l.append("")
        l.append("%2d. %s — %d fois, %d sessions, ~%d k jetons réécrits, ~%d k lus" % (
            i, c["categorie"], c["fois"], c["sessions"],
            c["jetons_reecrits"] / 1000, c["jetons_lus"] / 1000))
        l.append("    " + c["forme"])
        if len(c["agents"]) > 1 or n_dossiers > 1:
            l.append("    agents : " + ", ".join(c["agents"][:8]) + (" …" if len(c["agents"]) > 8 else ""))
        if extrait and c["extrait"]:
            for x in c["extrait"]:
                l.append("    | " + x)
    return l


def main(args):
    jours, sessions, maxi, fois = JOURS, SESSIONS, MAX, FOIS
    tous = json_ = extrait = False
    dossier = None
    i = 0
    while i < len(args):
        a = args[i]
        if a in ("--jours", "--sessions", "--max", "--fois") and i + 1 < len(args):
            try:
                v = int(args[i + 1])
            except ValueError:
                print("harnais repetitions : %s attend un nombre" % a)
                return 1
            if a == "--jours":
                jours = v
            elif a == "--fois":
                fois = v
            elif a == "--sessions":
                sessions = v
            else:
                maxi = v
            i += 2
            continue
        if a == "--tous":
            tous = True
        elif a == "--json":
            json_ = True
        elif a == "--extrait":
            extrait = True
        elif a in ("-h", "--help", "--aide"):
            print(__doc__)
            return 0
        elif not a.startswith("-"):
            dossier = a
        else:
            print("harnais repetitions : option inconnue %s" % a)
            return 1
        i += 1
    if extrait and tous:
        print("harnais repetitions : --extrait se lit sur un seul dossier, pas avec --tous")
        return 1
    liste = dossiers(dossier, tous)
    gestes, totaux = lit(liste, jours)
    cands = candidats(gestes, sessions, fois)
    if json_:
        sortie = {"jours": jours, "dossiers": len(liste), "sessions_min": sessions, "fois_min": fois,
                  "totaux": dict(totaux), "candidats": cands[:maxi] if maxi else cands}
        if not extrait:
            for c in sortie["candidats"]:
                c.pop("extrait", None)
        print(json.dumps(sortie, ensure_ascii=False, indent=1))
    else:
        print(_texte(cands, totaux, len(liste), jours, sessions, maxi, extrait, fois))
    return 0
