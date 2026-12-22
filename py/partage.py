# -*- coding: utf-8 -*-
"""L'INDEX DU DOSSIER PARTAGÉ (lot 4.3, 21/12/2026).

Mesuré le 21/12/2026 : le dossier partagé d'une équipe portait 235 fichiers,
230 à sa racine, sans aucun index. Un agent qui y cherche la trame d'un autre
ouvre au hasard ou renonce. L'index n'est pas une consigne (« tiens un
index ») : c'est le paquet qui l'écrit, en fin de tour, quand un fichier est
plus récent que lui. Il se commite avec la mémoire, comme le reste du dossier.

Ce qu'il dit : chaque fichier, son titre (le premier `# ` d'un markdown, dans
ses premières lignes), sa date de modification ; le plus récent d'abord. Les
pages du carnet sont résumées en une ligne — elles ont leur propre lecture,
servie au briefing. Le dossier `.etat/`, les fichiers cachés, `LISEZMOI.md` et
l'index lui-même n'y sont pas.

IL N'EST PAS VERSIONNÉ, et c'est le banc qui l'a dit (21/12/2026, « mémoire
partagée à deux », garantie 2) : commité, l'index de deux postes qui partagent
la mémoire était écrit par chacun à sa façon — A avec sa note, B avec la
sienne — et les deux versions se heurtaient : la fusion qui passait seule
s'arrêtait. Un index se recalcule du dossier ; il ne se partage pas. Il est
donc exclu de git dans CHAQUE copie (`info/exclude`, propre à la copie : aucun
fichier partagé n'est touché), et chaque poste régénère le sien.
"""
import os
import re
import time

NOM = "INDEX.md"
ENTETE = "# Index du dossier partagé — écrit par le paquet, ne pas l'éditer"
# Le titre se cherche dans les PREMIÈRES lignes : plus bas, un `# ` est un
# intertitre, pas le nom du document.
LIGNES_TITRE = 20
# Au-delà, l'index cesserait d'être lu d'un coup d'œil ; le reste est compté.
MAXI = 500
_PAGE = re.compile(r"^(\d{4}-\d{2})-[A-Za-z0-9_-]+\.md$")
_EXCLUS = (NOM, "LISEZMOI.md")


def _titre(chemin):
    if not chemin.lower().endswith(".md"):
        return None
    try:
        with open(chemin, encoding="utf-8", errors="replace") as h:
            for i, ligne in enumerate(h):
                if i >= LIGNES_TITRE:
                    break
                if ligne.startswith("# "):
                    t = ligne[2:].strip().replace("|", "\\|")
                    return t or None
    except OSError:
        return None
    return None


def _parcours(esp):
    """Rend `(fichiers, pages)` : `fichiers` = [(rel, mtime)], `pages` = mois
    des pages du carnet."""
    fichiers, pages = [], []
    for base, dossiers, noms in os.walk(esp):
        dossiers[:] = sorted(d for d in dossiers if not d.startswith("."))
        a_la_racine = os.path.normcase(base) == os.path.normcase(esp)
        for n in noms:
            if n.startswith("."):
                continue
            if a_la_racine:
                if n in _EXCLUS:
                    continue
                m = _PAGE.match(n)
                if m:
                    pages.append(m.group(1))
                    continue
            p = os.path.join(base, n)
            try:
                quand = os.path.getmtime(p)
            except OSError:
                continue
            fichiers.append((os.path.relpath(p, esp).replace(os.sep, "/"), quand))
    return fichiers, pages


def compose(esp):
    fichiers, pages = _parcours(esp)
    fichiers.sort(key=lambda x: (-x[1], x[0]))
    lignes = [ENTETE, "",
              "%d fichier(s), le plus récent d'abord." % len(fichiers)]
    if pages:
        pages.sort()
        lignes.append("Le carnet : %d page(s), de %s à %s — servi au briefing, pas listé ici."
                      % (len(pages), pages[0], pages[-1]))
    lignes.append("")
    if fichiers:
        lignes += ["| Fichier | Titre | Modifié |", "|---|---|---|"]
        for rel, quand in fichiers[:MAXI]:
            lignes.append("| `%s` | %s | %s |" % (
                rel, _titre(os.path.join(esp, rel)) or "—",
                time.strftime("%d/%m/%Y", time.localtime(quand))))
        if len(fichiers) > MAXI:
            lignes += ["", "… et %d autre(s), plus ancien(s)." % (len(fichiers) - MAXI)]
    return "\n".join(lignes) + "\n"


