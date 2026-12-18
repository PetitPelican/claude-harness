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

Décision du 17/12/2026 (0.20.9), pour tous les agents : sur leurs branches, ils
travaillent en autonomie, demandes de fusion comprises ; le clic garde la branche de
développement principale (`dev`) ET la Production. `dev` compte donc parmi les
branches principales, et `gh pr merge` se juge sur la branche qui reçoit.

CE QUI ATTEND LE CLIC DE L'HUMAIN (décision `ask`, jamais un refus) :
  · un `git push` qui touche une branche principale (`main`, `master`, `dev`,
    `develop`, `development`, et celles que le projet déclare en `production:`), sous
    toutes ses formes (`git -C x push`, derrière `cd`, `env`, `Set-Location`, au
    milieu d'une ligne) — sauf `--dry-run` / `-n`. La cible : chaque refspec
    (`x:main`, `HEAD:main`, `main`, `refs/heads/main`, la demande de revue
    `refs/for/main`, la suppression `:main` / `--delete main`) ; sans refspec,
    la branche amont de la branche courante, ou à défaut la branche courante ;
    `--all` et `--mirror` touchent tout. Dans le doute (variable, branche
    introuvable, tête détachée), le clic ; une boucle `for b in x y` sur des
    noms écrits en clair se lit nom par nom (14/12/2026) ;
  · un `git merge` dont la branche qui reçoit est une branche principale
    : la branche courante du dossier visé, ou celle qu'un `git checkout` /
    `git switch` plus tôt sur la même ligne vient de prendre. Rattraper `dev` sur
    `origin/dev` n'est pas une fusion ;
  · `gh pr merge` vers une branche principale, ou dont la cible ne se lit pas (elle
    est demandée à GitHub), et l'API GitHub en écriture vers une fusion.

CE QUI PASSE : les commits ; le push d'une branche de travail ou des seules
étiquettes (`--tags`) ; les merges et demandes de fusion entre branches de travail ;
`git merge --abort` ; tout le reste.

Le garde de la Production juge en plus, et lui REFUSE sans laissez-passer :
un refus l'emporte sur une demande.

MISE EN LIGNE LIBRE (0.19.29, décision du 05/12/2026) : un projet dont les règles
portent `production-oui: non` ne demande plus le clic pour ses branches de
production déclarées (`production:`), à l'agent qui a le droit de les pousser ;
la garde de la Production journalise chaque geste. Les autres branches
principales et le doute attendent toujours.

**fail-open** sur une entrée illisible : la commande suit ses réglages, comme avant.
"""
import os
import re
import sys

import production as P

DEVELOPPEMENT = {"dev", "develop", "development"}
PRINCIPALES = {"main", "master"} | DEVELOPPEMENT
CD = {"cd", "pushd", "set-location", "sl", "push-location"}
# Le hook a 30 s et, au-delà, laisse passer : trois lectures de 6 s au plus, puis le doute.
LECTURES_GITHUB = 3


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


def _cible_pr(dossier, demande, depot):
    """La branche qui reçoit la demande de fusion, lue sur GitHub, ou "" si elle ne se lit pas."""
    import subprocess
    cmd = ["gh", "pr", "view"] + ([demande] if demande else []) + ["--json", "baseRefName",
                                                                  "-q", ".baseRefName"]
    if depot:
        cmd += ["-R", depot]
    try:
        o = subprocess.run(cmd, cwd=dossier, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                           stderr=subprocess.PIPE, timeout=6)
    except (OSError, subprocess.SubprocessError):
        return ""
    return o.stdout.decode("utf-8", "replace").strip() if o.returncode == 0 else ""


# options de `gh pr merge` qui portent une valeur dans le jeton suivant
FUSION_PORTEUSES = {"-b", "--body", "-F", "--body-file", "-t", "--subject", "-A", "--author-email",
                    "--match-head-commit"}
# La cible change sur la ligne même (`gh pr edit 3 --base main && gh pr merge 3`) : GitHub
# rendrait l'ancienne. Un autre dépôt par l'environnement ne se lit pas non plus.
CIBLE_BOUGE = re.compile(r"--base\b|\s-B\b|\bbase=|\bGH_(?:REPO|HOST)=")


def _fusion_principale(args, depot, dossier, cible_pr, prise, principales):
    """La branche principale qu'un `gh pr merge <args>` atteint, "?" dans le doute, ou None."""
    demande, j = "", 0
    while j < len(args):
        a = args[j]
        if a in FUSION_PORTEUSES:
            j += 2
            continue
        if not a.startswith("-"):
            demande = a
            break
        j += 1
    demande = demande or prise or ""
    if re.search(r"[$`*]", demande + depot):
        return "?"
    cible = cible_pr(dossier, demande, depot)
    if not cible:
        return "?"
    return cible if cible in principales else None


def _rattrapage(args, recoit):
    """`git merge origin/dev` sur `dev` : la copie rattrape, rien n'entre dans `dev`."""
    if recoit not in DEVELOPPEMENT:
        return False
    sources = [a for a in args if not a.startswith("-")]
    return sources in (["origin/" + recoit], ["@{u}"], ["@{upstream}"])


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


# 18/12/2026 : `git push -u origin da/x > $S/push.txt 2>&1` arrêtait DA. Le fichier
# de sortie, nommé par une variable, était lu comme la branche visée. Une redirection
# et sa cible ne sont pas des arguments de git ; le numéro collé devant (`2>`) non plus.
REDIRECTIONS = {">", ">>", "<", "<<", "<<<", ">&", "<&", "&>", "&>>", ">|", "<>"}


def _sans_redirections(args):
    """Les arguments sans les redirections ni leur cible."""
    reste, j = [], 0
    while j < len(args):
        a = args[j]
        if a in REDIRECTIONS:
            j += 2
            continue
        if a.isdigit() and j + 1 < len(args) and args[j + 1] in REDIRECTIONS:
            j += 1
            continue
        reste.append(a)
        j += 1
    return reste


_LITTERAL = re.compile(r"^[A-Za-z0-9._/@+:-]+$")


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
            # Une liste illisible le reste : la boucle suivante, même en clair, ne la
            # rachète pas (17/12/2026 : le garde plantait là, et tout passait).
            if mots and all(_LITTERAL.match(m) for m in mots) and liees.get(var, []) is not None:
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


def a_envoyer(cmd, base, courante=_courante, amont=_amont, principales=PRINCIPALES,
              cible_pr=_cible_pr):
    """La raison si la ligne pousse ou fusionne vers une branche principale, sinon None."""
    jetons = P._jetons(cmd)
    liees = _boucles(jetons, cmd)
    # Une fusion par l'API, ou une branche principale déplacée à la main.
    fusion = re.compile(P.FUSION_API.pattern + r"|git/refs/heads/(?:%s)(?![\w./-])"
                        % "|".join(re.escape(b) for b in sorted(principales)))
    cwd, prises, i, lues = base, {}, 0, 0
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
            args = _sans_redirections(jetons[k + 1:fin])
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
                    if recoit in principales and not _rattrapage(args, recoit):
                        return "`git merge` vers `%s`, la branche principale" % recoit
        elif prog == "gh":
            mots, depot = P._sans_depot(jetons[tete + 1:fin])
            if mots[:2] == ["pr", "merge"] and not ({"--help", "-h"} & set(mots)):
                for jeu in _deplie(mots[2:], liees):
                    lues += 1
                    vise = ("?" if lues > LECTURES_GITHUB or CIBLE_BOUGE.search(cmd) else
                            _fusion_principale(jeu, depot, cwd, cible_pr,
                                               prises.get(os.path.normcase(cwd)), principales))
                    if vise == "?":
                        return "`gh pr merge` dont la branche qui reçoit ne se lit pas"
                    if vise is not None:
                        return "`gh pr merge` vers `%s`, la branche principale" % vise
            reste = " ".join(mots)
            if mots[:1] == ["api"] and fusion.search(reste) and P.ECRIT_GITHUB.search(" " + reste + " "):
                return "`gh api` demande une fusion sur GitHub"
        i = fin + 1 if fin < len(jetons) else fin
    if "api.github.com" in cmd and fusion.search(cmd) and P.ECRIT_GITHUB.search(" " + cmd + " "):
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


def _declarees(depart):
    """Les branches de Production que le projet déclare, en plus des noms usuels."""
    r = P.reglage(depart)
    return set(r[1]) if r is not None else set()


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
    depart = os.environ.get("CLAUDE_PROJECT_DIR") or base
    raison = a_envoyer(cmd, base, principales=(PRINCIPALES | _declarees(depart)) - _libres(depart))
    if raison is None:
        return None
    return ("envoi : %s. Décision du 17/12/2026 : l'agent commite, pousse et fusionne librement "
            "sur ses branches de travail ; ce qui entre dans la branche de développement "
            "principale ou dans la Production attend le clic de l'humain." % raison)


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
