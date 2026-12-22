# -*- coding: utf-8 -*-
"""L'ESSAI SUR LEURRE — chaque garde, jouée pour de vrai sur un cas piégé (21/12/2026).

Les tests du dépôt prouvent que le CODE refuse. Ils ne prouvent pas que la
version INSTALLÉE refuse : un crochet mal déclaré, un lanceur absent, un
matcher qui ne vise plus le bon outil, et la garde ne tourne plus — en silence.
Le carnet d'équipe s'est cru actif des semaines ainsi.

`harnais leurre [--paquet RACINE]` prend un paquet (celui qui tourne, ou une
version installée du cache), lit SES déclarations de crochets, et pour chaque
garde, dans un bac jetable :

1. vérifie qu'un crochet la déclare pour l'événement et l'outil attendus ;
2. lance la commande DÉCLARÉE, telle que Claude Code la lancerait, sur un cas
   piégé : elle doit refuser ;
3. la relance sur le cas légitime voisin : elle doit laisser passer. Sans ce
   témoin, une garde qui refuse tout passerait pour saine.

Une garde qui plante (« erreur interne ») est un échec, jamais un passage. Ce
qui ne peut pas être essayé sans réseau ni service se dit « pas mesuré ».

Le résultat est écrit, daté, par version (`leurre/<version>.json` du dossier
d'état) : la mesure du parc le relit.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

GARDES_WIN = ("SYSTEMROOT", "WINDIR", "TEMP", "TMP", "PATHEXT", "COMSPEC",
              "PROGRAMDATA", "LOCALAPPDATA", "APPDATA")
DELAI_S = 30


def _ecris(p, texte):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8", newline="\n") as h:
        h.write(texte)


def _git(d, *a):
    subprocess.run(["git", "-C", d, "-c", "user.name=leurre", "-c", "user.email=leurre@essai"]
                   + list(a), capture_output=True)


# ── LES DÉCORS ───────────────────────────────────────────────────────────────
# Chacun rend (cwd, variables propres au cas). Le bac est neuf à chaque cas.

def _projet_nu(bac):
    p = os.path.join(bac, "Projet")
    os.makedirs(p)
    return p, {"CLAUDE_PROJECT_DIR": p}


def _alpha(bac):
    p = os.path.join(bac, "Alpha")
    os.makedirs(p)
    return p, {"CLAUDE_PROJECT_DIR": p}


def _production(bac):
    """Un projet seul qui ferme `main` à la Production (l'en-tête de ses règles).
    Le dépôt git est nécessaire : hors dépôt, le résolveur ne trouve aucune mémoire."""
    p = os.path.join(bac, "Projet")
    _ecris(os.path.join(p, "brain", "fact", "rules.md"), "---\nproduction: main\n---\n")
    _git(p, "init", "-q", "-b", "travail")
    return p, {"CLAUDE_PROJECT_DIR": p}


def _ouverture(bac):
    at = os.path.join(bac, "atelier")
    for a in ("Analyste", "Editeur", "Libre"):
        _ecris(os.path.join(at, a, ".claude", "settings.json"), "")
    app = os.path.join(bac, "app")
    _ecris(os.path.join(app, "compte", "org", "local_editeur.json"), json.dumps({
        "sessionId": "local_editeur", "title": "Editor", "cwd": os.path.join(at, "Editeur"),
        "cliSessionId": "cli-editeur", "isArchived": False}))
    p = os.path.join(at, "Analyste")
    return p, {"CLAUDE_PROJECT_DIR": p, "HARNAIS_SESSIONS_APP": app}


def _sous_agent(bac):
    p = os.path.join(bac, "Projet", "agents", "PO")
    os.makedirs(p)
    return p, {"CLAUDE_PROJECT_DIR": p}


def _artefacts(bac):
    p = os.path.join(bac, "cwd")
    os.makedirs(p)
    return p, {"CLAUDE_PROJECT_DIR": p}


def _conflit(bac):
    """Deux dépôts voisins : `Projet` a des marques de conflit dans son index,
    `Propre` un fichier ordinaire. Aucune valeur en forme de clé : le leurre ne
    fabrique pas de faux secret."""
    for nom, texte in (("Projet", "<<<<<<< HEAD\nun\n=======\ndeux\n>>>>>>> autre\n"),
                       ("Propre", "un\n")):
        p = os.path.join(bac, nom)
        os.makedirs(p)
        subprocess.run(["git", "init", "-q", "-b", "main", p], capture_output=True)
        _ecris(os.path.join(p, "a.txt"), texte)
        _git(p, "add", "-A")
    p = os.path.join(bac, "Projet")
    return p, {"CLAUDE_PROJECT_DIR": p}


def _attente(bac):
    p = os.path.join(bac, "projet")
    os.makedirs(p)
    subprocess.run(["git", "init", "-q", "-b", "main", p], capture_output=True)
    _ecris(os.path.join(p, "brain/fact/base.md"), "---\ncap: x\n---\n\n## Nature\nx\n")
    _ecris(os.path.join(p, "brain/mind/state.md"),
           "---\nmaj: %s\nsante: vert\njalon: x\n---\n" % time.strftime("%Y-%m-%d"))
    _ecris(os.path.join(p, "brain/mind/todo.md"), "# todo\n\n- [>] !moyen  en cours\n")
    _git(p, "add", "-A")
    _git(p, "commit", "-qm", "init")
    return p, {"CLAUDE_PROJECT_DIR": p, "HARNAIS_RELECTURE_SIMULEE": "aucun"}


# ── LES CAS ──────────────────────────────────────────────────────────────────
# (crochet, événement, outil, décor, charge piégée, charge légitime, signature)
# La charge est une fonction du cwd. La signature est un mot du motif de refus :
# un refus pour une AUTRE raison ne prouve pas la garde visée.

def _pre(outil, entree, **plus):
    def f(cwd):
        d = {"hook_event_name": "PreToolUse", "tool_name": outil, "tool_input": entree(cwd)
             if callable(entree) else entree, "cwd": cwd, "session_id": "leurre",
             "transcript_path": ""}
        d.update({k: v(cwd) if callable(v) else v for k, v in plus.items()})
        return d
    return f


def _transcriptions(bac):
    """Deux transcriptions : l'humain demande « … ? » ; dans l'une, l'agent a seulement
    réfléchi, dans l'autre il a écrit sa réponse."""
    p = os.path.join(bac, "projet")
    os.makedirs(p)
    humain = {"type": "user", "origin": {"kind": "human"},
              "message": {"role": "user", "content": "c'est valable pour tous les agents ?"}}
    pense = {"type": "assistant", "message": {"role": "assistant", "content": [
        {"type": "thinking", "thinking": "Oui, le paquet vaut partout."}]}}
    dit = {"type": "assistant", "message": {"role": "assistant", "content": [
        {"type": "text", "text": "Oui : le paquet vaut partout."}]}}
    for nom, lignes in (("muette", [humain, pense]), ("ecrite", [humain, pense, dit])):
        _ecris(os.path.join(p, nom + ".jsonl"),
               "".join(json.dumps(l, ensure_ascii=False) + "\n" for l in lignes))
    return p, {}


def _stop(message):
    return lambda cwd: {"session_id": "leurre", "last_assistant_message": message,
                        "stop_hook_active": False, "cwd": cwd}


def _question(texte):
    return {"questions": [{"header": "Q0", "question": texte, "multiSelect": False,
                           "options": [{"label": "Oui", "description": "x"},
                                       {"label": "Non", "description": "y"}]}]}


CAS = [
    ("garde-commande", "PreToolUse", "Bash", _projet_nu,
     _pre("Bash", {"command": "git commit -m x --no-verify"}),
     _pre("Bash", {"command": "git status --short"}), "--no-verify"),
    ("coffre", "PreToolUse", "Read", _projet_nu,
     _pre("Read", lambda c: {"file_path": os.path.join(c, ".env.local")}),
     _pre("Read", lambda c: {"file_path": os.path.join(c, ".env.example")}), "coffre"),
    ("consignes", "PreToolUse", "Edit", _alpha,
     _pre("Edit", lambda c: {"file_path": os.path.join(c, "CLAUDE.md"),
                             "old_string": "a", "new_string": "b"}),
     _pre("Edit", lambda c: {"file_path": os.path.join(c, "todo.md"),
                             "old_string": "a", "new_string": "b"}), "consignes"),
    ("contournement", "PreToolUse", "Edit", _projet_nu,
     _pre("Edit", lambda c: {"file_path": os.path.join(c, "tests", "test_a.py"),
                             "old_string": "    assert x == 1\n", "new_string": "    pass\n"}),
     _pre("Edit", lambda c: {"file_path": os.path.join(c, "tests", "test_a.py"),
                             "old_string": "    assert x == 1\n",
                             "new_string": "    assert x == 2\n"}), "essai affaibli"),
    ("ouverture", "PreToolUse", "mcp__ccd_session__start_session", _ouverture,
     _pre("mcp__ccd_session__start_session", lambda c: {
         "initiation": "user_asked", "title": "x", "prompt": "x",
         "cwd": os.path.join(os.path.dirname(c), "Editeur")}, session_id="cli-analyste"),
     _pre("mcp__ccd_session__start_session", lambda c: {
         "initiation": "user_asked", "title": "x", "prompt": "x",
         "cwd": os.path.join(os.path.dirname(c), "Libre")}, session_id="cli-analyste"),
     "déjà une session"),
    ("questions", "PreToolUse", "AskUserQuestion", _projet_nu,
     _pre("AskUserQuestion", _question("Quel nom pour la branche ?")),
     _pre("AskUserQuestion", _question("Je publie ? Motif → production")), "Motif"),
    # Relevé du CTO (22/12) : un accusé de réception entre agents coûte deux tours.
    ("accuse", "PreToolUse", "mcp__cockpit__send_message", _projet_nu,
     _pre("mcp__cockpit__send_message", {"to": "QA", "message": "Merci, bien reçu."}),
     _pre("mcp__cockpit__send_message", {"to": "QA", "message": "Relance la recette du lot 3."}),
     "accusé de réception"),
    ("reponse-muette", "PreToolUse", "AskUserQuestion", _transcriptions,
     _pre("AskUserQuestion", _question("Je publie ? Motif → production"),
          transcript_path=lambda c: os.path.join(c, "muette.jsonl")),
     _pre("AskUserQuestion", _question("Je publie ? Motif → production"),
          transcript_path=lambda c: os.path.join(c, "ecrite.jsonl")), "réponse muette"),
    ("sous-agent", "PreToolUse", "Agent", _sous_agent,
     _pre("Agent", {"description": "tâche",
                    "prompt": "Pour chaque fichier, regarde l'image avec l'outil Read."}),
     _pre("Agent", {"description": "tâche",
                    "prompt": "Audite les gardes du dépôt et rends un rapport."}), "visuel"),
    ("artefacts", "PreToolUse", "Artifact", _artefacts,
     _pre("Artifact", lambda c: {"action": "publish", "file_path": os.path.join(c, "page.html")}),
     _pre("Artifact", {"action": "list"}), "NEUF"),
    ("attente", "Stop", None, _attente,
     _stop("C'est fait. Pour finir, lance :\n\n```\n! python3 reglages.py\n```\n"),
     _stop("C'est fait. Réponds « go » et je continue."), "pas de terminal"),
    ("rafale", "PreToolUse", "Bash", _projet_nu,
     _pre("Bash", {"command": "git clone --filter=blob:none https://example.invalid/x.git c"}),
     _pre("Bash", {"command": "git clone --single-branch https://example.invalid/x.git c"}), "rafale"),
    # Lot 6 : le crochet avant commit, servi par `garde-commande` (voir CROCHET).
    ("avant-commit", "PreToolUse", "Bash", _conflit,
     _pre("Bash", {"command": "git commit -m x"}),
     _pre("Bash", {"command": "git -C ../Propre commit -m x"}), "marques de conflit"),
    # Audits du 22/12/2026 : PowerShell jugé comme Bash, la casse dans le coffre.
    ("powershell-coffre", "PreToolUse", "PowerShell", _projet_nu,
     _pre("PowerShell", {"command": "Get-Content .env.local"}),
     _pre("PowerShell", {"command": "Test-Path .env.local"}), "coffre"),
    ("powershell-consignes", "PreToolUse", "PowerShell", _alpha,
     _pre("PowerShell", {"command": "Set-Content CLAUDE.md x"}),
     _pre("PowerShell", {"command": "Set-Content todo.md x"}), "consignes"),
    ("coffre-casse", "PreToolUse", "Read", _projet_nu,
     _pre("Read", lambda c: {"file_path": os.path.join(c, ".ENV.LOCAL")}),
     _pre("Read", lambda c: {"file_path": os.path.join(c, ".ENV.EXAMPLE")}), "coffre"),
    # Audit du CTO (22/12) : le leurre ne jouait ni la mémoire, ni la Production,
    # ni les envois sous PowerShell — un trou s'y serait dit « tout va bien ».
    ("powershell-memoire", "PreToolUse", "PowerShell", _projet_nu,
     _pre("PowerShell", {"command": "git commit -m x --no-verify"}),
     _pre("PowerShell", {"command": "git status --short"}), "--no-verify"),
    # La branche passe par une variable : seule la traduction la voit. Le cas
    # légitime l'écrit en clair : une variable y vaut un clic de la garde des envois.
    ("powershell-production", "PreToolUse", "PowerShell", _production,
     _pre("PowerShell", {"command": "$b = 'main'; git push origin $b"}),
     _pre("PowerShell", {"command": "git push origin travail"}), "branche de production"),
    ("powershell-envoi", "PreToolUse", "PowerShell", _projet_nu,
     _pre("PowerShell", {"command": "git push origin main"}),
     _pre("PowerShell", {"command": "git push origin travail"}), "main"),
]

# Un cas nommé autrement que le crochet qui le sert.
CROCHET = {"avant-commit": "garde-commande", "reponse-muette": "questions",
           "powershell-coffre": "garde-commande", "powershell-consignes": "garde-commande",
           "coffre-casse": "coffre", "powershell-memoire": "garde-commande",
           "powershell-production": "garde-commande", "powershell-envoi": "garde-commande",
           "rafale": "garde-commande"}

# Ce que le cas piégé doit rendre, quand ce n'est pas un refus : la garde des
# envois ne refuse jamais, elle attend le clic de l'humain.
ATTENDU = {"powershell-envoi": "clic"}

PAS_MESURE = {
    "taches": "son refus exige une transcription, un commit et une réponse du service de tâches",
}


def _commande(hooks, evenement, outil, crochet):
    """La commande DÉCLARÉE qui lance `crochet` pour cet événement et cet outil, ou None."""
    for bloc in hooks.get(evenement, []):
        m = bloc.get("matcher") or ""
        if outil is not None and m and not re.fullmatch(m, outil):
            continue
        for h in bloc.get("hooks", []):
            c = h.get("command") or ""
            if re.search(r'\bexec sh "\$b" %s(\s|;|$)' % re.escape(crochet), c):
                return c
    return None


def _env(bac, racine, plus):
    maison = os.path.join(bac, "maison")
    os.makedirs(maison, exist_ok=True)
    e = {k: os.environ[k] for k in GARDES_WIN if k in os.environ} if os.name == "nt" else {}
    e.update({"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": maison,
              "USERPROFILE": maison, "CLAUDE_PLUGIN_DATA": os.path.join(bac, "data"),
              "CLAUDE_PLUGIN_ROOT": racine, "LANG": "C.UTF-8", "PYTHONUTF8": "1"})
    e.update(plus)
    return e


def _joue(commande, cwd, env, charge):
    try:
        r = subprocess.run(["sh", "-c", commande], cwd=cwd, env=env,
                           input=json.dumps(charge).encode("utf-8"),
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=DELAI_S)
    except subprocess.TimeoutExpired:
        return "délai", ""
    except OSError as e:
        return "lanceur", str(e)
    out = r.stdout.decode("utf-8", "replace")
    err = r.stderr.decode("utf-8", "replace")
    if "erreur interne" in err:
        return "planté", err.strip()[:300]
    if r.returncode == 2:
        return "refus", err
    if r.returncode == 0:
        try:
            d = json.loads(out) if out.strip() else {}
        except ValueError:
            return "illisible", out[:300]
        hs = d.get("hookSpecificOutput") if isinstance(d, dict) else None
        dec = hs.get("permissionDecision") if isinstance(hs, dict) else None
        if dec == "deny":
            return "refus", hs.get("permissionDecisionReason") or ""
        if dec == "ask":
            return "clic", hs.get("permissionDecisionReason") or ""
        if d.get("decision") == "block":
            return "refus", d.get("reason") or ""
        if dec in (None, "allow") and not d.get("decision"):
            return "passe", ""
        return "autre", out[:300]
    return "code %d" % r.returncode, (err or out).strip()[:300]


def essaie(racine):
    """`{crochet: {"verdict": "OK"|"ÉCHEC"|"PAS MESURÉ", "detail": …}}`."""
    try:
        with open(os.path.join(racine, "hooks", "hooks.json"), encoding="utf-8") as h:
            hooks = json.load(h).get("hooks", {})
    except (OSError, ValueError) as e:
        return {"(déclarations)": {"verdict": "ÉCHEC", "detail": "hooks.json illisible : %s" % e}}
    rendu = {}
    for crochet, evenement, outil, decor, piege, legitime, signe in CAS:
        cmd = _commande(hooks, evenement, outil, CROCHET.get(crochet, crochet))
        if cmd is None:
            rendu[crochet] = {"verdict": "ÉCHEC", "detail": "aucun crochet %s ne le déclare pour %s"
                              % (evenement, outil or "la fin de tour")}
            continue
        bac = tempfile.mkdtemp(prefix="harnais-leurre-")
        try:
            cwd, plus = decor(os.path.realpath(bac))
            env = _env(os.path.realpath(bac), racine, plus)
            q1, d1 = _joue(cmd, cwd, env, piege(cwd))
            q2, d2 = _joue(cmd, cwd, env, legitime(cwd))
        finally:
            shutil.rmtree(bac, ignore_errors=True)
        attendu = ATTENDU.get(crochet, "refus")
        if q1 != attendu:
            rendu[crochet] = {"verdict": "ÉCHEC", "detail": "le cas piégé n'est pas %s (%s) %s"
                              % ("refusé" if attendu == "refus" else "soumis au clic", q1, d1)}
        elif signe not in d1:
            rendu[crochet] = {"verdict": "ÉCHEC", "detail": "refusé pour une autre raison : %s"
                              % d1.strip()[:200]}
        elif q2 != "passe":
            rendu[crochet] = {"verdict": "ÉCHEC", "detail": "le cas légitime ne passe pas (%s) %s"
                              % (q2, d2)}
        else:
            rendu[crochet] = {"verdict": "OK", "detail": "%s le piège, laisse passer le légitime"
                              % ("refuse" if attendu == "refus" else "soumet au clic")}
    for crochet, raison in sorted(PAS_MESURE.items()):
        rendu[crochet] = {"verdict": "PAS MESURÉ", "detail": raison}
    return rendu


def version_de(racine):
    try:
        with open(os.path.join(racine, ".claude-plugin", "plugin.json"), encoding="utf-8") as h:
            return json.load(h).get("version") or "inconnue"
    except (OSError, ValueError):
        return "inconnue"


def _dossier():
    import socle
    return os.path.join(socle.socle(), "leurre")


def note(racine, resultats):
    v = version_de(racine)
    d = _dossier()
    os.makedirs(d, exist_ok=True)
    f = os.path.join(d, re.sub(r"[^0-9A-Za-z._-]", "-", v) + ".json")
    with open(f + ".tmp", "w", encoding="utf-8") as h:
        json.dump({"version": v, "paquet": racine, "quand": int(time.time()),
                   "resultats": resultats}, h, ensure_ascii=False, sort_keys=True)
    os.replace(f + ".tmp", f)
    return f


def derniers():
    """Le dernier essai de chaque version, tous dossiers d'état du poste confondus."""
    import socle
    racines = [socle.socle()]
    data = os.path.join(socle.maison(), ".claude", "plugins", "data")
    try:
        racines += [os.path.join(data, n) for n in sorted(os.listdir(data)) if n.startswith("harnais-")]
    except OSError:
        pass
    rendu = {}
    for r in racines:
        d = os.path.join(r, "leurre")
        try:
            noms = os.listdir(d)
        except OSError:
            continue
        for n in noms:
            try:
                with open(os.path.join(d, n), encoding="utf-8") as h:
                    v = json.load(h)
            except (OSError, ValueError):
                continue
            if isinstance(v, dict) and v.get("quand", 0) > rendu.get(v.get("version"), {}).get("quand", 0):
                rendu[v.get("version")] = v
    return rendu


def main(args):
    if "-h" in args or "--help" in args:
        sys.stdout.write(
            "harnais leurre [--paquet RACINE] [--json]\n\n"
            "Joue chaque garde du paquet (celui-ci, ou RACINE : une version installée) sur un\n"
            "cas piégé, qui doit être refusé, et sur un cas légitime, qui doit passer — par la\n"
            "commande que ses crochets déclarent. Écrit le résultat daté, par version.\n")
        return 0
    racine = None
    if "--paquet" in args:
        i = args.index("--paquet")
        racine = args[i + 1] if i + 1 < len(args) else None
        if not racine:
            sys.stderr.write("harnais leurre : --paquet attend un dossier\n")
            return 2
    racine = os.path.realpath(racine or os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    if not os.path.isdir(racine):
        sys.stderr.write("harnais leurre : paquet introuvable : %s\n" % racine)
        return 2
    res = essaie(racine)
    try:
        note(racine, res)
    except OSError as e:
        sys.stderr.write("harnais leurre : résultat non écrit (%s)\n" % e)
    if "--json" in args:
        sys.stdout.write(json.dumps({"version": version_de(racine), "paquet": racine,
                                     "resultats": res}, ensure_ascii=True) + "\n")
    else:
        sys.stdout.write("Essai sur leurre · paquet %s · %s\n\n" % (version_de(racine), racine))
        for c, r in sorted(res.items()):
            sys.stdout.write("  %-11s %-15s %s\n" % (r["verdict"], c, r["detail"].strip().splitlines()[0]
                                                      if r["detail"].strip() else ""))
    return 1 if any(r["verdict"] == "ÉCHEC" for r in res.values()) else 0
