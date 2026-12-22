# -*- coding: utf-8 -*-
"""LE GARDE DES QUESTIONS AUX BOUTONS — hook PreToolUse (AskUserQuestion).

Décision du commanditaire du 28/10/2026 : une question ne lui parvient que si
elle dit pourquoi elle lui revient, par un motif pris dans une liste fermée —
irréversible, production, argent, données, hors du poste, cap, périmètre. Sans
motif, l'agent décide seul. Le garde B8-motif de la fin de tour ne lisait que les
lignes du todo ; depuis que les questions se posent aux boutons (05/11), presque
toutes y échappaient. Mesuré sur une semaine (16-23/11, 17 agents) : 273
questions aux boutons, une vingtaine avec un motif.

CE QUI EST REFUSÉ : un appel dont une question ne porte pas `Motif → <mot de la
liste>`, n'importe où dans son texte. Le refus nomme les questions en cause et
dit les deux voies : ajouter le motif si elle lui revient vraiment, sinon
décider, le dire en une ligne, et continuer.

CE QUI PASSE : un appel dont chaque question porte son motif ; et tout appel
d'un agent dont le métier est de questionner l'humain (un mentor, un
entretien) — réglage `HARNAIS_QUESTIONS=libres` dans l'`env` de ses réglages.

**fail-open** sur une entrée illisible : la question part, comme avant.

LA RÉPONSE MUETTE (21/12/2026). L'humain demande quelque chose (« c'est valable
pour tous les agents ? ») ; la réponse de l'agent reste dans sa réflexion, que
l'humain ne lit pas, et il ne reçoit que la question suivante aux boutons. Mesuré
dans la base de HUD : 3 questions sur 45, dont deux où il le signalait
(« je n'ai pas eu ta réponse à la question d'avant, pourquoi ? ça fait
plusieurs fois »). Est renvoyée, UNE fois par message de l'humain : une question
aux boutons quand son dernier message (ou sa réponse libre à une question
précédente) porte un « ? » et que l'agent n'a rien ÉCRIT depuis. La transcription
est lue par la fin ; absente ou illisible : la question part.
"""
import json
import os
import re
import sys

MOTIF = re.compile(r"\bmotif\s*(?:→|->|:)\s*(?:irr[ée]versible|production|argent|donn[ée]es"
                   r"|hors du poste|cap|p[ée]rim[èe]tre)\b", re.I)


def libres():
    return os.environ.get("HARNAIS_QUESTIONS", "").strip().lower() == "libres"


def sans_motif(d):
    """Les questions (en-tête, texte) sans motif, ou [] pour laisser passer."""
    if not isinstance(d, dict) or d.get("tool_name") != "AskUserQuestion":
        return []
    ti = d.get("tool_input") if isinstance(d.get("tool_input"), dict) else {}
    qs = ti.get("questions")
    if not isinstance(qs, list):
        return []
    out = []
    for q in qs:
        if not isinstance(q, dict):
            continue
        texte = q.get("question") if isinstance(q.get("question"), str) else ""
        if not MOTIF.search(texte):
            out.append((q.get("header") or "", texte))
    return out


MUETTE = "réponse muette"
QUEUE_LUE = 4 * 1024 * 1024     # la fin de la transcription suffit : le dernier message de l'humain
_PAS_HUMAIN = ("<", "[Request interrupted", "This session is being continued", "Stop hook feedback")


def _lignes(chemin):
    """Les entrées de la fin de la transcription ; une ligne cassée est sautée."""
    with open(chemin, "rb") as h:
        h.seek(0, 2)
        taille = h.tell()
        h.seek(max(0, taille - QUEUE_LUE))
        brut = h.read()
    if taille > QUEUE_LUE:
        brut = brut.split(b"\n", 1)[-1]        # la première ligne est coupée
    out = []
    for l in brut.decode("utf-8", "replace").splitlines():
        try:
            e = json.loads(l)
        except (ValueError, RecursionError):
            continue
        if isinstance(e, dict):
            out.append(e)
    return out


def _texte(contenu):
    if isinstance(contenu, str):
        return contenu
    if isinstance(contenu, list):
        return " ".join(x.get("text", "") for x in contenu
                        if isinstance(x, dict) and x.get("type") == "text" and isinstance(x.get("text"), str))
    return ""


