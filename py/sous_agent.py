# -*- coding: utf-8 -*-
"""LA GARDE DES SOUS-AGENTS — hook PreToolUse (Agent, Task, Workflow), et
`harnais laissez-passer-lot`.

ET LE MODÈLE DU FORFAIT (04/12/2026) : un lancement d'Agent en sonnet ou opus,
ou sans modèle, qui n'a pas le modèle du forfait Claude du poste (Pro : sonnet,
Max : opus) est refusé avec le bon modèle à passer. Forfait inconnu : rien.

Le 18/10/2026, un sous-agent a lu 2 273 images dans une
seule conversation : 43 M d'équivalent-entrée, la semaine bloquée deux jours.
Décision du 20/10/2026 : l'agent principal demande d'abord l'autorisation de
l'humain avant d'utiliser un sous-agent qui fasse cela. La règle est écrite dans les consignes
communes ; cette garde la fait tenir au moment du lancement.

CE QUI EST REFUSÉ, sans laissez-passer : une consigne de sous-agent qui
  · lui fait REGARDER un contenu visuel — un verbe qui voit (regarde, décris,
    lis, ouvre, examine, transcris ; look, describe, read, open…) suivi, à trois
    mots au plus, d'une image, photo, capture d'écran, diapositive, infographie,
    d'un PDF ou d'un fichier de ces formats ;
  · lui fait RÉDIGER des textes alternatifs, ou passe par l'OCR ;
  · lui confie un lot de plus de 30 images, captures, diapositives ou PDF
    (« les 2 273 images », « des centaines de captures »).
Un lot de texte (fichiers, pages, migrations) passe, quelle que soit sa taille :
sur un mois, aucun n'a dépassé 6,7 M, et le coupe-circuit du poste le couvre
(CTO, 20/10).
Un audit qui PARLE d'images (« images sans alt », « images surdimensionnées »)
sans les regarder passe : c'est le témoin muet, mesuré sur les 200 consignes de
sous-agents réelles de l'atelier.

LE LAISSEZ-PASSER, sur le modèle de celui de la Production : après le oui de
l'humain à la question majeure, `harnais laissez-passer-lot "<son oui, cité>"`.
Il vaut 120 minutes pour l'agent qui le pose, chaque lancement est journalisé.
Il ouvre le visuel, PAS le lot : même muni, une consigne de plus de 30 médias
est refusée — un sous-agent neuf par lot de 30 au plus, jamais un seul qui
grossit. Que l'agent puisse se l'accorder est une CONVENTION que le journal
rend visible ; le coupe-circuit du poste reste derrière.

**fail-open** sur une entrée illisible : un garde qui plante ne doit pas
bloquer tout sous-agent.
"""
import os
import re
import sys
import time

import socle

DUREE = 120
LOT_MAX = 30

_VOIT = (r"regarde|regarder|regardez|regardes|d[ée]cri(?:s|re|vez|t|vent)|lis|lire|lisez|lit|"
         r"ouvre|ouvrir|ouvrez|ouvres|examine|examiner|examinez|observe|observer|observez|"
         r"visionne|visionner|transcri(?:s|re|vez|t)|look(?:\s+at)?|views?|describe|read|reads|"
         r"reading|opens?|examine|inspect|inspects|captions?|transcribe")
_VISUEL = (r"images?|photos?|captures?(?:\s+d['’]\s*[ée]cran)?|screenshots?|diapositives?|"
           r"slides?|infographi\w*|visuels?|visuals?|pictures?|scans?|pdfs?|"
           r"[^\s\"'`«»()]*\.(?:png|jpe?g|webp|gif|heic|tiff?|bmp|pdf)")
# Trois mots au plus entre le verbe et l'objet, sans franchir une ponctuation qui
# clôt : « Lis d'abord docs/regles.md.\n5. Images : alt manquant » n'est pas une lecture d'images.
_ENTRE = r"(?:[ \t\u00a0]+[^\s.;:!?]+){0,3}?[ \t\u00a0]+[(«\"“]?(?:l['’]|d['’])?"
VOIT = re.compile(r"\b(?:%s)\b(?:\s*-\s*(?:la|le|les|l['’]))?%s(?:%s)\b"
                  % (_VOIT, _ENTRE, _VISUEL), re.I)
ALT = re.compile(r"\b(?:r[ée]dig\w*|[ée]cri\w*|g[ée]n[ée]r\w*|produi\w*|propos\w*|write\w*|"
                 r"generat\w*|draft\w*|creat\w*)\b%s(?:textes?\s+alternatifs?|"
                 r"alt[- ]?texts?|attributs?\s+alt|descriptions?\s+d['’]\s*images?)" % _ENTRE, re.I)
OCR = re.compile(r"\bOCR\b")
NOMBRE = r"\d{1,3}(?:[ \u00a0\u202f,]\d{3})+|\d+"
MEDIAS = (r"images?|photos?|captures?|screenshots?|diapositives?|slides?|infographies?|"
          r"pdfs?|visuels?|visuals?|pictures?|scans?")
