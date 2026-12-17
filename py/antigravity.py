# -*- coding: utf-8 -*-
"""LE TRADUCTEUR ANTIGRAVITY — les gardes du paquet sous un autre hôte.

Décision du 07/12/2026 : faire tourner le harnais sous Antigravity (agents
Gemini) comme sous Claude Code. Mesuré le même jour dans de vraies sessions
(commande `agy` 1.5.18) :

  · Antigravity sait charger le paquet (`agy plugin install`) et a les mêmes
    moments : début de session, avant un outil, après un outil, fin de tour,
    plus `PreInvocation` (avant chaque appel du modèle) ;
  · mais il ne parle pas comme Claude Code. L'ENTRÉE d'un crochet est
    `{"hookEventName", "toolCall": {"name", "args"}, "cwd", "workspacePaths"…}`
    — nos gardes n'y reconnaissent rien et laissent tout passer. La SORTIE au
    format Claude (`hookSpecificOutput`) n'est pas lue : l'outil échoue sur une
    erreur de lecture.

Ce module traduit dans les deux sens, À LA FRONTIÈRE DU PROCESSUS : il rejoue
la garde dans un second Python avec une charge au format Claude, lit ce qu'elle
a écrit et son code de sortie, et rend la réponse au format Antigravity. Un
second processus, et non un appel dans le même : plusieurs gardes sortent par
`sys.exit`, et la garde des commandes par un minuteur qui termine le processus
— une capture « en mémoire » perdrait leur refus, et un refus perdu est une
commande qui passe.

CE QUI SE TRADUIT (sortie Claude → sortie Antigravity) :
  avant un outil   refus / demande / accord → `{"decision": deny|force_ask|allow, "reason"}`
                   code 2 → refus, le motif est ce que la garde a écrit en erreur
                   RIEN À DIRE → RIEN D'ÉCRIT. Jamais `{}` : mesuré, `{}` est
                   lu comme un refus sans motif.
  après un outil   `{}` (Antigravity n'attend rien d'autre) ; la note de la
                   garde part sur la sortie d'erreur
  début de session, premier appel du modèle d'un tour
                   le texte de la garde → une consigne injectée (`injectSteps`)
  fin de tour      un renvoi (`decision: block`, ou code 2) → `{"decision": "continue"}`

`PreInvocation` part à CHAQUE appel du modèle : seul le premier d'un tour
(`invocationNum` 0) est le « message de l'humain » de Claude Code ; les autres
ne jouent aucune garde.
"""
import json
import os
import subprocess
import sys

# L'outil d'Antigravity → l'outil que nos gardes connaissent.
OUTILS = {
    "run_command": "Bash",
    "read_file": "Read", "view_file": "Read",
    "grep_search": "Grep",
    "write_file": "Write", "write_to_file": "Write",
    "replace_file_content": "Edit", "edit_file": "Edit", "multi_replace_file_content": "MultiEdit",
    "notebook_edit": "NotebookEdit",
    "invoke_subagent": "Agent",
    "run_workflow": "Workflow",
    "ask_question": "AskUserQuestion",
    "schedule": "ScheduleWakeup",
    "search_marketplace": "SearchPlugins",
    "search_web": "WebSearch",
}
MOMENTS = {"PreInvocation": "UserPromptSubmit"}
# Les noms d'arguments se lisent largement. Vus en session réelle (07 et
# 08/12/2026) : `CommandLine`, `write_file {Path, Content}`, `read_file {Path}`,
# `edit_file {Path, Target, Replacement}` ; les autres sont ceux de la documentation.
_CHEMIN = ("Path", "AbsolutePath", "TargetFile", "FilePath", "File")
_CONTENU = ("Content", "CodeContent", "NewContent")
_ANCIEN = ("OldString", "TargetContent", "Target", "Old")
_NOUVEAU = ("NewString", "ReplacementContent", "Replacement", "New")
_MOTIF = ("Query", "Pattern")
_OU = ("SearchPath", "SearchDirectory", "Path")
_CONSIGNE = ("Prompt", "Task", "Instructions", "Message")
DELAI = 14          # quand le manifeste ne dit rien du crochet
MARGE = 6           # ce qu'il faut garder pour démarrer, traduire et écrire la réponse

