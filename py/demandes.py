# -*- coding: utf-8 -*-
"""LA DEMANDE D'ORIGINE VOYAGE JUSQU'AU VERDICT (lot 4.4, 21/12/2026).

Le constat du CTO : un verdict de QA jugeait le travail contre le PLAN, réécrit
de main en main, et plus contre ce que l'humain avait demandé. La contre-expertise
le disait déjà (« cite la demande d'origine ») ; une consigne de plus n'y aurait
rien changé. Principe 1 du plan : mécaniser.

Trois gestes, rien de plus :

- NOTER. À chaque message que l'humain tape (hook UserPromptSubmit), ses mots
  partent dans un registre PAR PROJET — un seul pour toute une équipe, car c'est
  au PO qu'il parle et au QA de juger. Le registre vit dans les données du
  paquet, jamais dans un dépôt : rien n'est commité, rien ne voyage.
- RETROUVER. `harnais demandes` rend ces mots, tous agents confondus, le plus
  récent d'abord. Le QA cite l'humain, pas le résumé d'un pair.
- JUGER. Une étape « Demande d'origine » ou « Verdict » cochée dans un parcours
  de contre-expertise : ses citations (« … », “…”) sont cherchées dans le
  registre. Observation seulement (décision du 20/12, « observation d'abord ») :
  la mesure compte, rien ne renvoie.

Ce qui n'est pas l'humain ne se note pas : un message de pair, une notification
de tâche, une commande « / » seule. Les marqueurs sont ceux du juge de
contournement, réutilisés tels quels ; l'enveloppe d'un pair (celle que lit le
cadre des pairs du briefing) en fait partie.
"""
import json
import os
import re
import sys
import time

import socle

# Entrées gardées par projet, et ce qu'on laisse filer avant de couper : réécrire
# le fichier à chaque message coûterait pour rien.
MAXI = 500
TEXTE_MAX = 4000
CITATION_MIN = 12
JOURS = 30

_CITE = re.compile(r"«\s*([^«»]+?)\s*»|“\s*([^“”]+?)\s*”")


