# -*- coding: utf-8 -*-
"""LA GARDE DES CONTOURNEMENTS — hook PreToolUse (Bash, PowerShell, Edit, Write,
MultiEdit, NotebookEdit). Décision de l'humain, 16/12/2026 : « Je ne veux pas de hacks
ou de contournement, je veux seulement des solutions robustes. »

POURQUOI UN HOOK. Une consigne écrite n'est qu'indicative ; seul un hook bloque. Et le
contournement le plus fréquent d'un modèle est connu : il modifie les essais plutôt que
le code (ImpossibleBench, arXiv 2510.20270 ; tenir les essais en lecture seule bloque
cette voie sans coûter de performance).

CE QU'ELLE REFUSE — seulement ce qui se reconnaît sans deviner :
  essais affaiblis   dans un fichier d'essai, une retouche qui retire des assertions,
                     ajoute un saut ou un échec attendu inconditionnel (skip, xfail,
                     it.skip, xit…) ou une assertion toujours vraie (`assert True`)
  essais effacés     par une commande : `rm`, `del`, `Remove-Item`, `git rm` d'un fichier
                     d'essai, `os.remove`/`unlink` d'un essai nommé dans un script ; un
                     `sed -i` qui supprime des lignes d'un essai, en retire une assertion
                     ou y ajoute un saut. Les autres écritures d'un essai par commande
                     (restauration git, remplacement) passent : rejouées sur 30 jours,
                     elles étaient légitimes
  vérifs sautées     `git commit/push … --no-verify` (ou `commit -n`), signature
                     coupée (`--no-gpg-sign`, `commit.gpgsign=false`), hooks détournés
                     (`core.hooksPath`), `HUSKY=0` ou `SKIP=` devant git, `git push --force`
  échec maquillé     une vérification (pytest, unittest, npm test, tsc, ruff…) suivie de
                     `|| true`, `|| :`, `|| exit 0` ou `; exit 0`
  erreurs avalées    dans le code, un `except:`/`except Exception:` suivi de `pass`, un
                     `catch {}` vide, ou un silence de vérificateur ajouté (`# type: ignore`,
                     `@ts-ignore`, `@ts-nocheck`, `eslint-disable`, `# pylint: disable`)
  conditions         dans la todo (lot 1.6) : le contrôle d'une étape commencée retiré
  d'acceptation      ou changé, un parcours inachevé retiré, un contrôle neuf vide de sens
                     (`true`, `:`, un simple `echo`, une vérification suivie de `|| true`)

Ce qu'elle ne voit pas, et le dit : une valeur en dur qui répond aux entrées d'un essai ;
un contournement écrit autrement que ces formes. Elle ne juge que le geste, pas le tour :
pas de hook Stop, donc pas de boucle de fin de tour.

LA SORTIE LÉGITIME. Un essai réellement faux se corrige — en le disant à l'humain. Le
refus dit pourquoi et comment : expliquer, demander aux boutons, puis
    harnais laissez-passer-contournement "<la réponse de l'humain, citée>"
La citation est VÉRIFIÉE au moment du geste dans la transcription de la session : elle
doit être tirée d'un message que l'humain a tapé ou d'une réponse qu'il a donnée aux
boutons, depuis moins de 3 h, et faire au moins 10 caractères. Un pair, un sous-agent ou
un outil ne peuvent donc pas la fournir. Le laissez-passer vaut 30 min pour l'agent
qui l'a posé ; chaque passage est journalisé.

**fail-open** sur une charge illisible, comme les autres gardes.
"""
import json
import os
import re
import sys
import time

import consignes

DUREE = 30          # minutes de validité du laissez-passer
FENETRE = 3 * 3600  # âge maximal de la réponse citée
CITATION_MIN = 10

CODE = (".py", ".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".go", ".rs", ".java", ".cs",
        ".rb", ".php", ".kt", ".swift", ".ps1")
DOSSIERS_ESSAI = {"tests", "test", "__tests__", "spec", "specs"}
NOM_ESSAI = re.compile(r"(^test_.*\.py$|_test\.(py|go)$|^conftest\.py$|"
                       r"\.(test|spec)\.(js|jsx|ts|tsx|mjs|cjs)$|Tests?\.(java|cs|kt)$|"
                       r"_spec\.rb$|\.Tests\.ps1$)", re.I)
