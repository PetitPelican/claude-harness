# -*- coding: utf-8 -*-
"""`harnais parcours` — LA TODO DEVIENT UN PARCOURS (0.20.12).

Mesuré sur 41 todo de l'atelier le 17/12/2026 : 2 290 tâches cochées gardées
contre 1 162 ouvertes, jusqu'à 109 ouvertes à la fois chez un même agent, des
todo de 150 Ko, une « tâche » de 6 540 caractères. La todo était devenue un
journal : ce qui reste à faire s'y noyait, et personne ne la relisait en entier.

Le parcours, c'est la section `## Parcours — <chantier>` en tête de la todo :
une tâche par étape, « — sortie : » pour son critère, l'étape en cours marquée
`[>]`. Le briefing la récite à chaque message (`briefing.ligne_parcours`).

    harnais parcours [TODO]            l'étape en cours, telle que le briefing la dit
    harnais parcours range [TODO]      à blanc : ce qui sortirait de la todo
    harnais parcours range [TODO] --go le sortir, vers `todo-fait.md` à côté d'elle
    harnais parcours controle [--etape N] [--delai S]
                                       jouer le contrôle de l'étape, écrire sa preuve

CE QUI SORT : les tâches cochées hors du parcours, avec leurs lignes de suite ;
et le parcours lui-même quand toutes ses étapes sont cochées. CE QUI RESTE,
même coché : les étapes d'un parcours en cours (elles disent où il en est), une
tâche qui porte un `?constat` (la fin de tour la rejoue) ou un repère `cible`
(la fin de tour la suit). Rien n'est effacé : tout part, mot pour mot, sous un
titre daté dans `todo-fait.md`.

Sans `TODO`, la todo de l'agent du dossier courant (`CLAUDE_PROJECT_DIR`).
"""
import datetime
import os
import re
import sys

LONGUE = 1000          # au-delà, une tâche est un compte rendu : on le signale

_CASE = re.compile(r"^\s*[-*]\s*\[( |x|X|>|~)\]\s+")
_SUITE = re.compile(r"^\s+\S")
_GARDEE = re.compile(r"(?:^|(?<=\s))\?constat\b|\bcible [0-9a-f]{6}\b", re.I)


def _lignes(texte):
    return texte.split("\n")


def sections_parcours(lignes):
    """Toutes les sections « Parcours » de la todo, `(début, fin)` chacune, fin
    exclue. Le briefing ne récite que la première ; le rangement les tient toutes
    (20/12/2026 : les étapes cochées d'une deuxième section sortaient comme des
    tâches libres et laissaient son titre vide)."""
    import briefing
    secs = []
    debut = niv = None
    for i, l in enumerate(lignes):
        if debut is not None:
            t = briefing._TITRE_MD.match(l)
            if t and len(t.group(1)) <= niv:
                secs.append((debut, i))
                debut = None
        if debut is None:
            m = briefing._PARCOURS.match(l)
            if m:
                debut, niv = i, len(m.group(1))
    if debut is not None:
        secs.append((debut, len(lignes)))
    return secs


def _blocs(l):
    """Chaque tâche : `(début, fin, case)`, avec ses lignes de suite."""
    i = 0
    while i < len(l):
        m = _CASE.match(l[i])
        if m is None:
            i += 1
            continue
        j = i + 1
        while j < len(l) and l[j].strip() and _SUITE.match(l[j]) and not _CASE.match(l[j]):
            j += 1
        yield i, j, m.group(1)
        i = j


def taches_longues(texte):
    """Les tâches de plus de LONGUE caractères, texte entier (lot 1.9 : refusées
    au commit quand elles sont neuves)."""
    l = _lignes(texte.replace("\r\n", "\n"))
    return [b for b in ("\n".join(l[i:j]) for i, j, _ in _blocs(l)) if len(b) > LONGUE]


