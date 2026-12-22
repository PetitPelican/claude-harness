# -*- coding: utf-8 -*-
"""L'ÉTAT COURT (lot 3.5, plan approuvé le 20/12/2026).

L'état d'un agent (`state.md`) dit où en est le projet ; il est lu à chaque
message par le briefing et par le tableau de bord. Mesuré le 21/12/2026 sur le
poste : de 12 à 507 lignes, six états sur vingt et un au-delà de 40. Un état
de 500 lignes n'est plus un état, c'est un journal — et l'alarme « état
périmé » du briefing sonnait chaque matin sans que rien ne bouge.

Deux mécanismes, pas une consigne :

· LA CLÔTURE (garde B22). Un chantier — la section « Parcours » de la todo —
  qui se clôt (toutes ses étapes cochées, ou sa section rangée) alors que
  l'état n'a pas bougé depuis le dernier tour où il était ouvert : la fin de
  tour renvoie, une fois par session, tant que l'état n'a pas bougé. Un
  chantier déjà clos au premier passage du paquet est amnistié.

· LE PLAFOND (40 lignes). En OBSERVATION dans cette version : la mesure le
  compte, la garde de clôture le dit ; aucun commit n'est refusé. `harnais
  etat range` montre, puis archive avec `--go`, les dernières sections de
  l'état dans `docs/etat-archive.md` — datées, jamais effacées. Une première
  section trop longue ne se coupe pas au milieu : elle se résume à la main.
"""
import os
import sys

ETAT_MAX = 40


def _temoin(agent):
    import socle
    cle = socle.cle_memoire(os.path.realpath(agent)).strip("-") or "agent"
    return os.path.join(socle.socle(), "attente", "chantier-" + cle + ".json")


def _lis_temoin(f):
    import json
    try:
        with open(f, encoding="utf-8") as h:
            t = json.load(h)
    except (OSError, ValueError):
        return None
    if not isinstance(t, dict) or not isinstance(t.get("titre"), str) \
            or not isinstance(t.get("ouvert_vu"), (int, float)):
        return None
    return t


def _ecris_temoin(f, titre, quand):
    import json
    os.makedirs(os.path.dirname(f), exist_ok=True)
    with open(f, "w", encoding="utf-8") as h:
        json.dump({"titre": titre, "ouvert_vu": quand}, h, ensure_ascii=False)


def cloture(agent, texte_todo, state, maintenant=None):
    """Le titre du chantier clos sans que l'état ait bougé depuis le dernier
    tour où il était ouvert ; None sinon. Tient le témoin de l'agent : le
    chantier ouvert et l'heure du dernier tour où on l'a vu ouvert."""
    import time
    import briefing
    maintenant = time.time() if maintenant is None else maintenant
    p = briefing.etapes_todo(texte_todo or "")
    ouvert = p[0] if (p is not None and briefing.en_cours(p[1]) is not None) else None
    f = _temoin(agent)
    t = _lis_temoin(f)
    du = None
    if t is not None and ouvert != t["titre"]:
        # Le chantier suivi s'est clos : coché, rangé ou remplacé.
        try:
            m = os.path.getmtime(state)
        except OSError:
            m = None
        if m is not None and m < t["ouvert_vu"]:
            du = t["titre"]
        elif ouvert is None:
            os.remove(f)
    if ouvert is not None:
        _ecris_temoin(f, ouvert, maintenant)
    return du


def lignes(texte):
    return len((texte or "").splitlines())


def _sections(texte):
    """Le préambule (en-tête, titre) puis chaque section `## `, texte brut, dans l'ordre."""
    morceaux = [[]]
    for l in texte.splitlines(True):
        if l.startswith("## ") and (len(morceaux) > 1 or morceaux[0]):
            morceaux.append([])
        morceaux[-1].append(l)
    return ["".join(m) for m in morceaux]