# Décision du 07/12/2026. Mesuré en session réelle (agy 1.5.18) : un crochet qui
# plante, dépasse son délai ou ne part pas LAISSE PASSER le geste. Les gardes de
# l'irréversible — Production, envois vers la branche principale, consignes —
# écrivent donc un refus quand elles ne peuvent pas juger. Les autres laissent
# passer : une panne ne doit pas arrêter tout un agent pour une lecture.
FERMEES = ("garde-commande", "consignes", "contournement", "production", "envoi")


def panne(sous, detail):
    """Le refus d'une garde qui n'a pas pu juger, dit pour que l'agent le rapporte."""
    lignes = [l.strip() for l in (detail or "").splitlines() if l.strip()]
    return ("harnais : la garde « %s » est en panne et n'a pas pu juger ce geste. Elle protège "
            "de l'irréversible : le geste est refusé par précaution. Ne le tente pas par un autre "
            "chemin ; dis-le à l'humain, avec ce détail : %s"
            % (sous, (lignes[-1] if lignes else "aucun")[:300]))


def delai(sous, moment):
    """Le temps laissé à la garde : MOINS que celui que l'hôte laisse au crochet
    (manifeste natif). Passé le sien, Antigravity coupe et laisse passer — une
    garde qui répond après n'a rien refusé."""
    racine = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    try:
        with open(os.path.join(racine, "hooks.json"), encoding="utf-8") as f:
            groupes = (json.load(f).get(NOM) or {}).get(moment) or []
        for g in groupes:
            for h in g.get("hooks") or [g]:
                if str(h.get("command") or "").split()[-1:] == [sous]:
                    return max(3, int(h.get("timeout") or 30) - MARGE)
    except (OSError, ValueError, AttributeError, TypeError):
        pass
    return DELAI


def est_de_lui(texte):
    """La charge vient-elle d'Antigravity ? Claude Code écrit `hook_event_name` ; les
    deux clés se lisent au premier niveau (un fichier qui en parle ne trompe pas)."""
    if '"hookEventName"' not in texte:
        return False
    try:
        d = json.loads(texte)
    except (ValueError, RecursionError):
        return False
    return (isinstance(d, dict) and isinstance(d.get("hookEventName"), str)
            and "hook_event_name" not in d and "conversationId" in d)


def _premier(args, noms):
    for n in noms:
        v = args.get(n)
        if isinstance(v, str) and v:
            return v
    return None


def projet(d):
    """Le dossier de l'agent : son premier dossier de travail, sinon là où il est."""
    w = d.get("workspacePaths")
    if isinstance(w, list) and w and isinstance(w[0], str) and w[0]:
        return w[0]
    c = d.get("cwd")
    return c if isinstance(c, str) and c else os.getcwd()


def _morceaux_edition(args):
    """Liste normalisée `[{old_string, new_string}]` depuis `Edits` ou `ReplacementChunks`."""
    bruts = args.get("Edits") if isinstance(args.get("Edits"), list) else args.get("ReplacementChunks")
    if not isinstance(bruts, list) or not bruts:
        return None
    return [{
        "old_string": _premier(c, _ANCIEN) or "",
        "new_string": _premier(c, _NOUVEAU) or _premier(c, _CONTENU) or "",
    } for c in bruts if isinstance(c, dict)]


def _glob_grep(args):
    """Un motif unique depuis `Includes` (Antigravity), en priorisant un fichier de secrets."""
    inc = args.get("Includes")
    if not isinstance(inc, list):
        return None
    valides = [x for x in inc if isinstance(x, str) and x.strip()]
    if not valides:
        return None
    import coffre
    for x in valides:
        if coffre.fichier_secret(x) or ".env" in x.lower() or "mcp.json" in x.lower():
            return x
    return valides[0]