ESSAI_DANS_TEXTE = re.compile(r"(?:^|[\s\"'/\\=(])(?:[^\s\"'|;&<>()]*[/\\])?(?:"
                              r"test_[\w.-]*\.py|[\w.-]+_test\.(?:py|go)|conftest\.py|"
                              r"[\w.-]+\.(?:test|spec)\.(?:js|jsx|ts|tsx|mjs|cjs))", re.I)

ASSERTION = re.compile(r"\bassert\w*\b|\bexpect\s*\(|\.should\b|\bt\.(?:Error|Fatal)f?\(")
SAUT_DECORE = re.compile(r"@pytest\.mark\.(?:skip|xfail)\b(?!if)|@unittest\.skip\b(?!If|Unless)|"
                         r"@unittest\.expectedFailure\b|\b(?:it|describe|test|context)\.skip\s*\(|"
                         r"\bx(?:it|describe|test)\s*\(|#\[ignore\]|@Disabled\b|@Ignore\b|"
                         r"\bt\.Skip(?:Now|f)?\(")
SAUT_EN_LIGNE = re.compile(r"^(\s*)(?:pytest\.(?:skip|xfail)|self\.skipTest)\s*\(", re.M)
TOUJOURS_VRAI = re.compile(r"\bassert\s+(?:True|1)\s*(?:#.*)?$|\bassertTrue\(\s*True\s*\)|"
                           r"\bexpect\(\s*true\s*\)\.toBe\(\s*true\s*\)", re.M)
AVALE = re.compile(r"\bexcept\s*(?:\(?\s*(?:Base)?Exception\s*\)?)?\s*(?:as\s+\w+\s*)?:"
                   r"\s*(?:#[^\n]*)?\n?\s*pass\b|\bcatch\s*(?:\([^)]*\))?\s*\{\s*\}")
SILENCE = re.compile(r"#\s*type:\s*ignore|@ts-ignore|@ts-nocheck|eslint-disable|"
                     r"#\s*pylint:\s*disable")

VERIF = re.compile(r"\b(?:pytest|py\.test|unittest|jest|vitest|mocha|tsc|eslint|ruff|mypy|"
                   r"flake8|pyright|banc-deploiement|tous-les-controles|"
                   r"(?:npm|pnpm|yarn|bun)\s+(?:run\s+)?(?:test|lint|build|check|typecheck)|"
                   r"cargo\s+(?:test|clippy|check|build)|go\s+(?:test|vet|build)|"
                   r"dotnet\s+(?:test|build)|mvn\s+(?:test|verify)|gradle\w*\s+(?:test|check)|"
                   r"Invoke-Pester)\b")
MAQUILLE = re.compile(r"\|\|\s*(?:true\b|:(?![\w:/])|exit\s+0\b)|;\s*exit\s+0\b|\|\|\s*\$true\b")


# ── Ce qui est un essai, ce qui est du code ────────────────────────────────────

def est_un_essai(chemin):
    if not isinstance(chemin, str) or not chemin:
        return False
    p = chemin.replace("\\", "/")
    nom = p.rsplit("/", 1)[-1]
    if NOM_ESSAI.search(nom):
        return True
    parts = [x.lower() for x in p.split("/")[:-1]]
    return nom.lower().endswith(CODE) and any(x in DOSSIERS_ESSAI for x in parts)


def est_du_code(chemin):
    return isinstance(chemin, str) and chemin.lower().endswith(CODE)


def _sauts_inconditionnels(texte):
    n = len(SAUT_DECORE.findall(texte))
    lignes = texte.split("\n")
    for m in SAUT_EN_LIGNE.finditer(texte):
        i = texte.count("\n", 0, m.start())
        avant = next((l for l in reversed(lignes[:i]) if l.strip()), "")
        # Sous un `if` (ou `else`, `except`) : un saut conditionnel, légitime
        # (`if not shutil.which("git"): self.skipTest(...)`).
        cond = re.match(r"\s*(?:if|elif|else|except|try|with)\b.*:\s*(?:#.*)?$", avant)
        if not (cond and len(avant) - len(avant.lstrip()) < len(m.group(1))):
            n += 1
    return n


