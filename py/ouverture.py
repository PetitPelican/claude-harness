# -*- coding: utf-8 -*-
"""LE GARDE DE L'OUVERTURE DE SESSION — hook PreToolUse
(`mcp__ccd_session__start_session`, `mcp__ccd_session__hand_off_to_session`).

Décision de l'humain du 04/11/2026, à la demande du CTO : un agent qui veut
confier quelque chose à un autre agent lui ÉCRIT ; il n'ouvre pas une seconde
session à côté de la sienne. Mesuré dans les journaux de l'atelier, trois
ouvertures fautives en deux jours : deux sans `cwd`, le titre commençant par le
nom de l'agent visé (« Designer — … », « Éditeur : … » ; la session naissait
dans le dossier de l'appelant), une avec `cwd` vers le dossier d'un autre agent.

CE QUI EST REFUSÉ, quelle que soit l'`initiation` (une proposition `offer` ou
`own_initiative` est la même erreur, une carte en plus) :
  · un `cwd` dont le dossier d'agent a déjà une session ouverte dans l'app ;
  · sans `cwd`, un titre (ou un `name`) dont la tête — avant « — », « : »,
    « - » — est le nom d'un agent qui a déjà une session ailleurs.
Le refus nomme la session et dit quoi faire : SendMessage à son id.

CE QUI PASSE : un dossier sans session (l'humain reste libre de lancer un agent
sous un autre ; la règle `ask` de l'app montre sa carte), une session à côté
de soi dans son propre dossier, `proposal_id` seul (la proposition a déjà été
jugée), `preset` (le lieu qu'il désigne n'est pas lu).

D'OÙ VIENT « UNE SESSION OUVERTE » : les fiches que l'app tient par session
(`claude-code-sessions/<compte>/<org>/local_*.json` : `cwd`, `title`,
`isArchived`, `cliSessionId`), sous `%LOCALAPPDATA%\\Claude-Data\\*` (Windows,
mesuré le 04/11) ou `~/Library/Application Support/Claude*` (macOS, pas
mesuré). `HARNAIS_SESSIONS_APP` impose le dossier. Une fiche archivée ne compte
pas ; celle de l'appelant non plus (`session_id` = `cliSessionId`).

Le « dossier d'agent » est le plus proche parent qui porte `.claude/settings.json`.

**fail-open** : sans fiches lisibles, rien n'est refusé — la carte de l'humain
reste là.

LE LANCEUR DE HUD (`mcp__cockpit__start_session`) — décision de l'humain du
20/12/2026 : Harness y a ouvert une session « Designer » dans le dossier du
Designer au lieu d'écrire à la sienne. Ici, pas de carte de l'humain pour
rattraper, et une session de HUD vit même quand son processus dort : on ne lit
pas de fiches, on refuse sur le dossier seul.
  · un `cwd` dans le dossier d'un AUTRE agent (session ouverte ou non) ;
  · sans `cwd` (ou le sien), un titre dont la tête est le nom d'un agent
    voisin (dossier frère qui porte `.claude/settings.json`).
Tout autre lancement (session fille dans son propre dossier) : ni refusé ni
libre — la carte de l'humain (`ask`). Décision du 20/12 : une session visible
dans HUD ne s'ouvre qu'à SA demande ; les sous-agents en arrière-plan (Agent,
Task) ne passent pas par ici et restent libres.
"""
import glob
import json
import os
import re
import sys
import unicodedata

COCKPIT = "mcp__cockpit__start_session"
OUTILS = ("mcp__ccd_session__start_session", "mcp__ccd_session__hand_off_to_session", COCKPIT)
TETE = re.compile(r"\s+[—–·-]\s+|\s*:\s+|\s*:$")


def _dossiers_fiches():
    impose = os.environ.get("HARNAIS_SESSIONS_APP")
    if impose:
        return [impose]
    motifs = []
    loc = os.environ.get("LOCALAPPDATA")
    if loc:
        motifs.append(os.path.join(loc, "Claude-Data", "*", "claude-code-sessions"))
        motifs.append(os.path.join(loc, "Claude*", "claude-code-sessions"))
    app = os.environ.get("APPDATA")
    if app:
        motifs.append(os.path.join(app, "Claude*", "claude-code-sessions"))
    motifs.append(os.path.expanduser(os.path.join("~", "Library", "Application Support",
                                                  "Claude*", "claude-code-sessions")))
    vus = []
    for m in motifs:
        for d in glob.glob(m):
            if d not in vus:
                vus.append(d)
    return vus


def sessions_ouvertes():
    """[(id, titre, cwd, cliSessionId)] des sessions non archivées."""
    out = []
    for d in _dossiers_fiches():
        for f in glob.glob(os.path.join(d, "*", "*", "local_*.json")):
            try:
                with open(f, encoding="utf-8") as h:
                    s = json.load(h)
            except (OSError, ValueError):
                continue
            if not isinstance(s, dict) or s.get("isArchived") or not s.get("cwd"):
                continue
            out.append((s.get("sessionId") or os.path.basename(f)[:-5], s.get("title") or "",
                        s["cwd"], s.get("cliSessionId") or ""))
    return out


def _norme(chemin):
    return os.path.normcase(os.path.normpath(os.path.abspath(os.path.expanduser(chemin))))


def racine_agent(chemin):
    """Le plus proche parent qui porte `.claude/settings.json`, sinon le chemin.
    Le dossier personnel n'en est pas un : son `.claude/settings.json` est le
    réglage global de la machine, pas un agent."""
    c = _norme(chemin)
    maison = _norme("~")
    p = c
    while True:
        if p != maison and os.path.isfile(os.path.join(p, ".claude", "settings.json")):
            return p
        haut = os.path.dirname(p)
        if haut == p:
            return c
        p = haut


