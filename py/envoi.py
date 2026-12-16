# -*- coding: utf-8 -*-
"""LE GARDE DES ENVOIS — hook PreToolUse (Bash, PowerShell).

Décision du commanditaire du 24/11/2026 : un agent commite en local sans lui
demander ; ce qui quitte la copie de travail ou entre dans la branche principale
attend son clic. Mesuré sur huit jours (17 agents) : environ 1 800 commits, tous
libres, ce qui est voulu ; mais les push ne lui revenaient que là où un réglage
`ask` existait (six agents sans, et aucun réglage ne voyait PowerShell ni un
`git -C <ailleurs> push`), et environ 120 merges sont passés sans lui.

Décision du 01/12/2026 (0.19.26) : un clic par push sur tous les agents, c'était
trop ; le push vers une branche de travail part seul, seul ce qui touche une
branche principale attend.

CE QUI ATTEND LE CLIC DE L'HUMAIN (décision `ask`, jamais un refus) :
  · un `git push` qui touche une branche principale (`main`, `master`), sous
    toutes ses formes (`git -C x push`, derrière `cd`, `env`, `Set-Location`, au
    milieu d'une ligne) — sauf `--dry-run` / `-n`. La cible : chaque refspec
    (`x:main`, `HEAD:main`, `main`, `refs/heads/main`, la demande de revue
    `refs/for/main`, la suppression `:main` / `--delete main`) ; sans refspec,
    la branche amont de la branche courante, ou à défaut la branche courante ;
    `--all` et `--mirror` touchent tout. Dans le doute (variable, branche
    introuvable, tête détachée), le clic ; une boucle `for b in x y` sur des
    noms écrits en clair se lit nom par nom (14/12/2026) ;
  · un `git merge` dont la branche qui reçoit est une branche principale
    (`main`, `master`) : la branche courante du dossier visé, ou celle qu'un
    `git checkout` / `git switch` plus tôt sur la même ligne vient de prendre ;
  · `gh pr merge`, et l'API GitHub en écriture vers une fusion.

CE QUI PASSE : les commits ; le push d'une branche de travail ou des seules
étiquettes (`--tags`) ; les merges entre branches de travail ;
`git merge --abort` ; tout le reste.

Le garde de la Production juge en plus, et lui REFUSE sans laissez-passer :
un refus l'emporte sur une demande.

MISE EN LIGNE LIBRE (0.19.29, décision du 05/12/2026) : un projet dont les règles
portent `production-oui: non` ne demande plus le clic pour ses branches de
production déclarées (`production:`), à l'agent qui a le droit de les pousser ;
la garde de la Production journalise chaque geste. Les autres branches
principales, `gh pr merge` et le doute attendent toujours.

**fail-open** sur une entrée illisible : la commande suit ses réglages, comme avant.
"""
import os
import re
import sys

import production as P

PRINCIPALES = {"main", "master"}
CD = {"cd", "pushd", "set-location", "sl", "push-location"}
FUSION_API = re.compile(r"/merges\b|/pulls/\d+/merge\b")


def _verbe(jetons, k, fin, dossier):
    """(dossier, indice du verbe, verbe) après `git` et ses options globales."""
    while k < fin:
        u = jetons[k]
        if u == "-C" and k + 1 < fin:
            dossier = P._resoudre(dossier, jetons[k + 1])
            k += 2
            continue
        if u.startswith("-"):
            k += 2 if u in P.PORTEUSES else 1
            continue
        return dossier, k, u
    return dossier, k, None


def _branche_prise(args):
    """La branche où mène `git checkout|switch <args>`, ou None (fichiers, détaché)."""
    if "--" in args:
        return None
    j = 0
    while j < len(args):
        a = args[j]
        if a in ("-b", "-B", "-c", "-C", "--orphan") and j + 1 < len(args):
            return args[j + 1]
        if a.startswith("-"):
            j += 1
            continue
        return a
    return None


def _courante(dossier):
    """La branche du dossier, même sans commit encore (`symbolic-ref`, pas `rev-parse`)."""
    import subprocess
    try:
        o = subprocess.run(["git", "-C", dossier, "symbolic-ref", "--short", "-q", "HEAD"],
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=5)
    except (OSError, subprocess.SubprocessError):
        return ""
    return o.stdout.decode("utf-8", "replace").strip() if o.returncode == 0 else ""