def entree(d):
    """La charge d'Antigravity, dans la forme que Claude Code donne à un crochet."""
    moment = d.get("hookEventName") or ""
    out = {
        "hook_event_name": MOMENTS.get(moment, moment),
        "session_id": d.get("conversationId") or "",
        "cwd": d.get("cwd") or projet(d),
        "hote": "antigravity",
    }
    if isinstance(d.get("transcriptPath"), str) and d["transcriptPath"]:
        out["transcript_path"] = d["transcriptPath"]
    tc = d.get("toolCall")
    if isinstance(tc, dict):
        nom = tc.get("name") or ""
        args = tc.get("args") if isinstance(tc.get("args"), dict) else {}
        outil = OUTILS.get(nom, nom)
        ti = dict(args)
        if outil == "Bash":
            ti["command"] = args.get("CommandLine") if isinstance(args.get("CommandLine"), str) else ""
            if isinstance(args.get("Cwd"), str) and args["Cwd"]:
                out["cwd"] = args["Cwd"]
        elif outil in ("Read", "Write", "Edit", "MultiEdit", "NotebookEdit"):
            ti["file_path"] = _premier(args, _CHEMIN) or ""
            if outil == "Write":
                ti["content"] = _premier(args, _CONTENU) or ""
            elif outil in ("Edit", "MultiEdit"):
                morceaux = _morceaux_edition(args)
                if morceaux is not None:
                    outil = "MultiEdit"
                    ti["edits"] = morceaux
                elif outil == "Edit":
                    ti["old_string"] = _premier(args, _ANCIEN) or ""
                    ti["new_string"] = _premier(args, _NOUVEAU) or _premier(args, _CONTENU) or ""
                else:
                    ti["edits"] = []
        elif outil == "Grep":
            ti["pattern"] = _premier(args, _MOTIF) or ""
            ti["path"] = _premier(args, _OU) or ""
            if "output_mode" not in ti:
                ti["output_mode"] = "files_with_matches" if args.get("FilesOnly") else "content"
            if "glob" not in ti:
                g = _glob_grep(args)
                if g is not None:
                    ti["glob"] = g
        elif outil == "Agent":
            ti["prompt"] = _premier(args, _CONSIGNE) or ""
        elif outil == "Workflow":
            if isinstance(args.get("Description"), str):
                ti["description"] = args["Description"]
            if isinstance(args.get("Script"), str):
                ti["script"] = args["Script"]
            if isinstance(args.get("ScriptPath"), str):
                ti["scriptPath"] = args["ScriptPath"]
            if args.get("Args") is not None:
                ti["args"] = args["Args"]
            if isinstance(args.get("Cwd"), str) and args["Cwd"]:
                out["cwd"] = args["Cwd"]
        out["tool_name"] = outil
        out["outil_hote"] = nom
        out["tool_input"] = ti
        out["tool_use_id"] = tc.get("id") or ""
        if moment == "PostToolUse":
            out["tool_response"] = {"error": d.get("error") or ""}
    if moment == "PreInvocation":
        out["prompt"] = d.get("lastUserInput") or ""
    if moment == "SessionStart":
        out["source"] = "startup"
    if moment == "Stop":
        # `continuationActive` reste faux au second arrêt (mesuré) : le compteur fait foi.
        n = d.get("executionNum")
        out["stop_hook_active"] = bool(d.get("continuationActive")) or (isinstance(n, int) and n > 0)
        dernier = dernier_message(d.get("transcriptPath"))
        if dernier:
            out["last_assistant_message"] = dernier
    return out


def dernier_message(chemin):
    """Le dernier texte du modèle, lu dans le journal d'Antigravity. Illisible → vide."""
    if not isinstance(chemin, str) or not chemin:
        return ""
    try:
        with open(chemin, "rb") as f:
            taille = os.fstat(f.fileno()).st_size
            f.seek(max(0, taille - 2000000))
            brut = f.read().decode("utf-8", "replace")
    except (OSError, ValueError):
        return ""
    for l in reversed(brut.splitlines()):
        try:
            e = json.loads(l)
        except (ValueError, RecursionError):
            continue
        if isinstance(e, dict) and e.get("source") == "MODEL" and e.get("type") == "PLANNER_RESPONSE":
            c = e.get("content")
            if isinstance(c, str) and c.strip():
                return c
            if e.get("tool_calls"):
                continue
    return ""