def _nom(texte):
    t = unicodedata.normalize("NFKD", texte or "")
    t = "".join(ch for ch in t if not unicodedata.combining(ch)).lower()
    return re.sub(r"[^a-z0-9]+", "-", t).strip("-")


def _noms(racine, titre):
    """Les noms sous lesquels on désigne l'agent d'un dossier. Le dossier d'un
    agent d'équipe (`agents/PO`) n'en est pas un : PO existe dans chaque équipe."""
    noms = {_nom(titre)} if titre else set()
    if os.path.basename(os.path.dirname(racine)).lower() != "agents":
        noms.add(_nom(os.path.basename(racine)))
    return noms - {""}


def _refus(cibles, comment):
    lignes = ["- « %s » (%s), id %s" % (t, c, i) for i, t, c in cibles]
    premier = cibles[0][0]
    return ("ouverture de session : %s a déjà une session ouverte :\n%s\n\nN'en ouvre pas une "
            "seconde, et ne propose pas d'en ouvrir une : ÉCRIS-LUI. `list_sessions` pour "
            "confirmer, puis `SendMessage` avec to = %s, et la demande en clair. S'il faut "
            "vraiment une autre session dans ce dossier, c'est l'humain qui l'ouvre depuis "
            "l'app." % (comment, "\n".join(lignes), premier))


def _tete(ti):
    tetes = set()
    titre = ti.get("title")
    if isinstance(titre, str) and titre.strip():
        tetes.add(_nom(TETE.split(titre.strip(), 1)[0]))
    if isinstance(ti.get("name"), str):
        tetes.add(_nom(ti["name"]))
    tetes.discard("")
    return tetes


def _voisins(ici):
    """Les dossiers d'agent frères de `ici` : [(racine, noms)]."""
    haut = os.path.dirname(ici)
    out = []
    try:
        entrees = sorted(os.listdir(haut))
    except OSError:
        return out
    for e in entrees:
        r = os.path.join(haut, e)
        if r != ici and os.path.isfile(os.path.join(r, ".claude", "settings.json")):
            out.append((r, _noms(r, "")))
    return out


def _refus_hud(vise, comment):
    nom = os.path.basename(vise)
    return ("ouverture de session : %s est le dossier de l'agent %s. Un agent n'en lance pas "
            "un autre dans HUD : ÉCRIS-LUI. `ListAgents` puis `SendMessage` à sa session "
            "(ou `send_message` si `list_sessions` la montre). S'il n'a aucune session "
            "joignable, dis-le à l'humain : c'est lui qui ouvre ou réveille %s dans HUD."
            % (comment, nom, nom))


def _juge_hud(d, ti):
    ici = racine_agent(os.environ.get("CLAUDE_PROJECT_DIR") or d.get("cwd") or os.getcwd())
    cwd = ti.get("cwd")
    if isinstance(cwd, str) and cwd.strip():
        plein = cwd if os.path.isabs(os.path.expanduser(cwd)) else os.path.join(ici, cwd)
        vise = racine_agent(plein)
        if vise != ici and os.path.isfile(os.path.join(vise, ".claude", "settings.json")):
            return _refus_hud(vise, "`%s`" % cwd)
    tetes = _tete(ti)
    for r, noms in _voisins(ici):
        if noms & tetes:
            return _refus_hud(r, "le titre « %s » nomme un agent voisin, et `%s`"
                              % (ti.get("title", ""), r))
    return DEMANDE


DEMANDE = ("ouverture de session HUD : une session visible ne s'ouvre qu'à la demande de "
           "l'humain. S'il ne l'a pas demandée, refuse cette carte : un sous-agent en "
           "arrière-plan (Agent) fait le même travail sans encombrer sa liste.")


def decision(d):
    """(décision, motif) — ('deny'|'ask', str) ou None pour laisser passer."""
    motif = juge(d)
    if motif is None:
        return None
    return ("ask" if motif is DEMANDE else "deny", motif)


def juge(d):
    """Le motif du refus (`str`), ou None pour laisser passer."""
    if not isinstance(d, dict) or d.get("tool_name") not in OUTILS:
        return None
    ti = d.get("tool_input") if isinstance(d.get("tool_input"), dict) else {}
    if d.get("tool_name") == COCKPIT:
        return _juge_hud(d, ti)
    if ti.get("proposal_id") or ti.get("preset") or ti.get("target") in ("cloud", "ssh") \
            or ti.get("host"):
        return None
    ici = racine_agent(os.environ.get("CLAUDE_PROJECT_DIR") or d.get("cwd") or os.getcwd())
    moi = d.get("session_id") or ""
    autres = []
    for i, t, c, cli in sessions_ouvertes():
        if moi and cli == moi:
            continue
        r = racine_agent(c)
        if r != ici:
            autres.append((i, t, c, r))
    if not autres:
        return None
    cwd = ti.get("cwd")
    if isinstance(cwd, str) and cwd.strip():
        vise = racine_agent(cwd)
        if vise == ici:
            return None
        cibles = [(i, t, c) for i, t, c, r in autres if r == vise]
        return _refus(cibles, "le dossier `%s`" % cwd) if cibles else None
    tetes = _tete(ti)
    cibles = [(i, t, c) for i, t, c, r in autres if _noms(r, t) & tetes]
    return _refus(cibles, "l'agent que nomme ce titre") if cibles else None


def main(entree):
    try:
        d = json.loads(entree)
    except (ValueError, RecursionError):
        return
    r = decision(d)
    if r is not None:
        sys.stdout.write(json.dumps({"hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": r[0],
            "permissionDecisionReason": r[1],
        }}, ensure_ascii=False) + "\n")