def _amont(dossier):
    """La branche amont de la branche courante (`origin/main` -> `main`), ou ""."""
    import subprocess
    try:
        o = subprocess.run(["git", "-C", dossier, "rev-parse", "--abbrev-ref",
                            "--symbolic-full-name", "@{u}"],
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=5)
    except (OSError, subprocess.SubprocessError):
        return ""
    if o.returncode != 0:
        return ""
    amont = o.stdout.decode("utf-8", "replace").strip()
    return amont.split("/", 1)[1] if "/" in amont else amont


# options de `git push` qui portent une valeur dans le jeton suivant
PUSH_PORTEUSES = {"-o", "--push-option", "--repo", "--receive-pack", "--exec"}


def _nom_cible(ref):
    """Le nom de branche visé par une destination de refspec, ou None pour une étiquette."""
    r = ref
    for pre in ("refs/heads/", "refs/for/", "refs/drafts/", "refs/publish/"):
        if r.startswith(pre):
            r = r[len(pre):]
            break
    else:
        if r.startswith("refs/tags/"):
            return None
    return r.split("%", 1)[0]


def _push_principal(args, dossier, courante, amont, prise, principales=PRINCIPALES):
    """La branche principale qu'un `git push <args>` touche, "?" dans le doute, ou None."""
    pos, toutes, tags, j = [], False, False, 0
    while j < len(args):
        a = args[j]
        if a in PUSH_PORTEUSES:
            j += 2
            continue
        if a in ("--all", "--mirror", "--branches"):
            toutes = True
        elif a == "--tags":
            tags = True
        elif not a.startswith("-"):
            pos.append(a)
        j += 1
    if toutes:
        return "toutes les branches"
    refspecs = pos[1:]
    cour = prise if prise is not None else courante(dossier)
    if not refspecs:
        if tags:
            return None
        cible = (amont(dossier) if prise is None else "") or cour
        if not cible:
            return "?"
        return cible if cible in principales else None
    for rs in refspecs:
        if "$" in rs or rs.startswith("%"):
            return "?"
        rs = rs.lstrip("+")
        src, _, dst = rs.partition(":")
        if not _:
            dst = src
        if dst == "HEAD":
            if not cour:
                return "?"
            dst = cour
        nom = _nom_cible(dst)
        if nom in principales:
            return nom
    return None


_LITTERAL = re.compile(r"^[A-Za-z0-9._/@+:-]+$")


def _recoupe(jetons):
    """Un `;` collé à la fin d'un jeton (`));`) ferme aussi la commande (14/12/2026).

    Vérifié mauvais le 14/12 : dans `for b in $(git branch …)); do git push
    origin main; done`, le `;` restait collé aux parenthèses, le `git push`
    était lu comme la suite du `git branch`, et le push vers `main` passait
    sans le clic.
    """
    out = []
    for t in jetons:
        if len(t) > 1 and t.endswith(";") and t not in P.FINS:
            out.extend([t.rstrip(";"), ";"])
        else:
            out.append(t)
    return out


def _boucles(jetons, cmd):
    """Les variables d'une boucle `for X in a b c` sur des noms écrits en clair (14/12/2026).

    Mesuré le 14/12 : `for b in x y; do git push origin "$b"; done` vers des
    branches de travail ouvrait la fenêtre du doute, et deux agents sont restés
    2 h 30 devant. Une liste écrite en toutes lettres se lit : on juge chaque
    nom. Rien n'est lié si la variable est réaffectée ailleurs sur la ligne
    (`X=…`, `read`), ou si un mot de la liste n'est pas un nom en clair.
    """
    liees = {}
    i = 0
    while i + 2 < len(jetons):
        if jetons[i] == "for" and jetons[i + 2] == "in" and re.match(r"^[A-Za-z_]\w*$", jetons[i + 1]):
            var, j, mots = jetons[i + 1], i + 3, []
            while j < len(jetons) and jetons[j] not in P.FINS and jetons[j] != "do":
                mots.append(jetons[j])
                j += 1
            if mots and all(_LITTERAL.match(m) for m in mots):
                liees.setdefault(var, []).extend(mots)
            else:
                liees[var] = None
            i = j
            continue
        i += 1
    for var in list(liees):
        if liees[var] is None or re.search(r"(^|[\s;&|(])%s=|\bread\b" % re.escape(var), cmd):
            del liees[var]
    return liees


def _deplie(args, liees):
    """Les jeux d'arguments une fois chaque variable de boucle remplacée, ou [args]."""
    jeux = [list(args)]
    for var, valeurs in liees.items():
        motif = re.compile(r"\$\{%s\}|\$%s(?![A-Za-z0-9_])" % (re.escape(var), re.escape(var)))
        if not any(motif.search(a) for a in args):
            continue
        jeux = [[motif.sub(v, a) for a in jeu] for jeu in jeux for v in valeurs]
    return jeux


