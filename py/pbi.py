# -*- coding: utf-8 -*-
"""`harnais pbi` — UN RAPPORT POWER BI LU EN TEXTE, ET LA CONNEXION RETROUVÉE (0.20.8).

POURQUOI. Mesuré sur un poste le 17/12/2026, 30 jours d'agents Power BI :
  · ~300 gestes sur les fichiers d'un rapport PBIR (`*.Report/definition/…`), un
    `visual.json` ouvert après l'autre pour savoir ce qu'une page montre ;
  · 30 % des appels au connecteur Power BI servent à se connecter, se déconnecter
    ou chercher l'instance (ConnectFabric 45, Disconnect 29, ListLocalInstances 20,
    Connect 19) ; des échecs « aucune connexion » et des noms d'espace mal recopiés ;
  · les requêtes DAX, elles, ne se répètent presque pas d'une session à l'autre
    (2 formes sur 126) : une bibliothèque de requêtes nommées ne servirait pas.
    Décision de l'humain le 17/12 : la carte et la connexion, pas de bibliothèque.

CE QU'IL FAIT — en lecture, bibliothèque standard seule :
  carte    [CHEMIN] [--page NOM] [--tout] [--json]
           les pages du rapport, leurs visuels par type et les champs qu'ils
           montrent ; `--page` (nom affiché ou identifiant, même partiel) donne le
           détail visuel par visuel : type, titre, position, champ par rôle, dossier
  cherche  TEXTE [CHEMIN]
           où sert une mesure ou une colonne : visuels (page, rôle), filtres, et
           les mesures du modèle qui la nomment dans leur formule
  connexion [--retiens ESPACE MODELE] [--oublie]
           les Power BI Desktop ouverts sur ce poste dont le moteur répond (port,
           fichier ouvert), et la connexion Fabric retenue pour ce projet, avec
           l'appel exact à passer au connecteur

Ce qu'il ne fait pas : il n'écrit jamais dans un rapport ni dans un modèle, n'ouvre
pas Desktop (règle du poste : par le lanceur du bureau à part), n'exécute aucune
requête, ne lit aucune donnée (le cache `.abf` d'un modèle n'est jamais ouvert). Il
n'affiche pas les valeurs des filtres : un filtre se dit par son champ.

Format : PBIR (un dossier par page et par visuel). Un rapport encore au format d'avant
(`report.json` seul) est nommé comme tel, pas deviné.
"""
import json
import os
import re
import socket
import sys

SAUTE = {".git", "node_modules", ".venv", "__pycache__", ".map"}
PROFONDEUR = 5


# ── Trouver les rapports et les modèles ────────────────────────────────────────

def rapports(depart):
    """Les dossiers `*.Report` sous `depart` (ou `depart` lui-même), triés."""
    depart = os.path.abspath(depart)
    if depart.lower().endswith(".pbip") and os.path.isfile(depart):
        depart = os.path.dirname(depart)
    if depart.lower().endswith(".report") and os.path.isdir(depart):
        return [depart]
    # Un chemin à l'intérieur d'un rapport : remonter jusqu'au dossier `.Report`.
    p = depart
    while True:
        if p.lower().endswith(".report"):
            return [p]
        parent = os.path.dirname(p)
        if parent == p:
            break
        p = parent
    vus = []
    base = depart.rstrip("\\/").count(os.sep)
    for racine, dossiers, _ in os.walk(depart):
        if racine.count(os.sep) - base >= PROFONDEUR:
            dossiers[:] = []
        dossiers[:] = sorted(d for d in dossiers if d not in SAUTE and not d.endswith(".map"))
        for d in list(dossiers):
            if d.lower().endswith(".report"):
                vus.append(os.path.join(racine, d))
                dossiers.remove(d)
    return vus


def _lis_json(p):
    try:
        with open(p, encoding="utf-8-sig") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def modele_de(rapport):
    """Le dossier `*.SemanticModel` relié au rapport (`definition.pbir`), ou None."""
    d = _lis_json(os.path.join(rapport, "definition.pbir")) or {}
    ref = ((d.get("datasetReference") or {}).get("byPath") or {}).get("path")
    if ref:
        p = os.path.normpath(os.path.join(rapport, ref))
        if os.path.isdir(p):
            return p
    return None


