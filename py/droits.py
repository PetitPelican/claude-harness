# -*- coding: utf-8 -*-
"""LES DROITS DU PROJET, SOUS UN AUTRE HÔTE — hook PreToolUse (tout outil).

Décision du 08/12/2026. Sous Claude Code, les refus d'un projet
(`permissions.deny` de ses réglages) sont appliqués par l'hôte : la garde n'a
rien à y faire, et elle se tait. Antigravity ne lit pas ces réglages. Mesuré le
même jour en session réelle (`agy` 1.5.18) : un agent Gemini lancé dans le
dossier d'un agent d'équipe a écrit là où ses réglages disaient
`Edit(…/code/**)` refusé. Un droit écrit que personne n'applique est un espoir.

Cette garde relit donc les réglages qu'un agent Claude aurait reçus — ceux de
la machine, du projet, et le fichier local du projet — et juge le geste comme
l'hôte l'aurait jugé :

  `Bash(…)`, `PowerShell(…)`   la commande, et chacun de ses morceaux (`&&`,
                               `;`, `|`, saut de ligne). Antigravity n'a qu'UN
                               outil de commande : les deux familles s'y
                               appliquent. `*` vaut n'importe quoi ; `préfixe:*`
                               est la forme ancienne du préfixe.
  `Edit(…)`                    tout outil qui écrit un fichier ; `Read(…)` les
                               lectures et la recherche. Le chemin se lit comme
                               chez Claude Code : `//abs` depuis la racine du
                               disque, `~/` la maison, un seul `/` la racine du projet,
                               `./x` ou `a/b` là où l'agent est ; `**` traverse
                               les dossiers, `*` reste dans un seul.
  un nom d'outil seul          l'outil entier, sous son nom Claude ou sous le
                               nom que l'hôte lui donne.

`permissions.ask` suit le même chemin et sort en demande. Le refus passe avant.

CE QUE LA GARDE NE TIENT PAS, et qu'elle dit au début de session
(`non_tenus`) : les refus qui nomment un outil sans équivalent mesuré chez
l'hôte — outils MCP, recherche et lecture du web, arbres de travail, un
sous-agent précis. Ni `allow`, ni le mode par défaut : ce sont les modes de
l'hôte qui en décident.

DEUX ÉCARTS ASSUMÉS, tous deux du côté du refus : un motif sans aucune barre
(`fige.txt`) vaut à toute profondeur, et une commande est découpée sans lire
ses guillemets — un `;` dans une chaîne peut faire refuser une commande
innocente. Un refus de trop se voit et se corrige ; un refus manqué ne se
voit pas.

**fail-open** sur des réglages illisibles : la garde ne sait alors rien de ce
qui est refusé. Elle n'est pas de celles qui refusent en panne (décision du
07/12/2026 : l'irréversible seul) — elle part avant CHAQUE outil, une panne
arrêterait tout l'agent.
"""
import json
import os
import re

FICHIERS = ("settings.json", "settings.local.json")
ECRIT = ("Edit", "Write", "MultiEdit", "NotebookEdit")
LIT = ("Read", "Grep", "Glob")
COMMANDE = ("Bash", "PowerShell")
SOUS_AGENT = ("Agent", "Task")
MAPPES = ("Workflow", "AskUserQuestion", "ScheduleWakeup", "SearchPlugins", "WebSearch")
# Une règle : `Outil` ou `Outil(motif)`.
FORME = re.compile(r"^\s*([A-Za-z_][\w.-]*)\s*(?:\((.*)\))?\s*$", re.S)
HOTE = re.compile(r"^[a-z][a-z0-9_]*$")
COUPE = re.compile(r"&&|\|\||[;|&\n]")
DISQUE = re.compile(r"^[A-Za-z]:[\\/]")
_BS = chr(92)


def _maison(maison=None):
    if maison is None:
        maison = os.environ.get("HOME") or os.environ.get("USERPROFILE") or ""
    return maison


def _lis(chemin):
    """(deny, ask) d'un fichier de réglages ; illisible ou mal formé → rien."""
    try:
        with open(chemin, encoding="utf-8-sig") as f:
            j = json.load(f)
    except (OSError, ValueError, RecursionError):
        return [], []
    perm = j.get("permissions") if isinstance(j, dict) else None
    if not isinstance(perm, dict):
        return [], []

    def liste(c):
        v = perm.get(c)
        return [x for x in v if isinstance(x, str) and FORME.match(x)] if isinstance(v, list) else []
    return liste("deny"), liste("ask")