def _marge():
    return max(1, MAXI // 10)


def cle(depart):
    """La clé du registre : le nom et l'empreinte du projet. None hors projet."""
    import memoire
    return _cle_de(_ancre(memoire.resous(depart)))


def _ancre(r):
    """Le dossier du projet. En équipe, la racine d'équipe (la copie du code a son
    propre dépôt) ; seul, la racine du dépôt (`projet` y désigne `brain/`, le même
    nom partout). Sans mémoire du paquet : None, rien ne se note."""
    import memoire
    if not r.projet:
        return None
    return r.projet if r.forme == memoire.Forme.Equipe else (r.racine or r.projet)


def _cle_de(p):
    import attente
    if not p:
        return None
    x = os.path.normcase(os.path.realpath(p))
    return "%s-%s" % (attente.slug(os.path.basename(x.rstrip("/\\"))), attente.sha16(x)[:8])


def registre(c):
    return os.path.join(socle.socle(), "demandes", c + ".jsonl")


def est_humaine(prompt):
    if not isinstance(prompt, str) or not prompt.strip():
        return False
    import contournement
    t = prompt.strip()
    if any(h in t for h in contournement._HORS):
        return False
    if t.startswith("/") and not re.search(r"\s", t):
        return False
    return True


def lis(c):
    try:
        with open(registre(c), encoding="utf-8") as h:
            lignes = h.read().splitlines()
    except (OSError, UnicodeDecodeError):
        return []
    rendu = []
    for l in lignes:
        try:
            v = json.loads(l)
        except ValueError:
            continue
        if isinstance(v, dict) and isinstance(v.get("texte"), str):
            rendu.append(v)
    return rendu


def note(c, agent, session, prompt, quand=None):
    """Ajoute une entrée. Au-delà de MAXI et sa marge, garde les MAXI dernières
    (réécriture atomique). Deux agents qui notent à la même milliseconde qu'une
    coupe peuvent perdre une entrée : la coupe arrive une fois tous les MAXI/10
    messages, et le registre est une aide à la citation, pas une preuve."""
    p = registre(c)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    e = {"quand": float(time.time() if quand is None else quand), "agent": agent or "",
         "session": session or "", "texte": prompt[:TEXTE_MAX]}
    with open(p, "a", encoding="utf-8", newline="\n") as h:
        h.write(json.dumps(e, ensure_ascii=False) + "\n")
    try:
        with open(p, encoding="utf-8") as h:
            lignes = h.read().splitlines()
    except (OSError, UnicodeDecodeError):
        return
    if len(lignes) <= MAXI + _marge():
        return
    tmp = p + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as h:
        h.write("\n".join(lignes[-MAXI:]) + "\n")
    os.replace(tmp, p)


def au_message(depart, prompt, session):
    """Le branchement du hook : note le message s'il vient de l'humain."""
    if not est_humaine(prompt):
        return False
    import memoire
    r = memoire.resous(depart)
    a = _ancre(r)
    c = _cle_de(a)
    if c is None:
        return False
    agent = r.nom_agent or os.path.basename(a.rstrip("/\\"))
    note(c, agent, session if isinstance(session, str) else "", prompt.strip())
    return True


def _heure(e):
    q = e.get("quand")
    return float(q) if isinstance(q, (int, float)) and not isinstance(q, bool) else 0.0


def _plat(t):
    """Sans casse ni ponctuation : « clair : Enseigne » et « clair: enseigne » se valent."""
    return " ".join(re.sub(r"[^\w]+", " ", t.lower()).split())


def citations(texte):
    rendu = []
    for m in _CITE.finditer(texte or ""):
        x = (m.group(1) or m.group(2) or "").strip()
        if len(x) >= CITATION_MIN:
            rendu.append(x)
    return rendu


def retrouve(entrees, citation):
    """La plus récente des entrées qui contient la citation, ou None."""
    c = _plat(citation)
    if not c:
        return None
    for e in reversed(entrees):
        if c in _plat(e.get("texte", "")):
            return e
    return None


def juge(c, ligne):
    """`citee` : au moins une citation est dans les mots de l'humain.
    `introuvable` : des citations, aucune retrouvée. `sans-citation` : la ligne ne
    cite rien. `registre-vide` : rien de noté pour ce projet."""
    cs = citations(ligne)
    if not cs:
        return {"sorte": "sans-citation", "citations": 0}
    entrees = lis(c) if c else []
    if not entrees:
        return {"sorte": "registre-vide", "citations": len(cs)}
    for x in cs:
        e = retrouve(entrees, x)
        if e is not None:
            return {"sorte": "citee", "citations": len(cs), "agent": e.get("agent", ""),
                    "quand": e.get("quand")}
    return {"sorte": "introuvable", "citations": len(cs)}


AIDE = """harnais demandes [--jours N] [--cherche MOTS] [--json] [--depart DOSSIER]

Les mots que l'humain a tapés dans ce projet, tous agents confondus, le plus
récent d'abord (30 jours par défaut). Pour citer la demande d'origine dans une
contre-expertise : « … » (date, agent)."""


def main(args):
    jours, cherche, en_json = JOURS, None, False
    depart = os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd()
    a = list(args)
    while a:
        x = a.pop(0)
        if x in ("-h", "--help", "aide"):
            print(AIDE)
            return 0
        if x == "--json":
            en_json = True
        elif x in ("--jours", "--cherche", "--depart") and a:
            v = a.pop(0)
            if x == "--jours":
                try:
                    jours = float(v)
                except ValueError:
                    sys.stderr.write("--jours attend un nombre : %s\n" % v)
                    return 2
            elif x == "--cherche":
                cherche = v
            else:
                depart = v
        else:
            sys.stderr.write("argument inconnu : %s\n%s\n" % (x, AIDE))
            return 2
    c = cle(depart)
    if c is None:
        sys.stderr.write("demandes : hors projet (%s), aucun registre.\n" % depart)
        return 1
    depuis = time.time() - jours * 86400
    mots = _plat(cherche).split() if cherche else []
    rendu = []
    for e in sorted(lis(c), key=_heure, reverse=True):
        q = e.get("quand")
        if not isinstance(q, (int, float)) or q < depuis:
            continue
        t = _plat(e["texte"])
        if all(m in t for m in mots):
            rendu.append(e)
    if en_json:
        print(json.dumps(rendu, ensure_ascii=False, indent=1))
        return 0
    if not rendu:
        print("Aucune demande notée sur %g jour(s)%s." % (jours, " pour « %s »" % cherche if cherche else ""))
        return 0
    for e in rendu:
        print("%s · %s\n  « %s »\n" % (time.strftime("%d/%m/%Y %H:%M", time.localtime(e["quand"])),
                                        e.get("agent") or "?", e["texte"]))
    return 0
