# -*- coding: utf-8 -*-
"""LE GARDE DE COMMIT — hook PreToolUse (Bash), sur `git commit`.

Port de `harnais/src/mind_guard.rs` (0.12.8). Il garde deux choses, et pas la
même façon :

    .fact/          mémoire PARTAGÉE du projet — ne s'écrit qu'à la demande
    .mind/state.md  déclaration de l'agent — doit rester LISIBLE et FRAÎCHE

UN EN-TÊTE CASSÉ EST PIRE QU'UN EN-TÊTE VIEUX. `claude-projets` range le
projet en « aucune déclaration » et il disparaît du tableau de bord sans que
personne s'en aperçoive : un fichier illisible est un silence, et un silence
se lit comme une absence de problème.

LES DEUX ÉCHAPPATOIRES SE LISENT EN FIN DE COMMANDE, PAS N'IMPORTE OÙ.
C'était un test de sous-chaîne brut : une branche `essai-fact-ok` désarmait
le garde, sans intention et sans trace. Et `mind-ok` ne lève QUE les règles
sur la déclaration de l'agent — jamais celle sur `.fact/`, qui protège la
mémoire des autres agents. Une clé, une serrure.

**fail-open** : toute erreur, ambiguïté ou dépôt non git laisse passer.

VITESSE. Ce garde tourne avant CHAQUE commande Bash. Presque aucune n'est un
commit : le chemin « rien à faire » ne regarde que le texte brut et n'importe
RIEN (ni `json`, ni `re`, ni `subprocess`, ni `memoire`). Tout le reste vit
dans des fonctions qui importent à la demande.
"""

# --- à ajuster selon le projet ---------------------------------------------
PREFIXES_IGNORES = [".claude/", ".mind/", ".fact/", "docs/", ".memory/", ".logs/"]
# L'ESPACE DES LIVRABLES (décision du 12/10/2026 : un espace dédié aux livrables,
# appelé Assets) : ce qu'un agent PRODUIT — plans, analyses, requêtes,
# scripts livrés — vit dans `assets/` (mono-agent) ou `assets/<nom>/` (un dossier
# par agent), séparé de `docs/`, qui reste l'archive du projet, et du code, qui
# est ce qu'on livre. Un script SQL rangé ici n'oblige donc pas à mettre l'état
# à jour. Né dans le harnais Copilot sous le nom `outputs/`. Seul le dossier de
# la RACINE du projet (ou du lot) compte : `src/assets/` d'un site reste du code.
ESPACE_LIVRABLES = "assets/"
EXT_CODE = [
    ".py", ".sql", ".qmd", ".ipynb", ".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs",
    ".go", ".rs", ".java", ".kt", ".rb", ".php", ".c", ".h", ".hpp", ".cpp", ".cc",
    ".cs", ".swift", ".scala", ".sh", ".ps1", ".r", ".jl", ".vue", ".svelte",
    ".dart", ".ex", ".exs",
]
DOSSIERS_SRC = ["src/", "app/", "lib/", "python/", "sql/",
                "packages/", "services/", "api/"]
# ---------------------------------------------------------------------------

# Deux contrats, selon la forme. Avant migration le `cap` est dans
# `state.md` ; après, il appartient au projet et vit dans `.fact/base.md` —
# le réclamer ici ferait échouer tout commit d'un projet correctement migré.
# LES NOMS QUE LE SOCLE PRÉVOIT. La liste vit dans le socle : voir
# `socle.FAITS_MONO`. Elle était ici, dans `briefing.rs` et dans `migration.rs` —
# trois copies d'accord entre elles, ce qui est la forme la plus tranquille d'un
# futur désaccord (audit P5).


def noms_fact():
    import socle
    return socle.faits_tous()


# `todo-fait.md` : l'archive écrite par `harnais parcours range --go` (lot 1.9).
NOMS_MIND = ["state.md", "todo.md", "todo-fait.md"]

CHAMPS_REQUIS = ["maj", "cap", "jalon"]
CHAMPS_REQUIS_FACT = ["maj", "sante", "jalon"]

# Les blancs de Rust (`\s` du crate `regex`, `str::trim`) — pas ceux de Python,
# qui y ajoutent \x1c-\x1f.
BLANCS = ("\t\n\x0b\x0c\r \x85\xa0       "
          "         　")
S = ("[\\t\\n\\x0b\\x0c\\r \\x85\\xa0\\u1680\\u2000-\\u200a\\u2028\\u2029"
     "\\u202f\\u205f\\u3000]")


class Git(object):
    """`git` lancé DEPUIS un dossier donné."""

    def __init__(self, dossier):
        self.dossier = dossier

    def run(self, args):
        """`(code, sortie)`. Git absent ou dossier introuvable : `(1, "")`."""
        import subprocess
        try:
            o = subprocess.run(["git"] + list(args), cwd=self.dossier,
                               stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                               stderr=subprocess.DEVNULL)
        except (OSError, ValueError):
            return (1, "")
        return (o.returncode, o.stdout.decode("utf-8", "replace"))