LOT = re.compile(r"(?<![\w.,/\-])(%s)\s+(?:[^\W\d_]+\s+)?(%s)\b" % (NOMBRE, MEDIAS), re.I)
MASSE = re.compile(r"\b(?:des\s+centaines|des\s+milliers|hundreds|thousands)\s+(?:de|d['’]|of)\s*"
                   r"(?:\S+\s+)?(?:%s)\b" % MEDIAS, re.I)
NEGATION = re.compile(r"\bn['’]|\bne\s|\baucun|\bjamais\b|\bnever\b|\bdon['’]t\b|\bdo\s+not\b|"
                      r"\bnot\b|\bno\s", re.I)
BORNE = re.compile(r"[;!?\n,:]|\.\s")


def _niee(texte, debut):
    """La proposition qui porte la prise est-elle niée avant elle ?"""
    avant = texte[:debut]
    coupe = 0
    for m in BORNE.finditer(avant):
        coupe = m.end()
    return bool(NEGATION.search(avant[coupe:]))


def _extrait(texte, m):
    return " ".join(texte[m.start():m.end()].split())[:80]


def visuel(texte):
    """La prise (un extrait de la consigne) qui fait regarder du visuel, ou None."""
    for motif in (ALT, VOIT):
        for m in motif.finditer(texte):
            if not _niee(texte, m.start()):
                return _extrait(texte, m)
    m = OCR.search(texte)
    if m and not _niee(texte, m.start()):
        return "OCR"
    return None


def lot(texte):
    """`(nombre, extrait)` du plus gros lot de plus de LOT_MAX médias nommé, ou None."""
    pire = None
    for m in LOT.finditer(texte):
        n = int(re.sub(r"\D", "", m.group(1)))
        if n <= LOT_MAX or _niee(texte, m.start()):
            continue
        if pire is None or n > pire[0]:
            pire = (n, _extrait(texte, m))
    if pire:
        return pire
    m = MASSE.search(texte)
    if m and not _niee(texte, m.start()):
        return (None, _extrait(texte, m))
    return None


# ── le laissez-passer ────────────────────────────────────────────────────

def _agent():
    return os.path.abspath(os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd())


def _fichiers(agent):
    import socle
    d = socle.partage("sous-agents")
    try:
        os.makedirs(d, exist_ok=True)
    except OSError:
        pass
    s = socle.cle_memoire(agent).strip("-") or "agent"
    return os.path.join(d, s + ".laissez-passer"), os.path.join(d, s + ".log")


def journalise(agent, ligne):
    _, log = _fichiers(agent)
    try:
        with open(log, "a", encoding="utf-8") as h:
            h.write("%s\t%s\n" % (time.strftime("%Y-%m-%d %H:%M:%S"), ligne.replace("\n", " ")))
    except OSError:
        pass


def valide(agent):
    """Le motif d'un laissez-passer encore valide, ou None."""
    f, _ = _fichiers(agent)
    try:
        if time.time() - os.path.getmtime(f) > DUREE * 60:
            return None
        with open(f, encoding="utf-8") as h:
            return h.read().strip() or "(sans motif)"
    except (OSError, ValueError):
        return None


# ── le modèle, selon le forfait ─────────────────────────────────────────────
#
# Décision de l'humain, 04/12/2026 : les sous-agents prennent le modèle du forfait
# Claude du poste — Pro : sonnet, Max : opus. Le forfait se lit dans le compte
# connecté (`~/.claude.json`, `oauthAccount`, champs de palier) ; `HARNAIS_FORFAIT`
# (pro ou max) l'emporte. Forfait inconnu : rien ne change. Seuls « sonnet »,
# « opus » et l'absence de modèle sont ramenés au forfait ; un autre choix
# (haiku, fable, un identifiant complet, inherit) est délibéré et reste.

MODELE_DU_FORFAIT = {"pro": "sonnet", "max": "opus"}
_PALIERS = ("userRateLimitTier", "organizationRateLimitTier", "seatTier")


def forfait():
    """« pro », « max », ou None si on ne sait pas."""
    # Sous un autre hôte que Claude Code (0.20.0), la règle ne dit rien : `sonnet`
    # et `opus` n'y nomment aucun modèle, et le forfait Claude n'y décide de rien.
    if os.environ.get("HARNAIS_HOTE", "").strip().lower() == "antigravity":
        return None
    v = os.environ.get("HARNAIS_FORFAIT", "").strip().lower()
    if v in MODELE_DU_FORFAIT:
        return v
    import json
    try:
        with open(os.path.join(socle.maison(), ".claude.json"), encoding="utf-8") as h:
            compte = json.load(h).get("oauthAccount") or {}
    except (OSError, ValueError, AttributeError, RecursionError):
        return None
    paliers = " ".join(str(compte.get(k) or "") for k in _PALIERS).lower()
    if re.search(r"(?<![a-z])max(?![a-z])", paliers.replace("_", " ")):
        return "max"
    if re.search(r"(?<![a-z])pro(?![a-z])", paliers.replace("_", " ")):
        return "pro"
    return None