def a_envoyer(cmd, base, courante=_courante, amont=_amont, principales=PRINCIPALES):
    """La raison si la ligne pousse ou fusionne vers une branche principale, sinon None."""
    jetons = _recoupe(P._jetons(cmd))
    liees = _boucles(jetons, cmd)
    cwd, prises, i = base, {}, 0
    while i < len(jetons):
        t = jetons[i]
        if t.lower() in CD and i + 1 < len(jetons) and not jetons[i + 1].startswith("-"):
            cwd = P._resoudre(cwd, jetons[i + 1])
            i += 2
            continue
        fin = i + 1
        while fin < len(jetons) and jetons[fin] not in P.FINS:
            fin += 1
        tete = i
        while tete < fin and P._programme(jetons[tete]) not in ("git", "gh"):
            tete += 1
        prog = P._programme(jetons[tete]) if tete < fin else ""
        if prog == "git":
            dossier, k, verbe = _verbe(jetons, tete + 1, fin, cwd)
            args = jetons[k + 1:fin]
            if verbe == "push":
                if not ({"--dry-run", "-n"} & set(args)):
                    cle = os.path.normcase(dossier)
                    vise = None
                    for jeu in _deplie(args, liees):
                        v = _push_principal(jeu, dossier, courante, amont, prises.get(cle),
                                            principales)
                        if v is not None and v != "?":
                            vise = v
                            break
                        vise = vise or v
                    if vise == "?":
                        return "`git push` dont la branche visée ne se lit pas (variable, tête détachée)"
                    if vise is not None:
                        return "`git push` vers `%s`, la branche principale" % vise
            elif verbe in ("checkout", "switch"):
                b = _branche_prise(args)
                if b:
                    prises[os.path.normcase(dossier)] = b
            elif verbe == "merge":
                if not ({"--abort", "--quit"} & set(args)):
                    cle = os.path.normcase(dossier)
                    recoit = prises[cle] if cle in prises else courante(dossier)
                    if recoit in principales:
                        return "`git merge` vers `%s`, la branche principale" % recoit
        elif prog == "gh":
            mots = jetons[tete + 1:fin]
            if mots[:2] == ["pr", "merge"]:
                return "`gh pr merge` fusionne une demande de fusion"
            reste = " ".join(mots)
            if mots[:1] == ["api"] and FUSION_API.search(reste) and P.ECRIT_GITHUB.search(" " + reste + " "):
                return "`gh api` demande une fusion sur GitHub"
        i = fin + 1 if fin < len(jetons) else fin
    if "api.github.com" in cmd and FUSION_API.search(cmd) and P.ECRIT_GITHUB.search(" " + cmd + " "):
        return "l'API GitHub demande une fusion"
    return None


def _libres(depart):
    """Les branches de production que ce projet met en ligne sans le oui (0.19.29)."""
    r = P.reglage(depart)
    if r is None or not r[5]:
        return set()
    nomme = r[2]
    if nomme and P.agent_appelant(depart).lower() != nomme.lower():
        return set()
    return set(r[1])


def juge(d):
    """La raison de demander le clic (`str`), ou None pour laisser la commande à ses réglages."""
    if not isinstance(d, dict) or d.get("tool_name") not in ("Bash", "PowerShell"):
        return None
    ti = d.get("tool_input") if isinstance(d.get("tool_input"), dict) else {}
    cmd = ti.get("command")
    if not isinstance(cmd, str):
        return None
    if d.get("tool_name") == "PowerShell":
        cmd = cmd.replace("\\", "/")
    base = d.get("cwd") or os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd()
    raison = a_envoyer(cmd, base, principales=PRINCIPALES - _libres(
        os.environ.get("CLAUDE_PROJECT_DIR") or base))
    if raison is None:
        return None
    return ("envoi : %s. Décision du 01/12/2026 : l'agent commite et pousse ses branches "
            "de travail librement ; ce qui touche la branche principale (push ou merge) "
            "attend le clic de l'humain." % raison)


def main(entree):
    bas = entree.lower()
    if "push" not in bas and "merge" not in bas:
        return
    import json
    try:
        d = json.loads(entree)
    except (ValueError, RecursionError):
        return
    raison = juge(d)
    if raison is not None:
        sys.stdout.write(json.dumps({"hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "ask",
            "permissionDecisionReason": raison,
        }}, ensure_ascii=False) + "\n")