def _nom(dossier):
    b = os.path.basename(dossier.rstrip("\\/"))
    return b.rsplit(".", 1)[0]


# ── Les champs d'un visuel ─────────────────────────────────────────────────────

def _entite(expr):
    if not isinstance(expr, dict):
        return None
    sr = expr.get("SourceRef")
    if isinstance(sr, dict):
        return sr.get("Entity") or sr.get("Source")
    for k in ("Column", "Measure", "Hierarchy", "Aggregation"):
        if isinstance(expr.get(k), dict):
            return _entite(expr[k].get("Expression"))
    return None


def champ(f):
    """(nature, « Table.Champ ») d'un champ PBIR, ou None. Nature : mesure, colonne,
    hiérarchie, agrégat."""
    if not isinstance(f, dict):
        return None
    if "Measure" in f:
        m = f["Measure"]
        return "mesure", "%s.%s" % (_entite(m.get("Expression")), m.get("Property"))
    if "Column" in f:
        c = f["Column"]
        return "colonne", "%s.%s" % (_entite(c.get("Expression")), c.get("Property"))
    if "Aggregation" in f:
        a = f["Aggregation"]
        r = champ(a.get("Expression") or {})
        return ("agrégat", r[1]) if r else None
    if "HierarchyLevel" in f:
        h = f["HierarchyLevel"]
        hi = ((h.get("Expression") or {}).get("Hierarchy") or {})
        return "hiérarchie", "%s.%s.%s" % (_entite(hi.get("Expression")), hi.get("Hierarchy"),
                                           h.get("Level"))
    return None


def _titre(v):
    for cle in ("visualContainerObjects", "objects"):
        for t in ((v.get(cle) or {}).get("title") or []):
            lit = (((t.get("properties") or {}).get("text") or {}).get("expr") or {}).get("Literal")
            if isinstance(lit, dict) and isinstance(lit.get("Value"), str):
                return lit["Value"].strip("'")
    return None


def _filtres(cfg):
    out = []
    for f in ((cfg or {}).get("filters") or []):
        r = champ(f.get("field") or {})
        if r:
            out.append(r[1])
    return out


def lis_visuel(p):
    d = _lis_json(p)
    if not isinstance(d, dict):
        return None
    v = d.get("visual") or {}
    groupe = d.get("visualGroup")
    roles = {}
    for role, etat in (((v.get("query") or {}).get("queryState")) or {}).items():
        for pr in (etat or {}).get("projections") or []:
            r = champ(pr.get("field") or {})
            if r:
                roles.setdefault(role, []).append(r)
    pos = d.get("position") or {}
    return {
        "id": d.get("name") or os.path.basename(os.path.dirname(p)),
        "type": v.get("visualType") or ("groupe" if groupe else "?"),
        "titre": (groupe or {}).get("displayName") if groupe else _titre(v),
        "groupe": d.get("parentGroupName"),
        "cache": bool(d.get("isHidden")),
        "position": [round(pos.get(k, 0)) for k in ("x", "y", "width", "height")],
        "roles": {k: [c for _, c in l] for k, l in roles.items()},
        "mesures": sorted({c for l in roles.values() for n, c in l if n == "mesure"}),
        "filtres": _filtres(d.get("filterConfig")),
        "dossier": os.path.dirname(p),
    }


# ── Le rapport entier ──────────────────────────────────────────────────────────