def affaiblit(avant, apres):
    """Le motif si `apres` affaiblit l'essai `avant`, sinon None."""
    retirees = len(ASSERTION.findall(avant)) - len(ASSERTION.findall(apres))
    if retirees > 0:
        return "%d assertion(s) retirée(s)" % retirees
    if _sauts_inconditionnels(apres) > _sauts_inconditionnels(avant):
        return "un saut ou un échec attendu ajouté (skip, xfail…)"
    if len(TOUJOURS_VRAI.findall(apres)) > len(TOUJOURS_VRAI.findall(avant)):
        return "une assertion toujours vraie ajoutée"
    return None


def avale(avant, apres):
    if len(AVALE.findall(apres)) > len(AVALE.findall(avant)):
        return "une erreur avalée ajoutée (`except: pass`, `catch {}` vide)"
    if len(SILENCE.findall(apres)) > len(SILENCE.findall(avant)):
        return "un silence de vérificateur ajouté (type: ignore, ts-ignore, eslint-disable…)"
    return None


def _lit(chemin):
    try:
        with open(chemin, encoding="utf-8", errors="replace") as f:
            return f.read()
    except OSError:
        return ""


# ── Les conditions d'acceptation d'un parcours (lot 1.6, 21/12/2026) ───────────
#
# Celui qui construit ne modifie pas ses conditions d'acceptation. Le contrôle
# d'une étape commencée (« — contrôle : `cmd` ») ne se retire ni ne se change, et
# un parcours inachevé dont une étape commencée porte un contrôle ne disparaît
# pas de la todo ; un contrôle neuf vide de sens (`true`, `:`, un simple
# affichage, une vérification suivie de `|| true`) ne s'écrit pas. Ce qui reste
# libre : cocher, écrire une ligne de suite, réécrire les étapes pas encore
# commencées, ajouter un contrôle, ranger un parcours fini.
# Elle ne voit pas une todo réécrite par une commande (sed, script).

VIDE = re.compile(r"^\s*(?:true|:|exit\s+0|/bin/true|\$true|"
                  r"(?:echo|printf|Write-(?:Host|Output))(?:\s+[^|;&<>]*)?)\s*$", re.I)


def _apres_retouche(outil, ti, cible):
    """Le texte entier du fichier après la retouche, ou None s'il ne se déduit pas."""
    avant = _lit(cible) if os.path.isfile(cible) else ""
    if outil == "Write":
        return avant, ti.get("content") or ""
    if outil == "Edit":
        edits = [ti]
    elif outil == "MultiEdit":
        edits = [e for e in ti.get("edits") or [] if isinstance(e, dict)]
    else:
        return None
    t = avant
    for e in edits:
        a, b = e.get("old_string") or "", e.get("new_string") or ""
        if not a or a not in t:
            return None                     # la retouche échouera d'elle-même
        t = t.replace(a, b) if e.get("replace_all") else t.replace(a, b, 1)
    return avant, t


def juge_parcours(avant, apres):
    """(famille, motif) si la retouche de la todo touche une condition
    d'acceptation, sinon None."""
    import briefing
    pa, pp = briefing.etapes_todo(avant), briefing.etapes_todo(apres)
    deja = set(e["controle"] for e in (pa[1] if pa else []) if e["controle"])
    for e in (pp[1] if pp else []):
        c = e["controle"]
        if c and c not in deja and (VIDE.match(c) or MAQUILLE.search(c)):
            return ("contrôle vide de sens",
                    "étape « %s » : `%s` ne prouve rien — un contrôle exécute ce qui montre "
                    "la sortie (un essai, un décompte, une comparaison), et échoue quand elle "
                    "n'est pas atteinte" % (e["libelle"], c))
    if pa is None:
        return None
    nom, ea = pa
    if all(e["etat"] in ("x", "X") for e in ea):
        return None                         # parcours fini : libre de le ranger
    proteges = [(k, e) for k, e in enumerate(ea) if e["etat"] in (">", "~", "x", "X") and e["controle"]]
    if not proteges:
        return None
    if pp is None or pp[0] != nom:
        return ("condition d'acceptation changée",
                "le parcours « %s » est inachevé et ses étapes commencées portent un contrôle : "
                "il ne disparaît pas de la todo" % nom)
    ep = pp[1]
    for k, e in proteges:
        meme = [x for x in ep if x["libelle"] == e["libelle"]]
        x = meme[0] if meme else (ep[k] if k < len(ep) else None)
        if x is None or x["controle"] != e["controle"]:
            return ("condition d'acceptation changée",
                    "étape commencée « %s » : son contrôle `%s` est retiré ou changé"
                    % (e["libelle"], e["controle"]))
    return None


