# -*- coding: utf-8 -*-
"""LA GARDE DES AGENTS EXPERTS (B16) — ce qui identifie quelqu'un ne part pas avec le dépôt.

Un agent au profil expert (`HARNAIS_PROFIL=expert`) range ce qui IDENTIFIE
quelqu'un — numéros, adresses, état civil, montants payés — dans un REGISTRE
LOCAL (`local/registre.md`, à côté des faits), jamais dans une fiche partagée :
le dépôt part sur un serveur et chez d'autres personnes. La garde vérifie ce
qu'une machine peut vérifier sans se tromper : un registre que git SUIT n'est
pas local. Une fois par état, comme les autres gardes d'état.

LE JUGE DES FAITS A ÉTÉ RETIRÉ (20/12/2026). Du 12/10 au 20/12/2026, cette garde
appelait en plus un modèle en fin de tour, pour dire si un fait donné par le
commanditaire était noté quelque part. Mesuré sur un poste réel au jour du
retrait : 1 014 passages en deux mois, 1 014 « juge muet », aucun avis rendu,
aucun renvoi — le programme du modèle n'était pas joignable depuis le hook, et
rien d'autre que le journal ne le disait. Une garde qui se croit active et ne
l'est pas est pire que pas de garde : la règle « un fait donné se note le tour
même » se lisait comme tenue.

Ce n'était pas qu'une panne de branchement. Un modèle appelé dans une fin de
tour que l'hôte coupe à 40 s est une porte qui dépend du réseau, d'un délai et
d'une réponse à relire ; et un détecteur à mots-clés ne fait pas mieux (mesuré
le 12/10/2026 sur 86 messages : il en signale plus d'un sur deux, et en rate).
La règle reste écrite au briefing de l'expert ; ce qui la portera est un geste
de l'agent, validé par le commanditaire — pas un juge.
"""
import os

REGISTRE = os.path.join("local", "registre.md")


def actif():
    import socle
    return socle.profil_expert()


def registre_local(d_fact):
    """`local/registre.md`, À CÔTÉ des faits (dans `brain/`), jamais dedans : les
    faits partent avec le dépôt, le registre reste sur la machine."""
    return os.path.join(os.path.dirname(d_fact.rstrip("/\\")), REGISTRE)


def ignore_par_git(chemin):
    """Le dépôt qui contient ce chemin l'ignore-t-il ? `git check-ignore` répond
    même pour un fichier qui n'existe pas encore. Hors dépôt : vrai (rien à suivre)."""
    import subprocess
    d = os.path.dirname(chemin)
    while d and not os.path.isdir(d):
        d = os.path.dirname(d)
    try:
        r = subprocess.run(["git", "check-ignore", "-q", chemin], cwd=d or ".",
                           stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return False
    if r.returncode == 128:          # pas un dépôt
        return True
    return r.returncode == 0


# ── la garde ────────────────────────────────────────────────────────────────

SUFFIXE_ETAT = ".registre"


def _sig(*parts):
    import hashlib
    return hashlib.sha1("|".join(parts).encode("utf-8")).hexdigest()[:16]


def _lis(f):
    try:
        with open(f, encoding="utf-8") as h:
            return h.read().strip()
    except (OSError, ValueError):
        return ""


def _ecris(f, texte):
    try:
        with open(f, "w", encoding="utf-8") as h:
            h.write(texte)
    except OSError:
        pass


def garde(d_fact, ed, session, affiche):
    """None quand il n'y a rien à dire ; sinon `(message, "B16-local", "1")`.

    `affiche(chemin)` rend le chemin tel qu'on le nomme à l'agent. Aucun appel
    hors de la machine, aucun modèle : `git check-ignore`, et rien d'autre."""
    if d_fact is None or not os.path.isdir(d_fact):
        return None
    registre = registre_local(d_fact)
    if not os.path.isfile(registre) or ignore_par_git(registre):
        return None
    # UNE FOIS PAR ÉTAT : le témoin est de session, la purge des témoins de
    # session l'emporte avec les autres.
    f = os.path.join(ed, session + SUFFIXE_ETAT)
    s = _sig("local", registre)
    if _lis(f) == s:
        return None
    _ecris(f, s)
    return (MSG_LOCAL.format(registre=affiche(registre),
                             dossier=os.path.dirname(REGISTRE) + "/"),
            "B16-local", "1")


MSG_LOCAL = (
    "attente : le registre local ({registre}) est SUIVI par le dépôt. Ce qui identifie "
    "quelqu'un partirait avec lui — sur GitHub, et chez l'autre personne.\n\n"
    "Ajoute `{dossier}` au `.gitignore` du dépôt qui le contient ; s'il a déjà été "
    "enregistré, retire-le de l'index (`git rm --cached`) sans l'effacer, et dis-le à "
    "l'humain."
)
