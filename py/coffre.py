# -*- coding: utf-8 -*-
"""LE GARDE DU COFFRE — aucun outil n'affiche une valeur de secret, et celle qui passe se voit.

16/10/2026 : pourquoi les agents affichent-ils si souvent des clés ? QA a
mesuré la cause : une écriture dans le coffre (Doppler) réimprime les secrets,
valeurs comprises — le 07/10, puis le 16/10, où une clé de Production est
restée dans un terminal. Élargi le soir même à tous les outils qui en affichent.

DEUX NIVEAUX.
  1. `coffre` (PreToolUse Bash, Read, Grep) — la vraie barrière : refuse la forme
     qui affiche, sauf si sa sortie est jetée ou écrite dans un fichier
     (`> /dev/null`, `> .env.local`), capturée (`X=$(gh auth token)`), ou réduite
     aux noms (`--only-names`, `| cut -d= -f1`, `| jq keys`, `| wc -l`, `grep -c`).
  2. `coffre-temoin` (PostToolUse) — cherche dans ce qui vient de passer les formes
     de clé connues et le DIT, à l'agent et à l'humain : la clé est à refaire. Il
     n'empêche rien, la sortie est déjà lue. Le journal garde la sorte de clé, sa
     longueur et une empreinte courte — jamais la valeur.

MESURÉ (17/10/2026) sur Doppler 3.77.0, contre un faux coffre local :
  · `secrets set` réimprime les secrets écrits ; `delete` et `upload`, TOUT le coffre ;
    `--silent` fait taire ces trois-là, même avec `--debug` ;
  · `secrets` et `secrets get` impriment toujours, `--silent` ou non ; `--only-names`
    n'imprime que les noms ; `download --no-file` imprime ; `--json` imprime aussi.
LU DANS L'AIDE, PAS JOUÉ (on ne joue pas une commande qui affiche une vraie clé) :
  `supabase projects api-keys --reveal`, `supabase status` (les clés du projet
  local), `gh auth token`, `gh auth status --show-token`, `security find-*-password
  -w` (sur la sortie) et `-g` (sur la sortie d'erreur), `stripe config --list`,
  `vercel env pull /dev/stdout`.

**fail-open** sur une ligne illisible (guillemet non fermé) : on ne devine pas.
"""
import os
import re
import sys

# ── ce qui affiche ───────────────────────────────────────────────────────

A_VALEUR = {"--api-host", "--attempts", "--config-dir", "--dashboard-host",
            "--dns-resolver-address", "--dns-resolver-proto", "--dns-resolver-timeout",
            "--scope", "--timeout", "-t", "--token", "-p", "--project", "-c", "--config",
            "--type", "--visibility", "--format", "--name-transformer", "--passphrase",
            "--fallback", "--fallback-passphrase", "--use-env", "--output",
            "--mount", "--mount-format", "--mount-template", "--mount-max-reads",
            "--command", "--project-ref", "--workdir", "--profile", "-o", "--output-format",
            "--hostname", "--environment", "--git-branch", "--cwd", "--override-name"}
PREFIXES = {"env", "command", "time", "sudo", "nice", "nohup", "exec", "builtin",
            "npx", "bunx", "xargs"}
GESTIONNAIRES = {"pnpm", "yarn", "bun"}
COQUILLES = {"sh", "bash", "zsh", "dash"}
ECRAN = {"/dev/stdout", "/dev/stderr", "/dev/tty", "/dev/fd/1", "/dev/fd/2", "-"}
VIDAGES = {"env", "printenv"}
LANCEURS = {"doppler": "run", "op": "run", "infisical": "run", "vercel": "env"}
LECTEURS = {"cat", "bat", "batcat", "head", "tail", "less", "more", "nl", "tac", "grep",
            "egrep", "fgrep", "rg", "ag", "sed", "awk", "gawk", "jq", "xxd", "hexdump", "od",
            "strings", "diff", "sort", "uniq", "column", "tee", "paste", "fold", "base64", "cut",
            "tr", "rev", "pr", "expand"}
SEPARATEURS = {"&&", "||", ";", "&", ";;", "(", ")", "{", "}"}
TUBES = {"|", "|&"}
SANS_VALEURS = (".example", ".sample", ".template", ".dist", ".defaults", ".schema")


def _nom(t):
    return re.split(r"[\\/]", t)[-1].lower()