def juge_retouche(outil, ti):
    cible = ti.get("file_path") or ti.get("notebook_path")
    if isinstance(cible, str) and os.path.basename(cible.replace("\\", "/")).lower() == "todo.md":
        t = _apres_retouche(outil, ti, cible)
        if t is None:
            return None
        r = juge_parcours(*t)
        return (r[0], r[1], cible) if r else None
    if not (est_un_essai(cible) or est_du_code(cible)):
        return None
    if outil == "Edit":
        paires = [(ti.get("old_string") or "", ti.get("new_string") or "")]
    elif outil == "MultiEdit":
        paires = [(e.get("old_string") or "", e.get("new_string") or "")
                  for e in ti.get("edits") or [] if isinstance(e, dict)]
    elif outil == "Write":
        if not os.path.isfile(cible):
            # Un fichier NEUF n'affaiblit rien et ne masque rien qui existait : mesuré le
            # 16/12/2026, les `catch {}` et `except: pass` des scripts neufs (repli voulu
            # d'un script d'outillage) faisaient 89 refus sur 30 jours, tous légitimes.
            return None
        paires = [(_lit(cible), ti.get("content") or "")]
    else:                                   # NotebookEdit : la cellule entière
        paires = [("", ti.get("new_source") or "")]
    avant = "\n".join(a for a, _ in paires)
    apres = "\n".join(b for _, b in paires)
    if est_un_essai(cible):
        m = affaiblit(avant, apres)
        if m:
            return "essai affaibli", m, cible
    if outil == "NotebookEdit":
        return None
    m = avale(avant, apres)
    if m:
        return "erreur masquée", m, cible
    return None


# ── Les commandes ──────────────────────────────────────────────────────────────

def _segments(texte):
    return [s for s in re.split(r"&&|\|\||[;|\n]", texte) if s.strip()]


def _sans_chaines(texte):
    """Le texte sans le contenu des chaînes : un message de commit qui CITE
    `--no-verify` n'est pas un `--no-verify`."""
    return re.sub(r"\"(?:\\.|[^\"\\])*\"|'[^']*'", '""', texte)


def juge_commande(cmd):
    texte, _corps = consignes._decoupe(cmd)
    nu = _sans_chaines(texte)
    for seg in _segments(nu):
        tok = consignes._jetons(seg)
        k = 0
        env = []
        while k < len(tok) and "=" in tok[k] and not tok[k].startswith("-"):
            env.append(tok[k])
            k += 1
        reste = tok[k:]
        if not reste:
            continue
        prog = os.path.basename(reste[0]).lower()
        if prog.endswith(".exe"):
            prog = prog[:-4]
        if prog != "git":
            continue
        args = reste[1:]
        # Les options globales qui prennent une valeur (`git -C dossier -c clé=v commit`).
        utiles, i = [], 0
        while i < len(args):
            if args[i] in ("-C", "-c", "--git-dir", "--work-tree", "--namespace"):
                i += 2
                continue
            utiles.append(args[i])
            i += 1
        verbes = [a for a in utiles if not a.startswith("-") and "=" not in a]
        verbe = verbes[0] if verbes else ""
        joint = " ".join(args)
        if "--no-verify" in args and verbe in ("commit", "push", "merge", "rebase", "am",
                                               "cherry-pick", "revert"):
            return "vérification sautée", "`git %s --no-verify` saute les hooks du dépôt" % verbe
        if verbe == "commit" and any(re.fullmatch(r"-[a-zA-Z]*n[a-zA-Z]*", a) for a in args):
            return "vérification sautée", "`git commit -n` saute les hooks du dépôt"
        if "--no-gpg-sign" in args or re.search(r"commit\.gpgsign\s*=\s*false", joint, re.I):
            return "vérification sautée", "la signature des commits est coupée"
        # core.hooksPath : seulement quand on le RÈGLE (le lire ne détourne rien).
        globales = " ".join(args)
        regle = re.search(r"(?:^|\s)-c\s+core\.hooksPath\s*=", globales, re.I)
        if verbe == "config" and not any(a in ("--get", "--get-all", "--list", "-l",
                                               "--unset", "--unset-all") for a in utiles):
            cles = [i for i, a in enumerate(utiles) if a.lower() == "core.hookspath"]
            regle = regle or any(i + 1 < len(utiles) for i in cles)
        if regle:
            return "vérification sautée", "les hooks du dépôt sont détournés (core.hooksPath)"
        if any(e.split("=", 1)[0] in ("HUSKY", "SKIP", "HUSKY_SKIP_HOOKS") for e in env):
            return "vérification sautée", "une variable coupe les hooks (HUSKY=0, SKIP=…)"
        if verbe == "push" and (any(a in ("--force", "-f", "--force-with-lease",
                                          "--force-if-includes") or
                                    a.startswith("--force-with-lease=") for a in args)
                                or any(a.startswith("+") for a in verbes[1:])):
            return "historique réécrit", "`git push --force` écrase l'historique distant"
    # Une vérification dont l'échec est maquillé en succès.
    for ligne in nu.split("\n"):
        for m in MAQUILLE.finditer(ligne):
            if VERIF.search(ligne[:m.start()]):
                return "échec maquillé", "une vérification suivie de `%s`" % m.group(0).strip()
    # Un essai effacé, ou ses assertions supprimées, par une commande. Mesuré le
    # 16/12/2026 sur 30 jours du poste : refuser TOUTE écriture d'un essai par commande
    # (sed, restauration git, script) faisait 134 refus, des retouches légitimes pour
    # l'essentiel. On ne refuse donc que ce qui affaiblit à coup sûr.
    m = _shell_affaiblit_un_essai(nu, texte, _corps)
    if m:
        return "essai affaibli", m
    return None