def autorise(cmd, mot):
    """Ce que la forme exige : un `#` de commentaire shell, le mot, puis la fin."""
    import re
    return re.search("#" + S + "*" + re.escape(mot) + S + "*\\Z", cmd) is not None


def refus(motif):
    return {"hookSpecificOutput": {
        "hookEventName": "PreToolUse",
        "permissionDecision": "deny",
        "permissionDecisionReason": motif,
    }}


def entete(texte):
    """L'en-tête `---` en tête de fichier, en YAML plat. Liste vide si absent.

    Liste de couples `(clé, valeur)` dans l'ordre du fichier : une clé répétée
    y figure deux fois, et `champ()` rend la DERNIÈRE."""
    import re
    m = re.match("(?s)" + S + "*---" + S + "*\\n(.*?)\\n---" + S + "*(\\n|\\Z)", texte)
    if m is None:
        return []
    cmt = re.compile(S + "+#.*\\Z")
    out = []
    g = m.group(1)
    for l in g.split("\n"):
        if ":" in l and not l.lstrip(BLANCS).startswith("#"):
            c, v = l.split(":", 1)
            out.append((c.strip(BLANCS).lower(), cmt.sub("", v, count=1).strip(BLANCS)))
    return out


def champ(e, cle):
    # Python : le DERNIER gagne, un dict écrase la clé répétée.
    for k, v in reversed(e):
        if k == cle:
            return v
    return None


def aujourd_hui():
    import time
    return time.strftime("%Y-%m-%d")


def verifie_state(texte, champs):
    """Les reproches, ÉTIQUETÉS PAR NATURE. La distinction n'est pas cosmétique :
    un fichier illisible fait disparaître le projet du tableau de bord sans
    bruit, un fichier périmé l'y montre avec une date fausse.

    Rend une liste de couples `("structure" | "fraicheur", message)`."""
    d = entete(texte)
    if not d:
        return [("structure",
                 "il n'a plus d'en-tête `---` en première ligne — le collecteur le "
                 "range en « aucune déclaration » et le projet disparaît du tableau de bord")]
    maux = []
    manquants = ["`%s:`" % c for c in champs if not champ(d, c)]
    if manquants:
        maux.append(("structure", "il lui manque %s" % ", ".join(manquants)))
    maj = champ(d, "maj") or ""
    if maj:
        import re
        if re.match("\\d{4}-\\d{2}-\\d{2}\\Z", maj) is None:
            maux.append(("structure",
                         "`maj:` doit être une date ISO `AAAA-MM-JJ`, pas « %s »" % maj[:20]))
        elif maj != aujourd_hui():
            maux.append(("fraicheur",
                         "`maj:` porte %s alors que le commit est d'aujourd'hui (%s) — le "
                         "tableau de bord datera ce projet du mauvais jour"
                         % (maj, aujourd_hui())))
    return maux


def est_du_code(f, lot, projet):
    """Deux jeux de préfixes à ignorer, pas un : le harnais de l'AGENT et celui du
    PROJET. N'ignorer que le second faisait compter `agents/ios/.claude/hooks/`
    pour du code projet."""
    for p in PREFIXES_IGNORES + [ESPACE_LIVRABLES]:
        if f.startswith(lot + p) or f.startswith(projet + p):
            return False
    if f.startswith(projet + "site/") and not f.startswith(projet + "site/_content/"):
        return False   # moteur / rendu généré du site de doc
    for e in EXT_CODE:
        if f.endswith(e):
            return True
    for d in DOSSIERS_SRC:
        if f.startswith(lot + d) or f.startswith(projet + d):
            return True
    return False


def _prefixe(rel):
    """`rel` : liste de composants. Vide → pas de préfixe."""
    if not rel:
        return ""
    return "/".join(rel) + "/"


def _cwd(repli):
    import os
    try:
        return os.getcwd()
    except OSError:
        return repli


def dossier_du_commit(cmd, courant):
    """Voir `memoire.dossier_du_commit` — le journal en a besoin aussi."""
    import memoire
    return memoire.dossier_du_commit(cmd, courant)


def contexte_defaut(depart):
    """`contexte()` tel que la version Python l'appelle : git depuis le dossier
    COURANT, `depart` seulement pour l'arithmétique de chemins.

    Rend `(lot, projet, faits)`."""
    return contexte(Git(_cwd(depart)), depart)