def _lit(sorti):
    """(verdict, motif, contexte) d'après ce qu'une garde a écrit pour Claude Code."""
    sorti = (sorti or "").strip()
    if not sorti:
        return None, "", ""
    try:
        j = json.loads(sorti)
    except (ValueError, RecursionError):
        return None, "", sorti          # du texte nu : un contexte, comme sous Claude Code
    if not isinstance(j, dict):
        return None, "", sorti
    hso = j.get("hookSpecificOutput") if isinstance(j.get("hookSpecificOutput"), dict) else {}
    verdict = hso.get("permissionDecision")
    motif = hso.get("permissionDecisionReason") or j.get("reason") or ""
    if j.get("decision") == "block":
        verdict = "block"
    contexte = hso.get("additionalContext") or j.get("systemMessage") or ""
    return verdict, motif if isinstance(motif, str) else "", contexte if isinstance(contexte, str) else ""


def _consigne(texte):
    return {"injectSteps": [{"systemMessage": {"systemMessage": texte}}]}


def sortie(moment, sorti, erreur, code, sous=None):
    """Ce qu'Antigravity doit lire, en texte. "" = ne rien écrire (rien à dire)."""
    if moment == "PreToolUse" and sous in FERMEES and code not in (0, 2):
        return json.dumps({"decision": "deny", "reason": panne(sous, erreur)}, ensure_ascii=True)
    verdict, motif, contexte = _lit(sorti)
    refus = verdict in ("deny", "block") or code == 2
    if refus and not motif:
        motif = (erreur or "").strip() or contexte or "refusé par le harnais"
    if moment == "PreToolUse":
        if refus:
            return json.dumps({"decision": "deny", "reason": motif}, ensure_ascii=True)
        if verdict == "ask":
            # Mesuré (agy 1.5.18) : `ask` respecte les accords déjà donnés et le mode
            # de la session — une écriture en mode « accept-edits » part sans un mot.
            # Une garde qui demande veut le clic : `force_ask` le pose toujours.
            return json.dumps({"decision": "force_ask", "reason": motif}, ensure_ascii=True)
        if verdict == "allow":
            return json.dumps({"decision": "allow", "reason": motif}, ensure_ascii=True)
        return ""
    if moment == "PostToolUse":
        return "{}"
    if moment in ("SessionStart", "PreInvocation"):
        if refus and moment == "PreInvocation":
            return json.dumps({"injectSteps": [{"errorMessage": {"userMessage": motif}}],
                               "terminationBehavior": "terminate"}, ensure_ascii=True)
        texte = contexte or (motif if refus else "")
        return json.dumps(_consigne(texte), ensure_ascii=True) if texte else ""
    if moment == "Stop":
        if refus:
            return json.dumps({"decision": "continue", "reason": motif}, ensure_ascii=True)
        return ""
    return ""


CONSIGNES_MAX = 30000
_ENV_PREFIXES = ("HARNAIS_", "ATTENTE_", "CLAUDE_MEMOIRE_")
_ENV_RESERVEES = {"HARNAIS_HOTE", "HARNAIS_TRADUIT", "HARNAIS_PYTHON"}


def env_reglages(dossier, maison=None):
    """Variables `env` du harnais lues dans les réglages Claude (machine, projet, local).
    Antigravity ne lit pas `.claude/settings.json` : sans cela, `ATTENTE_DESTINATAIRES`,
    `HARNAIS_PROFIL`, `HARNAIS_PROJETS`, `HARNAIS_TACHES`… restent muets. Seuls les
    préfixes du harnais passent, jamais un secret ni une variable système."""
    if maison is None:
        maison = os.environ.get("HOME") or os.environ.get("USERPROFILE") or ""
    sources = []
    if maison:
        sources.append(os.path.join(maison, ".claude", "settings.json"))
    if dossier:
        sources.append(os.path.join(dossier, ".claude", "settings.json"))
        sources.append(os.path.join(dossier, ".claude", "settings.local.json"))
    out = {}
    for s in sources:
        try:
            with open(s, encoding="utf-8-sig") as f:
                j = json.load(f)
        except (OSError, ValueError, RecursionError):
            continue
        bloc = j.get("env") if isinstance(j, dict) else None
        if not isinstance(bloc, dict):
            continue
        for k, v in bloc.items():
            if (isinstance(k, str) and isinstance(v, str)
                    and k.startswith(_ENV_PREFIXES) and k not in _ENV_RESERVEES):
                out[k] = v
    return out


