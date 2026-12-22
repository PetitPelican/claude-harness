# -*- coding: utf-8 -*-
"""LA GARDE DES RAFALES — ce qui a déjà lancé des milliers de processus git.

POURQUOI. Le 22/12/2026 à 11 h 35, la mise à jour d'une copie git ALLÉGÉE
(`--filter=blob:none`) a lancé 5 300 processus : chaque objet manquant relançait un
git, et l'entretien automatique en relançait d'autres. Tous les agents du poste
recevaient « fork: Resource temporarily unavailable ».

CE QU'ELLE REFUSE, sans laissez-passer :
  · fabriquer une copie allégée : `git clone|fetch|pull|submodule … --filter`,
    `gh repo clone … -- --filter`, ou la poser à la main par la configuration ;
  · remettre en route l'entretien automatique de git pour tout le poste :
    `maintenance.auto`, `gc.auto` (les activer, les retirer, retirer leur section,
    éditer ou écrire la configuration globale à la main), `git maintenance start`.

CE QU'ELLE NE VOIT PAS : un programme qui lance git lui-même, une retouche de
`~/.gitconfig` par l'outil d'édition, et une copie DÉJÀ allégée qu'on met à jour
sans `--filter`. Elle ne borne pas les processus : c'est au poste de le faire.

**fail-open** sur une entrée illisible, comme les autres gardes de commande.
"""
import json
import os
import re
import sys

import consignes as C
import production as P

PORTE_UNE_COPIE = {"clone", "fetch", "pull", "submodule"}
FILTRE = re.compile(r"^--fil(?:t(?:er?)?)?(?:=|$)")     # git accepte l'option abrégée
CLES_PARTIELLE = re.compile(r"(?:^remote\..+\.(?:partialclonefilter|promisor)$|^extensions\.partialclone$)", re.I)
CLES_ENTRETIEN = {"maintenance.auto", "gc.auto"}
SECTIONS = {"maintenance", "gc"}
FAUX = {"false", "no", "off", "0"}
# Les options de `git config` qui emportent le mot suivant.
AVEC_VALEUR = {"-f", "--file", "--blob", "--type", "--default", "--comment", "--value"}
LECTURE = {"--get", "--get-all", "--get-regexp", "--get-urlmatch", "-l", "--list", "get", "list"}

POURQUOI = ("Le 22/12/2026, la mise à jour d'une copie git allégée a lancé 5 300 processus et "
            "bloqué tous les agents du poste. Pas de laissez-passer.")
QUE_FAIRE_COPIE = ("À faire : cloner ENTIER, une seule branche, sans --filter — "
                   "`git clone --single-branch --branch <branche> <dépôt> <dossier temporaire>` — "
                   "et supprimer le dossier après.")
QUE_FAIRE_ENTRETIEN = ("À faire : laisser `maintenance.auto=false` et `gc.auto=0` dans la "
                       "configuration globale. Si un dépôt a besoin d'un entretien, le lancer une "
                       "fois, à la main, dans ce dépôt (`git gc`) ; pour le reste, le dire à l'humain.")


def _config_du_poste(chemin):
    """`~/.gitconfig` ou `~/.config/git/config` du poste — pas celui d'un dossier d'essai."""
    c = chemin.strip("'\"").replace("\\", "/")
    maison = (os.environ.get("HOME") or os.environ.get("USERPROFILE") or "").replace("\\", "/")
    for prefixe in ("~/", "$HOME/", "${HOME}/", maison.rstrip("/") + "/" if maison else "~/"):
        if c.startswith(prefixe):
            return c[len(prefixe):] in (".gitconfig", ".config/git/config")
    return False


def _config(args):
    """(refuser la copie allégée ?, refuser l'entretien ?) pour les arguments de `git config`."""
    globale, mots, options = False, [], set()
    k = 0
    while k < len(args):
        a = args[k]
        if a in ("--global", "--system"):
            globale = True
        elif a in ("-f", "--file") and k + 1 < len(args):
            globale = globale or _config_du_poste(args[k + 1])
            k += 1
        elif a.startswith("--file="):
            globale = globale or _config_du_poste(a[len("--file="):])
        elif a in AVEC_VALEUR:
            k += 1
        elif a.startswith("-"):
            options.add(a)
        else:
            mots.append(a)
        k += 1
    action = mots.pop(0) if mots and mots[0] in (
        "set", "unset", "get", "list", "edit", "remove-section", "rename-section") else None
    if action in LECTURE or options & LECTURE:
        return False, False
    retire = action == "unset" or bool(options & {"--unset", "--unset-all"})
    section = action in ("remove-section", "rename-section") or bool(
        options & {"--remove-section", "--rename-section"})
    edite = action == "edit" or bool(options & {"-e", "--edit"})
    cle = mots[0].lower() if mots else ""
    ecrit = len(mots) > 1
    allege = bool(mots) and bool(CLES_PARTIELLE.match(mots[0])) and ecrit and not retire \
        and mots[1].lower() not in FAUX
    if not globale:
        return allege, False
    if edite or (section and cle in SECTIONS):
        return allege, True
    if cle in CLES_ENTRETIEN:
        if retire:
            return allege, True
        if ecrit:
            valeur = mots[1].lower()
            return allege, (valeur != "0") if cle == "gc.auto" else (valeur not in FAUX)
    return allege, False