def contexte(g, depart):
    """`(lot, projet, faits)` — où l'agent travaille, et sous quelle forme.

    MESURÉ le 04/09/2026 : `git diff --cached --name-only` rend des chemins
    relatifs à la RACINE DU DÉPÔT, jamais au dossier courant. Un agent de
    `agents/ios/` voit donc `agents/ios/.mind/state.md`, et la constante
    `.mind/state.md` ne correspondait plus à rien : le garde laissait passer
    TOUT, sans le dire.
    """
    import memoire
    import os
    rc, out = g.run(["rev-parse", "--show-toplevel"])
    if rc != 0:
        return ("", "", None)
    racine = memoire._canon(out.strip(BLANCS))
    if racine is None:
        return ("", "", None)
    agent = memoire._canon(depart)
    if agent is None:
        return ("", "", None)
    rel = memoire._strip_prefix(agent, racine)
    if rel is None:
        return ("", "", None)
    lot = _prefixe(rel)
    # Le projet : le premier ancêtre qui porte un `.fact/`, sans jamais sortir
    # du dépôt. Absent = forme d'avant migration, tout se lit dans `.mind/`.
    p = agent
    while True:
        if os.path.isdir(os.path.join(p, ".fact")):
            r = memoire._strip_prefix(p, racine)
            pre = _prefixe(r) if r is not None else ""
            return (lot, pre, pre + ".fact/")
        parent = os.path.dirname(p)
        if p == racine or not parent or parent == p:
            return (lot, lot, None)
        p = parent


def indexe(g, chemin):
    """Le contenu tel qu'il sera COMMITÉ, pas celui du disque : lire le disque
    laisserait passer une correction non indexée."""
    rc, out = g.run(["show", ":" + chemin])
    return out if rc == 0 else None


def fichier_de_secrets(chemin):
    """Un fichier qui ne se versionne jamais : ceux du coffre, sauf `.mcp.json`
    — les réglages MCP d'un projet se versionnent, et une clé qu'ils porteraient
    est vue par le contenu, comme partout."""
    import coffre
    return coffre.fichier_secret(chemin) and chemin.replace("\\", "/").rsplit("/", 1)[-1] != ".mcp.json"


def _avec_a(cmd):
    """`git commit -a` / `--all` : le commit prend aussi les fichiers suivis non
    indexés. Lu largement — un `-a` dans un message ne fait que juger plus."""
    import re
    return re.search(r"\bcommit\b.*?(?:\s-[A-Za-z]*a[A-Za-z]*(?=\s|\Z)|\s--all\b)",
                     cmd, re.S) is not None


def _ajouts(texte):
    """`{fichier: [lignes ajoutées]}` d'un diff unifié. L'en-tête `+++ ` ne se lit
    qu'entre `diff --git` et le premier `@@` : plus loin, c'est une ligne ajoutée
    qui commence par `++ `. Git termine par une tabulation le nom qui porte une
    espace."""
    r, f, tete = {}, None, False
    for l in _lignes(texte):
        if l.startswith("diff --git "):
            f, tete = None, True
        elif tete and l.startswith("@@"):
            tete = False
        elif tete and l.startswith("+++ "):
            f = l[4:].rstrip("\t")
            f = None if f == "/dev/null" else (f[2:] if f.startswith("b/") else f)
        elif not tete and l.startswith("+") and f is not None:
            r.setdefault(f, []).append(l[1:])
    return r


def juge_contenu(g, cmd):
    """LOT 6 — LE CROCHET AVANT COMMIT COMMUN (21/12/2026). Ce que le commit FERAIT
    ENTRER, jamais ce qu'il retire : retirer une fuite doit toujours passer.

    1. un fichier de secrets (`.env`, `.envrc`, `.…secrets/`) — sans échappatoire ;
    2. une clé en clair dans une ligne ajoutée, aux formes du coffre — la valeur
       n'est jamais recopiée, seulement sa sorte, son fichier et son empreinte ;
       ` # cle-publique` l'ouvre (une clé faite pour partir dans l'app) ;
    3. des marques de conflit (`<<<<<<<` ET `>>>>>>>` dans le même fichier) — un
       titre souligné de `=======` n'en est pas un ; ` # conflit-voulu` l'ouvre
       (une doc ou un essai qui doit les porter).

    Avant les règles de la mémoire, et `mind-ok` ne les lève pas. Fail-open : git
    qui échoue ne juge rien. Pas jugé : `git commit <chemin>` (les chemins nommés
    sur la ligne), comme le reste de cette garde."""
    import re
    sources = [["diff", "--cached"]] + ([["diff"]] if _avec_a(cmd) else [])
    noms, ajouts = [], {}
    for s in sources:
        base = ["-c", "core.quotepath=off"] + s
        rc, out = g.run(base + ["--name-only", "--diff-filter=d"])
        if rc == 0:
            noms += [f for f in (x.strip(BLANCS) for x in _lignes(out)) if f]
        rc, out = g.run(base + ["-U0", "--no-color", "--no-ext-diff", "--no-textconv"])
        if rc == 0:
            for f, ls in _ajouts(out).items():
                ajouts.setdefault(f, []).extend(ls)

    secrets = sorted(set(f for f in noms if fichier_de_secrets(f)))
    if secrets:
        return ("mind-guard : ce commit ferait entrer un fichier de secrets (%s). Ces fichiers "
                "ne se versionnent jamais : une valeur commitée reste dans l'historique, même "
                "retirée ensuite. Retire-le de l'index (`git rm --cached <fichier>`), ajoute-le "
                "à `.gitignore`, puis recommite. Un gabarit sans valeurs se nomme `.env.example`."
                % echantillon(secrets, 4))

    if not autorise(cmd, "cle-publique"):
        import coffre
        vues = []
        for f in sorted(ajouts):
            t = "\n".join(ajouts[f])
            if any(i in t for i in coffre.INDICES):
                vues += ["%s dans %s (empreinte %s)" % (s, f, e) for s, _, e in coffre.cles(t)]
        if vues:
            return ("mind-guard : ce commit ferait entrer une clé en clair — %s. Une clé commitée "
                    "reste dans l'historique, même retirée ensuite, et part avec chaque copie du "
                    "dépôt. Remplace la valeur par une lecture du coffre ou d'une variable "
                    "d'environnement, réindexe, puis recommite. Ne la recopie nulle part. Si c'est "
                    "une clé publique par nature (faite pour partir dans l'app) et que le "
                    "commanditaire l'a confirmé, ajoute ` # cle-publique` à la fin de la commande."
                    % echantillon(vues, 3))

    debut, fin = re.compile(r"^<{7}(?: |\Z)"), re.compile(r"^>{7}(?: |\Z)")
    conflits = sorted(f for f, ls in ajouts.items()
                      if any(debut.match(l) for l in ls) and any(fin.match(l) for l in ls))
    if autorise(cmd, "conflit-voulu"):
        conflits = []
    if conflits:
        return ("mind-guard : ce commit porte des marques de conflit non résolu (%s). Résous-les "
                "(garde la bonne version, retire `<<<<<<<`, `=======` et `>>>>>>>`), réindexe, "
                "puis recommite. Si le fichier doit vraiment les porter (une doc, un essai), "
                "ajoute ` # conflit-voulu` à la fin de la commande." % echantillon(conflits, 4))
    return None


