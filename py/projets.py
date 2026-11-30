# -*- coding: utf-8 -*-
"""UN EXPERT, PLUSIEURS PROJETS — hook UserPromptSubmit (demande de l'humain, 30/11/2026).

Un expert de métier sert plusieurs projets sans les mélanger : chaque projet a
SA conversation, sa fiche (`fiches/<projet>.md`) et son carnet
(`carnets/<projet>.md`), dans le dossier de l'expert. Le modèle est dans la
bibliothèque des métiers, `expert-plusieurs-projets.md`.

POURQUOI UN DÉCLENCHEUR ET PAS SEULEMENT UNE CONSIGNE. Mesuré le 30/11/2026 sur
un expert d'essai à deux projets : avec la seule consigne « lis la fiche puis
le carnet », l'agent a répondu trois fois sur trois « la fiche manque » sans
avoir rien ouvert. Avec ce déclencheur, qui lui DONNE la fiche et le carnet
lus, il répond d'après la charte et le carnet du bon projet, et n'ouvre jamais
le carnet de l'autre.

CE QU'IL FAIT, à chaque message, chez un agent qui porte `HARNAIS_PROJETS=oui`
et dont le dossier de lancement a `fiches/` ET `carnets/` (rien ailleurs : un
autre agent reste à l'octet) :

- il lit l'en-tête : `[de <agent>] <projet> : <demande>`, ou `<projet> : …`
  (de l'humain) ; un projet n'existe que s'il a sa fiche ;
- au premier message d'une conversation sur un projet, il lie la conversation
  au projet et donne la fiche et le carnet ;
- un message sur un autre projet que celui de la conversation : l'expert le dit
  en une ligne et ne bascule JAMAIS lui-même (0.19.24 : le 30/11, cinq
  conversations de l'humain ont été remises à zéro par des bascules ; seule la
  commande des sessions change de conversation, et jamais une conversation où
  l'humain a parlé) ;
- une conversation déjà commencée, sans projet, qui reçoit « <projet> : … »
  devient celle de ce projet : on l'adopte, on ne la remplace pas ;
- il tient le registre `carnets/.conversations.json`, que lit la commande de
  bascule de l'outil des sessions :

      {"courante": {"session": "<id>", "projet": "<projet>" | null},
       "projets": {"<projet>": {"session": "<id>", "ouvert_par": "<qui>",
                                "dernier": <epoch s>, "dernier_par": "<qui>"}}}

FAIL-OPEN : une panne (registre illisible, dossier absent) ne bloque jamais un
message ; elle se tait, le message passe sans contexte ajouté.
"""
import json
import os
import re
import time
import unicodedata

HUMAIN = "l'humain"
REGISTRE = os.path.join("carnets", ".conversations.json")
CARNET_MAX = 12000
FICHE_MAX = 20000

_ENTETE = re.compile(r"^\s*(?:\[de ([^\]\n]{1,40})\]\s*)?([^:\n\[\]<>]{1,40}?)\s*:\s")


def slug(s):
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode("ascii")
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")


def concerne(cwd):
    """`HARNAIS_PROJETS=oui` dans les réglages de l'agent (posé à sa migration),
    ET `fiches/` et `carnets/` dans son dossier. Sans la variable, rien : un
    dossier qui a déjà des fiches (l'entraîneur, par sport) n'est pas basculé
    avant que la commande de bascule existe chez lui."""
    if os.environ.get("HARNAIS_PROJETS", "").strip().lower() != "oui":
        return False
    return os.path.isdir(os.path.join(cwd, "fiches")) and os.path.isdir(os.path.join(cwd, "carnets"))


def fiches(cwd):
    try:
        noms = os.listdir(os.path.join(cwd, "fiches"))
    except OSError:
        return []
    return sorted(n[:-3] for n in noms
                  if n.endswith(".md") and n not in ("LISEZMOI.md", "tronc-commun.md"))


def entete(prompt, connus):
    """(qui, projet) : `qui` vaut l'humain sans signature ; `projet` vaut None
    si l'en-tête ne nomme pas une fiche existante."""
    m = _ENTETE.match(prompt or "")
    if not m:
        return HUMAIN, None
    qui = (m.group(1) or "").strip() or HUMAIN
    p = slug(m.group(2))
    return qui, (p if p in connus else None)