def _sans_textes_joints(cmd):
    """Un heredoc est un texte — sauf s'il nourrit un shell."""
    hors, corps = C._decoupe(cmd)
    joues = [b for ligne, b in corps if re.search(r"(?:^|[\s;&|/])(?:ba|z|da)?sh\b[^<]*<<", ligne)]
    # La marque `<<FIN` part avec son corps : relue, elle ferait du RESTE de la commande un heredoc.
    hors = re.sub(r"(?<!<)<<-?[ \t]*(['\"]?)[A-Za-z_]\w*\1", "", hors)
    return "\n".join([hors] + joues)


def motif(cmd):
    """Le motif du refus, ou None."""
    jetons = P._jetons(_sans_textes_joints(cmd))
    i = 0
    while i < len(jetons):
        fin = i + 1
        while fin < len(jetons) and jetons[fin] not in P.FINS:
            fin += 1
        tete = i
        while tete < fin and P._programme(jetons[tete]) not in ("git", "gh"):
            tete += 1
        prog = P._programme(jetons[tete]) if tete < fin else ""
        if prog == "gh":
            mots = jetons[tete + 1:fin]
            if mots[:2] == ["repo", "clone"] and any(FILTRE.match(m) for m in mots):
                return _refus("cette commande fabrique une copie git allégée", QUE_FAIRE_COPIE)
        elif prog == "git":
            k = tete + 1
            while k < fin and jetons[k].startswith("-"):
                k += 2 if jetons[k] in P.PORTEUSES else 1
            verbe = jetons[k] if k < fin else ""
            args = jetons[k + 1:fin]
            if verbe in PORTE_UNE_COPIE and any(FILTRE.match(a) for a in args):
                return _refus("cette commande fabrique une copie git allégée", QUE_FAIRE_COPIE)
            if verbe == "maintenance" and args[:1] == ["start"]:
                return _refus("`git maintenance start` remet l'entretien automatique en route",
                              QUE_FAIRE_ENTRETIEN)
            if verbe == "config":
                allege, entretien = _config(args)
                if allege:
                    return _refus("ce réglage transforme le dépôt en copie allégée", QUE_FAIRE_COPIE)
                if entretien:
                    return _refus("cette commande remet en route l'entretien automatique de git pour "
                                  "tout le poste", QUE_FAIRE_ENTRETIEN)
        i = fin + 1 if fin < len(jetons) else fin
    if C.ecrit_vers(_sans_textes_joints(cmd), _config_du_poste, re.compile(r"\.gitconfig|\.config/git/config")):
        return _refus("cette commande écrit à la main la configuration globale de git, où l'entretien "
                      "automatique est coupé", "À faire : passer par `git config --global <clé> <valeur>`.")
    return None


def _refus(quoi, que_faire):
    return "rafale : %s.\n\n%s\n\n%s" % (quoi, POURQUOI, que_faire)


def juge(d):
    if not isinstance(d, dict) or d.get("tool_name") not in ("Bash", "PowerShell"):
        return None
    ti = d.get("tool_input") if isinstance(d.get("tool_input"), dict) else {}
    cmd = ti.get("command")
    if not isinstance(cmd, str):
        return None
    if d.get("tool_name") == "PowerShell":
        cmd = cmd.replace("\\", "/")
    return motif(cmd)


def main(entree):
    bas = entree.lower()
    if "git" not in bas and "--fil" not in bas:
        return
    try:
        d = json.loads(entree)
    except (ValueError, RecursionError):
        return
    raison = juge(d)
    if raison is not None:
        sys.stdout.write(json.dumps({"hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "deny",
            "permissionDecisionReason": raison,
        }}, ensure_ascii=False) + "\n")
