# -*- coding: utf-8 -*-
"""LE BATTEMENT — chaque crochet du paquet note qu'il a tourné (21/12/2026).

Une garde qui ne tourne plus ne dit rien : un crochet mal déclaré, un lanceur
introuvable, une version jamais servie, et le silence ressemble à « rien à
signaler ». Les relevés du CTO l'ont montré plusieurs fois (le carnet d'équipe
se croyait actif sans avoir jamais rien versé). Le battement rend ce silence
visible : pour chaque agent et chaque crochet, la dernière fois qu'il a tourné,
combien de temps, comment il est sorti — et s'il a planté, où.

OÙ : `socle()/battement/<projet>/<crochet>.json`, un fichier par crochet. Les
crochets d'un même événement tournent EN PARALLÈLE ; un fichier commun serait
relu et réécrit par plusieurs à la fois, et l'un effacerait l'autre.

COÛT : `usage` tourne après chaque lecture de fichier et doit rester de l'ordre
de la milliseconde. Un passage ordinaire (sorti 0, rapide, sans erreur) n'est
donc réécrit qu'une fois par minute au plus ; tout ce qui sort de l'ordinaire —
un refus, une erreur, une lenteur — s'écrit toujours.

LA FIN DE TOUR SOUS DÉLAI. Claude Code tue la fin de tour à 40 s, et un crochet
tué ne dit rien. Chaque passage plus long que LENT_S est compté (dates des
sept derniers jours), pour que la mesure puisse dire « cette garde frôle son
délai » avant qu'elle ne soit tuée.

Rien ici ne doit jamais faire échouer un crochet : toute erreur d'écriture est
avalée, parce que le battement est un témoin, pas une garde. Une écriture
manquée se voit d'elle-même — par un battement absent ou vieux.
"""
import os

# Un passage ordinaire n'est réécrit qu'une fois par minute.
ORDINAIRE_S = 60.0
# Au-delà, une fin de tour s'approche de son délai (40 s, tuée sans un mot).
LENT_S = 30.0
# Les lenteurs gardées : sept jours.
LENTS_JOURS = 7

# Posé par une garde au moment où elle refuse (`attente.sortie`), lu ici.
GARDE = [None]


# LE CHEMIN ORDINAIRE N'IMPORTE NI `hashlib`, NI `json`, NI `re` : mesuré le
# 21/12/2026, les trois ajoutaient 21 ms à chaque lecture de fichier (8,7 ms pour
# `hashlib`, 12,6 ms pour `socle` qui charge `json` et `re`). `zlib` est compilé
# dans l'interpréteur ; le dossier d'état est lu comme `socle.socle()` le lit, et
# un test vérifie que les deux disent la même chose.
_PERMIS = frozenset("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789._-")


def _cle(projet):
    import zlib
    nom = os.path.basename(os.path.normpath(projet)) or "racine"
    nom = "".join(c if c in _PERMIS else "-" for c in nom).strip("-") or "projet"
    h = zlib.crc32(os.path.normcase(os.path.realpath(projet)).encode("utf-8"))
    return "%s-%08x" % (nom, h)


def projet_courant():
    return os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd()


def _socle():
    """`socle.socle()`, sans en payer l'import."""
    d = os.environ.get("CLAUDE_PLUGIN_DATA")
    if d:
        return d
    maison = os.environ.get("HOME") or os.environ.get("USERPROFILE") or "."
    return os.path.join(maison, ".claude")


def dossier(projet=None):
    return os.path.join(_socle(), "battement", _cle(projet or projet_courant()))


def note(crochet, debut, fin, code, erreur=None, projet=None):
    """Écrit le battement de `crochet`. `debut`, `fin` : `time.time()`."""
    try:
        _note(crochet, debut, fin, code, erreur, projet)
    except Exception:       # noqa — un témoin ne fait jamais tomber ce qu'il observe
        pass