def motif_forfait(d):
    """Le motif du refus quand un lancement d'Agent n'a pas le modèle du forfait,
    ou None. On refuse au lieu de réécrire l'entrée : la réécrire obligerait le
    garde à accorder la permission d'office (`allow`), ou laisserait le mode auto
    refuser l'appel changé (doc des hooks, PreToolUse, `updatedInput`)."""
    if not isinstance(d, dict) or d.get("tool_name") not in ("Agent", "Task"):
        return None
    ti = d.get("tool_input")
    if not isinstance(ti, dict):
        return None
    f = forfait()
    if f is None:
        return None
    voulu = MODELE_DU_FORFAIT[f]
    actuel = ti.get("model")
    if actuel not in (None, "", "sonnet", "opus") or actuel == voulu:
        return None
    return ("sous-agent : le forfait Claude de ce poste est %s, les sous-agents y prennent "
            "`%s` (Pro : sonnet, Max : opus). Relance le même appel avec model: \"%s\". "
            "Haiku ou fable restent possibles quand la fiche ou l'humain le demande : nomme-le."
            % (f.capitalize(), voulu, voulu))


# ── le hook ──────────────────────────────────────────────────────────────

def consigne(d):
    """Le texte que le sous-agent recevra, ou None si ce n'est pas un lancement."""
    if not isinstance(d, dict) or d.get("tool_name") not in ("Agent", "Task", "Workflow"):
        return None
    ti = d.get("tool_input") if isinstance(d.get("tool_input"), dict) else {}
    morceaux = [ti.get(k) for k in ("description", "prompt", "script")]
    chemin = ti.get("scriptPath")
    if isinstance(chemin, str) and chemin:
        try:
            with open(chemin, encoding="utf-8") as h:
                morceaux.append(h.read())
        except (OSError, ValueError):
            pass
    if ti.get("args") is not None:
        import json
        morceaux.append(json.dumps(ti.get("args"), ensure_ascii=False))
    return "\n".join(m for m in morceaux if isinstance(m, str))


QUESTION = (
    "Pose d'abord à l'humain la question majeure, fermée, dans ton message de fin de tour : "
    "ce que le sous-agent lira (images, captures, PDF…), combien d'éléments en tout, et le "
    "découpage — un sous-agent neuf par lot de %d au plus, donc combien de lots. Sur son oui, "
    "et seulement lui : `harnais laissez-passer-lot \"<son oui, cité>\"` (valable %d min, chaque "
    "lancement journalisé), puis relance, une consigne par lot." % (LOT_MAX, DUREE))


def juge(d):
    """Le motif du refus (`str`), ou None pour laisser passer."""
    texte = consigne(d)
    if not texte:
        return None
    agent = os.path.abspath(os.environ.get("CLAUDE_PROJECT_DIR") or d.get("cwd") or os.getcwd())
    l = lot(texte)
    if l is not None:
        n, extrait = l
        combien = ("%d médias" % n) if n else "une masse de médias"
        return ("sous-agent : la consigne lui confie %s (« %s »), au-delà du lot de %d.\n\n"
                "Un sous-agent neuf par lot de %d au plus, jamais un seul qui grossit (18/10 : "
                "2 273 images lues par un seul, la semaine bloquée deux jours). Même avec un "
                "laissez-passer, découpe : donne à chacun sa part, pas le total. %s"
                % (combien, extrait, LOT_MAX, LOT_MAX, QUESTION))
    prise = visuel(texte)
    if prise is None:
        return None
    motif = valide(agent)
    if motif is None:
        return ("sous-agent : la consigne lui fait lire du visuel (« %s »).\n\nUn sous-agent "
                "qui lit des images, des captures ou des PDF ne part pas sans l'accord de l'humain "
                "(18/10 : 2 273 images lues, 43 M de jetons, la semaine bloquée). %s"
                % (prise, QUESTION))
    journalise(agent, "usage\t%s\t%s" % (motif, " ".join(texte.split())[:160]))
    return None


def main(entree):
    import json
    try:
        d = json.loads(entree)
    except (ValueError, RecursionError):
        return
    motif = juge(d) or motif_forfait(d)
    if motif is not None:
        sys.stdout.write(json.dumps({"hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "deny",
            "permissionDecisionReason": motif,
        }}, ensure_ascii=False) + "\n")


def laissez_passer(args):
    """`harnais laissez-passer-lot "motif"` : le oui de l'humain, cité, pour cet agent."""
    agent = _agent()
    motif = " ".join(a for a in args if a).strip()
    if not motif:
        sys.stderr.write("laissez-passer-lot : cite le oui de l'humain, entre guillemets.\n")
        return 2
    f, log = _fichiers(agent)
    with open(f, "w", encoding="utf-8") as h:
        h.write(motif + "\n")
    journalise(agent, "déposé\t%s" % motif)
    sys.stdout.write("Laissez-passer posé : %d min, pour les sous-agents lancés depuis %s, par "
                     "lots de %d au plus. Journal : %s\n" % (DUREE, agent, LOT_MAX, log))
    return 0
