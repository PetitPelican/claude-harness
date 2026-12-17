# -*- coding: utf-8 -*-
"""UN AGENT BLOQUÉ LE DIT AU GUICHET — hook Notification (demande de l'humain, 14/12/2026).

Le 14/12/2026, deux agents du compte pro sont restés 2 h 30 devant une fenêtre
de confirmation du garde des envois. Le compte pro n'a pas de pont vers l'app :
ni l'humain ni l'agent qui tient le guichet des questions ne l'ont vu ; on ne
l'a su qu'en lisant leur écran. L'humain : « pourquoi les blocages ne remontent
pas automatiquement […] c'est pénible d'être en attente constamment ».

CE QU'IL FAIT. Claude Code lève l'événement `Notification` quand une fenêtre
attend quelqu'un : `permission_prompt` (une confirmation, celle d'un hook `ask`
comprise : mesuré le 14/12, l'événement part à l'ouverture de la fenêtre) et
`elicitation_dialog` (un serveur MCP qui demande une saisie). Une question aux
boutons (`AskUserQuestion`) lève aussi `permission_prompt` (mesuré le 14/12). Chez un agent qui
porte `HARNAIS_GUICHET=<agent>`, il donne un tour à cet agent-là, par
`agents dis`, avec une ligne : qui attend, quoi, depuis quand.

CE QUE LE MESSAGE NE CITE JAMAIS (17/12/2026). `agents dis` tape dans le panneau
du guichet : la ligne y arrive avec l'origine « human », comme si l'humain
l'avait écrite. Elle citait 160 caractères de la commande ou de la question d'un
autre agent — du texte venu d'ailleurs, reçu avec la voix de l'humain. Elle ne
porte plus que ce que le paquet écrit lui-même : sa signature, le nom de
l'agent, le genre d'attente, le nom de l'outil, l'heure. Ni commande, ni
question, ni chemin, ni message de la fenêtre.

CE QU'IL NE FAIT PAS :
  · `idle_prompt` (la fin de tour ordinaire, après 60 s) n'est pas un blocage ;
  · rien sans `HARNAIS_GUICHET` : un autre agent reste à l'octet ;
  · le guichet ne s'écrit pas à lui-même ;
  · il ne réveille personne : un guichet qui dort ne reçoit rien (l'outil des
    sessions le dit) — relancer un agent demande l'accord de l'humain ;
  · une même fenêtre ne part qu'une fois (session + outil en attente) ;
  · aucune sonde : il ne tourne que sur l'événement, et rend la main tout de
    suite (la livraison part en arrière-plan).

FAIL-OPEN : une panne se tait. Ce hook n'a rien à garder, il prévient.
"""
import json
import os
import re
import subprocess
import sys
import time

TYPES = ("permission_prompt", "elicitation_dialog")
SIGNATURE = "Message automatique du paquet harnais, pas de l'humain."
QUEUE = 262144                  # on ne relit que la fin de la conversation
DEJA_MAX = 200


def _agents_bin():
    return os.environ.get("HARNAIS_AGENTS_BIN") or os.path.expanduser("~/.local/bin/claude-agents")


def _en_attente(transcript):
    """(id, nom) du dernier appel d'outil de la conversation, ou (None, None).

    Le nom seulement : ni la commande, ni la question, ni le chemin."""
    try:
        with open(transcript, "rb") as f:
            f.seek(0, 2)
            n = f.tell()
            f.seek(max(0, n - QUEUE))
            lignes = f.read().decode("utf-8", "replace").splitlines()
    except (OSError, TypeError):
        return None, None
    for l in reversed(lignes):
        try:
            d = json.loads(l)
        except ValueError:
            continue
        c = (d.get("message") or {}).get("content") if isinstance(d, dict) else None
        if not isinstance(c, list):
            continue
        for x in reversed(c):
            if isinstance(x, dict) and x.get("type") == "tool_use":
                return x.get("id"), x.get("name")
    return None, None