def lis_disque(p):
    """Le fichier tel qu'il est SUR LE DISQUE. Déportée, la mémoire n'est pas dans
    l'index du dépôt de code ; le disque est alors la seule vérité."""
    try:
        with open(p, encoding="utf-8", newline="") as h:
            return h.read()
    except (OSError, ValueError):
        return ""


def echantillon(v, n):
    s = ", ".join(v[:n])
    if len(v) > n:
        s += ", …"
    return s


def chemin_de_copie(cmd):
    """Le dossier que `git worktree add` va créer : son premier argument qui
    n'est pas une option. None si la commande ne se lit pas."""
    import re
    import shlex
    m = re.search(r"\bworktree\s+add\b([^;&|]*)", cmd)
    if m is None:
        return None
    try:
        mots = shlex.split(m.group(1))
    except ValueError:
        return None
    avec_valeur = ("-b", "-B", "--reason", "--orphan")
    i = 0
    while i < len(mots):
        w = mots[i]
        if w in avec_valeur:
            i += 2
            continue
        if w.startswith("-"):
            i += 1
            continue
        return w
    return None


def juge_copie(cmd, depart):
    """UNE COPIE DU CODE DE PLUS NE VIT QUE DANS LE DOSSIER DE L'AGENT (14/10/2026).

    Mesuré le jour même sur une équipe réelle : 12 copies du code, dont 5 posées à la main
    dans un dossier caché hors du projet, 2 dans des dossiers temporaires. Le
    déménagement « un dossier par agent » ne ferme pas ces sources : seul un
    refus au moment du geste le fait. Ne vaut qu'en forme équipe."""
    import memoire
    import os
    r = memoire.resous(depart)
    if r.forme != memoire.Forme.Equipe or not r.nom_agent:
        return None
    if autorise(cmd, "copie-ok"):
        return None
    c = chemin_de_copie(cmd)
    if c is None:
        return None
    try:
        ici = os.getcwd()
    except OSError:
        ici = depart
    base = memoire.dossier_du_commit(cmd, ici)
    cible = os.path.normpath(os.path.join(base, os.path.expanduser(c)))
    chez_lui = os.path.realpath(r.mind)
    parent = os.path.realpath(os.path.dirname(cible)) if os.path.isdir(os.path.dirname(cible)) else os.path.dirname(cible)
    cible = os.path.join(parent, os.path.basename(cible))
    if cible == chez_lui or cible.startswith(chez_lui + os.sep):
        return None
    return (
        "mind-guard : cette copie du code (`%s`) serait créée hors de ton dossier. En équipe, "
        "une copie de plus vit dans `%s` — c'est ce qui la rend visible et attribuée. "
        "Si le commanditaire a demandé cet emplacement, ajoute ` # copie-ok` à la fin de la "
        "commande." % (cible, os.path.join(r.mind, "code-<sujet>")))