# Les noms de fichiers qui portent des secrets, comparés en minuscules : NTFS et
# APFS ignorent la casse, `.ENV` y est `.env` (audit du CTO, 22/12/2026). La liste
# s'est élargie le même jour (audit d'Archi) aux clés et identifiants courants.
NOMS_SECRETS = {".envrc", ".mcp.json", ".npmrc", ".netrc", "_netrc", ".git-credentials",
                ".pypirc", "credentials.json", "token.pickle"}
SUFFIXES_SECRETS = (".pem", ".p12", ".pfx")
_CLE_SSH = re.compile(r"^id_(rsa|dsa|ecdsa|ed25519)(_sk)?$")
SSH_PUBLICS = {"known_hosts", "known_hosts.old", "config", "authorized_keys", "environment"}


def fichier_secret(chemin):
    """Un fichier qui porte des valeurs de secrets, quelle que soit la casse :
    `.env`, `.env.*` (sauf les gabarits), `.envrc`, `.mcp.json`, `.npmrc`, `.netrc`,
    `.git-credentials`, `.pypirc`, `credentials.json`, `client_secret*.json`,
    `token.pickle`, les clés (`*.pem`, `*.p12`, `*.pfx`, `id_rsa`…, tout `.ssh/` sauf
    le public), `.aws/credentials`, `token` ou `*.token` dans un dossier caché, et tout ce
    qui vit sous un dossier caché `.…secrets`."""
    if not chemin or not isinstance(chemin, str):
        return False
    p = os.path.expanduser(chemin.strip("'\""))
    morceaux = [m for m in re.split(r"[\\/]", p) if m]
    if not morceaux:
        return False
    base = morceaux[-1].lower()
    parent = morceaux[-2].lower() if len(morceaux) > 1 else ""
    if base == ".env" or base.startswith(".env.") or base.startswith(".env*"):
        if not base.endswith(SANS_VALEURS):
            return True
    if base in NOMS_SECRETS or base.endswith(SUFFIXES_SECRETS) or _CLE_SSH.match(base):
        return True
    if base.startswith("client_secret") and base.endswith(".json"):
        return True
    if parent == ".aws" and base == "credentials":
        return True
    if parent == ".ssh" and base not in SSH_PUBLICS and not base.endswith(".pub"):
        return True
    # Le jeton d'un service local, rangé dans son dossier caché (`~/.service/token`) :
    # qui le lit parle au service à la place de l'humain (audit du CTO, 22/12/2026).
    # Hors d'un dossier caché, un fichier `token` est du code et passe.
    if (base == "token" or base.endswith(".token")) and parent.startswith(".") and parent not in (".", ".."):
        return True
    return any(re.match(r"^\.[\w.-]*secrets?$", m, re.I) for m in morceaux[:-1])


# Un joker qui vise un fichier caché (`.e?v`, `.en*`) est jugé contre ces noms ;
# un autre (`*.pem`), contre le disque.
_EXEMPLES_CACHES = (".env", ".env.local", ".env.production", ".envrc", ".mcp.json", ".npmrc",
                    ".netrc", ".git-credentials", ".pypirc")


def _sur_disque(motif, cwd):
    import glob
    try:
        return glob.glob(os.path.join(cwd or os.getcwd(), os.path.expanduser(motif)))
    except (OSError, ValueError):
        return []


def secret_vise(chemin, cwd=None):
    """Le fichier nommé, ou l'un de ceux qu'un joker désigne, porte des secrets."""
    if fichier_secret(chemin):
        return True
    if not isinstance(chemin, str) or not re.search(r"[*?\[]", chemin):
        return False
    import fnmatch
    base = re.split(r"[\\/]", chemin)[-1].lower()
    if base.startswith(".") and any(fnmatch.fnmatchcase(e, base) and fichier_secret(e)
                                    for e in _EXEMPLES_CACHES):
        return True
    return any(fichier_secret(f) for f in _sur_disque(chemin, cwd))


def _option(args, *noms):
    for a in args:
        for n in noms:
            if a == n or a == n + "=true" or (n.startswith("--") and a.startswith(n + "=")
                                               and not a.endswith("=false")):
                return True
    return False