def _humain(e):
    """Le texte d'un message de l'humain, ou None."""
    if e.get("type") != "user" or e.get("isMeta"):
        return None
    contenu = (e.get("message") or {}).get("content")
    if isinstance(contenu, list) and any(isinstance(x, dict) and x.get("type") == "tool_result" for x in contenu):
        return None
    origine = e.get("origin")
    texte = _texte(contenu)
    if isinstance(origine, dict) and origine.get("kind") != "human":
        return None
    # Même marqué « human », un texte injecté (reprise de HUD, rappel système) n'est pas lui.
    return None if texte.lstrip().startswith(_PAS_HUMAIN) else texte


_FIN_REPONSE = re.compile(r'", "|"\. |"\.?\s*$')


def _reponses(resultat):
    """Les seules réponses de l'humain dans le résultat d'une question aux boutons
    (`"<question>"="<réponse>"`, une ou plusieurs) : le texte des questions de
    l'agent, qui porte ses « ? », n'en fait pas partie."""
    out = []
    for morceau in resultat.split('"="')[1:]:
        m = _FIN_REPONSE.search(morceau)
        out.append(morceau[:m.start()] if m else morceau)
    return " / ".join(out)


def reponse_muette(d):
    """Le dernier message de l'humain resté sans réponse écrite, ou None."""
    chemin = d.get("transcript_path") if isinstance(d, dict) else None
    if not isinstance(chemin, str) or not chemin:
        return None
    try:
        entrees = _lignes(chemin)
    except OSError:
        return None
    demande, ecrit, deja, boutons = None, False, False, set()
    for e in entrees:
        contenu = (e.get("message") or {}).get("content")
        h = _humain(e)
        if h is not None:
            demande, ecrit, deja = h, False, False
            continue
        if not isinstance(contenu, list):
            continue
        for x in contenu:
            if not isinstance(x, dict):
                continue
            if e.get("type") == "assistant":
                if x.get("type") == "text" and str(x.get("text", "")).strip():
                    ecrit = True
                elif x.get("type") == "tool_use" and x.get("name") == "AskUserQuestion":
                    boutons.add(x.get("id"))
            elif x.get("type") == "tool_result":
                r = _texte(x.get("content"))
                if MUETTE in r:
                    deja = True
                elif (x.get("tool_use_id") in boutons and not x.get("is_error")
                      and not r.lstrip().startswith("PreToolUse:")):
                    # Sa réponse aux boutons est un message : « Autre » peut porter une question.
                    demande, ecrit, deja = _reponses(r), False, False
    if demande is None or "?" not in demande or ecrit or deja:
        return None
    return demande


def juge(d):
    """Le motif du refus (`str`), ou None pour laisser passer."""
    if libres():
        return None
    manquent = sans_motif(d)
    if not manquent:
        demande = reponse_muette(d) if isinstance(d, dict) and d.get("tool_name") == "AskUserQuestion" else None
        if demande is None:
            return None
        return (
            "questions : %s. L'humain t'a demandé :\n« %s »\n\n"
            "Depuis, tu n'as rien ÉCRIT : ta réponse est restée dans ta réflexion, qu'il ne lit "
            "pas, et il ne recevrait que ta question. Écris d'abord ta réponse en texte, en "
            "quelques lignes, puis repose la question ; ou mets la réponse en tête du texte de "
            "la question. Si ta question commence DÉJÀ par ta réponse, repose-la telle quelle : "
            "renvoyé une seule fois pour ce message."
            % (MUETTE, " ".join(demande.split())[:300]))
    liste = "\n".join("- [%s] %s" % (h, " ".join(t.split())[:140]) for h, t in manquent)
    return (
        "questions : %d question(s) ne disent pas pourquoi elles reviennent à l'humain :\n%s\n\n"
        "Décision du 28/10/2026 : une question ne lui parvient que si elle porte "
        "`Motif → <un mot>` pris dans cette liste : irréversible, production, argent, "
        "données, hors du poste, cap, périmètre. Sans motif, c'est à toi de décider.\n\n"
        "Pour chacune, une des deux voies :\n"
        "1. Elle lui revient vraiment → ajoute `Motif → …` dans le texte de la question, "
        "puis repose l'appel.\n"
        "2. Aucun motif ne tient → décide toi-même (la voie que tu recommandais), dis-le en "
        "une ligne avec comment le défaire, et continue.\n\n"
        "Si la réponse est un fait que tu peux mesurer, ce n'est pas une question : mesure-le."
        % (len(manquent), liste))


def main(entree):
    try:
        d = json.loads(entree)
    except (ValueError, RecursionError):
        return
    motif = juge(d)
    if motif is not None:
        sys.stdout.write(json.dumps({"hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "deny",
            "permissionDecisionReason": motif,
        }}, ensure_ascii=False) + "\n")