def range_todo(texte):
    """Rend `(reste, sorti, longues)` : le texte de la todo sans ce qui sort, les
    morceaux sortis (texte brut, dans l'ordre), et le début des tâches de plus
    de LONGUE caractères, à résumer par l'agent."""
    import briefing
    l = _lignes(texte)
    secs = sections_parcours(l)
    garde = [True] * len(l)
    sorti = []
    for a, b in secs:
        p = briefing.etapes_todo("\n".join(l[a:b]))
        if p is None or briefing.en_cours(p[1]) is not None:
            continue
        while b > a + 1 and not l[b - 1].strip():
            b -= 1
        for k in range(a, b):
            garde[k] = False
        sorti.append("\n".join(l[a:b]))
    longues = []
    for i, j, case in _blocs(l):
        bloc = "\n".join(l[i:j])
        if len(bloc) > LONGUE:
            longues.append(re.sub(r"\s+", " ", bloc)[:70])
        dans = any(a <= i < b for a, b in secs)
        if case in ("x", "X") and not dans and not _GARDEE.search(bloc) and garde[i]:
            for k in range(i, j):
                garde[k] = False
            sorti.append(bloc)
    reste = "\n".join(x for k, x in enumerate(l) if garde[k])
    reste = re.sub(r"\n{3,}", "\n\n", reste)
    return reste, sorti, longues


def _todo_par_defaut():
    import briefing
    import memoire
    r, projet = briefing.racines({})
    a = r if r is not None else projet
    if a is None:
        return None
    return os.path.join(briefing.mind_de(a, memoire.resous(a)), "todo.md")


def _lis(p):
    with open(p, encoding="utf-8", newline="") as f:
        return f.read()


def _ecris(p, t):
    tmp = p + ".parcours"
    with open(tmp, "w", encoding="utf-8", newline="") as f:
        f.write(t)
    os.replace(tmp, p)


# ── LE CONTRÔLE D'UNE ÉTAPE (lot 1.3 et 1.5, 21/12/2026) ─────────────────────
#
# « — sortie : » était du texte que rien n'exécutait : une étape se cochait sur
# parole. Une étape peut désormais porter « — contrôle : `commande` » ; l'agent
# la joue par `harnais parcours controle`, qui écrit la PREUVE (étape, commande,
# résultat, heure, empreinte du code). C'est l'agent qui la lance, pas une garde :
# aucun délai de crochet à tenir. La garde de fin de tour (1.4) compare ensuite
# l'empreinte de la preuve à celle du code au moment où l'étape est cochée.

DELAI_S = 600          # un contrôle plus long se découpe en étapes
DEUX_ECHECS = 2
_FIN = 1500            # caractères de la sortie montrés et gardés


def _cle(r):
    import battement
    return battement._cle(r)


def _fichier_preuves(r):
    import socle
    return os.path.join(socle.socle(), "parcours", "%s.json" % _cle(r))


def _lis_preuves(r):
    import json
    try:
        with open(_fichier_preuves(r), encoding="utf-8") as f:
            v = json.load(f)
    except (OSError, ValueError):
        return {"format": 1, "preuves": {}, "echecs": {}}
    if not isinstance(v, dict):
        return {"format": 1, "preuves": {}, "echecs": {}}
    for k in ("preuves", "echecs"):
        if not isinstance(v.get(k), dict):
            v[k] = {}
    return v


def _ecris_preuves(r, v):
    import socle
    f = _fichier_preuves(r)
    os.makedirs(os.path.dirname(f), exist_ok=True)
    socle.ecrire_json(f, v)


def _cle_etape(libelle, commande):
    return "%s\x1f%s" % (libelle, commande or "")


def preuve(r, libelle, commande):
    """La dernière preuve RÉUSSIE de ce contrôle de cette étape, ou None."""
    p = _lis_preuves(r)["preuves"].get(_cle_etape(libelle, commande))
    return p if isinstance(p, dict) else None


def echecs(r, libelle, commande):
    """Les échecs d'affilée de ce contrôle (remis à zéro par une réussite)."""
    n = _lis_preuves(r)["echecs"].get(_cle_etape(libelle, commande), 0)
    return n if isinstance(n, int) else 0


def _git(d, *args):
    import subprocess
    try:
        o = subprocess.run(["git", "-C", d] + list(args), capture_output=True, timeout=20)
    except (OSError, subprocess.SubprocessError):
        return None
    return o.stdout if o.returncode == 0 else None