def _mots(args):
    mots, i = [], 0
    while i < len(args):
        a = args[i]
        if a == "--":
            mots.append(a)
            mots.extend(args[i + 1:])
            break
        if a.startswith("-"):
            i += 2 if a in A_VALEUR else 1
            continue
        mots.append(a)
        i += 1
    return mots


def _valeur(args, *noms):
    for i, a in enumerate(args):
        for n in noms:
            if a == n and i + 1 < len(args):
                return args[i + 1]
            if a.startswith(n + "="):
                return a[len(n) + 1:]
    return None


def _reducteur(prog, args):
    """Ce segment ne laisse passer que des noms, des comptes ou rien."""
    texte = " ".join(args)
    if prog == "wc":
        return True
    if prog in ("grep", "egrep", "fgrep", "rg"):
        if any(re.match(r"^-[A-Za-z]*[clLq]", a) or a in ("--count", "--files-with-matches",
                                                              "--quiet", "--files-without-match")
               for a in args):
            return True
        # Les noms seuls : `grep -oE '^[A-Z_][A-Z0-9_]*='`. Pas `cut -d= -f1` ni
        # `sed 's/=.*//'` : une valeur sur plusieurs lignes (une clé PEM) les
        # traverse presque entière — mesuré au faux coffre le 17/10/2026.
        return (any(re.match(r"^-[A-Za-z]*o", a) for a in args)
                and any(a.startswith("^[A-Z_][A-Z0-9_]*=") for a in args))
    if prog == "jq":
        return "keys" in texte
    return False


def _commande(prog, args, cwd=None):
    """`(raison, taisable)` si la commande affiche des valeurs, sinon None.
    `taisable` : `--silent` la fait taire (les écritures Doppler)."""
    mots = _mots(args)
    # `doppler run -- env`, `op run -- printenv X`… : tout le coffre d'un coup.
    if prog in LANCEURS and mots[:1] == [LANCEURS[prog]]:
        apres = mots[mots.index("--") + 1:] if "--" in mots else []
        cmd = _valeur(args, "--command")
        tete = _nom(apres[0]) if apres else (_nom(cmd.split()[0]) if cmd and cmd.split() else "")
        if tete in VIDAGES:
            return ("`%s %s -- %s` affiche les secrets injectés, valeurs comprises"
                    % (prog, LANCEURS[prog], tete), False)
    if prog == "doppler":
        if mots[:1] != ["secrets"]:
            return None
        sous = mots[1] if len(mots) > 1 else ""
        if sous == "":
            if _option(args, "--only-names"):
                return None
            return ("`doppler secrets` imprime tout le coffre, valeurs comprises — pour les "
                    "noms seuls : `doppler secrets --only-names`", False)
        if sous == "get":
            return ("`doppler secrets get` imprime la valeur, `--silent` ou non — elle ne se "
                    "lit que capturée (`X=$(doppler secrets get NOM --plain)`) ; pour savoir "
                    "qu'elle existe : `doppler secrets --only-names`", False)
        if sous in ("set", "delete", "upload"):
            if _option(args, "--silent"):
                return None
            quoi = "les secrets écrits" if sous == "set" else "TOUT le coffre"
            return ("`doppler secrets %s` réimprime %s, valeurs comprises — ajoute `--silent`"
                    % (sous, quoi), True)
        if sous == "download" and _option(args, "--no-file"):
            return ("`doppler secrets download --no-file` imprime le coffre — écris-le dans un "
                    "`.env*.local` (`> .env.local`) ou retire `--no-file`", False)
        if sous == "substitute" and _valeur(args, "--output") is None:
            return ("`doppler secrets substitute` imprime le gabarit rempli — `--output "
                    "FICHIER`", False)
        return None
    if prog == "supabase":
        if mots[:1] == ["status"]:
            return ("`supabase status` imprime les clés du projet (service_role, secret, S3) "
                    "— pour l'état seul, réduis la sortie : `supabase status -o json | jq "
                    "keys`", False)
        if mots[:2] == ["projects", "api-keys"]:
            return ("`supabase projects api-keys` imprime les clés du projet — pour savoir "
                    "qu'elles existent : `supabase projects api-keys | wc -l`", False)
        return None
    if prog == "gh":
        if mots[:2] == ["auth", "token"]:
            return ("`gh auth token` imprime le jeton — il ne se lit que capturé "
                    "(`GH_TOKEN=$(gh auth token)`)", False)
        if mots[:2] == ["auth", "status"] and _option(args, "-t", "--show-token"):
            return "`gh auth status --show-token` imprime le jeton — retire `--show-token`", False
        return None
    if prog == "security":
        if mots[:1] and mots[0] in ("find-generic-password", "find-internet-password"):
            if _option(args, "-w"):
                return ("`security %s -w` imprime le mot de passe — il ne se lit que capturé"
                        % mots[0], False)
            if _option(args, "-g"):
                return ("`security %s -g` imprime le mot de passe sur la sortie d'erreur — "
                        "retire `-g`" % mots[0], "erreur")
            return None
        if mots[:1] == ["dump-keychain"] and _option(args, "-d"):
            return "`security dump-keychain -d` imprime le trousseau en clair", False
        return None
    if prog == "stripe":
        if mots[:1] == ["config"] and _option(args, "--list"):
            return ("`stripe config --list` imprime les clés d'API — `stripe config --list | "
                    "grep -c _key` pour savoir qu'elles existent", False)
        return None
    if prog == "vercel":
        if mots[:2] == ["env", "pull"] and len(mots) > 2 and mots[2] in ECRAN:
            return ("`vercel env pull %s` imprime les variables — laisse-la écrire "
                    "`.env.local`" % mots[2], False)
        return None
    if prog in LECTEURS:
        if _reducteur(prog, args):
            return None
        fichiers = [a for a in args if not a.startswith("-")]
        if (prog in ("grep", "egrep", "fgrep", "rg", "sed", "awk", "gawk", "jq") and fichiers
                and not any(a in ("-e", "-f", "--regexp", "--file") for a in args)):
            fichiers = fichiers[1:]         # le premier mot est le motif ou le programme
        for f in fichiers:
            if secret_vise(f, cwd):
                return ("`%s %s` affiche un fichier de secrets — pour ses noms seuls : "
                        "`grep -oE '^[A-Z_][A-Z0-9_]*=' %s` (ou `jq keys` pour un JSON)" % (prog, f, f), False)
        return None
    if prog == "git":
        return _git(args)
    if prog in INTERPRETES:
        code = _code_en_ligne(prog, args)
        if code and _lit_un_secret(code):
            return ("`%s` lit un fichier de secrets et en affiche le contenu — pour ses noms "
                    "seuls : `grep -oE '^[A-Z_][A-Z0-9_]*=' FICHIER` (ou `jq keys` pour un "
                    "JSON)" % prog, False)
    return None