def _plus_recent(esp):
    """L'heure du fichier le plus récent du dossier, index exclu."""
    fichiers, _ = _parcours(esp)
    plus = 0.0
    for rel, quand in fichiers:
        plus = max(plus, quand)
    # Les pages du carnet comptent : une page neuve change le résumé.
    for n in os.listdir(esp):
        if _PAGE.match(n):
            try:
                plus = max(plus, os.path.getmtime(os.path.join(esp, n)))
            except OSError:
                pass
    return plus


def a_jour(esp):
    idx = os.path.join(esp, NOM)
    try:
        return os.path.getmtime(idx) >= _plus_recent(esp)
    except OSError:
        return False


def hors_git(esp):
    """Exclut l'index (et son fichier de passage) de la copie git qui porte le
    dossier. Rend vrai si la copie l'exclut, faux hors d'un dépôt ou en cas
    d'échec — jamais d'exception : la fin de tour ne doit pas tomber pour ça."""
    import memoire
    top = memoire.git(esp, ["rev-parse", "--show-toplevel"])
    chemin = memoire.git(esp, ["rev-parse", "--git-path", "info/exclude"])
    if not top or not chemin:
        return False
    if not os.path.isabs(chemin):
        chemin = os.path.join(esp, chemin)
    try:
        rel = os.path.relpath(os.path.realpath(esp), os.path.realpath(top)).replace(os.sep, "/")
    except ValueError:
        return False
    if rel.startswith(".."):
        return False
    base = "" if rel == "." else "/" + rel
    voulues = [base + "/" + NOM, base + "/.index.tmp"]
    try:
        with open(chemin, encoding="utf-8", errors="replace") as h:
            deja = set(l.strip() for l in h)
    except OSError:
        deja = set()
    manque = [v for v in voulues if v not in deja]
    if manque:
        try:
            os.makedirs(os.path.dirname(chemin), exist_ok=True)
            with open(chemin, "a", encoding="utf-8", newline="") as h:
                h.write("\n# l'index du dossier partagé : régénéré par chaque poste, jamais versionné\n")
                for v in manque:
                    h.write(v + "\n")
        except OSError:
            return False
    return True


def index(esp):
    """Écrit l'index s'il change. Rend vrai si le fichier a été écrit.

    Un contenu inchangé n'est pas réécrit — le commit de la mémoire ne doit
    pas bouger pour rien. Mais si un fichier est plus récent que l'index sans
    en changer le texte (une page du carnet allongée), l'index est daté de
    nouveau : sinon chaque fin de tour le recomposerait."""
    if not esp or not os.path.isdir(esp):
        return False
    # AVANT d'écrire : le commit de la mémoire qui suit dans la même fin de tour
    # ne doit pas le prendre.
    hors_git(esp)
    idx = os.path.join(esp, NOM)
    texte = compose(esp)
    try:
        with open(idx, encoding="utf-8", newline="") as h:
            ancien = h.read()
    except OSError:
        ancien = None
    if ancien == texte:
        # Daté au plus récent, pas à « maintenant » : un fichier daté dans le
        # futur (horloge d'un autre poste) le laisserait en retard à jamais.
        plus = _plus_recent(esp)
        try:
            if os.path.getmtime(idx) < plus:
                q = max(time.time(), plus)
                os.utime(idx, (q, q))
        except OSError:
            pass
        return False
    # Caché, donc jamais listé, même laissé par un arrêt brutal.
    tmp = os.path.join(esp, ".index.tmp")
    with open(tmp, "w", encoding="utf-8", newline="") as h:
        h.write(texte)
    os.replace(tmp, idx)
    return True