def _mot(x, defaut):
    """Un nom, jamais une phrase : ce qui n'y ressemble pas est remplacé."""
    x = str(x or "").strip()
    return x if re.match(r"^[\w.-]+(?: [\w.-]+){0,3}$", x) and len(x) <= 60 else defaut


def eveille(sortie_veille, nom):
    """Vrai si `agents veille` montre `nom` éveillé (●), jamais endormi (○)."""
    propre = re.sub(r"\x1b\[[0-9;]*m", "", sortie_veille or "")
    for l in propre.splitlines():
        m = re.match(r"^[\s▸]*([●○])\s(.+?)(?:\s{2,}|~|$)", l)
        if m and m.group(2).strip().lower() == nom.strip().lower():
            return m.group(1) == "●"
    return False


def _guichet_eveille(b, nom):
    try:
        o = subprocess.run([b, "veille"], stdin=subprocess.DEVNULL, capture_output=True, timeout=5)
    except (OSError, subprocess.SubprocessError):
        return False
    return eveille(o.stdout.decode("utf-8", "replace"), nom)


def _deja(cle):
    """Vrai si cette fenêtre est déjà partie ; sinon la note et rend Faux."""
    import socle
    chemin = os.path.join(socle.socle(), "blocages-partis.json")
    try:
        with open(chemin, encoding="utf-8") as f:
            vus = json.load(f)
        if not isinstance(vus, list):
            vus = []
    except (OSError, ValueError):
        vus = []
    if cle in vus:
        return True
    vus = (vus + [cle])[-DEJA_MAX:]
    try:
        os.makedirs(os.path.dirname(chemin), exist_ok=True)
        tmp = chemin + ".%d" % os.getpid()
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(vus, f)
        os.replace(tmp, chemin)
    except OSError:
        pass
    return False


def ligne(d, agent, maintenant=None):
    """Le message pour le guichet, ou None si cet événement n'en mérite pas."""
    if not isinstance(d, dict) or d.get("notification_type") not in TYPES:
        return None, None
    tid, outil = _en_attente(d.get("transcript_path"))
    if d.get("notification_type") == "elicitation_dialog":
        quoi = "une saisie demandée par un serveur MCP"
    elif outil == "AskUserQuestion":
        quoi = "une question aux boutons"
    else:
        quoi = "une confirmation"
        outil = _mot(outil, "")
        if outil:
            quoi += " pour l'outil " + outil
    heure = time.strftime("%H:%M", time.localtime(maintenant))
    cle = "%s|%s|%s" % (d.get("session_id") or "", tid or "", d.get("notification_type"))
    texte = ("%s [blocage] %s attend quelqu'un depuis %s : %s — la fenêtre est sur son "
             "écran. Va la lire là-bas, puis préviens l'humain."
             % (SIGNATURE, _mot(agent, "un agent"), heure, quoi))
    return texte, cle


def main(entree):
    guichet = (os.environ.get("HARNAIS_GUICHET") or "").strip()
    if not guichet:
        return
    try:
        d = json.loads(entree)
    except (ValueError, RecursionError):
        return
    import production as P
    depart = os.environ.get("CLAUDE_PROJECT_DIR") or (d.get("cwd") if isinstance(d, dict) else "") or os.getcwd()
    try:
        agent = P.agent_appelant(depart)
    except Exception:
        agent = ""
    if agent and agent.lower() == guichet.lower():
        return
    texte, cle = ligne(d, agent)
    if texte is None or _deja(cle):
        return
    b = _agents_bin()
    if not os.path.isfile(b):
        sys.stderr.write("harnais blocage : l'outil des sessions manque (%s), le guichet n'est pas prévenu\n" % b)
        return
    if not _guichet_eveille(b, guichet):
        return
    try:
        subprocess.Popen([b, "dis", guichet, texte],
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, start_new_session=True)
    except OSError:
        pass