# ── git et les interprètes (audit du 22/12/2026) ─────────────────────────

GIT_OPTIONS_A_VALEUR = {"-C", "-c", "--git-dir", "--work-tree", "--namespace"}
GIT_CONTENU = {"show", "diff", "blame", "annotate", "log", "whatchanged", "grep", "cat-file"}
GIT_REDUIT = {"--stat", "--name-only", "--name-status", "--shortstat", "--numstat", "--quiet",
              "--exit-code", "--summary", "--dirstat", "--raw"}


def _git(args):
    i = 0
    while i < len(args) and args[i].startswith("-"):
        i += 2 if args[i] in GIT_OPTIONS_A_VALEUR else 1
    if i >= len(args) or args[i] not in GIT_CONTENU:
        return None
    sous, reste = args[i], args[i + 1:]
    if any(a in GIT_REDUIT or a.startswith(("--stat=", "--dirstat=")) for a in reste):
        return None
    if sous == "cat-file" and "-p" not in reste:
        return None                         # `-t`, `-s`, `-e` : le type, la taille, l'existence
    if sous in ("log", "whatchanged") and not any(
            a in ("-p", "--patch", "-u") or a.startswith("-L") for a in reste):
        return None
    for a in reste:
        if a.startswith("-"):
            continue
        chemin = a.split(":", 1)[1] if ":" in a and not re.match(r"^[A-Za-z]:[\\/]", a) else a
        if fichier_secret(chemin):
            return ("`git %s %s` affiche le contenu d'un fichier de secrets — `git %s --stat` "
                    "ou `--name-only` pour savoir ce qui a changé" % (sous, a, sous), False)
    return None