def decoupe(texte):
    """`(garde, sortie)` : le préambule et la première section restent toujours ;
    les suivantes restent tant que l'état tient dans ETAT_MAX lignes, et toutes
    celles d'après sortent."""
    s = _sections(texte)
    if len(s) > 1 and not s[0].startswith("## "):
        tete, s = s[0] + s[1], s[2:]
    else:
        tete, s = s[0], s[1:]
    garde = tete
    for i, sec in enumerate(s):
        if lignes(garde + sec) > ETAT_MAX:
            return garde, s[i:]
        garde += sec
    return garde, []


def _agent():
    return os.path.abspath(os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd())


def state_de(agent):
    import briefing
    import memoire
    return os.path.join(briefing.mind_de(agent, memoire.resous(agent)), "state.md")


AIDE = ("harnais etat range [--go]\n\n"
        "range : l'état de cet agent au-delà de %d lignes — ses dernières sections partent,\n"
        "datées, dans `docs/etat-archive.md`. À blanc par défaut ; rien n'est jamais effacé.\n"
        % ETAT_MAX)


def main(args):
    if not args or args[0] != "range" or "-h" in args or "--help" in args:
        sys.stdout.write(AIDE)
        return 0 if (not args or args[0] in ("-h", "--help")) else 2
    import datetime
    a = _agent()
    st = state_de(a)
    try:
        with open(st, encoding="utf-8", newline="") as h:
            texte = h.read()
    except OSError:
        sys.stderr.write("harnais etat : pas d'état ici (%s).\n" % st)
        return 2
    garde, sort = decoupe(texte)
    n = lignes(texte)
    if not sort:
        if n > ETAT_MAX:
            sys.stdout.write("L'état fait %d lignes, et sa première section en porte l'essentiel : "
                             "rien ne se coupe au milieu — résume-la à la main (%d lignes au plus).\n"
                             % (n, ETAT_MAX))
        else:
            sys.stdout.write("L'état fait %d lignes : rien à ranger (plafond %d).\n" % (n, ETAT_MAX))
        return 0
    titres = [s.splitlines()[0].strip() for s in sort]
    arch = os.path.join(a, "docs", "etat-archive.md")
    sys.stdout.write("L'état fait %d lignes (plafond %d) : %d section(s) partiraient dans %s — %s.\n"
                     % (n, ETAT_MAX, len(sort), arch, " · ".join(titres)))
    if lignes(garde) > ETAT_MAX:
        sys.stdout.write("Il resterait %d lignes : la première section est à résumer à la main.\n"
                         % lignes(garde))
    if "--go" not in args:
        sys.stdout.write("À blanc : rien n'a bougé. `harnais etat range --go` pour ranger.\n")
        return 0
    jour = datetime.date.today().strftime("%d/%m/%Y")
    deja = os.path.exists(arch)
    os.makedirs(os.path.dirname(arch), exist_ok=True)
    corps = "".join(s if s.endswith("\n") else s + "\n" for s in sort)
    with open(arch, "a", encoding="utf-8", newline="") as h:
        if not deja:
            h.write("# Archive de l'état\n")
        h.write("\n## Archivé le %s, depuis l'état\n\n%s" % (jour, corps))
    with open(st, "w", encoding="utf-8", newline="") as h:
        h.write(garde.rstrip("\n") + "\n")
    sys.stdout.write("Rangé : %d section(s) archivée(s), l'état fait %d lignes. Mets `maj:` à jour.\n"
                     % (len(sort), lignes(garde)))
    return 0


MSG_B22 = (
    "attente : le chantier « {titre} » est clos, mais l'état n'a pas bougé depuis ({ou}). On ne "
    "ferme pas un chantier sans le dire : mets l'état à jour — où en est le projet, ce qui vient "
    "ensuite, `maj:` du jour.{taille}")
MSG_B22_TAILLE = (
    " Il fait {n} lignes pour un plafond de {max} : `harnais etat range` montre ce qui partirait "
    "en archive (`--go` pour le faire, rien n'est effacé).")