def lis_registre(cwd):
    try:
        with open(os.path.join(cwd, REGISTRE), encoding="utf-8") as f:
            r = json.load(f)
        if isinstance(r, dict) and isinstance(r.get("projets"), dict):
            return r
    except (OSError, ValueError):
        pass
    return {"courante": None, "projets": {}}


def ecris_registre(cwd, r):
    f = os.path.join(cwd, REGISTRE)
    tmp = f + ".tmp"
    with open(tmp, "w", encoding="utf-8") as h:
        json.dump(r, h, ensure_ascii=False, indent=1)
    os.replace(tmp, f)


def _lis(cwd, rel, maxi):
    try:
        with open(os.path.join(cwd, rel), encoding="utf-8") as f:
            t = f.read()
    except OSError:
        return None
    if len(t) > maxi:
        return "(début coupé : le reste est dans le fichier, plus ancien)\n…" + t[-maxi:]
    return t


def projet_de(r, sid):
    for p, v in r["projets"].items():
        if isinstance(v, dict) and v.get("session") == sid:
            return p
    return None


def decide(cwd, sid, prompt, transcript=None, maintenant=None):
    """Rend (contexte à donner ou None, registre à écrire ou None)."""
    if not sid or not prompt or prompt.lstrip().startswith(("<", "/")):
        return None, None
    connus = fiches(cwd)
    qui, proj = entete(prompt, connus)
    r = lis_registre(cwd)
    t = int(maintenant if maintenant is not None else time.time())
    cur = projet_de(r, sid)

    def touche(p):
        v = r["projets"].get(p) or {}
        if v.get("session") != sid:
            v = {"session": sid, "ouvert_par": qui}
        v["dernier"], v["dernier_par"] = t, qui
        r["projets"][p] = v
        r["courante"] = {"session": sid, "projet": p}
        return r

    if cur and proj and proj != cur:
        return ("Ce message nomme le projet « %s », mais cette conversation porte sur « %s ». "
                "Ne change pas de conversation toi-même, ne lance aucune remise à zéro ni "
                "bascule. Réponds en une ligne que cette conversation porte sur %s et que %s se "
                "traite dans la sienne ; si c'est l'humain, demande-lui s'il veut qu'on y passe."
                % (proj, cur, cur, proj)), None
    if cur:
        return "Projet de cette conversation : %s." % cur, touche(cur)
    if proj:
        fiche = _lis(cwd, os.path.join("fiches", proj + ".md"), FICHE_MAX)
        carnet = _lis(cwd, os.path.join("carnets", proj + ".md"), CARNET_MAX)
        ctx = ("Cette conversation porte désormais sur le projet « %s », et sur lui seul. Voici "
               "sa fiche et son carnet, lus pour toi. N'ouvre le carnet d'aucun autre projet.\n\n"
               "=== fiches/%s.md\n%s\n\n=== carnets/%s.md\n%s" % (
                   proj, proj, fiche if fiche is not None else "(absente)",
                   proj, carnet if carnet is not None else "(vide : aucune entrée encore)"))
        return ctx, touche(proj)
    if (r.get("courante") or {}).get("session") == sid:
        return "Conversation sans projet.", None
    r["courante"] = {"session": sid, "projet": None}
    liste = ", ".join(connus) if connus else "aucune fiche encore"
    return ("Aucun projet n'est lié à cette conversation : réponds ici, ne lance aucune remise à "
            "zéro ni bascule. Projets connus : %s. Si le message porte clairement sur l'un "
            "d'eux, lis sa fiche et son carnet avant de répondre." % liste), r


def main(entree):
    try:
        d = json.loads(entree)
    except (ValueError, RecursionError):
        return
    if not isinstance(d, dict):
        return
    cwd = d.get("cwd") or os.getcwd()
    if not concerne(cwd):
        return
    try:
        ctx, r = decide(cwd, d.get("session_id"), d.get("prompt") or "", d.get("transcript_path"))
        if r is not None:
            ecris_registre(cwd, r)
    except Exception:  # fail-open : jamais un message bloqué par une panne d'ici
        return
    if ctx:
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "UserPromptSubmit",
                                                 "additionalContext": ctx}}, ensure_ascii=False))