INTERPRETES = {"python", "python3", "py", "node", "deno", "bun", "ruby", "perl", "php"}
_DRAPEAUX_CODE = {"-c", "-e", "-p", "-r", "--eval", "--print", "eval"}
_LIT = re.compile(r"\bopen\s*\(|read_text|read_bytes|readFileSync|readFile\s*\(|"
                  r"createReadStream|File\.read|IO\.read|file_get_contents|dotenv_values|"
                  r"\bslurp\b|Get-Content", re.I)
_LITTERAL = re.compile(r"(['\"])([^'\"\n]{1,200})\1")


def _code_en_ligne(prog, args):
    for k, a in enumerate(args):
        if a in _DRAPEAUX_CODE and k + 1 < len(args):
            return args[k + 1]
    return None


def _lit_un_secret(code):
    """Le code ouvre un fichier de secrets nommé en clair et le lit."""
    return bool(_LIT.search(code)) and any(fichier_secret(m.group(2))
                                           for m in _LITTERAL.finditer(code))


# ── la ligne de commande ─────────────────────────────────────────────────

def _jetons(ligne):
    import shlex
    lex = shlex.shlex(ligne, posix=True, punctuation_chars=True)
    lex.whitespace_split = True
    lex.commenters = ""
    return list(lex)


def _lignes(cmd):
    """Les lignes de commande, suites `\\` jointes et corps de heredoc sautés — sauf
    celui qu'un interprète exécute (`python - <<'EOF'`) : il est rendu comme son code
    en ligne (`-c CORPS`), que `_commande` lit (audit du 22/12/2026)."""
    import shlex
    lignes, fin_heredoc, courante, corps = [], None, "", []
    for l in cmd.replace("\r\n", "\n").split("\n"):
        if fin_heredoc is not None:
            if l.strip() == fin_heredoc:
                fin_heredoc = None
                ouvre = lignes[-1]
                tete = ouvre.split("<<")[0].split()
                prog = re.split(r"[\\/]", tete[0])[-1].lower() if tete else ""
                if (prog[:-4] if prog.endswith(".exe") else prog) in INTERPRETES:
                    lignes[-1] = ouvre + " -c " + shlex.quote("\n".join(corps))
                corps = []
            else:
                corps.append(l)
            continue
        if l.endswith("\\"):
            courante += l[:-1] + " "
            continue
        courante += l
        m = re.search(r"<<-?\s*['\"]?([A-Za-z_][\w-]*)['\"]?", courante)
        lignes.append(courante)
        courante = ""
        if m:
            fin_heredoc = m.group(1)
    if courante:
        lignes.append(courante)
    return lignes


def _substitutions(ligne):
    """`(reste, [contenus capturés])` : `$(…)` et `…` sortis de la ligne."""
    captures, sortie, i = [], [], 0
    while i < len(ligne):
        if ligne.startswith("$(", i) and not ligne.startswith("$((", i):
            prof, j = 1, i + 2
            while j < len(ligne) and prof:
                prof += {"(": 1, ")": -1}.get(ligne[j], 0)
                j += 1
            captures.append(ligne[i + 2:j - 1])
            sortie.append(" CAPTURE ")
            i = j
            continue
        if ligne[i] == "`":
            j = ligne.find("`", i + 1)
            if j < 0:
                break
            captures.append(ligne[i + 1:j])
            sortie.append(" CAPTURE ")
            i = j + 1
            continue
        sortie.append(ligne[i])
        i += 1
    return "".join(sortie), captures


def _redirige(seg, flux):
    """Le flux (1 : sortie, 2 : erreur) du segment part ailleurs qu'à l'écran."""
    for k, t in enumerate(seg):
        if t not in (">", ">>", ">|", "&>", "&>>"):
            continue
        avant = seg[k - 1] if k else ""
        if t in ("&>", "&>>"):
            vise = (1, 2)
        elif avant.isdigit():
            vise = (int(avant),)
        else:
            vise = (1,)
        cible = seg[k + 1] if k + 1 < len(seg) else ""
        if flux in vise and cible and cible not in ECRAN:
            return True
    return False


def _programme(seg):
    """`(nom, arguments)` du programme lancé, après `env X=1`, `time`, `npx`…"""
    i = 0
    while i < len(seg):
        t = seg[i]
        n = _nom(t)
        if re.match(r"^[A-Za-z_]\w*=", t):
            i += 1
        elif n in PREFIXES:
            i += 1
            while i < len(seg) and seg[i].startswith("-"):
                i += 2 if seg[i] in ("-u", "-C", "-S", "-n") else 1
        elif n in GESTIONNAIRES:
            i += 1
            if i < len(seg) and seg[i] in ("dlx", "exec", "x"):
                i += 1
        else:
            prog = n[:-4] if n.endswith(".exe") else n
            return prog, seg[i + 1:]
    return "", []


