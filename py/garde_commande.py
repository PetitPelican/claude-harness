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

    Bash        mind-guard, production, coffre, consignes, contournement, envoi
    PowerShell  production, contournement, envoi

La garde des contournements (0.20.7) s'est ajoutée ici plutôt qu'en sixième hook,
pour la raison même de ce fichier.

Les gardes séparées restent appelables (`harnais coffre`, …) : les tests, les
contrôles et le banc les jouent une à une.

UNE GARDE QUI PLANTE n'arrête pas les autres. Son erreur s'écrit sur la sortie
d'erreur, au même format que `main.py`, et la suivante juge quand même. Si aucune
ne décide, le code est 1 (l'erreur se voit, la commande passe), comme avant.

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
          ("consignes", "consignes"), ("contournement", "contournement"), ("envoi", "envoi"))
PAR_OUTIL = {"PowerShell": ("production", "contournement", "envoi")}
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


def _erreur(sous, e):
    # Le même message que `main.py` pour une garde lancée seule.
    import traceback
    ou = traceback.extract_tb(e.__traceback__)[-1]
    sys.stderr.write("harnais : erreur interne dans « %s » — %s: %s (%s:%s). "
                     "Le garde n'a pas jugé.\n" % (sous, type(e).__name__, e,
                                                  ou.filename.rsplit("/", 1)[-1], ou.lineno))


def juge(entree, gardes=None):
    """(sortie de la première garde qui décide, ou "" ; code de sortie)."""
    code = 0
    for sous, nom in gardes if gardes is not None else gardes_pour(entree):
        tampon = io.StringIO()
        vraie, sys.stdout = sys.stdout, tampon
        try:
            __import__(nom).main(entree)
        except SystemExit:
            raise
        except Exception as e:      # noqa — une garde qui plante ne fait pas taire les autres
            _erreur(sous, e)
            code = 1
        finally:
            sys.stdout = vraie
        if tampon.getvalue().strip():
            return tampon.getvalue(), 0
    return "", code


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