def regles(projet, maison=None):
    """[(genre, règle, fichier)] — `deny` puis `ask`, de la machine au projet."""
    sources = []
    m = _maison(maison)
    if m:
        sources.append(os.path.join(m, ".claude", FICHIERS[0]))
    if projet:
        sources.extend(os.path.join(projet, ".claude", n) for n in FICHIERS)
    refus, demandes = [], []
    for s in sources:
        d, a = _lis(s)
        refus.extend(("deny", r, s) for r in d)
        demandes.extend(("ask", r, s) for r in a)
    return refus + demandes


def _decoupe(regle):
    m = FORME.match(regle)
    return (m.group(1), m.group(2)) if m else (None, None)


def tenue(regle):
    """Cette règle peut-elle être jugée sous l'hôte ?"""
    nom, motif = _decoupe(regle)
    if nom is None:
        return False
    if nom in COMMANDE or nom in ECRIT or nom == "Read":
        return True
    if nom in SOUS_AGENT or nom in ("Grep", "Glob") or nom in MAPPES:
        return motif is None
    return bool(HOTE.match(nom)) and not nom.startswith("mcp_")


def non_tenus(projet, maison=None):
    """Les règles écrites que la garde ne sait pas appliquer sous cet hôte."""
    vus = []
    for _, r, _ in regles(projet, maison):
        if not tenue(r) and r not in vus:
            vus.append(r)
    return vus


# ── les chemins ─────────────────────────────────────────────────────────

def _plat(c):
    c = os.path.normpath(c).replace(_BS, "/")
    return c.lower() if os.name == "nt" else c


def _cibles(chemin, cwd):
    """Le chemin visé, tel qu'il est écrit et tel qu'il se résout (liens)."""
    if not os.path.isabs(chemin) and not DISQUE.match(chemin):
        chemin = os.path.join(cwd or os.getcwd(), chemin)
    a = os.path.abspath(chemin)
    out = [_plat(a)]
    try:
        r = _plat(os.path.realpath(a))
        if r not in out:
            out.append(r)
    except (OSError, ValueError):
        pass
    return out


def _glob(motif):
    """Un motif de chemin (barres droites) → une expression qui lit tout le chemin."""
    out, i = [], 0
    while i < len(motif):
        if motif.startswith("**/", i):
            out.append("(?:.*/)?")
            i += 3
        elif motif.startswith("**", i):
            out.append(".*")
            i += 2
        elif motif[i] == "*":
            out.append("[^/]*")
            i += 1
        elif motif[i] == "?":
            out.append("[^/]")
            i += 1
        else:
            out.append(re.escape(motif[i]))
            i += 1
    # Un dossier refusé refuse ce qu'il contient.
    return re.compile("^" + "".join(out) + "(?:/.*)?$", re.S)


def _bases(d):
    try:
        r = os.path.realpath(d)
    except (OSError, ValueError):
        r = d
    return [d] if _plat(r) == _plat(d) else [d, r]


def motifs(motif, projet, cwd, maison):
    """Les expressions d'un motif de chemin, d'après sa forme."""
    m = motif.strip().replace(_BS, "/")
    if not m:
        return []
    if "/" not in m or m.startswith("**"):
        m = m if m.startswith("**") else "**/" + m       # à toute profondeur, où que ce soit
        return [_glob(m.lower() if os.name == "nt" else m)]
    if m.startswith("//"):
        reste = m[2:]
        if DISQUE.match(reste):
            bases, reste = [""], reste
        elif os.name == "nt" and re.match(r"^[A-Za-z]/", reste):
            bases, reste = [""], reste[0] + ":" + reste[1:]
        else:
            bases, reste = [""], "/" + reste
    elif DISQUE.match(m):
        bases, reste = [""], m
    elif m == "~" or m.startswith("~/"):
        bases, reste = _bases(maison or ""), m[2:]
    elif m.startswith("/"):
        bases, reste = _bases(projet or cwd or ""), m[1:]
    else:
        bases, reste = _bases(cwd or projet or ""), m[2:] if m.startswith("./") else m
    out = []
    for b in bases:
        plein = (b.replace(_BS, "/").rstrip("/") + "/" + reste) if b else reste
        # `normpath` lit `..` et les doubles barres ; les étoiles lui sont de simples lettres.
        plein = os.path.normpath(plein).replace(_BS, "/")
        out.append(_glob(plein.lower() if os.name == "nt" else plein))
    return out


def _chemins(ti):
    """Les chemins d'un outil de fichier : l'argument connu, sinon toute valeur
    en forme de chemin — un nom d'argument inconnu ne doit pas faire un trou."""
    for k in ("file_path", "path", "notebook_path"):
        v = ti.get(k)
        if isinstance(v, str) and v:
            return [v]
    return [v for v in ti.values() if isinstance(v, str) and 0 < len(v) < 1000 and "\n" not in v
            and ("/" in v or _BS in v)]