VERBES_DOPPLER = {"secrets", "run"}


def _lance_doppler(seg, args, cwd):
    """Le programme du segment est-il un script qui relaie ses arguments à Doppler ?
    Lu seulement si un verbe de Doppler suit : la plupart des commandes n'y viennent pas."""
    if not any(a in VERBES_DOPPLER for a in args):
        return False
    tete = seg[len(seg) - len(args) - 1]    # le jeton du programme, tel qu'écrit
    import shutil
    chemin = os.path.expanduser(tete)
    if not re.search(r"[\\/]", tete):
        chemin = shutil.which(tete) or ""
    elif not os.path.isabs(chemin):
        chemin = os.path.join(cwd or os.getcwd(), chemin)
    try:
        with open(chemin, "rb") as h:
            debut = h.read(8192)
    except (OSError, ValueError):
        return False
    if b"\0" in debut:
        return False            # un programme compilé : on ne lit pas dedans
    texte = debut.decode("utf-8", "replace")
    return bool(re.search(r"\bdoppler\b", texte) and re.search(r'"\$[@*]"|\$\{@|\$@|"\$\{@', texte))


def _chaines(jetons):
    """`a | b && c` → [[a, b], [c]]."""
    chaines, chaine, seg = [], [], []
    for t in jetons + [";"]:
        if t in SEPARATEURS:
            if seg:
                chaine.append(seg)
            if chaine:
                chaines.append(chaine)
            chaine, seg = [], []
        elif t in TUBES:
            chaine.append(seg)
            seg = []
        else:
            seg.append(t)
    return chaines


def _juge_jetons(jetons, profondeur, capture, cwd=None):
    for chaine in _chaines(jetons):
        for k, seg in enumerate(chaine):
            prog, args = _programme(seg)
            if prog in COQUILLES and "-c" in args:
                i = args.index("-c")
                if i + 1 < len(args):
                    r = _juge_texte(args[i + 1], profondeur + 1,
                                    capture or _redirige(chaine[-1], 1), cwd)
                    if r:
                        return r
                continue
            if prog == "eval":
                r = _juge_texte(" ".join(args), profondeur + 1, capture or _redirige(chaine[-1], 1),
                                cwd)
                if r:
                    return r
                continue
            if prog in ("cmd", "powershell", "pwsh"):
                # `cmd /c type .env`, `powershell -c "gc .env"` : le texte lancé, traduit
                # dans la forme que ce garde juge (audits du 22/12/2026).
                import powershell
                s = powershell.lance(prog, args)
                if s:
                    r = _juge_texte(powershell.en_bash(s), profondeur + 1,
                                    capture or _redirige(chaine[-1], 1), cwd)
                    if r:
                        return r
                continue
            d = _commande(prog, args, cwd)
            if d is None and prog not in ("doppler",) and _lance_doppler(seg, args, cwd):
                # `~/.secrets/coffre prd secrets` : un lanceur qui finit par
                # `exec doppler "$@"`. Ses premiers mots sont à lui ; Doppler commence
                # au premier verbe qu'il connaît (QA, 17/10/2026).
                k0 = next((i for i, a in enumerate(args) if a in VERBES_DOPPLER), None)
                if k0 is not None:
                    d = _commande("doppler", args[k0:])
            if d is None:
                continue
            raison, taisable = d
            if taisable == "erreur":
                # La valeur sort sur l'erreur : ni un tube ni une capture ne la retiennent.
                if _redirige(seg, 2):
                    continue
                return raison
            if capture or _redirige(seg, 1):
                continue
            # Sa sortie part dans un tube : un réducteur plus loin, ou une fin hors écran.
            suite = chaine[k + 1:]
            if suite and (any(_reducteur(*_programme(s)) for s in suite)
                          or _redirige(chaine[-1], 1)):
                continue
            return raison
    return None