def empreinte(r):
    """L'EMPREINTE DU CODE de l'agent : son dépôt (limité à son dossier) et ses
    copies de code `code*/`, chacune par sa tête, son écart à la tête et ses
    fichiers non suivis (nom, taille, date). La MÉMOIRE n'y entre pas — todo,
    état, faits, décisions, `.claude/` — : cocher l'étape ne doit pas invalider
    sa propre preuve. None hors de git."""
    import hashlib
    import briefing
    import memoire
    res = memoire.resous(r)
    hors = [".claude", ":(glob)**/decisions.md", ":(glob)**/todo*.md"]
    for m in (briefing.mind_de(r, res), getattr(res, "fact", None)):
        if m:
            rel = os.path.relpath(m, r).replace("\\", "/")
            if not rel.startswith(".."):
                hors.append(rel)
    depots = []
    try:
        depots = [d for d in sorted(os.listdir(r))
                  if d.startswith("code") and os.path.exists(os.path.join(r, d, ".git"))]
    except OSError:
        pass
    h = hashlib.sha1()
    vu = False
    for d, spec in [(r, ["."] + [":(exclude)%s" % x if not x.startswith(":(") else
                                 x.replace(":(glob)", ":(glob,exclude)") for x in hors + depots])] + \
                   [(os.path.join(r, d), ["."]) for d in depots]:
        tete = _git(d, "rev-parse", "HEAD")
        if tete is None:
            if _git(d, "rev-parse", "--git-dir") is None:
                continue
            tete = b"(sans commit)"
        vu = True
        h.update(b"\x00depot\x00" + os.path.relpath(d, r).encode("utf-8") + b"\x00" + tete)
        ecart = _git(d, "diff", "HEAD", "--binary", "--", *spec) if tete != b"(sans commit)" else b""
        h.update(ecart or b"")
        autres = _git(d, "ls-files", "-o", "--exclude-standard", "-z", "--", *spec) or b""
        for n in sorted(x for x in autres.split(b"\x00") if x):
            p = os.path.join(d, n.decode("utf-8", "replace"))
            try:
                s = os.stat(p)
                h.update(b"\x00" + n + (b"\x00%d\x00%d" % (s.st_size, s.st_mtime_ns)))
            except OSError:
                h.update(b"\x00" + n)
    return h.hexdigest() if vu else None


# ── LA CLÔTURE D'UNE ÉTAPE, VUE EN FIN DE TOUR (lot 1.4 et 1.7) ───────────────
#
# Une étape qui vient d'être cochée est notée selon ce qui la prouve :
#   preuve          un contrôle réussi sur le code tel qu'il est ;
#   preuve-perimee  un contrôle réussi, mais le code a bougé depuis ;
#   sans-preuve     un contrôle déclaré, jamais réussi ;
#   jugement        « contrôle : aucun (raison) » — comptée à part ;
#   sans-controle   rien de déclaré.
# OBSERVATION (décision de l'humain du 20/12/2026) : une semaine notée sans
# renvoi, puis renvoi si les fausses alertes sont rares. La première fois,
# tout ce qui est déjà coché est amnistié : la garde ne juge que ce qu'elle a vu
# se cocher.

CLOTURES_MAX = 500


def clotures(r):
    """Les clôtures notées, de la plus ancienne à la plus récente."""
    c = _lis_preuves(r).get("clotures")
    return [x for x in c if isinstance(x, dict)] if isinstance(c, list) else []


def _savoir_faire_clos(brut, ouverts):
    """Lot 2.5 : à la clôture, le savoir-faire que l'étape nomme a-t-il été ouvert ?
    `ouverts` rend l'ensemble des savoir-faire ouverts récemment (None : illisible).
    « savoir-faire : aucun (raison) » est une raison écrite."""
    import briefing
    import savoir_faire
    if briefing._AUCUN.match(brut):
        return {"sorte": "raison"}
    noms = savoir_faire.noms_dans(brut)
    if not noms:
        return None
    o = ouverts()
    if o is None:
        return {"sorte": "illisible", "noms": noms}
    manque = [n for n in noms if n not in o]
    return {"sorte": "non-ouvert" if manque else "ouvert", "noms": noms, "manque": manque}


def _juge_la_demande(nom, libelle):
    """Lot 4.4 : les étapes d'une contre-expertise qui doivent citer l'humain."""
    n, l = _plat(nom), _plat(libelle)
    return n.startswith("contre-expertise") and (l.startswith("demande d'origine")
                                                  or l.startswith("verdict"))


def _plat(t):
    return (t or "").strip().lower().replace("’", "'")