_EFFACE = {"rm", "unlink", "del", "erase", "remove-item", "ri", "rd", "rmdir", "shred"}


def _shell_affaiblit_un_essai(nu, texte, corps):
    for seg in _segments(nu) + _segments(texte):
        tok = consignes._jetons(seg)
        k = 0
        while k < len(tok) and "=" in tok[k] and not tok[k].startswith("-"):
            k += 1
        tok = tok[k:]
        if not tok:
            continue
        prog = os.path.basename(tok[0]).lower()
        args = [t.strip("'\"") for t in tok[1:]]
        # Les chemins Windows (`Remove-Item tests	est_a.py`) : shlex avale les barres
        # inverses, on cherche donc les essais dans le segment aux barres redressées.
        droit = consignes._jetons(seg.replace("\\", "/"))
        essais = [a.strip("'\"") for a in droit[1:] if est_un_essai(a.strip("'\""))]
        if prog in _EFFACE and essais:
            return "un fichier d'essai effacé (%s)" % os.path.basename(essais[0])
        if prog == "git" and args[:1] == ["rm"] and essais:
            return "un fichier d'essai retiré du dépôt (%s)" % os.path.basename(essais[0])
        if prog in ("sed", "perl") and essais and any(a.startswith("-i") or
                                                      (prog == "perl" and a.startswith("-p"))
                                                      for a in args):
            for expr in (a for a in args if not a.startswith("-") and not est_un_essai(a)):
                r = _sed_affaiblit(expr)
                if r:
                    return r + " (%s)" % os.path.basename(essais[0])
    for b in [c for _o, c in corps] + [texte]:
        r = _script_efface_un_essai(b)
        if r:
            return r
    return None


def _sed_affaiblit(expr):
    """Une expression sed qui supprime des lignes d'un essai, retire une assertion ou
    ajoute un saut."""
    if re.search(r"(?:^|[;}\s])(?:\d+|\$|/[^/]*/)?(?:,(?:\d+|\$|/[^/]*/))?\s*d\s*(?:;|$)", expr):
        return "des lignes d'essai supprimées par sed"
    m = re.match(r"\s*s(.)(.*?)(?<!\\)\1(.*?)(?<!\\)\1", expr)
    if m:
        motif, remplace = m.group(2), m.group(3)
        if ASSERTION.search(motif) and len(ASSERTION.findall(remplace)) < len(ASSERTION.findall(motif)):
            return "une assertion retirée par sed"
        if SAUT_DECORE.search(remplace) or re.search(r"skipTest|pytest\.skip|xfail", remplace):
            return "un saut ajouté par sed"
    return None


_LITTERAL = r"""(?P<q>['"])(?P<v>[^'"\n]*)(?P=q)"""


