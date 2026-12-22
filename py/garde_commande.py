# -*- coding: utf-8 -*-
"""LA GARDE DES COMMANDES — un seul hook PreToolUse par outil shell (0.19.22).

POURQUOI. Jusqu'à 0.19.20, chaque commande Bash lançait CINQ hooks : `mind-guard`,
`production`, `coffre`, `consignes` et `envoi`, chacun son `sh`, chacun son Python.
Mesuré le 27/11/2026 : 0,6 à 1 s chacun seul, 0,86 s de médiane pour les cinq en
parallèle sur une commande neutre. Sur une machine chargée (navigateurs sans écran,
54 processus Python), les cinq ont dépassé leur délai ensemble : cinq avis « didn't
answer in time », et la commande est passée SANS contrôle.

CE QU'ELLE FAIT. Un seul Python, qui appelle dans l'ordre les mêmes fonctions que
les cinq hooks d'avant, avec la même charge. Le premier qui rend une décision
l'emporte : sa sortie est rendue telle quelle, octet pour octet, et les suivants ne
jugent pas. L'ordre est celui de la déclaration d'avant ; les quatre gardes qui
refusent passent avant `envoi`, qui ne fait que demander le clic de l'humain.

    Bash        mind-guard, production, coffre, consignes, contournement, rafale, envoi
    PowerShell  les mêmes, sur la commande traduite en Bash (`powershell.py`) ;
                production, contournement et envoi jugent aussi le texte d'origine

POWERSHELL JUGÉ COMME BASH (audits du CTO et d'Archi, 22/12/2026). Jusque-là,
sous PowerShell, seules production, contournement et envoi jugeaient :
`Get-Content .env`, `Set-Content CLAUDE.md`, un commit de faits passaient. Chaque
garde joue maintenant aussi la commande traduite ; sous Bash, un `powershell -c`
ou `pwsh -Command` est déplié et traduit de même.

Les gardes des contournements (0.20.7) et des rafales (0.21.1) se sont ajoutées ici
plutôt qu'en hooks de plus, pour la raison même de ce fichier.

Les gardes séparées restent appelables (`harnais coffre`, …) : les tests, les
contrôles et le banc les jouent une à une.

UNE GARDE QUI PLANTE n'arrête pas les autres. Son erreur s'écrit sur la sortie
d'erreur, au même format que `main.py`, et la suivante juge quand même. Si aucune
ne décide, la commande est REFUSÉE, avec la ligne de l'erreur (22/12/2026 ; avant,
code 1 et la commande passait sans jugement) ; si seule la garde des envois a
planté, le clic de l'humain est demandé.

LE DÉLAI (décision du 27/11/2026).
  · Côté Claude Code : 30 s (`hooks.json`). Les cinq d'avant avaient 10 à 20 s,
    chacune pour UN processus ; l'unique processus d'aujourd'hui porte tout, et la
    panne mesurée dépassait 10 à 20 s.
  · Au-delà, Claude Code ne bloque rien : il affiche UN avis (contre cinq) et la
    commande passe sans contrôle. Aucun réglage du hook ne change ça — un délai
    dépassé n'est jamais un refus pour Claude Code.
  · D'où une montre INTERNE : une fois Python démarré, si le jugement n'a pas
    rendu après DELAI_JUGEMENT secondes (20), la garde REFUSE elle-même, avec un
    motif qui dit pourquoi. Il reste 10 s au démarrage de `sh` et de Python. Le
    jugement prend normalement quelques millisecondes : 20 s, c'est un `git` bloqué
    ou une machine à genoux, et ces gardes-là refusent quand elles ne peuvent pas
    juger. Seul un démarrage de plus de 30 s laisse encore passer sans contrôle.
"""
import io
import json
import sys

# (nom de la sous-commande, module) — l'ordre est celui de l'ancienne déclaration.
GARDES = (("mind-guard", "mind_guard"), ("production", "production"), ("coffre", "coffre"),
          ("consignes", "consignes"), ("contournement", "contournement"), ("rafale", "rafale"), ("envoi", "envoi"))
PAR_OUTIL = {"PowerShell": ("production", "contournement", "rafale", "envoi")}
DELAI_JUGEMENT = 20.0

MOTIF_DELAI = (
    "garde-commande : la garde du harnais n'a pas fini de juger cette commande en %d s "
    "(machine chargée, ou un `git` bloqué). Elle refuse plutôt que de la laisser passer "
    "sans contrôle. Relancer la commande ; si le refus revient, le dire à l'humain.")


def gardes_pour(entree):
    """Les gardes (nom, module) à jouer, d'après l'outil nommé dans la charge."""
    try:
        outil = json.loads(entree).get("tool_name")
    except (ValueError, RecursionError, AttributeError):
        outil = None
    noms = PAR_OUTIL.get(outil)
    return tuple(g for g in GARDES if noms is None or g[0] in noms)