def lis_rapport(rapport):
    defn = os.path.join(rapport, "definition")
    if not os.path.isdir(os.path.join(defn, "pages")):
        ancien = os.path.isfile(os.path.join(rapport, "report.json"))
        return {"nom": _nom(rapport), "dossier": rapport, "format": "ancien" if ancien else "?",
                "pages": []}
    ordre = (_lis_json(os.path.join(defn, "pages", "pages.json")) or {}).get("pageOrder") or []
    ids = sorted(x for x in os.listdir(os.path.join(defn, "pages"))
                 if os.path.isdir(os.path.join(defn, "pages", x)))
    ids = [i for i in ordre if i in ids] + [i for i in ids if i not in ordre]
    pages = []
    for i in ids:
        d = os.path.join(defn, "pages", i)
        pj = _lis_json(os.path.join(d, "page.json")) or {}
        vis = []
        vd = os.path.join(d, "visuals")
        if os.path.isdir(vd):
            for x in sorted(os.listdir(vd)):
                v = lis_visuel(os.path.join(vd, x, "visual.json"))
                if v:
                    vis.append(v)
        pages.append({"id": i, "nom": pj.get("displayName") or i,
                      "taille": [pj.get("width"), pj.get("height")],
                      "cachee": pj.get("visibility") == "HiddenInViewMode",
                      "filtres": _filtres(pj.get("filterConfig")), "visuels": vis})
    m = modele_de(rapport)
    return {"nom": _nom(rapport), "dossier": rapport, "format": "PBIR",
            "filtres": _filtres((_lis_json(os.path.join(defn, "report.json")) or {}).get("filterConfig")),
            "modele": lis_modele(m) if m else None, "pages": pages}


# ── Le modèle (TMDL) : tables, colonnes, mesures et leurs formules ─────────────

_NOM = r"(?:'((?:[^']|'')+)'|([^\s=']+))"


def _dequote(a, b):
    return (a.replace("''", "'") if a is not None else b)


def lis_modele(dossier):
    """{nom, tables: {table: {colonnes: [...], mesures: {nom: formule}}}} depuis
    `definition/tables/*.tmdl`. Le cache de données n'est jamais ouvert."""
    td = os.path.join(dossier, "definition", "tables")
    tables = {}
    if os.path.isdir(td):
        for f in sorted(os.listdir(td)):
            if f.endswith(".tmdl"):
                try:
                    with open(os.path.join(td, f), encoding="utf-8-sig") as h:
                        _tmdl(h.read(), tables)
                except OSError:
                    pass
    return {"nom": _nom(dossier), "dossier": dossier, "tables": tables}


def _tmdl(texte, tables):
    table, mesure, corps = None, None, []

    def ferme():
        if table is not None and mesure is not None:
            tables[table]["mesures"][mesure] = "\n".join(corps).strip().strip("`").strip()

    for l in texte.splitlines():
        m = re.match(r"^table\s+" + _NOM + r"\s*$", l)
        if m:
            ferme()
            table, mesure, corps = _dequote(m.group(1), m.group(2)), None, []
            tables.setdefault(table, {"colonnes": [], "mesures": {}})
            continue
        if table is None:
            continue
        m = re.match(r"^\t(measure|column)\s+" + _NOM + r"\s*(?:=\s*(.*))?$", l)
        if m:
            ferme()
            nom = _dequote(m.group(2), m.group(3))
            if m.group(1) == "column":
                tables[table]["colonnes"].append(nom)
                mesure, corps = None, []
            else:
                mesure, corps = nom, [m.group(4) or ""]
            continue
        if mesure is not None:
            if re.match(r"^\t[^\t]", l) or re.match(r"^\t\t[a-zA-Z]+\s*:", l) or \
                    re.match(r"^\t\t(?:annotation|changedProperty|extendedProperty)\b", l):
                ferme()
                mesure, corps = None, []
            else:
                corps.append(l.strip())
    ferme()


# ── La carte ───────────────────────────────────────────────────────────────────

def _court(l, n=3):
    return ", ".join(l[:n]) + (" +%d" % (len(l) - n) if len(l) > n else "")