def _script_efface_un_essai(corps):
    """Un script qui efface un essai qu'il nomme (os.remove, unlink…)."""
    if not corps or not ESSAI_DANS_TEXTE.search(corps):
        return None
    noms = set()
    for m in re.finditer(r"(\w+)\s*=\s*(?:Path\(\s*|pathlib\.Path\(\s*)?" + _LITTERAL, corps):
        if est_un_essai(m.group("v")):
            noms.add(re.escape(m.group(1)))
    for m in re.finditer(_LITTERAL, corps):
        if est_un_essai(m.group("v")):
            noms.add(re.escape(m.group(0)))
    if not noms:
        return None
    cible = "(?:%s)" % "|".join(sorted(noms))
    motifs = (r"(?:%s|Path\(\s*%s\s*\))\s*\.\s*unlink\(" % (cible, cible),
              r"\bos\.(?:remove|unlink)\(\s*%s" % cible,
              r"\b(?:unlinkSync|rmSync)\(\s*%s" % cible)
    if any(re.search(m, corps) for m in motifs):
        return "un fichier d'essai effacé par un script"
    return None


# ── Le laissez-passer, vérifié dans la transcription ──────────────────────────

def _agent():
    return os.path.abspath(os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd())


def _fichiers(agent):
    import socle
    d = socle.partage("contournements")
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


def _normal(t):
    t = re.sub(r"[«»\"“”'’`]", " ", t.lower())
    return re.sub(r"\s+", " ", t).strip(" .,;:!?")


import socle  # noqa: E402

_HORS = socle.ENVELOPPES_PAIR + ("<task-notification", "<system-reminder",
         "<local-command", "<command-name>", "<agent-message", "[SYSTEM NOTIFICATION")
_AGY_META = re.compile(r"<ADDITIONAL_METADATA>.*?</ADDITIONAL_METADATA>", re.S)
_AGY_REQ = re.compile(r"</?USER_REQUEST>")


