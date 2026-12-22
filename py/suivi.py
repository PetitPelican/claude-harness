# -*- coding: utf-8 -*-
"""LE SUIVI D'UN AGENT — `harnais parcours etat [DOSSIER] [--json]` (22/12/2026).

L'humain veut voir, pour chaque agent, sur quoi il travaille, où il en est, ce
qui vient ensuite et ce qui l'attend (décision du 22/12 : « 1 Vite »). Tout est
déjà écrit par l'agent dans sa todo et ses décisions ; il manquait UN lecteur,
celui du paquet, pour que HUD n'en garde pas une copie qui diverge.

Lecture seule, sans modèle, sans réseau. Rend, pour le dossier d'un agent :
  · chaque section `## Parcours — <chantier>` ouverte : ses étapes (état,
    libellé, sortie, contrôle), l'étape en cours, la suivante, faites / total ;
  · les tâches ouvertes adressées à quelqu'un (`@user`, `@CTO`…) ;
  · l'heure de la dernière écriture de la todo et le dernier commit ;
  · les titres des dernières décisions datées.

Aucune durée restante n'est estimée : rien de mesuré ne la soutient aujourd'hui.
"""
import json
import os
import re
import subprocess
import sys

import briefing

_TACHE = re.compile(r"^\s*[-*]\s*\[( |x|X|>|~)\]\s+")


def sections(texte):
    """Toutes les sections « Parcours » de la todo, dans l'ordre :
    [(nom, [étapes])], chaque étape telle que `briefing._etape` la lit."""
    out = []
    niv = None
    for k, l in enumerate(briefing._lignes(texte or "")):
        m = briefing._PARCOURS.match(l)
        if m:
            niv = len(m.group(1))
            out.append((m.group(2), []))
            continue
        if niv is None:
            continue
        t = briefing._TITRE_MD.match(l)
        if t and len(t.group(1)) <= niv:
            niv = None
            continue
        e = briefing._ETAPE.match(l)
        if e:
            out[-1][1].append(briefing._etape(e.group(1), e.group(2), k))
    return [(n, es) for n, es in out if es]


def _parcours(nom, etapes):
    i = briefing.en_cours(etapes)
    suivante = None
    if i is not None:
        suivante = next((k for k in range(i + 1, len(etapes)) if etapes[k]["etat"] == " "), None)
    return {
        "nom": nom or "todo",
        "faites": sum(1 for e in etapes if e["etat"] in ("x", "X")),
        "total": len(etapes),
        "en_cours": None if i is None else i + 1,
        "suivante": None if suivante is None else suivante + 1,
        "fini": i is None,
        "etapes": [{"n": k + 1, "etat": {"x": "faite", "X": "faite", ">": "en cours",
                                          "~": "en cours", " ": "à faire"}[e["etat"]],
                    "libelle": e["libelle"], "sortie": e["sortie"], "controle": e["controle"]}
                   for k, e in enumerate(etapes)],
    }


def _todo_de(d):
    import memoire
    r = memoire.resous(d)
    for m in (r.mind, os.path.join(d, "brain", "mind"), os.path.join(d, ".mind"), d):
        if m and os.path.isfile(os.path.join(m, "todo.md")):
            return os.path.join(m, "todo.md"), r
    return None, r


def _decisions(d, r, combien=3):
    vus = []
    for base in (getattr(r, "projet", None), getattr(r, "racine", None), d):
        if not base or base in vus:
            continue
        vus.append(base)
        f = os.path.join(base, "docs", "decisions.md")
        if os.path.isfile(f):
            titres = [l[3:].strip() for l in briefing._lignes(briefing.lis(f)) if l.startswith("## ")]
            return titres[-combien:][::-1]
    return []


def _dernier_commit(d):
    try:
        r = subprocess.run(["git", "-C", d, "log", "-1", "--format=%ct%x09%s"],
                           capture_output=True, text=True, encoding="utf-8", timeout=10)
    except (OSError, subprocess.SubprocessError):
        return None
    if r.returncode != 0 or "\t" not in r.stdout:
        return None
    quand, sujet = r.stdout.strip().split("\t", 1)
    return {"quand": int(quand), "sujet": sujet}


def etat(d):
    d = os.path.abspath(d)
    todo, r = _todo_de(d)
    texte = briefing.lis(todo) if todo else ""
    try:
        maj = int(os.path.getmtime(todo)) if todo else None
    except OSError:
        maj = None
    return {
        "dossier": d,
        "todo": todo,
        "todo_maj": maj,
        "parcours": [_parcours(n, es) for n, es in sections(texte)],
        "attentes": [{"prio": p, "libelle": l, "qui": q}
                     for p, l, q in briefing.attentes(texte, avec_qui=True)],
        "dernier_commit": _dernier_commit(d),
        "decisions": _decisions(d, r),
    }


def _texte(e):
    l = []
    if not e["todo"]:
        return "suivi : pas de todo dans %s\n" % e["dossier"]
    ouverts = [p for p in e["parcours"] if not p["fini"]]
    if not ouverts:
        l.append("aucun parcours ouvert")
    for p in ouverts:
        l.append("%s — %d/%d faites" % (p["nom"], p["faites"], p["total"]))
        for s in p["etapes"]:
            marque = {"faite": "x", "en cours": ">", "à faire": " "}[s["etat"]]
            lib = s["libelle"] if len(s["libelle"]) <= 110 else s["libelle"][:109] + "…"
            l.append("  [%s] %d. %s" % (marque, s["n"], lib))
    if e["attentes"]:
        l.append("attend :")
        l += ["  @%s %s" % (a["qui"], a["libelle"][:110]) for a in e["attentes"]]
    if e["dernier_commit"]:
        l.append("dernier commit : %s" % e["dernier_commit"]["sujet"][:110])
    if e["decisions"]:
        l.append("dernières décisions : " + " · ".join(x[:60] for x in e["decisions"]))
    return "\n".join(l) + "\n"


def main(args):
    jsn = "--json" in args
    reste = [a for a in args if a != "--json"]
    d = reste[0] if reste else (os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd())
    e = etat(d)
    if jsn:
        sys.stdout.write(json.dumps(e, ensure_ascii=False) + "\n")
    else:
        sys.stdout.write(_texte(e))
    return 0