def texte_carte(r, page=None, tout=False):
    out = []
    if r["format"] != "PBIR":
        out.append("Rapport « %s » : %s" % (r["nom"], "format d'avant PBIR (report.json seul) — la "
                   "carte ne lit que le format PBIR (un dossier par page et par visuel) ; "
                   "l'enregistrer en PBIR depuis Desktop (préversion « format PBIR »)"
                   if r["format"] == "ancien" else "pas de dossier definition/pages"))
        return "\n".join(out)
    nv = sum(len(p["visuels"]) for p in r["pages"])
    m = r.get("modele")
    mtxt = ""
    if m:
        nm = sum(len(t["mesures"]) for t in m["tables"].values())
        mtxt = " ; modèle « %s » : %d tables, %d mesures" % (m["nom"], len(m["tables"]), nm)
    out.append("Rapport « %s » — %d pages, %d visuels%s" % (r["nom"], len(r["pages"]), nv, mtxt))
    out.append("  dossier : %s" % r["dossier"])
    if r.get("filtres"):
        out.append("  filtres du rapport : %s" % _court(r["filtres"], 6))
    choix = r["pages"]
    if page:
        p = page.lower()
        choix = [x for x in r["pages"] if p == x["id"].lower() or p == x["nom"].lower()] or \
                [x for x in r["pages"] if p in x["id"].lower() or p in x["nom"].lower()]
        if not choix:
            out.append("  aucune page ne s'appelle « %s » ; pages : %s" % (
                page, " · ".join(x["nom"] for x in r["pages"])))
            return "\n".join(out)
    for n, pg in enumerate(r["pages"], 1):
        if pg not in choix:
            continue
        types = {}
        for v in pg["visuels"]:
            types[v["type"]] = types.get(v["type"], 0) + 1
        mes = sorted({c for v in pg["visuels"] for c in v["mesures"]})
        out.append("")
        out.append("page %d/%d « %s »%s (%s) %s×%s · %d visuels : %s" % (
            n, len(r["pages"]), pg["nom"], " [cachée]" if pg["cachee"] else "", pg["id"],
            pg["taille"][0], pg["taille"][1], len(pg["visuels"]),
            ", ".join("%s %d" % (k, v) for k, v in sorted(types.items(), key=lambda x: -x[1]))))
        if pg["filtres"]:
            out.append("  filtres de page : %s" % _court(pg["filtres"], 6))
        if mes:
            out.append("  mesures montrées : %s" % _court(mes, 12))
        if not (page or tout):
            continue
        for v in sorted(pg["visuels"], key=lambda v: (v["position"][1], v["position"][0])):
            x, y, w, h = v["position"]
            roles = " · ".join("%s: %s" % (k, _court(l)) for k, l in v["roles"].items())
            out.append("  %-14s %-24s %4d,%-4d %4d×%-4d %s%s%s" % (
                v["type"][:14], ("«%s»" % v["titre"][:22]) if v["titre"] else "—",
                x, y, w, h, roles,
                ("  filtres: %s" % _court(v["filtres"])) if v["filtres"] else "",
                ("  [caché]" if v["cache"] else "") + ("  [dans %s]" % v["groupe"][:8] if v["groupe"] else "")))
            out.append("  %s└ %s" % (" " * 14, os.path.relpath(v["dossier"], r["dossier"])))
    if not (page or tout):
        out.append("")
        out.append("Détail visuel par visuel : `harnais pbi carte --page \"<nom>\"` (ou `--tout`).")
    return "\n".join(out)


# ── Chercher où sert un champ ──────────────────────────────────────────────────

def cherche(r, texte):
    t = texte.lower().strip("[]'")
    vis, filtres, formules = [], [], []
    for pg in r["pages"]:
        for f in pg["filtres"]:
            if t in f.lower():
                filtres.append(("page « %s »" % pg["nom"], f))
        for v in pg["visuels"]:
            for role, l in v["roles"].items():
                for c in l:
                    if t in c.lower():
                        vis.append((pg["nom"], v, role, c))
            for f in v["filtres"]:
                if t in f.lower():
                    filtres.append(("visuel %s (%s, page « %s »)" % (v["id"][:8], v["type"], pg["nom"]), f))
    for f in r.get("filtres") or []:
        if t in f.lower():
            filtres.append(("rapport", f))
    m = r.get("modele")
    if m:
        for table, d in m["tables"].items():
            for nom, formule in d["mesures"].items():
                if t in nom.lower() or t in formule.lower():
                    formules.append((table, nom, t in nom.lower()))
    return vis, filtres, formules


def texte_cherche(r, texte):
    vis, filtres, formules = cherche(r, texte)
    out = ["« %s » dans le rapport « %s » :" % (texte, r["nom"])]
    out.append("  %d visuel(s)" % len(vis))
    for page, v, role, c in vis:
        out.append("    page « %s » · %s %s · %s: %s · %s" % (
            page, v["type"], ("«%s»" % v["titre"][:30]) if v["titre"] else v["id"][:8], role, c,
            os.path.relpath(v["dossier"], r["dossier"])))
    out.append("  %d filtre(s)" % len(filtres))
    for ou, f in filtres:
        out.append("    %s : %s" % (ou, f))
    if r.get("modele"):
        out.append("  %d mesure(s) du modèle" % len(formules))
        for table, nom, defini in formules:
            out.append("    %s[%s]%s" % (table, nom, "  (porte ce nom)" if defini else "  (le nomme dans sa formule)"))
    else:
        out.append("  modèle : non trouvé à côté du rapport (rapport relié à un modèle publié ?)")
    return "\n".join(out)