def _regles_dossier(racine_rules):
    """Tous les `.md` d'un dossier `.claude/rules/`, triés de façon stable."""
    if not os.path.isdir(racine_rules):
        return []
    out = []
    for base, dirs, noms in os.walk(racine_rules):
        dirs.sort()
        for n in sorted(noms):
            if n.lower().endswith(".md"):
                out.append(os.path.join(base, n))
    return out


def _dans_bornes(cible, bornes):
    try:
        r = os.path.normcase(os.path.realpath(cible))
    except (OSError, ValueError):
        return False
    for b in bornes:
        if not b:
            continue
        try:
            rb = os.path.normcase(os.path.realpath(b))
        except (OSError, ValueError):
            continue
        if r == rb or r.startswith(rb.rstrip(os.sep) + os.sep):
            return True
    return False


def _imports_de(texte, source, maison, bornes):
    """Directives `@chemin` d'un fichier de consignes (hors blocs de code et secrets)."""
    import re
    import coffre
    base = os.path.dirname(os.path.abspath(source))
    out, dans_code = [], False
    for l in texte.splitlines():
        if l.lstrip().startswith("```"):
            dans_code = not dans_code
            continue
        if dans_code:
            continue
        m = re.match(r"^\s*@([^\s`\"'<>]+)\s*$", l)
        if not m:
            continue
        brut = m.group(1).rstrip(".,;:)")
        if not brut or "@" in brut:
            continue
        if brut.startswith("~/") and maison:
            cible = os.path.join(maison, brut[2:])
        elif os.path.isabs(brut):
            cible = brut
        else:
            cible = os.path.join(base, brut)
        if not os.path.isfile(cible):
            continue
        if coffre.fichier_secret(cible) or not _dans_bornes(cible, bornes):
            continue
        out.append(cible)
    return out


def consignes(dossier, maison=None):
    """Les consignes que Claude Code charge d'office et qu'Antigravity ne lit pas :
    `~/.claude/CLAUDE.md` et `~/.claude/rules/`, les `CLAUDE.md` / `.claude/CLAUDE.md`
    / `CLAUDE.local.md` des dossiers parents jusqu'au projet, `.claude/rules/` du
    projet, et les `@imports` de fichiers existants. Injectés au début de session."""
    if maison is None:
        maison = os.environ.get("HOME") or os.environ.get("USERPROFILE") or ""
    fichiers = []
    if maison:
        fichiers.append(os.path.join(maison, ".claude", "CLAUDE.md"))
        fichiers.extend(_regles_dossier(os.path.join(maison, ".claude", "rules")))
    chaine, d = [], os.path.abspath(dossier)
    for _ in range(8):
        chaine.append(d)
        parent = os.path.dirname(d)
        if parent == d or (maison and os.path.normcase(d) == os.path.normcase(os.path.abspath(maison))):
            break
        d = parent
    for etage in reversed(chaine):
        fichiers.append(os.path.join(etage, "CLAUDE.md"))
        fichiers.append(os.path.join(etage, ".claude", "CLAUDE.md"))
        fichiers.append(os.path.join(etage, "CLAUDE.local.md"))
    fichiers.extend(_regles_dossier(os.path.join(os.path.abspath(dossier), ".claude", "rules")))

    bornes = [b for b in (dossier, maison) if b]
    blocs, vus, total = [], set(), 0

    def charge(f, prof=0):
        nonlocal total
        if total >= CONSIGNES_MAX or prof > 3:
            return
        try:
            cle = os.path.normcase(os.path.realpath(f))
        except (OSError, ValueError):
            cle = os.path.normcase(os.path.abspath(f))
        if cle in vus:
            return
        try:
            with open(f, encoding="utf-8") as h:
                t = h.read().strip()
        except (OSError, ValueError):
            return
        vus.add(cle)
        if not t:
            return
        morceau = t[:CONSIGNES_MAX - total]
        total += len(morceau)
        blocs.append("── %s ──\n%s" % (f, morceau))
        for imp in _imports_de(t, f, maison, bornes):
            charge(imp, prof + 1)

    for f in fichiers:
        charge(f, 0)

    import droits
    refus = droits.annonce(dossier, maison)
    if not blocs:
        return refus
    return ("CONSIGNES DE L'ATELIER — ces fichiers CLAUDE.md valent pour toi comme pour un agent "
            "Claude ; suis-les comme tes propres règles.\n\n" + "\n\n".join(blocs)
            + ("\n\n" + refus if refus else ""))