# ── les commandes ───────────────────────────────────────────────────────

def _commande(motif, texte):
    m = motif.strip()
    if m.endswith(":*"):
        p = m[:-2].rstrip()
        return texte == p or texte.startswith(p + " ")
    if "*" not in m:
        return texte == m
    if m.endswith(" *") and texte == m[:-2].rstrip():
        return True
    return re.fullmatch(".*".join(re.escape(x) for x in m.split("*")), texte, re.S) is not None


def _morceaux(cmd):
    out = [cmd.strip()]
    for x in COUPE.split(cmd):
        x = x.strip()
        if x and x not in out:
            out.append(x)
    return out


# ── le jugement ─────────────────────────────────────────────────────────

def _touche(regle, outil, brut, ti, projet, cwd, maison):
    nom, motif = _decoupe(regle)
    if nom is None:
        return False
    if nom in COMMANDE:
        famille = outil == "Bash"
    elif nom in ECRIT:
        famille = outil in ECRIT
    elif nom in LIT:
        famille = outil in LIT if nom == "Read" else outil == nom
    elif nom in SOUS_AGENT:
        famille = outil in SOUS_AGENT
    else:
        famille = nom in (outil, brut)
    if not famille:
        return False
    if motif is None or motif.strip() in ("", "*", "**"):
        return True
    if nom in COMMANDE:
        cmd = ti.get("command")
        return isinstance(cmd, str) and any(_commande(motif, x) for x in _morceaux(cmd))
    if nom in ECRIT or nom == "Read":
        exprs = motifs(motif, projet, cwd, maison)
        for c in _chemins(ti):
            for cible in _cibles(c, cwd):
                if any(e.match(cible) for e in exprs):
                    return True
        return False
    return False        # un outil précisé d'une façon que la garde ne sait pas lire


def juge(d, projet=None, maison=None):
    """`(genre, règle, fichier)` de la première règle qui touche ce geste, ou None."""
    outil = d.get("tool_name")
    ti = d.get("tool_input")
    if not isinstance(outil, str) or not outil:
        return None
    if not isinstance(ti, dict):
        ti = {}
    cwd = d.get("cwd") if isinstance(d.get("cwd"), str) and d.get("cwd") else None
    projet = projet or os.environ.get("CLAUDE_PROJECT_DIR") or cwd
    brut = d.get("outil_hote") if isinstance(d.get("outil_hote"), str) else outil
    m = _maison(maison)
    for genre, regle, source in regles(projet, m):
        try:
            if _touche(regle, outil, brut, ti, projet, cwd or projet, m):
                return (genre, regle, source)
        except (re.error, ValueError, TypeError, OSError):
            continue        # une règle qu'on ne sait pas lire ne juge rien
    return None


def motif_refus(regle, source):
    return ("droits : ce geste est refusé par les réglages de ce projet.\n\n"
            "  règle  : %s\n  écrite : %s\n\n"
            "Ce refus est posé par l'humain. Ne tente pas le geste par un autre chemin "
            "(une commande à la place de l'outil, un autre dossier) : si tu en as besoin, "
            "écris-le dans ton todo, adressé à l'humain, avec la raison." % (regle, source))


def annonce(projet, maison=None):
    """Ce que le début de session dit des refus que l'hôte ne tient pas."""
    n = non_tenus(projet, maison)
    if not n:
        return ""
    return ("DROITS — ces refus des réglages du projet ne sont appliqués par aucune garde sous cet "
            "hôte ; ils valent quand même pour toi, tiens-les de toi-même :\n"
            + "\n".join("  · %s" % r for r in n[:40]))


def main(entree):
    try:
        d = json.loads(entree)
    except (ValueError, RecursionError):
        return
    if not isinstance(d, dict) or d.get("hote") != "antigravity":
        return      # sous Claude Code, l'hôte applique lui-même ses réglages
    v = juge(d)
    if v is None:
        return
    import sys
    genre, regle, source = v
    if genre == "deny":
        texte = motif_refus(regle, source)
    else:
        texte = "droits : les réglages de ce projet demandent l'accord de l'humain pour ce geste (règle %s)." % regle
    sys.stdout.write(json.dumps({"hookSpecificOutput": {
        "hookEventName": "PreToolUse",
        "permissionDecision": genre,
        "permissionDecisionReason": texte,
    }}, ensure_ascii=False) + "\n")