def _juge_texte(cmd, profondeur=0, capture=False, cwd=None):
    if profondeur > 4:
        return None
    for l in _lignes(cmd):
        reste, captures = _substitutions(l)
        for c in captures:
            r = _juge_texte(c, profondeur + 1, True, cwd)
            if r:
                return r
        r = _juge_jetons(_jetons(reste), profondeur, capture, cwd)
        if r:
            return r
    return None


def affiche_un_secret(cmd, cwd=None):
    """La raison si la ligne de commande affiche une valeur de secret, sinon None."""
    try:
        return _juge_texte(cmd, cwd=cwd)
    except ValueError:      # guillemet non fermé : on ne devine pas
        return None


# ── le hook d'avant ──────────────────────────────────────────────────────

FIN = ("\n\nUne valeur affichée reste dans la conversation : elle est à tenir pour fuitée, "
       "et la clé à refaire. Sortie jetée ou écrite dans un fichier, capturée dans une "
       "variable, ou réduite aux noms : la commande passe.")


def juge(d):
    """Le motif du refus (`str`), ou None."""
    if not isinstance(d, dict):
        return None
    outil = d.get("tool_name")
    ti = d.get("tool_input") if isinstance(d.get("tool_input"), dict) else {}
    if outil == "Bash":
        cmd = ti.get("command")
        raison = affiche_un_secret(cmd, d.get("cwd")) if isinstance(cmd, str) else None
    elif outil == "Read":
        f = ti.get("file_path")
        raison = None
        if isinstance(f, str) and fichier_secret(f):
            raison = ("ouvrir `%s` affiche ses valeurs — pour ses noms seuls : `grep -oE "
                      "'^[A-Z_][A-Z0-9_]*=' FICHIER` (ou `jq keys` pour un JSON)" % os.path.basename(f))
    elif outil == "Grep":
        raison = None
        if ti.get("output_mode") == "content":
            import fnmatch
            chemin, motif = ti.get("path"), ti.get("glob")
            if ((isinstance(chemin, str) and fichier_secret(chemin))
                    or (isinstance(motif, str) and any(
                        fnmatch.fnmatch(n, re.split(r"[\\/]", motif)[-1])
                        for n in (".env", ".env.local", ".mcp.json")))):
                raison = ("chercher en mode contenu dans un fichier de secrets affiche ses "
                          "valeurs — `output_mode: count` ou `files_with_matches`")
    else:
        return None
    return None if raison is None else "coffre : %s.%s" % (raison, FIN)


def main(entree):
    bas = entree.lower()
    if not any(m in bas for m in ("doppler", "supabase", "gh", "security", "stripe", "vercel",
                                  "env", "mcp.json", "secret", "printenv")):
        return
    import json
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


# ── le témoin d'après ────────────────────────────────────────────────────

FORMES = [
    ("Supabase, jeton personnel", r"sbp_[A-Za-z0-9]{20,}"),
    ("Supabase, clé secrète", r"sb_secret_[A-Za-z0-9_-]{16,}"),
    ("Stripe, clé de Production", r"[sr]k_live_[A-Za-z0-9]{16,}"),
    ("Stripe, clé de test", r"[sr]k_test_[A-Za-z0-9]{16,}"),
    ("GitHub, jeton", r"(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{40,})"),
    ("Doppler, jeton", r"dp\.(?:st|pt|ct|sa|scim|audit)\.[A-Za-z0-9._-]{20,}"),
    ("Anthropic, clé", r"sk-ant-[A-Za-z0-9_-]{30,}"),
    ("OpenAI, clé", r"sk-(?!ant-)(?:proj-|svcacct-)?[A-Za-z0-9_-]{32,}"),
    # Bornées : sans bornes, 20 caractères pris au milieu d'un long texte encodé (une
    # image, un fichier en base64) passent pour une clé (16/11/2026, QA et Designer).
    ("AWS, clé d'accès", r"(?<![0-9A-Za-z+/])(?:AKIA|ASIA)[0-9A-Z]{16}(?![0-9A-Za-z+/])"),
    ("Google, clé d'API", r"(?<![0-9A-Za-z+/_-])AIza[0-9A-Za-z_-]{35}(?![0-9A-Za-z+/_-])"),
    ("Slack, jeton", r"xox[abposr]-[A-Za-z0-9-]{10,}"),
    ("GitLab, jeton", r"glpat-[A-Za-z0-9_-]{20,}"),
    ("npm, jeton", r"npm_[A-Za-z0-9]{36}"),
    ("jeton JWT", r"eyJ[A-Za-z0-9_-]{8,}\.eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{16,}"),
]
# Le tri rapide, avant les motifs : une sortie sans aucun de ces débuts n'est pas
# lue. Une forme ajoutée sans son début ici ne serait jamais vue.
INDICES = ("sbp_", "sb_secret_", "k_live_", "k_test_", "gh", "dp.", "sk-", "eyJ",
           "AKIA", "ASIA", "AIza", "xox", "glpat-", "npm_")