def _note(crochet, debut, fin, code, erreur, projet):
    projet = projet or projet_courant()
    d = dossier(projet)
    f = os.path.join(d, crochet + ".json")
    ms = int(round((fin - debut) * 1000))
    lent = ms >= LENT_S * 1000
    garde = GARDE[0]
    ordinaire = (code == 0 and erreur is None and not lent and garde is None)
    if ordinaire:
        try:
            if fin - os.stat(f).st_mtime < ORDINAIRE_S:
                return
        except OSError:
            pass
    import json
    ancien = {}
    try:
        with open(f, encoding="utf-8") as h:
            ancien = json.load(h)
        if not isinstance(ancien, dict):
            ancien = {}
    except (OSError, ValueError):
        pass
    lents = [t for t in ancien.get("lents", []) if isinstance(t, (int, float))
             and fin - t < LENTS_JOURS * 86400]
    if lent:
        lents.append(int(fin))
    v = {
        "crochet": crochet,
        "projet": projet,
        "quand": int(fin),
        "ms": ms,
        "code": code,
        "garde": garde,
        "erreur": erreur,
        "lents": lents[-50:],
    }
    # LES REFUS DES SEPT DERNIERS JOURS, garde par garde. Ils survivent aux
    # passages ordinaires : « la garde a mordu hier » reste lisible même si elle
    # a laissé passer cent fois depuis. Le journal des renvois existe déjà, mais
    # il nomme l'agent par son seul nom, que deux équipes peuvent partager ; ici
    # le fichier est celui du dossier exact de l'agent.
    refus = [r for r in ancien.get("refus", []) if isinstance(r, list) and len(r) == 2
             and isinstance(r[0], (int, float)) and fin - r[0] < LENTS_JOURS * 86400]
    if garde is not None:
        refus.append([int(fin), garde])
    v["refus"] = refus[-200:]
    if erreur is not None:
        v["derniere_erreur"] = {"quand": int(fin), "erreur": erreur}
    elif isinstance(ancien.get("derniere_erreur"), dict):
        v["derniere_erreur"] = ancien["derniere_erreur"]
    os.makedirs(d, exist_ok=True)
    tmp = "%s.%d.tmp" % (f, os.getpid())
    with open(tmp, "w", encoding="utf-8") as h:
        json.dump(v, h, ensure_ascii=False, sort_keys=True)
    os.replace(tmp, f)


def bases():
    """OÙ RELIRE LES BATTEMENTS. Le crochet écrit sous CLAUDE_PLUGIN_DATA, un
    terminal n'a pas cette variable : on lit aussi chaque dossier de données
    `harnais-*` du poste (même raison que `versions.dossiers`)."""
    ici = os.path.join(_socle(), "battement")
    maison = os.environ.get("HOME") or os.environ.get("USERPROFILE") or "."
    racine = os.path.join(maison, ".claude", "plugins", "data")
    try:
        autres = [os.path.join(racine, n, "battement") for n in sorted(os.listdir(racine))
                  if n.startswith("harnais-")]
    except OSError:
        autres = []
    vus, rendu = set(), []
    for b in [ici] + autres:
        k = os.path.normcase(os.path.realpath(b))
        if k not in vus:
            vus.add(k)
            rendu.append(b)
    return rendu


def de(projet):
    """Les battements d'un dossier de lancement, toutes bases confondues : le plus
    récent de chaque crochet. `{crochet: battement}`."""
    cle = _cle(projet)
    rendu = {}
    for b in bases():
        for crochet, v in _lis_dossier(os.path.join(b, cle)).items():
            if crochet not in rendu or v.get("quand", 0) > rendu[crochet].get("quand", 0):
                rendu[crochet] = v
    return rendu


def _lis_dossier(d):
    """`{crochet: battement}` d'un dossier de projet ; vide s'il manque."""
    import json
    rendu = {}
    try:
        noms = sorted(os.listdir(d))
    except OSError:
        return rendu
    for n in noms:
        if not n.endswith(".json"):
            continue
        try:
            with open(os.path.join(d, n), encoding="utf-8") as h:
                v = json.load(h)
        except (OSError, ValueError):
            continue
        if isinstance(v, dict):
            rendu[n[:-5]] = v
    return rendu


def lis_tout(base=None):
    """Tous les battements d'une base : `{cle_projet: {crochet: battement}}`."""
    base = base or os.path.join(_socle(), "battement")
    rendu = {}
    try:
        projets = sorted(os.listdir(base))
    except OSError:
        return rendu
    for p in projets:
        v = _lis_dossier(os.path.join(base, p))
        if v:
            rendu[p] = v
    return rendu