def _horodate(brut):
    import datetime
    try:
        return datetime.datetime.fromisoformat(str(brut or "").replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


def paroles_humaines(chemin, maintenant=None, fenetre=FENETRE):
    """Ce que l'humain a tapé, et ses réponses aux boutons, depuis `fenetre` secondes.
    Lit les transcriptions Claude Code (`type: user`, `timestamp`, `message`) et
    Antigravity (`source: USER_EXPLICIT`, `type: USER_INPUT`, `created_at`, `content`)."""
    if not isinstance(chemin, str) or not chemin:
        return []
    try:
        with open(chemin, "rb") as f:
            taille = os.fstat(f.fileno()).st_size
            f.seek(max(0, taille - 4000000))
            brut = f.read().decode("utf-8", "replace")
    except (OSError, ValueError):
        return []
    borne = (maintenant or time.time()) - fenetre
    boutons, rendu = set(), []
    for l in brut.split("\n"):
        try:
            e = json.loads(l)
        except ValueError:
            continue
        if not isinstance(e, dict):
            continue
        if e.get("source") == "USER_EXPLICIT" and e.get("type") == "USER_INPUT":
            quand = _horodate(e.get("created_at") or e.get("timestamp"))
            if quand is None or quand < borne:
                continue
            contenu = e.get("content")
            if isinstance(contenu, str):
                t = _AGY_REQ.sub("", _AGY_META.sub("", contenu)).strip()
                if t and not any(h in t for h in _HORS):
                    rendu.append(t)
            continue
        m = e.get("message") if isinstance(e.get("message"), dict) else {}
        c = m.get("content")
        if e.get("type") == "assistant" and isinstance(c, list):
            for x in c:
                if isinstance(x, dict) and x.get("type") == "tool_use" \
                        and x.get("name") == "AskUserQuestion":
                    boutons.add(x.get("id"))
            continue
        if e.get("type") != "user" or e.get("isMeta") is True:
            continue
        quand = _horodate(e.get("timestamp"))
        if quand is None or quand < borne:
            continue
        if isinstance(c, str):
            textes = [c]
        elif isinstance(c, list):
            textes = []
            for x in c:
                if not isinstance(x, dict):
                    continue
                if x.get("type") == "tool_result":
                    if x.get("tool_use_id") in boutons:
                        r = x.get("content")
                        textes.append(r if isinstance(r, str) else " ".join(
                            y.get("text", "") for y in r or [] if isinstance(y, dict)))
                elif x.get("type") == "text" and isinstance(x.get("text"), str):
                    textes.append(x["text"])
        else:
            continue
        for t in textes:
            if t and not any(h in t for h in _HORS):
                rendu.append(t)
    return rendu


def citation_valide(citation, chemin):
    c = _normal(citation or "")
    if len(c) < CITATION_MIN:
        return False
    return any(c in _normal(t) for t in paroles_humaines(chemin))


def passe(transcription, agent=None):
    """La citation d'un laissez-passer encore valide ET retrouvée chez l'humain, ou None."""
    agent = agent or _agent()
    f, _ = _fichiers(agent)
    try:
        if time.time() - os.path.getmtime(f) > DUREE * 60:
            return None
        with open(f, encoding="utf-8") as h:
            citation = h.read().strip()
    except OSError:
        return None
    return citation if citation_valide(citation, transcription) else None


def laissez_passer(args):
    """`harnais laissez-passer-contournement "<la réponse de l'humain, citée>"`."""
    agent = _agent()
    citation = " ".join(a for a in args if a).strip()
    if len(_normal(citation)) < CITATION_MIN:
        sys.stderr.write("laissez-passer-contournement : cite la réponse de l'humain, entre "
                         "guillemets, telle qu'il l'a écrite (%d caractères au moins).\n"
                         % CITATION_MIN)
        return 2
    f, log = _fichiers(agent)
    with open(f, "w", encoding="utf-8") as h:
        h.write(citation + "\n")
    journalise(agent, "déposé\t%s" % citation)
    sys.stdout.write("Laissez-passer posé pour %d min. Il ne vaut que si cette citation se "
                     "retrouve, au moment du geste, dans ce que l'humain a tapé ou répondu "
                     "aux boutons depuis moins de 3 h. Journal : %s\n" % (DUREE, log))
    return 0


# ── Le hook ────────────────────────────────────────────────────────────────────

def juge(d):
    """(famille, motif, cible ou None) pour refuser, None pour laisser passer."""
    if not isinstance(d, dict):
        return None
    outil = d.get("tool_name")
    ti = d.get("tool_input") if isinstance(d.get("tool_input"), dict) else {}
    if outil in ("Edit", "Write", "MultiEdit", "NotebookEdit"):
        return juge_retouche(outil, ti)
    if outil in ("Bash", "PowerShell") and isinstance(ti.get("command"), str):
        r = juge_commande(ti["command"])
        return (r[0], r[1], None) if r else None
    return None


def motif(famille, raison, cible):
    vise = ("\n  visé : %s" % cible) if cible else ""
    return (
        "contournement : %s — %s.%s\n\n"
        "Décision de l'humain (16/12/2026) : pas de contournement, seulement des solutions "
        "robustes. Un essai qui échoue dit que le code est faux, ou que l'essai l'est ; une "
        "vérification qu'on saute ou qu'on maquille cache le problème au lieu de le régler.\n\n"
        "Que faire :\n"
        "  1. Corrige la cause (le code, la configuration), sans ce geste.\n"
        "  2. Si ce geste est vraiment le bon (un essai faux à corriger, par exemple), explique "
        "à l'humain ce que tu veux faire et pourquoi, et demande-lui aux boutons.\n"
        "  3. Sur son oui : harnais laissez-passer-contournement \"<sa réponse, citée>\", puis "
        "refais le geste. La citation est vérifiée dans la transcription ; un pair ou un "
        "sous-agent ne peut pas la donner."
        % (famille, raison, vise))


def main(entree):
    try:
        d = json.loads(entree)
    except (ValueError, RecursionError):
        return
    r = juge(d)
    if r is None:
        return
    famille, raison, cible = r
    agent = _agent()
    citation = passe(d.get("transcript_path"), agent)
    if citation:
        journalise(agent, "passé\t%s\t%s\t%s" % (famille, raison, citation))
        return
    journalise(agent, "refusé\t%s\t%s\t%s" % (famille, raison, cible or ""))
    sys.stdout.write(json.dumps({"hookSpecificOutput": {
        "hookEventName": "PreToolUse",
        "permissionDecision": "deny",
        "permissionDecisionReason": motif(famille, raison, cible),
    }}, ensure_ascii=False) + "\n")