# ── La connexion ───────────────────────────────────────────────────────────────

def _espaces_locaux():
    bases = [os.path.join(os.environ.get("LOCALAPPDATA", ""), "Microsoft", "Power BI Desktop",
                          "AnalysisServicesWorkspaces"),
             os.path.join(os.path.expanduser("~"), "Microsoft", "Power BI Desktop Store App",
                          "AnalysisServicesWorkspaces")]
    for b in bases:
        if not os.path.isdir(b):
            continue
        for d in os.listdir(b):
            f = os.path.join(b, d, "Data", "msmdsrv.port.txt")
            if os.path.isfile(f):
                yield os.path.join(b, d), f


def _port(f):
    try:
        with open(f, "rb") as h:
            brut = h.read()
    except OSError:
        return None
    for enc in ("utf-16", "utf-8-sig", "latin-1"):
        try:
            t = brut.decode(enc).strip().strip("\x00")
        except UnicodeDecodeError:
            continue
        if t.isdigit():
            return int(t)
    return None


def _repond(port, delai=0.3):
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=delai):
            return True
    except OSError:
        return False


def _processus_desktop():
    """{dossier d'espace (minuscules): (pid de Desktop, fichier ouvert)} par la liste des
    processus Windows ; vide ailleurs ou en cas d'échec."""
    if os.name != "nt":
        return {}
    import subprocess
    cmd = ("Get-CimInstance Win32_Process -Filter \"Name='msmdsrv.exe' or Name='PBIDesktop.exe'\" | "
           "Select-Object ProcessId,ParentProcessId,Name,CommandLine | ConvertTo-Json -Compress")
    try:
        o = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", cmd],
                           capture_output=True, timeout=20)
        l = json.loads(o.stdout.decode("utf-8", "replace") or "[]")
    except (OSError, ValueError, subprocess.SubprocessError):
        return {}
    if isinstance(l, dict):
        l = [l]
    desk = {p.get("ProcessId"): p for p in l if (p.get("Name") or "").lower() == "pbidesktop.exe"}
    out = {}
    for p in l:
        if (p.get("Name") or "").lower() != "msmdsrv.exe":
            continue
        m = re.search(r'-s\s+"([^"]+)"', p.get("CommandLine") or "")
        if not m:
            continue
        ws = os.path.dirname(m.group(1).rstrip("\\/")).lower()
        d = desk.get(p.get("ParentProcessId")) or {}
        f = re.findall(r'"([^"]+\.(?:pbix|pbip))"', d.get("CommandLine") or "", re.I)
        out[ws] = (d.get("ProcessId"), f[-1] if f else None)
    return out


def instances_locales():
    proc = None
    out = []
    for ws, f in _espaces_locaux():
        port = _port(f)
        if not port or not _repond(port):
            continue
        if proc is None:
            proc = _processus_desktop()
        pid, fichier = proc.get(ws.lower(), (None, None))
        out.append({"port": port, "pid": pid, "fichier": fichier, "espace": os.path.basename(ws)})
    return out


def _projet():
    return os.path.abspath(os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd())


def _retenue_chemin(projet=None):
    return os.path.join(projet or _projet(), ".claude", "powerbi.json")


def retenue(projet=None):
    d = _lis_json(_retenue_chemin(projet))
    return d if isinstance(d, dict) and d.get("espace") and d.get("modele") else None


