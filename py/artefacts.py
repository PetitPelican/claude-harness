# -*- coding: utf-8 -*-
"""LA GARDE DES ARTEFACTS — hooks PreToolUse et PostToolUse (Artifact).

Demandé par l'humain le 30/11/2026 : « je trouve qu'ils font beaucoup trop
d'artefacts claude, quand j'ai une nouvelle demande ou une demande de
modification, au lieu de reprendre et d'améliorer l'artefact qu'ils ont fait,
ils en font un nouveau ». Le compte en portait 180 ce jour-là, dont des séries
entières de versions d'une même pièce.

POURQUOI ÇA ARRIVE. Republier le même fichier met l'artefact à jour, mais
seulement dans la même conversation ; d'une conversation à l'autre (remise à
zéro, reprise, compaction, fichier de brouillon effacé), l'agent ne sait plus
ce qu'il a déjà publié, et une publication sans lien en crée un neuf.

CE QUE LA GARDE FAIT.
- Après chaque appel de l'outil (PostToolUse), elle relève les liens
  d'artefact de la réponse et, pour une publication, inscrit au registre de
  l'agent : lien, titre, chemin, date, conversation.
- Avant une CRÉATION (publication sans `url`, hors dépôt de fichier `asset`),
  elle arrête l'agent UNE fois par (conversation, chemin) et lui donne ses 15
  derniers artefacts : si la publication refait ou modifie l'un d'eux, il le
  lit puis republie avec son `url` ; si le sujet est vraiment neuf, il relance
  la même publication telle quelle, et elle passe.
- Le même chemin republié dans la même conversation passe : c'est la mise à
  jour normale. Le même chemin déjà publié dans une AUTRE conversation est
  arrêté une fois avec son lien.

Le registre vit dans le dossier d'état du paquet, une clé par dossier de
lancement : jamais dans le dossier de l'agent.

FAIL-OPEN : une panne (registre illisible, entrée inattendue) laisse passer.
"""
import hashlib
import json
import os
import re
import time

import socle

LIENS = re.compile(r"https://claude\.ai/(?:code/)?artifact/[A-Za-z0-9_-]+")
MONTRES = 15
GARDES = 400


def _fichier(cwd):
    cle = hashlib.sha1(os.path.realpath(cwd or ".").encode("utf-8")).hexdigest()[:16]
    return os.path.join(socle.socle(), "harnais-artefacts", cle + ".json")


def lis(cwd):
    try:
        with open(_fichier(cwd), encoding="utf-8") as f:
            r = json.load(f)
        if isinstance(r, dict):
            r.setdefault("publies", [])
            r.setdefault("arrets", [])
            return r
    except (OSError, ValueError):
        pass
    return {"publies": [], "arrets": []}


def ecris(cwd, r):
    f = _fichier(cwd)
    os.makedirs(os.path.dirname(f), exist_ok=True)
    r["publies"] = r["publies"][-GARDES:]
    r["arrets"] = r["arrets"][-GARDES:]
    tmp = f + ".tmp"
    with open(tmp, "w", encoding="utf-8") as h:
        json.dump(r, h, ensure_ascii=False, indent=1)
    os.replace(tmp, f)


def creation(ti):
    """Une publication qui créerait un artefact neuf ?"""
    if not isinstance(ti, dict):
        return False
    if (ti.get("action") or "publish") != "publish":
        return False
    if ti.get("url") or ti.get("asset"):
        return False
    return bool(ti.get("file_path") or ti.get("type_url"))


def _chemin(ti):
    return ti.get("file_path") or ti.get("type_url") or ""


def titre(ti):
    if ti.get("title"):
        return str(ti["title"])[:120]
    try:
        with open(ti.get("file_path") or "", encoding="utf-8", errors="replace") as f:
            m = re.search(r"<title>(.*?)</title>", f.read(200000), re.S | re.I)
        if m:
            return re.sub(r"\s+", " ", m.group(1)).strip()[:120]
    except OSError:
        pass
    return os.path.basename(_chemin(ti)) or "(sans titre)"


def liste(r):
    vus, lignes = set(), []
    for e in reversed(r["publies"]):
        if e.get("lien") in vus:
            continue
        vus.add(e.get("lien"))
        lignes.append("- %s — %s (%s)" % (e.get("titre") or "(sans titre)", e.get("lien"), e.get("date", "?")))
        if len(lignes) >= MONTRES:
            break
    return "\n".join(lignes)


def juge(d):
    """Rend (motif ou None, registre à écrire ou None)."""
    ti = d.get("tool_input") or {}
    if not creation(ti):
        return None, None
    cwd, sid, ch = d.get("cwd") or os.getcwd(), d.get("session_id") or "?", _chemin(ti)
    r = lis(cwd)
    memes = [e for e in r["publies"] if ch and e.get("chemin") == ch]
    if any(e.get("session") == sid for e in memes):
        return None, None  # même fichier, même conversation : mise à jour normale
    cle = [sid, ch]
    if cle in r["arrets"]:
        return None, None  # second essai identique : l'agent a confirmé
    r["arrets"].append(cle)
    if memes:
        lien = memes[-1].get("lien")
        return ("Ce fichier a déjà été publié dans une autre conversation : %s. Ne crée pas de doublon : "
                "lis-le (action read sur ce lien), puis republie avec url=%s. Si c'est vraiment un "
                "artefact distinct, relance la même publication telle quelle." % (lien, lien)), r
    if r["publies"]:
        return ("Avant de créer un artefact NEUF : voici les tiens, du plus récent au plus ancien.\n%s\n"
                "Si cette publication refait ou modifie l'un d'eux (même sujet, nouvelle version, "
                "retouche demandée), lis-le (action read sur son lien), reprends-le, et republie avec "
                "son url : le lien reste le même pour l'humain. Si le sujet est vraiment neuf, relance "
                "la même publication telle quelle." % liste(r)), r
    return ("Avant de créer un artefact NEUF : liste les artefacts du compte (action list) et cherche "
            "celui qui porte sur le même sujet. S'il existe, lis-le (action read), reprends-le et "
            "republie avec son url : le lien reste le même pour l'humain. Si le sujet est vraiment "
            "neuf, relance la même publication telle quelle."), r


def releve(d):
    """PostToolUse : inscrit au registre ce qu'une publication a rendu."""
    ti = d.get("tool_input") or {}
    if not isinstance(ti, dict) or (ti.get("action") or "publish") != "publish" or ti.get("asset"):
        return None
    rep = d.get("tool_response")
    texte = rep if isinstance(rep, str) else json.dumps(rep, ensure_ascii=False)
    liens = LIENS.findall(texte or "")
    lien = ti.get("url") or (liens[0] if liens else None)
    if not lien:
        return None
    cwd = d.get("cwd") or os.getcwd()
    r = lis(cwd)
    r["publies"].append({"lien": lien, "titre": titre(ti), "chemin": _chemin(ti),
                         "date": time.strftime("%Y-%m-%d"), "session": d.get("session_id") or "?"})
    return r


def main(entree):
    try:
        d = json.loads(entree)
        if not isinstance(d, dict):
            return
        motif, r = juge(d)
        if r is not None:
            ecris(d.get("cwd") or os.getcwd(), r)
    except Exception:  # fail-open
        return
    if motif:
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse",
                                                 "permissionDecision": "deny",
                                                 "permissionDecisionReason": motif}}, ensure_ascii=False))


def apres(entree):
    try:
        d = json.loads(entree)
        if not isinstance(d, dict):
            return
        r = releve(d)
        if r is not None:
            ecris(d.get("cwd") or os.getcwd(), r)
    except Exception:  # fail-open
        return