def joue(sous, texte):
    """Rejoue la garde `sous` au format Claude et écrit la réponse d'Antigravity.
    Rend le code de sortie du crochet (0 : Antigravity lit la sortie)."""
    try:
        d = json.loads(texte)
    except (ValueError, RecursionError):
        return 0
    if not isinstance(d, dict):
        return 0
    moment = d.get("hookEventName") or ""
    if moment == "PreInvocation" and d.get("invocationNum") != 0:
        return 0
    try:
        return _joue(sous, d, moment)
    except Exception as e:      # noqa — le traducteur lui-même en panne
        if moment == "PreToolUse" and sous in FERMEES:
            sys.stdout.write(json.dumps({"decision": "deny", "reason": panne(
                sous, "%s: %s" % (type(e).__name__, e))}, ensure_ascii=True) + "\n")
            return 0
        raise


def _joue(sous, d, moment):
    limite = delai(sous, moment)
    env = dict(os.environ)
    for k, v in env_reglages(projet(d)).items():
        env.setdefault(k, v)
    env["CLAUDE_PROJECT_DIR"] = projet(d)
    env["HARNAIS_HOTE"] = "antigravity"
    env["HARNAIS_TRADUIT"] = "1"
    racine = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    env["CLAUDE_PLUGIN_ROOT"] = env.get("PLUGIN_ROOT") or racine
    if env.get("PLUGIN_DATA"):
        env["CLAUDE_PLUGIN_DATA"] = env["PLUGIN_DATA"]
    env["PYTHONIOENCODING"] = "utf-8"
    cmd = [sys.executable, "-S", "-E", os.path.join(racine, "py", "main.py"), sous]
    try:
        r = subprocess.run(cmd, input=json.dumps(entree(d), ensure_ascii=False).encode("utf-8"),
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env, timeout=limite,
                           cwd=projet(d) if os.path.isdir(projet(d)) else None)
        sorti = r.stdout.decode("utf-8", "replace")
        erreur = r.stderr.decode("utf-8", "replace")
        code = r.returncode
    except subprocess.TimeoutExpired:
        sorti, erreur, code = "", "harnais : la garde « %s » n'a pas fini de juger en %d s." % (sous, limite), 1
    except OSError as e:
        sorti, erreur, code = "", "harnais : la garde « %s » n'a pas pu partir (%s)." % (sous, e), 1
    if moment == "SessionStart" and sous == "briefing":
        plus = consignes(projet(d))
        if plus:
            _, _, ctx = _lit(sorti)
            sorti = (ctx + "\n\n" if ctx else "") + plus
    rendu = sortie(moment, sorti, erreur, code, sous)
    if erreur.strip() and not (moment in ("PreToolUse", "Stop") and code == 2):
        sys.stderr.write(erreur if erreur.endswith("\n") else erreur + "\n")
    _, _, contexte = _lit(sorti)
    if moment == "PostToolUse" and contexte:
        sys.stderr.write("harnais : %s\n" % contexte)
    if rendu:
        sys.stdout.write(rendu + "\n")
    return 0


# ── le manifeste natif ──────────────────────────────────────────────────
# Antigravity sait convertir un paquet Claude Code à l'installation, mais sa
# conversion écrit des commandes `sh` que l'invite de Windows ne lit pas et
# saute le moment « message de l'humain ». Le paquet livre donc SON manifeste
# (`.antigravity-plugin/plugin.json` et `hooks.json` à la racine), tiré de
# `hooks/hooks.json` par `crochets()` : une seule liste à tenir, un essai
# vérifie que les deux fichiers disent la même chose.

