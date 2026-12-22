# -*- coding: utf-8 -*-
"""L'ACCUSÉ DE RÉCEPTION ENTRE AGENTS — hook PreToolUse (SendMessage, send_message de HUD).

Relevé du CTO, 22/12/2026 (équipes QA / PO / OPS) : un message à un autre agent
réveille son destinataire pour un tour complet ; s'il répond, ou si son rapport
revient à l'expéditeur, c'est un tour de plus. Un « merci, bien reçu » coûte donc
deux tours et n'apporte rien. Aucune règle ne l'interdisait ; une consigne ne
part pas toujours. La garde le refuse au moment de l'envoi, et dit où écrire à la
place : le carnet, la todo ou un fichier, qui se lisent sans réveiller personne.

CE QUI EST REFUSÉ : un message court (300 caractères au plus), sans « ? », dont il
ne reste presque rien une fois retirés les mots de remerciement, d'accord et de
politesse (« Merci, bien reçu », « OK, c'est noté », « Pris en compte »).

CE QUI PASSE : tout le reste — une action (« OK, lance le déploiement sur dev »),
une question, un fait qui change quelque chose (« Reçu. Le contrôle échoue sur… »),
un accusé envoyé « pour info » par HUD (`information: true` : il attend le tour
suivant du destinataire sans en ouvrir un), les autres outils. **fail-open** sur une entrée illisible : le message part.
"""
import json
import re
import sys

OUTILS = ("SendMessage", "mcp__cockpit__send_message")
LONGUEUR = 300

# Les mots d'un accusé : remerciement, accord, réception.
_ACCUSE = set("""
merci mercis reçu recu reçus noté note notée notés notées ok okay d'accord daccord accord
parfait super top nickel génial entendu compris pris compte bien beaucoup vu lu bravo
impeccable excellent cool thanks thank you got it ack noted received great perfect
""".split())
# Les mots de liaison et de politesse qui les entourent.
_LIEN = set("""
je j'ai j'en c'est ce est de d' du des le la les l' un une ton ta tes mon ma mes votre vos
retour message côté rien à a ajouter pour ça cela tout toi vous et en effet bon oui très
mille encore ici m'en occupe of the for that
""".split())


def _message(d):
    if not isinstance(d, dict) or d.get("tool_name") not in OUTILS:
        return None
    ti = d.get("tool_input")
    if not isinstance(ti, dict):
        return None
    m = ti.get("message")
    return m if isinstance(m, str) else None


def est_accuse(texte):
    t = texte.strip()
    if not t or len(t) > LONGUEUR or "?" in t:
        return False
    mots = re.findall(r"[\w’']+", t.lower().replace("’", "'"))
    reste = [m for m in mots if m not in _ACCUSE and m not in _LIEN]
    return len(reste) <= 1 and any(m in _ACCUSE for m in mots)


def _pour_info(d):
    """HUD : `information: true` part avec le tour suivant du destinataire, sans en
    ouvrir un (décision de l'humain, 22/12/2026 : c'est ainsi qu'un accusé se dit)."""
    return d.get("tool_name") == "mcp__cockpit__send_message" and d["tool_input"].get("information") is True


def juge(d):
    """Le motif du refus (`str`), ou None pour laisser passer."""
    m = _message(d)
    if m is None or not est_accuse(m) or _pour_info(d):
        return None
    hud = d.get("tool_name") == "mcp__cockpit__send_message"
    return (
        "accusé : « %s » n'est qu'un accusé de réception. Envoyé, il réveille l'agent pour un "
        "tour complet, puis son rapport te revient : deux tours pour rien (relevé du CTO, "
        "22/12/2026).\n\n"
        "N'envoie rien. Si tu as quelque chose à garder, écris-le là où il se lit sans réveil : "
        "le carnet d'équipe (`↗ agent : quoi` sous la tâche cochée), ta todo ou un fichier du "
        "dossier partagé. Un message ne part que pour une action à faire ou une question qui "
        "bloque, et il dit ce qu'il attend.%s"
        % (" ".join(m.split())[:120],
           "\n\nS'il doit quand même partir (l'accusé du rapport d'une fille), envoie-le "
           "« pour info » : `information: true`, il attendra le tour suivant du destinataire "
           "sans en ouvrir un." if hud else ""))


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
