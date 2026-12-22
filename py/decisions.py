# -*- coding: utf-8 -*-
"""LES DÉCISIONS ARCHIVÉES PAR ANNÉE (lot 3.6, plan approuvé le 20/12/2026).

`docs/decisions.md` dit le pourquoi de chaque choix, daté. Il ne fait que
grandir : mesuré le 21/12/2026, de 380 à plus de 6 000 lignes selon les
projets — relu en entier pour retrouver la décision du mois. `harnais
decisions range` sépare les décisions actives de l'archive : une entrée de plus
de 90 jours part, telle quelle, dans `docs/decisions-archive-<année>.md`, et une
ligne d'index reste dans `decisions.md` (son titre, et où elle est). Rien n'est
supprimé.

Ne sort qu'une entrée datée SANS AMBIGUÏTÉ dans son titre : `## AAAA-MM-JJ — …`
ou `## JJ/MM/AAAA — …`. Une date sans année (`## 03/12 — …`), impossible
(`2026-02-30`), ou absente (« Points ouverts ») reste : l'absence de preuve
n'est pas un âge. À blanc par défaut, `--go` pour écrire.
"""
import os
import re
import sys

JOURS = 90
INDEX = "## Décisions archivées (index)"
_ISO = re.compile(r"^(\d{4})-(\d{2})-(\d{2})(?!\d)")
_FR = re.compile(r"^(\d{2})/(\d{2})/(\d{4})(?!\d)")


def _aujourdhui():
    import datetime
    return datetime.date.today().isoformat()


def date_de(titre):
    import datetime
    m = _ISO.match(titre)
    if m:
        a, mo, j = int(m.group(1)), int(m.group(2)), int(m.group(3))
    else:
        m = _FR.match(titre)
        if not m:
            return None
        j, mo, a = int(m.group(1)), int(m.group(2)), int(m.group(3))
    try:
        return datetime.date(a, mo, j)
    except ValueError:
        return None


def _sections(texte):
    morceaux = [[]]
    for l in texte.splitlines(True):
        if l.startswith("## ") and (len(morceaux) > 1 or morceaux[0]):
            morceaux.append([])
        morceaux[-1].append(l)
    return ["".join(m) for m in morceaux if m]


def _nb(t):
    return sum(1 for l in t.splitlines() if l.startswith("## "))


def decoupe(texte, jour, jours=JOURS):
    """`(reste, {année: texte archivé})` — `(texte, {})` quand rien n'est assez ancien."""
    import datetime
    auj = datetime.date.fromisoformat(jour)
    garde, archives, index, existant = [], {}, [], []
    for s in _sections(texte):
        tete = s.split("\n", 1)[0].rstrip("\r")
        if tete.startswith("## "):
            titre = tete[3:].strip()
            if tete.strip() == INDEX:
                existant = [l for l in s.splitlines()[1:] if l.strip()]
                continue
            d = date_de(titre)
            if d is not None and (auj - d).days > jours:
                a = str(d.year)
                archives.setdefault(a, []).append(s if s.endswith("\n") else s + "\n")
                index.append("- %s → `decisions-archive-%s.md`" % (titre, a))
                continue
        garde.append(s)
    if not index:
        return texte, {}
    reste = "".join(garde).rstrip("\n") + "\n\n" + INDEX + "\n\n" + "\n".join(existant + index) + "\n"
    return reste, {a: "".join(v) for a, v in archives.items()}


def _agent():
    return os.path.abspath(os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd())


def fichier_de(agent):
    """Le `docs/decisions.md` de l'agent : son dossier, puis la racine, puis le projet."""
    import memoire
    bases = [agent]
    try:
        r = memoire.resous(agent)
        bases += [b for b in (r.racine, r.projet) if b]
    except Exception:       # noqa — une mémoire illisible : le dossier seul
        pass
    for b in bases:
        f = os.path.join(b, "docs", "decisions.md")
        if os.path.isfile(f):
            return f
    return None


def _lis(f):
    with open(f, encoding="utf-8", newline="") as h:
        return h.read()


def a_archiver(f, jour=None):
    """Le nombre de décisions de plus de JOURS jours dans `f` ; None sans fichier."""
    try:
        t = _lis(f)
    except OSError:
        return None
    return sum(_nb(v) for v in decoupe(t, jour or _aujourdhui())[1].values())


def _pleines(t):
    return sorted(l.rstrip("\r") for l in t.splitlines() if l.strip())


AIDE = ("harnais decisions range [--go] [--jours N]\n\n"
        "range : les décisions de plus de %d jours (titre daté AAAA-MM-JJ ou JJ/MM/AAAA)\n"
        "partent, telles quelles, dans `docs/decisions-archive-<année>.md` ; une ligne d'index\n"
        "reste. À blanc par défaut ; rien n'est supprimé.\n" % JOURS)


def main(args):
    if not args or args[0] != "range" or "-h" in args or "--help" in args:
        sys.stdout.write(AIDE)
        return 0 if (not args or args[0] in ("-h", "--help")) else 2
    jours = JOURS
    if "--jours" in args:
        i = args.index("--jours")
        try:
            jours = int(args[i + 1])
        except (IndexError, ValueError):
            sys.stderr.write("harnais decisions : `--jours` attend un nombre.\n")
            return 2
    f = fichier_de(_agent())
    if f is None:
        sys.stderr.write("harnais decisions : pas de décisions ici (docs/decisions.md).\n")
        return 2
    texte = _lis(f)
    reste, archives = decoupe(texte, _aujourdhui(), jours)
    if not archives:
        sys.stdout.write("%s : rien à archiver (aucune décision datée de plus de %d jours).\n" % (f, jours))
        return 0
    n = sum(_nb(v) for v in archives.values())
    quoi = " · ".join("decisions-archive-%s.md (%d)" % (a, _nb(archives[a])) for a in sorted(archives))
    sys.stdout.write("%s : %d décision(s) de plus de %d jours partiraient — %s.\n" % (f, n, jours, quoi))
    if "--go" not in args:
        sys.stdout.write("À blanc : rien n'a bougé. `harnais decisions range --go` pour archiver.\n")
        return 0
    # RIEN NE SE PERD : chaque ligne pleine du fichier se retrouve, une fois,
    # dans ce qui reste ou dans l'archive — sinon on n'écrit rien.
    nouvelles = set(l for l in reste.splitlines() if l.startswith("- ") and "→ `decisions-archive-" in l)
    ancien_index = set(l for l in texte.splitlines() if l.startswith("- ") and "→ `decisions-archive-" in l)
    sans = "\n".join(l for l in reste.splitlines()
                     if l.strip() != INDEX and not (l in nouvelles and l not in ancien_index))
    avant = "\n".join(l for l in texte.splitlines() if l.strip() != INDEX)
    if _pleines(sans + "\n" + "".join(archives.values())) != _pleines(avant):
        sys.stderr.write("harnais decisions : le découpage perdrait ou doublerait une ligne — rien n'est "
                         "écrit. À signaler au mainteneur du paquet.\n")
        return 2
    d = os.path.dirname(f)
    for a in sorted(archives):
        p = os.path.join(d, "decisions-archive-%s.md" % a)
        deja = os.path.exists(p)
        with open(p, "a", encoding="utf-8", newline="") as h:
            if not deja:
                h.write("# Décisions archivées — %s\n" % a)
            h.write("\n" + archives[a])
    with open(f, "w", encoding="utf-8", newline="") as h:
        h.write(reste)
    sys.stdout.write("Archivé : %d décision(s) ; l'index reste dans %s.\n" % (n, f))
    return 0