def observe(r, texte_todo, journaux=None):
    """Note les étapes cochées depuis le dernier passage ; rend les clôtures
    nouvelles. Ne renvoie jamais (observation). `journaux` : le dossier des
    transcriptions de l'agent (celui du journal de la session), où se lit si le
    savoir-faire d'une étape a été ouvert."""
    import time
    import briefing
    p = briefing.etapes_todo(texte_todo)
    if p is None:
        return []
    v = _lis_preuves(r)
    nom, etapes = p
    cochees = [e for e in etapes if e["etat"] in ("x", "X")]
    cles = ["%s\x1f%s" % (nom, e["libelle"]) for e in cochees]
    premiere = not isinstance(v.get("vus"), list)
    vus = set() if premiere else set(x for x in v["vus"] if isinstance(x, str))
    nouvelles = []
    lus = []

    def ouverts():
        # Lu une fois, et seulement si une étape close nomme un savoir-faire.
        if not lus:
            import savoir_faire
            lus.append(savoir_faire.ouverts_recents(
                journaux or savoir_faire.dossier_transcriptions(r)))
        return lus[0]

    if not premiere:
        emp = []
        cle_dem = []
        for e, k in zip(cochees, cles):
            if k in vus:
                continue
            if e["jugement"]:
                sorte = "jugement"
            elif not e["controle"]:
                sorte = "sans-controle"
            else:
                pr = preuve(r, e["libelle"], e["controle"])
                if pr is None:
                    sorte = "sans-preuve"
                else:
                    if not emp:
                        emp.append(empreinte(r))
                    sorte = "preuve" if pr.get("empreinte") == emp[0] else "preuve-perimee"
            c = {"quand": time.time(), "parcours": nom, "etape": e["libelle"],
                 "commande": e["controle"], "sorte": sorte}
            sf = _savoir_faire_clos(e["savoir_faire"], ouverts) if e["savoir_faire"] else None
            if sf:
                c["savoir_faire"] = sf
            if _juge_la_demande(nom, e["libelle"]):
                import demandes
                if not cle_dem:
                    cle_dem.append(demandes.cle(r))
                c["demande"] = demandes.juge(cle_dem[0], briefing._lignes(texte_todo)[e["ligne"]])
            nouvelles.append(c)
    # Ce qui n'est plus coché (décoché, parcours rangé) sort de la liste : une
    # étape recochée plus tard est jugée à nouveau.
    if nouvelles:
        v["clotures"] = (clotures(r) + nouvelles)[-CLOTURES_MAX:]
    if premiere or nouvelles or set(cles) != vus:
        v["vus"] = sorted(set(cles))
        _ecris_preuves(r, v)
    return nouvelles


def _agent():
    import briefing
    r, projet = briefing.racines({})
    return r if r is not None else projet


def controle(args):
    """`harnais parcours controle [--etape N] [--delai S] [TODO]`."""
    import time
    import briefing
    args = list(args)
    n_etape = delai = None
    for opt in ("--etape", "--delai"):
        if opt in args:
            k = args.index(opt)
            try:
                v = int(args[k + 1])
            except (IndexError, ValueError):
                sys.stderr.write("parcours controle : %s attend un nombre\n" % opt)
                return 2
            del args[k:k + 2]
            if opt == "--etape":
                n_etape = v
            else:
                delai = v
    r = _agent()
    todo = args[0] if args else _todo_par_defaut()
    if r is None or todo is None or not os.path.isfile(todo):
        sys.stderr.write("parcours controle : pas de todo %s\n" % ("ici" if todo is None else "à " + todo))
        return 2
    p = briefing.etapes_todo(_lis(todo))
    if p is None:
        sys.stderr.write("parcours controle : pas de section « ## Parcours — <chantier> » dans %s\n" % todo)
        return 2
    nom, etapes = p
    i = briefing.en_cours(etapes) if n_etape is None else n_etape - 1
    if i is None or not 0 <= i < len(etapes):
        sys.stderr.write("parcours controle : pas d'étape %s (le parcours en compte %d)\n" % (
            "en cours" if n_etape is None else n_etape, len(etapes)))
        return 2
    e = etapes[i]
    titre = "étape %d/%d %s" % (i + 1, len(etapes), e["libelle"])
    if e["jugement"]:
        sys.stdout.write("%s : étape de jugement (%s) — pas de contrôle machine, elle est "
                         "comptée à part\n" % (titre, e["jugement"]))
        return 0
    if not e["controle"]:
        sys.stderr.write("%s : pas de contrôle. Écris-le sur l'étape : « — contrôle : `commande` », "
                         "ou « — contrôle : aucun (raison) » si c'est un jugement ou un accord "
                         "humain.\n" % titre)
        return 2
    import subprocess
    import attente
    debut = time.time()
    try:
        # `pipefail` : sans lui, `pytest | tail` rend le code de `tail`, et une étape aux
        # essais rouges était notée réussie (audit du CTO, 22/12/2026).
        o = subprocess.run([attente._bash(), "-o", "pipefail", "-c", e["controle"]], cwd=r,
                           capture_output=True, timeout=delai or DELAI_S)
        code = o.returncode
        sortie = (o.stdout + o.stderr).decode("utf-8", "replace")
    except subprocess.TimeoutExpired:
        code, sortie = None, ""
    except OSError as x:
        code, sortie = None, str(x)
    ms = int((time.time() - debut) * 1000)
    fin = sortie[-_FIN:]
    if fin.strip():
        sys.stdout.write(("…\n" if len(sortie) > _FIN else "") + fin.rstrip("\n") + "\n")
    v = _lis_preuves(r)
    k = _cle_etape(e["libelle"], e["controle"])
    if code == 0:
        v["echecs"].pop(k, None)
        v["preuves"][k] = {"parcours": nom, "etape": e["libelle"], "commande": e["controle"],
                           "code": 0, "quand": time.time(), "ms": ms, "empreinte": empreinte(r),
                           "fin": fin[-300:]}
        _ecris_preuves(r, v)
        sys.stdout.write("%s : `%s` → RÉUSSI (code 0, %.1f s) — preuve écrite ; coche l'étape "
                         "sans retoucher le code, sinon rejoue le contrôle\n" % (titre, e["controle"], ms / 1000.0))
        return 0
    v["preuves"].pop(k, None)
    n = v["echecs"].get(k, 0)
    n = (n if isinstance(n, int) else 0) + 1
    v["echecs"][k] = n
    _ecris_preuves(r, v)
    quoi = ("délai de %d s dépassé" % (delai or DELAI_S)) if code is None else "code %d" % code
    sys.stdout.write("%s : `%s` → ÉCHEC (%s) — essai n° %d\n" % (titre, e["controle"], quoi, n))
    if n >= DEUX_ECHECS:
        sys.stdout.write("%d échecs d'affilée sur ce contrôle : avant un nouvel essai, pose la "
                         "question aux boutons (AskUserQuestion) — le contrôle est-il juste, "
                         "l'étape faisable, faut-il changer de voie ?\n" % n)
    return 1


