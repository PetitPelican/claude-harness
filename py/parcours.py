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


def section_parcours(lignes):
    """(début, fin) de la section « Parcours » — fin exclue —, ou None."""
    import briefing
    debut = niv = None
    for i, l in enumerate(lignes):
        if debut is None:
            m = briefing._PARCOURS.match(l)
            if m:
                debut, niv = i, len(m.group(1))
            continue
        t = briefing._TITRE_MD.match(l)
        if t and len(t.group(1)) <= niv:
            return debut, i
    return (debut, len(lignes)) if debut is not None else None


def range_todo(texte):
    """Rend `(reste, sorti, longues)` : le texte de la todo sans ce qui sort, les
    morceaux sortis (texte brut, dans l'ordre), et le début des tâches de plus
    de LONGUE caractères, à résumer par l'agent."""
    import briefing
    l = _lignes(texte)
    sec = section_parcours(l)
    p = briefing.parcours_todo(texte)
    fini = p is not None and p[1] is None
    garde = [True] * len(l)
    sorti = []
    if sec is not None and fini:
        a, b = sec
        while b > a + 1 and not l[b - 1].strip():
            b -= 1
        for k in range(a, b):
            garde[k] = False
        sorti.append("\n".join(l[a:b]))
    longues = []
    i = 0
    while i < len(l):
        m = _CASE.match(l[i])
        if m is None:
            i += 1
            continue
        j = i + 1
        while j < len(l) and l[j].strip() and _SUITE.match(l[j]) and not _CASE.match(l[j]):
            j += 1
        bloc = "\n".join(l[i:j])
        if len(bloc) > LONGUE:
            longues.append(re.sub(r"\s+", " ", bloc)[:70])
        dans = sec is not None and sec[0] <= i < sec[1]
        if m.group(1) in ("x", "X") and not dans and not _GARDEE.search(bloc) and garde[i]:
            for k in range(i, j):
                garde[k] = False
            sorti.append(bloc)
        i = j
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


def main(args):
    args = list(args)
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