def traduite(entree):
    """POWERSHELL JUGÉ COMME BASH (audits du 22/12/2026). La charge à juger en plus
    de l'originale, ou None : sous PowerShell, la commande traduite en Bash ; sous
    Bash, les scripts que lance `powershell -c` / `pwsh -Command`, traduits."""
    try:
        d = json.loads(entree)
    except (ValueError, RecursionError):
        return None
    if not isinstance(d, dict) or not isinstance(d.get("tool_input"), dict):
        return None
    cmd = d["tool_input"].get("command")
    if not isinstance(cmd, str):
        return None
    import powershell
    if d.get("tool_name") == "PowerShell":
        bash = powershell.en_bash(cmd)
    elif d.get("tool_name") == "Bash":
        bash = "\n".join(powershell.en_bash(s) for s in powershell.dans_bash(cmd))
    else:
        return None
    if not bash.strip():
        return None
    ti = dict(d["tool_input"], command=bash)
    return json.dumps(dict(d, tool_name="Bash", tool_input=ti), ensure_ascii=False)


def a_jouer(entree):
    """[(sous-commande, module, charge)] dans l'ordre des gardes : pour chacune, la
    charge originale si elle la juge, puis la traduite s'il y en a une."""
    t = traduite(entree)
    pour = gardes_pour(entree)
    out = []
    for g in GARDES:
        if g in pour:
            out.append(g + (entree,))
        if t is not None:
            out.append(g + (t,))
    return out


def _erreur(sous, e):
    """Le message de `main.py` pour une garde lancée seule ; rend sa ligne courte."""
    import traceback
    ou = traceback.extract_tb(e.__traceback__)[-1]
    ligne = "« %s » — %s: %s (%s:%s)" % (sous, type(e).__name__, str(e)[:200],
                                         ou.filename.replace("\\", "/").rsplit("/", 1)[-1],
                                         ou.lineno)
    sys.stderr.write("harnais : erreur interne dans %s. Le garde n'a pas jugé.\n" % ligne)
    return ligne


# Seule la garde des envois ne refuse pas : elle demande le clic de l'humain.
DEMANDENT = ("envoi",)
MOTIF_PANNE = (
    "garde-commande : une garde du harnais a planté sur cette commande (%s) et n'a pas pu "
    "la juger. Elle %s plutôt que de la laisser passer sans contrôle (audits du 22/12/2026). "
    "Dis-le à l'humain, avec cette ligne ; ne contourne pas la garde.")


def juge(entree, gardes=None):
    """(sortie de la première garde qui décide, ou "" ; code de sortie). Si personne
    ne décide et qu'une garde a planté, la commande est refusée (ou soumise au clic
    de l'humain, si seule la garde des envois a planté)."""
    pannes = []
    liste = [g + (entree,) for g in gardes] if gardes is not None else a_jouer(entree)
    for sous, nom, charge in liste:
        tampon = io.StringIO()
        vraie, sys.stdout = sys.stdout, tampon
        try:
            __import__(nom).main(charge)
        except SystemExit:
            raise
        except Exception as e:      # noqa — une garde qui plante ne fait pas taire les autres
            pannes.append((sous, _erreur(sous, e)))
        finally:
            sys.stdout = vraie
        if tampon.getvalue().strip():
            return tampon.getvalue(), 0
    if not pannes:
        return "", 0
    refuse = any(s not in DEMANDENT for s, _ in pannes)
    return json.dumps({"hookSpecificOutput": {
        "hookEventName": "PreToolUse",
        "permissionDecision": "deny" if refuse else "ask",
        "permissionDecisionReason": MOTIF_PANNE % (
            " ; ".join(l for _, l in pannes),
            "refuse" if refuse else "demande ton clic"),
    }}, ensure_ascii=False) + "\n", 0


def _montre(delai, sortie, verrou, etat):
    """Refuse et termine le processus si le jugement dépasse `delai` secondes."""
    import threading

    def sonne():
        with verrou:
            if etat["fini"]:
                return
            etat["fini"] = True
            sortie.write(json.dumps({"hookSpecificOutput": {
                "hookEventName": "PreToolUse",
                "permissionDecision": "deny",
                "permissionDecisionReason": MOTIF_DELAI % delai,
            }}, ensure_ascii=False) + "\n")
            sortie.flush()
            import os
            os._exit(0)
    t = threading.Timer(delai, sonne)
    t.daemon = True
    t.start()
    return t


def main(entree, delai=None):
    import threading
    sortie = sys.stdout
    verrou = threading.Lock()
    etat = {"fini": False}
    montre = _montre(DELAI_JUGEMENT if delai is None else delai, sortie, verrou, etat)
    try:
        texte, code = juge(entree)
    finally:
        montre.cancel()
    with verrou:
        if etat["fini"]:            # la montre a déjà parlé
            return 0
        etat["fini"] = True
        if texte:
            sortie.write(texte)
    return code