VERS_LUI = {
    "Bash": ("run_command",),
    "Read": ("view_file", "read_file"),
    "Grep": ("grep_search",),
    "Edit": ("replace_file_content", "edit_file", "multi_replace_file_content"),
    "MultiEdit": ("multi_replace_file_content",),
    "Write": ("write_to_file", "write_file"),
    "NotebookEdit": ("notebook_edit",),
    "Agent": ("invoke_subagent",),
    "Task": ("invoke_subagent",),
    "Workflow": ("run_workflow",),
    "AskUserQuestion": ("ask_question",),
}
MOMENTS_VERS_LUI = {"SessionStart": "SessionStart", "UserPromptSubmit": "PreInvocation",
                    "PreToolUse": "PreToolUse", "PostToolUse": "PostToolUse", "Stop": "Stop"}
NOM = "harnais"
# Ce que seul cet hôte demande. Les droits refusés d'un projet : Claude Code les
# applique lui-même, Antigravity ne les lit pas — la garde part avant tout outil.
PROPRES = {"PreToolUse": [{"matcher": "*", "hooks": [
    {"type": "command", "command": "sh ./bin/harnais droits", "timeout": 30}]}]}


def _sous(commande):
    import re
    m = re.search(r'exec sh "\$b" ([\w-]+)', commande or "")
    return m.group(1) if m else None


def crochets(claude):
    """Le `hooks.json` d'Antigravity, d'après celui de Claude Code (`{"hooks": …}`).
    Un moment ou un outil sans équivalent ne produit rien."""
    out = {}
    for moment, groupes in (claude.get("hooks") or {}).items():
        lui = MOMENTS_VERS_LUI.get(moment)
        if lui is None:
            continue
        for g in groupes:
            outils = []
            for o in (g.get("matcher") or "").split("|"):
                for t in VERS_LUI.get(o.strip(), ()):
                    if t not in outils:
                        outils.append(t)
            if lui in ("PreToolUse", "PostToolUse") and not outils:
                continue
            mains = []
            for h in g.get("hooks") or []:
                sous = _sous(h.get("command"))
                if sous:
                    # Deux Python par crochet (le traducteur, puis la garde) : dix secondes de plus.
                    mains.append({"type": "command", "command": "sh ./bin/harnais %s" % sous,
                                  "timeout": int(h.get("timeout") or 30) + 10})
            if not mains:
                continue
            if lui in ("PreToolUse", "PostToolUse"):
                out.setdefault(lui, []).append({"matcher": "|".join(outils), "hooks": mains})
            else:
                out.setdefault(lui, []).extend(mains)
    for lui, groupes in PROPRES.items():
        out.setdefault(lui, []).extend(json.loads(json.dumps(groupes)))
    return {NOM: out}


def _racine():
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def manifeste():
    """(plugin.json, hooks.json) d'Antigravity, en texte, tels que le paquet doit les livrer."""
    r = _racine()
    with open(os.path.join(r, ".claude-plugin", "plugin.json"), encoding="utf-8") as f:
        p = json.load(f)
    with open(os.path.join(r, "hooks", "hooks.json"), encoding="utf-8") as f:
        h = json.load(f)
    auteur = p.get("author")
    plugin = {"name": p.get("name") or NOM, "version": p.get("version") or "",
              "description": p.get("description") or ""}
    if auteur:
        plugin["author"] = auteur
    ecrit = lambda x: json.dumps(x, ensure_ascii=False, indent=2) + "\n"
    return ecrit(plugin), ecrit(crochets(h))


def ecrit(args):
    """`harnais antigravity-manifeste [--go]` : montre, ou écrit, le manifeste natif."""
    plugin, hooks = manifeste()
    cibles = ((os.path.join(_racine(), ".antigravity-plugin", "plugin.json"), plugin),
              (os.path.join(_racine(), "hooks.json"), hooks))
    go = "--go" in args
    for chemin, texte in cibles:
        try:
            with open(chemin, encoding="utf-8", newline="") as f:
                pareil = f.read() == texte
        except OSError:
            pareil = False
        if go and not pareil:
            os.makedirs(os.path.dirname(chemin), exist_ok=True)
            with open(chemin, "w", encoding="utf-8", newline="\n") as f:
                f.write(texte)
        sys.stdout.write("%s %s\n" % ("à jour  " if pareil else ("écrit   " if go else "À ÉCRIRE"), chemin))
    return 0