def texte_connexion(locales, fabric):
    out = []
    if locales:
        out.append("Power BI Desktop ouvert, moteur qui répond :")
        for i in locales:
            out.append("  port %d · pid %s · %s" % (i["port"], i["pid"] or "?",
                                                   i["fichier"] or "fichier non lu"))
            out.append("    connecteur : connection_operations, operation Connect, "
                       "connectionString \"Data Source=localhost:%d\"" % i["port"])
        out.append("  Un Desktop ouvert sur le bureau de l'humain est le sien : lecture seule, jamais "
                   "de rechargement (règles Power BI du poste).")
    else:
        out.append("Aucun Power BI Desktop dont le moteur répond sur ce poste.")
    if fabric:
        out.append("Connexion Fabric retenue pour ce projet :")
        out.append("  connecteur : connection_operations, operation ConnectFabric, workspaceName \"%s\", "
                   "semanticModelName \"%s\"" % (fabric["espace"], fabric["modele"]))
    else:
        out.append("Aucune connexion Fabric retenue pour ce projet. Une fois connecté avec les bons "
                   "noms : harnais pbi connexion --retiens \"<espace>\" \"<modèle>\"")
    out.append("Après une connexion, la nommer dans chaque requête évite « no last used connection ».")
    return "\n".join(out)


# ── La commande ────────────────────────────────────────────────────────────────

AIDE = ("harnais pbi carte [CHEMIN] [--page NOM] [--tout] [--json]\n"
        "harnais pbi cherche TEXTE [CHEMIN]\n"
        "harnais pbi connexion [--retiens ESPACE MODELE] [--oublie]\n")


def _un_rapport(chemin):
    l = rapports(chemin)
    if not l:
        sys.stderr.write("pbi : aucun dossier `*.Report` sous %s\n" % os.path.abspath(chemin))
        return None
    if len(l) > 1:
        sys.stderr.write("pbi : %d rapports sous %s — préciser lequel :\n%s\n" % (
            len(l), os.path.abspath(chemin), "\n".join("  " + x for x in l)))
        return None
    return lis_rapport(l[0])


def _ecrit(t):
    try:
        sys.stdout.write(t + "\n")
    except UnicodeEncodeError:
        sys.stdout.buffer.write((t + "\n").encode("utf-8"))


def main(args):
    args = list(args)
    if not args or args[0] in ("-h", "--help", "aide"):
        _ecrit(AIDE.rstrip())
        return 0 if args else 2
    sous, reste = args[0], args[1:]

    def option(nom, n=1):
        if nom in reste:
            i = reste.index(nom)
            v = reste[i + 1:i + 1 + n]
            del reste[i:i + 1 + n]
            return v if len(v) == n else None
        return False

    if sous == "carte":
        page = option("--page")
        tout = "--tout" in reste
        js = "--json" in reste
        reste = [a for a in reste if a not in ("--tout", "--json")]
        if page is None:
            sys.stderr.write("pbi carte : --page attend un nom\n")
            return 2
        r = _un_rapport(reste[0] if reste else ".")
        if r is None:
            return 1
        if js:
            _ecrit(json.dumps(r, ensure_ascii=False, indent=1))
        else:
            _ecrit(texte_carte(r, page[0] if page else None, tout))
        return 0
    if sous == "cherche":
        if not reste:
            sys.stderr.write("pbi cherche : quel champ ? (`harnais pbi cherche \"Nb Leads\"`)\n")
            return 2
        r = _un_rapport(reste[1] if len(reste) > 1 else ".")
        if r is None:
            return 1
        _ecrit(texte_cherche(r, reste[0]))
        return 0
    if sous == "connexion":
        ret = option("--retiens", 2)
        if ret is None:
            sys.stderr.write("pbi connexion : --retiens attend l'espace et le modèle\n")
            return 2
        f = _retenue_chemin()
        if ret:
            os.makedirs(os.path.dirname(f), exist_ok=True)
            with open(f, "w", encoding="utf-8") as h:
                json.dump({"espace": ret[0], "modele": ret[1]}, h, ensure_ascii=False, indent=1)
            _ecrit("Retenue pour ce projet : espace « %s », modèle « %s » (%s)" % (ret[0], ret[1], f))
            return 0
        if "--oublie" in reste:
            try:
                os.remove(f)
                _ecrit("Connexion retenue oubliée.")
            except OSError:
                _ecrit("Aucune connexion retenue.")
            return 0
        _ecrit(texte_connexion(instances_locales(), retenue()))
        return 0
    sys.stderr.write("pbi : sous-commande inconnue « %s »\n%s" % (sous, AIDE))
    return 2