def juge(entree, depart):
    """Rend le motif (`str`) pour refuser, `None` pour laisser passer."""
    import json
    try:
        d = json.loads(entree, parse_constant=_refuse)
    except (ValueError, RecursionError):
        return None
    if not isinstance(d, dict):
        return None
    ti = d.get("tool_input")
    cmd = ti.get("command") if isinstance(ti, dict) else None
    if not isinstance(cmd, str):
        cmd = ""
    import re
    if "worktree" in cmd and re.search(r"\bgit\b.*\bworktree\s+add\b", cmd):
        return juge_copie(cmd, depart)
    if re.search(r"\bgit\b.+\bcommit\b", cmd) is None:
        return None
    import memoire
    import os
    from memoire import Forme
    # GIT TOURNE DEPUIS LE DOSSIER COURANT, PAS DEPUIS `depart`. La version
    # Python appelle `_git` sans `cwd`, donc depuis le processus ; `depart`
    # (`CLAUDE_PROJECT_DIR`) ne sert qu'à l'arithmétique de chemins. Les
    # confondre ne se voit que si les deux pointent des dépôts DIFFÉRENTS —
    # et alors le garde jugerait l'index du mauvais dépôt.
    courant = dossier_du_commit(cmd, _cwd(depart))
    g = Git(courant)

    # `mind-ok` N'EST PAS TESTÉ ICI : chaque échappatoire est testée devant la
    # règle qu'elle lève, et pas avant.
    # LA FORME EST DEMANDÉE, PLUS DEVINÉE. Elle se lisait ici sur la présence
    # d'un `.fact/`, et DEUX CONTRATS D'EN-TÊTE en dépendent — déplacer ce
    # dossier aurait fait retomber six projets sur `CHAMPS_REQUIS`, qui exige
    # un `cap:` qu'aucun de leurs `state.md` ne porte. Tous leurs commits
    # auraient été refusés dès le premier jour, celui de la migration compris.
    # GIT DEPUIS LE DOSSIER COURANT, POSITION DEPUIS `depart` — les deux
    # repères de ce fichier, déjà nommés plus haut, et déjà confondus une fois.
    r = memoire.resous_depuis(courant, depart)
    # `prefixe_lot`, PAS `lot` : ce qui suit compose des chemins.
    lot, projet = r.prefixe_lot, r.prefixe_projet
    # En forme DÉPORTÉE, `.fact/` n'est pas dans CE dépôt : aucun chemin rendu
    # par `git diff --cached` ne peut le viser. La serrure y est donc inerte
    # par construction, et le relais vit dans le hook de fin de tour, qui juge
    # le dépôt de mémoire. Le mot impossible le dit au lieu de le taire.
    forme = r.forme
    # ÉQUIPE, ET GIT TOURNE DANS LA MÉMOIRE. L'agent se tient dans
    # `agents/<nom>/`, qui est le dépôt de la mémoire : un `git commit` tapé là
    # sans `-C code` n'enregistre pas son code, il enregistre la mémoire —
    # que la synchronisation de fin de tour enregistre déjà, et dont les faits
    # ne s'écrivent qu'à la demande de l'humain. Relevé par QA le 14/10/2026.
    #
    # `fact-ok` et `fact-neuf` OUVRENT AUSSI : écrire les faits à la demande de
    # l'humain passe par ce dépôt, et `autorise()` ne lit qu'un mot en fin de
    # commande — exiger `memoire-ok` EN PLUS rendrait la serrure des faits
    # impossible à ouvrir. La suite du garde juge alors l'index de la mémoire.
    en_memoire = forme == Forme.Equipe and r.racine is not None and r.racine == r.projet
    if en_memoire and not any(autorise(cmd, m) for m in ("memoire-ok", "fact-ok", "fact-neuf")):
        return (
            "mind-guard : ce `git commit` vise la MÉMOIRE de l'équipe (`%s`), pas ton code. "
            "Ton code est dans `code/` : `git -C code commit …`. La mémoire s'enregistre "
            "toute seule en fin de tour. S'il faut vraiment l'enregistrer à la main (le "
            "commanditaire l'a demandé), ajoute ` # memoire-ok` à la fin de la commande."
            % r.projet)
    # LA TÂCHE NOTION DU COMMIT (0.19.2, demandé par QA, 18/10/2026) : dans la copie
    # du code d'une équipe dont le projet a posé `HARNAIS_TACHES`, chaque message
    # cite sa tâche. Éteinte ailleurs. Voir `taches.py`.
    if forme == Forme.Equipe and not en_memoire:
        import taches
        motif = taches.juge_commit(cmd, courant)
        if motif is not None:
            return motif
    if forme in (Forme.EnPlace, Forme.Ambigue) or en_memoire:
        faits = r.prefixe_fact
    elif forme == Forme.Equipe or (forme == Forme.Brain and r.brain_autonome):
        # v2 · le cerveau. Ce qui décide n'est plus la forme mais son
        # autonomie : un cerveau qui a son propre dépôt ne montre aucun de ses
        # chemins ici, exactement comme la mémoire déportée d'avant.
        faits = "«cerveau à part»"
    elif forme == Forme.Brain:
        faits = r.prefixe_fact
    elif forme == Forme.Deportee:
        faits = "«déporté»"
    else:                       # HorsDepot, SansMemoire
        faits = None
    # `prefixe_mind`, DEMANDÉ AU RÉSOLVEUR. Cette ligne composait
    # `lot + ".mind/state.md"` — un nom juste avant la migration et
    # faux après : sur un arbre `brain/`, aucun fichier indexé ne s'appelle
    # `.mind/state.md`, donc le contrôle de lisibilité ci-dessous ne trouvait
    # JAMAIS son fichier et laissait passer un en-tête cassé. Mesuré le
    # 10/09/2026 sur une copie migrée, en indexant un `state.md` sans en-tête :
    # `allow`. Le garde n'avait pas faibli, il regardait ailleurs.
    state = r.prefixe_mind + "state.md"
    # `resous()` rend TOUJOURS des chemins — c'est tout l'intérêt. Mais quatre
    # tests d'ici lisaient `Some(chemin)` comme « la mémoire est déportée »,
    # parce que l'ancienne signature ne rendait un chemin que dans ce cas. Le
    # sens était porté par la présence, pas par le nom. Ici on demande la
    # FORME, et les chemins ne servent plus qu'à lire des fichiers.
    # « La mémoire vit dans un AUTRE dépôt » — le seul sens qui reste. En v1
    # c'était la forme déportée ; en v2 c'est un cerveau qui a son propre `.git`.
    deportee = not en_memoire and (forme in (Forme.Deportee, Forme.Equipe)
                                   or (forme == Forme.Brain and r.brain_autonome))
    if deportee:
        d_mind, d_fact = r.mind, r.fact
    else:
        d_mind, d_fact = None, None
    champs = CHAMPS_REQUIS_FACT if memoire.a_des_faits(forme) else CHAMPS_REQUIS

    rc, out = g.run(["diff", "--cached", "--name-only"])
    if rc != 0:
        return None   # pas un dépôt git, ou git indisponible
    # Lot 6 : ce que le commit ferait entrer (clé, fichier de secrets, conflit).
    # Avant `if not fichiers` : `git commit -a` n'a rien d'indexé et entre quand même.
    motif = juge_contenu(g, cmd)
    if motif is not None:
        return motif
    fichiers = [f.strip(BLANCS) for f in _lignes(out)]
    fichiers = [f for f in fichiers if f]
    if not fichiers:
        return None   # `git commit --amend`, commit vide… : rien à juger

    # UN EXPERT ÉCRIT SES FAITS : c'est son métier (décision du 12/10/2026). Le fait
    # que l'humain donne EST l'accord, et il se note le jour même — lui demander
    # ` # fact-ok` en plus, ou plafonner les noms de ses fiches libres, opposerait
    # la garde à la règle de son métier.
    import socle
    expert = socle.profil_expert()

    # 0. `.fact/` NE S'ÉCRIT QU'À LA DEMANDE DE L'HUMAIN. C'est la seule mémoire
    # partagée par tous les agents d'un projet : un agent qui la réécrit depuis
    # son lot efface ce qu'un autre y avait mis, et personne ne le voit.
    if faits is not None and not expert:
        # `fact-neuf` VAUT `fact-ok`, et ce n'est pas une clé partagée : c'est
        # une hiérarchie, déclarée ici plutôt que subie. `autorise()` ancre le
        # mot en FIN de commande — deux mots ne peuvent donc pas cohabiter. Or
        # créer un cinquième fichier de faits, c'est nécessairement toucher aux
        # faits : les deux serrures se ferment sur le même commit. Sans cette
        # ligne, `fact-neuf` serait une serrure qu'aucune commande ne peut
        # ouvrir — mesuré, 8 cas sur 9, le 10/09/2026.
        if not autorise(cmd, "fact-ok") and not autorise(cmd, "fact-neuf"):
            touches = [x for x in fichiers if x.startswith(faits)]
            if touches:
                return (
                    "mind-guard : ce commit modifie `.fact/` (%s). Ces fichiers sont partagés par "
                    "TOUS les agents du projet et ne s'écrivent qu'à la demande du commanditaire — un "
                    "agent qui les réécrit depuis son lot efface le travail d'un autre en silence. Si "
                    "le commanditaire l'a demandé, ajoute ` # fact-ok` à la fin de la commande : "
                    "l'autorisation restera dans l'historique." % echantillon(touches, 4))

    # 0 bis. LE PLAFOND, ET IL PORTE SUR LES NOMS.
    #
    # « Jamais un 5ᵉ fichier dans les faits, jamais un 3ᵉ dans l'esprit, sans le
    # demander au commanditaire » est une règle du socle depuis toujours, et
    # elle n'était **vérifiée nulle part** : mesuré le 10/09/2026 en indexant
    # un `fact/extra.md` — passé sans un mot. Une règle qu'aucun mécanisme ne
    # porte se lit comme tenue, parce que rien ne la contredit jamais.
    #
    # UNE CLÉ, UNE SERRURE : ` # fact-ok` autorise à ÉCRIRE les faits, pas à en
    # créer un cinquième. Le mot est donc distinct — et c'est voulu : la
    # première autorisation est courante, la seconde change la forme du projet.
    # Un mot qui ouvrirait les deux ferait passer la seconde à chaque fois
    # qu'on demande la première.
    #
    # Le plafond ne compte QUE les fichiers à la racine du dossier : un
    # sous-dossier et son contenu n'ont pas de plafond. Aucun n'est prévu —
    # `belief/` et `experience/` étaient nommés ici sans que rien ne les crée
    # ni ne les lise (audit du 11/09/2026) ; les noms sont retirés, pas la règle.
    if faits is not None and not expert:
        if not autorise(cmd, "fact-neuf"):
            noms = noms_fact()
            intrus = []
            for x in fichiers:
                if x.startswith(faits):
                    reste = x[len(faits):]
                    if "/" not in reste and reste not in noms:
                        intrus.append(reste)
            if intrus:
                return (
                    "mind-guard : ce commit ajoute un fichier de faits que le socle ne prévoit pas (%s). Les faits d'un projet tiennent en quatre noms — `base`, `architecture`, `stack`, `rules` — plus `roles` à plusieurs agents et `workflow` pour tous, et ce plafond existe pour qu'on sache toujours où chercher. Un cinquième nom se demande au commanditaire. S'il l'a accordé, ajoute ` # fact-neuf` à la fin de la commande."
                    % echantillon(intrus, 4))
    if r.prefixe_mind and not autorise(cmd, "mind-neuf"):
        intrus = []
        for x in fichiers:
            if x.startswith(r.prefixe_mind):
                reste = x[len(r.prefixe_mind):]
                # En équipe, le dossier de l'agent porte aussi son RÔLE.
                admis = NOMS_MIND + (["CLAUDE.md"] if forme == Forme.Equipe else [])
                if "/" not in reste and reste not in admis:
                    intrus.append(reste)
        if intrus:
            return (
                "mind-guard : ce commit ajoute un fichier d'état que le socle ne prévoit pas (%s). L'esprit d'un agent tient en deux fichiers — `state` et `todo` — et le reste se range dans `docs/`, dans les faits, ou dans la mémoire auto selon ce que c'est. Un troisième nom se demande au commanditaire. S'il l'a accordé, ajoute ` # mind-neuf` à la fin de la commande."
                % echantillon(intrus, 4))

    # UNE TÂCHE N'EST PAS UN COMPTE RENDU (lot 1.9, 21/12/2026). Mesuré le 17/12
    # sur 41 todo : une « tâche » de 6 540 caractères, des todo de 150 Ko. Une
    # tâche NEUVE (ou réécrite) de plus de 1 000 caractères est refusée, sans
    # échappatoire : la résumer suffit toujours. Celles d'avant ce commit ne sont
    # pas jugées — le rangement du parc les signale.
    if r.prefixe_mind and d_mind is None:
        t = r.prefixe_mind + "todo.md"
        if t in fichiers:
            import parcours
            neuf = indexe(g, t)
            rc, ancien = g.run(["show", "HEAD:" + t])
            avant = set(parcours.taches_longues(ancien if rc == 0 else ""))
            longues = [b for b in parcours.taches_longues(neuf or "") if b not in avant]
            if longues:
                import re
                debut = re.sub(r"\s+", " ", longues[0])[:80]
                return ("mind-guard : ce commit écrit dans `%s` %d tâche(s) de plus de 1 000 "
                        "caractères (« %s… »). La todo dit ce qui reste à faire, pas le récit : "
                        "résume-la en une ligne, sa preuve en une ligne de suite au plus, et mets "
                        "le récit dans le journal, le compte rendu ou `docs/`." % (t, len(longues), debut))

    if autorise(cmd, "mind-ok"):
        return None

    # 1. LISIBILITÉ — vaut même sans code, un fichier cassé est le pire cas.
    if state in fichiers or d_mind is not None:
        if d_mind is not None:
            texte = lis_disque(os.path.join(d_mind, "state.md"))
        else:
            texte = indexe(g, state)
        # `None` = suppression ou renommage : ce n'est pas notre sujet.
        if texte is not None:
            maux = verifie_state(texte, champs)
            if maux:
                if any(k == "structure" for k, _ in maux):
                    tete = "ne serait plus lisible par le tableau de bord"
                else:
                    tete = "n'est pas à jour"
                liste = " ; ".join(m for _, m in maux)
                return ("mind-guard : `%s` %s — %s. Corrige, réindexe (`git add %s`), "
                        "puis recommite." % (state, tete, liste, state))

    # 2. FRAÎCHEUR — du code sort, la déclaration doit suivre.
    code = [f for f in fichiers if est_du_code(f, lot, projet)]
    if not code:
        return None

    # Le projet doit savoir dire où il va. `.fact/base.md` porte le `cap:` —
    # il a quitté `state.md` le 04/09/2026, parce qu'un projet n'a qu'une
    # destination même à plusieurs agents.
    if faits is not None:
        if d_fact is not None:
            contenu = lis_disque(os.path.join(d_fact, "base.md"))
        else:
            rc, tete = g.run(["show", "HEAD:%sbase.md" % faits])
            s = indexe(g, "%sbase.md" % faits)
            if s is not None and s != "":
                contenu = s
            else:
                contenu = tete if rc == 0 else ""
        if not champ(entete(contenu), "cap"):
            return (
                "mind-guard : `%sbase.md` ne porte pas de `cap:` — le tableau de bord n'a alors "
                "AUCUNE réponse au niveau du projet, quel que soit le nombre d'agents qui s'y "
                "déclarent. Écris-y l'en-tête `---` avec `cap:`, puis recommite (` # fact-ok`, "
                "c'est `.fact/`)." % faits)

    # DÉPORTÉ, `state.md` n'est JAMAIS dans l'index du dépôt de code : exiger
    # qu'il y soit bloquerait tous les commits, pour toujours. La règle devient
    # « il doit être plus récent que le code », lue sur le disque.
    if d_mind is not None:
        # LES CHEMINS DE `git diff --cached` SONT RELATIFS À LA RACINE DU DÉPÔT,
        # jamais au dossier courant — les stat-er tels quels ne trouverait rien,
        # et le garde laisserait tout passer sans le dire.
        rc, out = g.run(["rev-parse", "--show-toplevel"])
        if rc != 0:
            return None
        rr = out.strip(BLANCS)
        try:
            s = os.stat(os.path.join(d_mind, "state.md")).st_mtime_ns
        except OSError:
            return None
        recent = None
        for f in code:
            try:
                t = os.stat(os.path.join(rr, f)).st_mtime_ns
            except OSError:
                continue
            if recent is None or t > recent:
                recent = t
        if recent is None:
            return None
        if s >= recent:
            return None
        # Nommé depuis le dossier de l'agent, comme partout ailleurs. Chemins
        # RÉSOLUS : sous macOS, le dossier temporaire a deux orthographes.
        ici = memoire._canon(depart) or depart
        return (
            "mind-guard : du code projet est indexé (%s) alors que ta déclaration d'état n'a "
            "pas bougé depuis. C'est ce que le tableau de bord lit pour savoir où en est ce "
            "projet. Mets `%s` à jour (dont le champ `maj:`), puis recommite. Si "
            "elle n'a vraiment pas à bouger, ajoute ` # mind-ok` à la fin de la commande.\n\n"
            "Ta mémoire vit dans un dépôt à part (`%s`) : il n'y a rien à `git add`, elle est "
            "versionnée à part et commitée toute seule en fin de tour."
            % (echantillon(code, 5), socle.chemin_affiche(ici, os.path.join(d_mind, "state.md")),
               socle.chemin_affiche(ici, r.projet or d_mind) or "."))

    if state not in fichiers:
        return (
            "mind-guard : du code projet est indexé (%s) sans mise à jour de `%s`. C'est ce "
            "que le tableau de bord lit pour savoir où en est ce projet — pas poussé, mais lu "
            "sur le disque : un commit qui le laisse en arrière rend le projet muet. Mets-le à "
            "jour (dont le champ `maj:`), indexe-le (`git add %s`), puis recommite. Si la "
            "déclaration n'a vraiment pas à bouger, ajoute ` # mind-ok` à la fin de la "
            "commande.\n\n`.mind/todo.md` n'est plus exigé ICI — c'est le hook `Stop` qui le "
            "réclame, à chaque fin de tour." % (echantillon(code, 5), state, state))
    return None