def _role_jwt(j):
    import base64
    import json
    try:
        p = j.split(".")[1]
        return json.loads(base64.urlsafe_b64decode(p + "=" * (-len(p) % 4))).get("role")
    except (ValueError, IndexError, AttributeError):
        return None


def cles(texte):
    """`[(sorte, longueur, empreinte)]` des clés trouvées — jamais la valeur.
    Une clé `anon` de Supabase est publique (elle part dans l'app) : pas une fuite."""
    import hashlib
    vues, trouvees = set(), []
    for sorte, motif in FORMES:
        for m in re.finditer(motif, texte):
            v = m.group(0)
            if v in vues:
                continue
            vues.add(v)
            if sorte == "jeton JWT" and _role_jwt(v) == "anon":
                continue
            trouvees.append((sorte, len(v), hashlib.sha256(v.encode()).hexdigest()[:10]))
    return trouvees


def _journal(lignes):
    import time
    try:
        import socle
        d = os.path.join(socle.socle(), "coffre")
        os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, "fuites.log"), "a", encoding="utf-8") as h:
            for l in lignes:
                h.write("%s\t%s\n" % (time.strftime("%Y-%m-%d %H:%M:%S"), l))
        return os.path.join(d, "fuites.log")
    except OSError:
        return None


_CHAMPS_BINAIRES = ("base64", "data")


def sans_binaire(v):
    """La réponse d'un outil sans ses contenus binaires encodés : une image, un PDF
    lus par `Read` arrivent en base64, et le modèle les voit comme image, jamais comme
    texte. Ce qu'on y trouverait n'est pas une clé passée en clair, c'est le hasard
    de l'encodage — six captures d'écran sur six, le 16/11/2026, « AWS » à tort."""
    if isinstance(v, list):
        return [sans_binaire(x) for x in v]
    if not isinstance(v, dict):
        if isinstance(v, str) and v.startswith("data:") and ";base64," in v[:200]:
            return v[:v.index(";base64,")]
        return v
    media = (v.get("type") in ("image", "document", "pdf", "base64")
             or any(k in v for k in ("mimeType", "media_type", "dimensions", "originalSize")))
    return {k: ("" if media and k in _CHAMPS_BINAIRES and isinstance(x, str)
                else sans_binaire(x)) for k, x in v.items()}


def temoin(entree):
    """PostToolUse : la clé vue dans la commande ou sa sortie se signale."""
    if not any(m in entree for m in INDICES):
        return
    import json
    try:
        d = json.loads(entree)
    except (ValueError, RecursionError):
        return
    if not isinstance(d, dict):
        return
    texte = json.dumps([d.get("tool_input"), sans_binaire(d.get("tool_response"))],
                       ensure_ascii=False)
    trouvees = cles(texte)
    if not trouvees:
        return
    outil = d.get("tool_name") or "?"
    projet = os.environ.get("CLAUDE_PROJECT_DIR") or d.get("cwd") or "?"
    log = _journal(["%s\t%s\t%s\t%d car.\tempreinte %s" % (projet, outil, s, n, e)
                    for s, n, e in trouvees])
    liste = ", ".join("%s (empreinte %s)" % (s, e) for s, _, e in trouvees)
    note = ("coffre : une clé est passée en clair dans ce que %s vient de lire ou d'écrire — "
            "%s. Elle est dans la conversation : à tenir pour fuitée et à refaire. Ne la "
            "recopie nulle part ; dis à l'humain laquelle refaire (la sorte et l'empreinte, "
            "jamais la valeur).%s" % (outil, liste,
                                      " Journal : %s" % log if log else ""))
    sys.stdout.write(json.dumps({
        "systemMessage": "coffre : clé vue en clair (%s) — à refaire." % liste,
        "hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext": note},
    }, ensure_ascii=False) + "\n")