def main(args):
    args = list(args)
    if args and args[0] == "controle":
        return controle(args[1:])
    if args and args[0] == "etat":
        import suivi
        return suivi.main(args[1:])
    go = "--go" in args
    args = [a for a in args if a != "--go"]
    sous = args.pop(0) if args and args[0] == "range" else None
    if args and args[0] in ("-h", "--help", "aide"):
        sys.stdout.write(__doc__.split("\n\n")[3] + "\n")
        return 0
    todo = args[0] if args else _todo_par_defaut()
    if todo is None or not os.path.isfile(todo):
        sys.stderr.write("parcours : pas de todo %s\n" % ("ici" if todo is None else "à " + todo))
        return 1
    texte = _lis(todo)
    import briefing
    if sous is None:
        sys.stdout.write((briefing.ligne_parcours(os.path.dirname(todo)) or "") + "\n")
        return 0
    crlf = "\r\n" in texte                    # une todo écrite sous Windows garde ses fins de ligne
    reste, sorti, longues = range_todo(texte.replace("\r\n", "\n"))
    n = sum(1 for s in sorti if _CASE.match(s))
    sys.stdout.write("%s : %d morceau(x) sortirai(en)t, %d ligne(s) sur %d%s\n" % (
        todo, len(sorti), len(texte.split("\n")) - len(reste.split("\n")), len(texte.split("\n")),
        "" if go else " — à blanc, `--go` pour écrire"))
    for s in sorti:
        sys.stdout.write("  ↦ %s\n" % re.sub(r"\s+", " ", s)[:100])
    for x in longues:
        sys.stdout.write("  ⚠ tâche de plus de %d caractères, c'est un compte rendu : la résumer — %s…\n" % (LONGUE, x))
    if not go or not sorti:
        return 0
    archive = os.path.join(os.path.dirname(todo), "todo-fait.md")
    avant = _lis(archive) if os.path.isfile(archive) else "# Fait — sorti de la todo par `harnais parcours range`\n"
    jour = datetime.date.today().strftime("%Y-%m-%d")
    ajout = "\n## Sorti le %s\n\n%s\n" % (jour, "\n".join(sorti))
    nl = "\r\n" if crlf else "\n"
    _ecris(archive, (avant.replace("\r\n", "\n").rstrip("\n") + "\n" + ajout).replace("\n", nl))
    _ecris(todo, reste.replace("\n", nl))
    sys.stdout.write("écrit : %s (%d tâche(s)) ; todo réduite\n" % (archive, n))
    return 0