def _refuse(c):
    # serde_json refuse NaN et Infinity ; `json.loads` de Python les accepte.
    raise ValueError(c)


def _lignes(texte):
    """`str::lines()` de Rust : coupe sur `\\n` seulement, retire un `\\r` final
    devant un `\\n`."""
    morceaux = texte.split("\n")
    sortie = []
    dernier = len(morceaux) - 1
    for i, p in enumerate(morceaux):
        if i == dernier:
            if p != "":
                sortie.append(p)
        else:
            sortie.append(p[:-1] if p.endswith("\r") else p)
    return sortie


def main(entree):
    # LE CHEMIN « RIEN À FAIRE » — presque toutes les commandes Bash : pas un mot
    # `commit` dans le texte, donc pas de `git commit`. Seule une échappation
    # `\uXXXX` pourrait le déguiser, et elle part au chemin complet. Rien n'est
    # importé avant ce test.
    # `worktree` aussi depuis le 14/10/2026 : la garde des copies en équipe.
    if "commit" not in entree and "worktree" not in entree and "\\u" not in entree:
        return
    import memoire
    depart = memoire.depart_defaut()
    motif = juge(entree, depart)
    if motif is not None:
        import json
        import sys
        sys.stdout.write(json.dumps(refus(motif)) + "\n")
    # Pas de sortie = décision par défaut (allow).
