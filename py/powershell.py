# -*- coding: utf-8 -*-
"""POWERSHELL JUGÉ COMME BASH — lot B des audits du 22/12/2026.

POURQUOI. Sous l'outil PowerShell, la garde des commandes ne jouait que la
Production, les contournements et les envois, en lisant le texte comme du Bash.
Le CTO et Archi l'ont trouvé chacun de leur côté : `Get-Content .env`,
`Set-Content CLAUDE.md`, un commit de faits passaient, et
`& $g push origin main` ou `Start-Process git` passaient la Production.
PowerShell est le shell principal du poste.

CE QUE FAIT CE MODULE. Il traduit une commande PowerShell dans la forme Bash
que les gardes jugent déjà : `Get-Content X` devient `cat X`, `Set-Content X`
devient `tee X > /dev/null`, `Copy-Item A B` devient `cp A B`,
`$x = commande` devient une capture, `Start-Process`, `Invoke-Expression`,
`powershell -Command`, `-EncodedCommand` et `cmd /c` sont dépliés, un appel
par variable (`$g = 'git'; & $g …`) est résolu. Les gardes ne changent pas :
une seule logique, deux shells.

CE QU'IL NE FAIT PAS. Ce n'est pas un interpréteur : un chemin calculé
(`Join-Path`, une variable remplie par une commande) n'est pas suivi. Les
blocs (`{ … }`, `( … )`, `$( … )`) sont jugés comme des commandes à part
entière : c'est plus strict que PowerShell, jamais moins.

PURE : aucune lecture de disque, aucune commande lancée.
"""
import base64
import re
import shlex

# ── les mots ─────────────────────────────────────────────────────────────

_OPS = ("&&", "||", "2>&1", "*>>", "*>", "2>>", "2>", ">>", ">", "|", ";", "$(", "@(", "@{",
        "(", ")", "{", "}", "\n", "&", ",")
_FIN_MOT = set(" \t\r\n;|&(){},<>")


class Mot(object):
    __slots__ = ("v", "brut", "q")

    def __init__(self, v, brut, q):
        self.v, self.brut, self.q = v, brut, q      # q : "" nu, "'" simple, '"' double


def _lex(s):
    """Une liste de `Mot` et d'opérateurs (`str`). Jamais d'exception."""
    out, i, n = [], 0, len(s)
    while i < n:
        c = s[i]
        if c in " \t\r":
            i += 1
            continue
        if c == "`" and i + 1 < n and s[i + 1] in "\r\n":
            i += 2                                  # suite de ligne
            continue
        if s.startswith("<#", i):
            j = s.find("#>", i + 2)
            i = n if j < 0 else j + 2
            continue
        if c == "#":
            j = s.find("\n", i)
            i = n if j < 0 else j
            continue
        op = next((o for o in _OPS if s.startswith(o, i)), None)
        if op:
            out.append(op)
            i += len(op)
            continue
        # Un mot : des morceaux nus et des morceaux entre guillemets, collés.
        v, brut, q, j = [], [], "", i
        while j < n and s[j] not in _FIN_MOT:
            if s[j] == "'":
                k, morceau = j + 1, []
                while k < n:
                    if s[k] == "'" and k + 1 < n and s[k + 1] == "'":
                        morceau.append("'")
                        k += 2
                        continue
                    if s[k] == "'":
                        break
                    morceau.append(s[k])
                    k += 1
                v.append("".join(morceau))
                brut.append(s[j:k + 1])
                q = q or "'"
                j = k + 1
                continue
            if s[j] == '"':
                k, morceau = j + 1, []
                while k < n and s[k] != '"':
                    if s[k] == "`" and k + 1 < n:
                        morceau.append(s[k + 1])
                        k += 2
                        continue
                    morceau.append(s[k])
                    k += 1
                v.append(("\0" + "".join(morceau) + "\0"))      # à déplier : variables
                brut.append(s[j:k + 1])
                q = q or '"'
                j = k + 1
                continue
            if s[j] == "`" and j + 1 < n:
                v.append(s[j + 1])
                brut.append(s[j:j + 2])
                j += 2
                continue
            if s[j] == "$" and j + 1 < n and s[j + 1] == "(":
                break                                   # `$(` : un opérateur
            v.append(s[j])
            brut.append(s[j])
            j += 1
        if j == i:                                      # caractère seul (`<`…)
            out.append(Mot(s[i], s[i], ""))
            i += 1
            continue
        out.append(Mot("".join(v), "".join(brut), q))
        i = j
    return out


_VAR = re.compile(r"\$\{([^}]+)\}|\$([A-Za-z_][\w]*(?::[\w]+)?)")


def _deplie(mot, variables):
    """La valeur du mot, variables connues remplacées (dans un mot nu ou entre
    guillemets doubles, jamais entre simples)."""
    morceaux = mot.v.split("\0")
    out = []
    for k, m in enumerate(morceaux):
        if k % 2 == 0 and mot.q == "'":
            out.append(m)               # entre guillemets simples : littéral
            continue
        out.append(_VAR.sub(lambda x: variables.get((x.group(1) or x.group(2)).lower(),
                                                    x.group(0)), m))
    return "".join(out)


# ── les commandes ────────────────────────────────────────────────────────

LIRE = {"get-content", "gc", "cat", "type", "import-csv", "ipcsv", "more"}
CHERCHER = {"select-string", "sls"}
ECRIRE = {"set-content", "sc", "add-content", "ac", "out-file", "tee-object", "tee"}
AJOUTER = {"add-content", "ac"}
COPIER = {"copy-item", "cp", "copy", "cpi"}
DEPLACER = {"move-item", "mv", "move", "mi"}
RENOMMER = {"rename-item", "ren", "rni"}
EFFACER = {"remove-item", "rm", "del", "erase", "ri", "rd", "rmdir"}
CREER = {"new-item", "ni"}
VIDER = {"clear-content", "clc"}
DIRE = {"write-output", "echo", "write", "write-host"}
COMPTER = {"measure-object", "measure"}
TAIRE = {"out-null"}
LANCER = {"start-process", "saps", "start"}
EVALUER = {"invoke-expression", "iex"}
COQUILLES = {"powershell", "pwsh"}

# Paramètres qui prennent une valeur (le mot suivant).
A_VALEUR = {"-path", "-literalpath", "-lp", "-pspath", "-destination", "-value", "-encoding",
            "-pattern", "-filter", "-include", "-exclude", "-totalcount", "-head", "-first",
            "-tail", "-last", "-readcount", "-delimiter", "-stream", "-name", "-newname",
            "-itemtype", "-filepath", "-argumentlist", "-args", "-workingdirectory",
            "-inputobject", "-width", "-credential", "-type", "-skip", "-property",
            "-expandproperty", "-redirectstandardoutput", "-redirectstandarderror",
            "-redirectstandardinput", "-windowstyle", "-verb", "-context", "-header"}
_CHEMIN = ("-path", "-literalpath", "-lp", "-pspath", "-filepath")


def _params(mots):
    """(positionnels, {param: [valeurs]}, {interrupteurs}) ; `-Path:x` compris."""
    pos, val, sw, i = [], {}, set(), 0
    while i < len(mots):
        m = mots[i]
        if len(m) > 1 and m[0] == "-" and re.match(r"^-[A-Za-z]", m):
            nom, deux, reste = m.partition(":")
            nom = nom.lower()
            if deux:
                val.setdefault(nom, []).append(reste)
            elif nom in A_VALEUR and i + 1 < len(mots):
                val.setdefault(nom, []).append(mots[i + 1])
                i += 1
            else:
                sw.add(nom)
        else:
            pos.append(m)
        i += 1
    return pos, val, sw


def _premier(val, noms):
    for n in noms:
        if val.get(n):
            return val[n][0]
    return None


def _q(x):
    return shlex.quote(x.replace("\\", "/"))


def _cmd_bash(nom, mots, prof):
    """La forme Bash d'une commande PowerShell (nom en minuscules, sans `.exe`)."""
    pos, val, sw = _params(mots)
    chemins = pos + sum((val.get(n, []) for n in _CHEMIN), [])
    if nom in LIRE:
        return "cat " + " ".join(_q(c) for c in chemins)
    if nom in CHERCHER:
        motif = _premier(val, ("-pattern",))
        fichiers = list(chemins)
        if motif is None and pos:
            motif = pos[0]
            fichiers = pos[1:] + sum((val.get(n, []) for n in _CHEMIN), [])
        drapeau = "-q " if "-quiet" in sw else ""
        return "grep %s%s %s" % (drapeau, _q(motif or ""), " ".join(_q(c) for c in fichiers))
    if nom in ECRIRE:
        cible = _premier(val, _CHEMIN) or (pos[0] if pos else "")
        a = "-a " if nom in AJOUTER or "-append" in sw else ""
        return "tee %s%s > /dev/null" % (a, _q(cible)) if cible else "cat > /dev/null"
    if nom in COPIER or nom in DEPLACER:
        src = _premier(val, _CHEMIN) or (pos[0] if pos else "")
        reste = [p for p in pos if p != src]
        dst = _premier(val, ("-destination",)) or (reste[0] if reste else ".")
        return "%s %s %s" % ("cp" if nom in COPIER else "mv", _q(src), _q(dst))
    if nom in RENOMMER:
        src = _premier(val, _CHEMIN) or (pos[0] if pos else "")
        reste = [p for p in pos if p != src]
        dst = _premier(val, ("-newname",)) or (reste[0] if reste else "")
        return "mv %s %s" % (_q(src), _q(dst))
    if nom in EFFACER:
        return "rm " + " ".join(_q(c) for c in chemins)
    if nom in CREER:
        cible = chemins[:1] + val.get("-name", [])
        return "touch " + _q("/".join(cible)) if cible else "true"
    if nom in VIDER:
        return "truncate -s 0 " + " ".join(_q(c) for c in chemins)
    if nom in DIRE:
        return "echo " + " ".join(_q(p) for p in pos)
    if nom in COMPTER:
        return "wc -l"
    return None


def _deplie_lancement(nom, mots, prof, variables):
    """`Start-Process`, `iex`, `powershell -c`, `cmd /c` : le texte qu'ils lancent,
    en PowerShell, ou None."""
    if nom in LANCER:
        pos, val, _ = _params(mots)
        prog = _premier(val, ("-filepath",)) or (pos[0] if pos else "")
        args = val.get("-argumentlist", []) + val.get("-args", [])
        args += pos[1:] if pos and prog == pos[0] else pos
        return " ".join([_ps_q(prog)] + [a if " " in a and len(args) == 1 else _ps_q(a)
                                         for a in args])
    if nom in EVALUER:
        return " ".join(mots)
    if nom in COQUILLES:
        for k, m in enumerate(mots):
            b = m.lower()
            if b in ("-e", "-ec") or (len(b) >= 4 and "-encodedcommand".startswith(b)):
                if k + 1 >= len(mots):
                    return None
                try:
                    return base64.b64decode(mots[k + 1]).decode("utf-16-le")
                except (ValueError, UnicodeDecodeError):
                    return None
            if b == "-c" or (len(b) >= 3 and "-command".startswith(b)):
                return " ".join(mots[k + 1:])
        return None
    if nom == "cmd":
        for k, m in enumerate(mots):
            if m.lower() in ("/c", "/k", "/r"):
                return " ".join(mots[k + 1:])
        return None
    return None


def _ps_q(x):
    return "'" + x.replace("'", "''") + "'"


_NET = re.compile(r"\[\s*(?:system\.)?io\.(file|streamreader|filestream)\s*\]\s*::\s*(\w+)"
                  r"\s*\(\s*(['\"])(.*?)\3(?:\s*,\s*(['\"])(.*?)\5)?", re.I | re.S)


def _net(texte):
    """Les lectures et écritures .NET (`[IO.File]::ReadAllText('x')`…), en Bash."""
    out = []
    for m in _NET.finditer(texte):
        classe, meth, a, b = m.group(1).lower(), m.group(2).lower(), m.group(4), m.group(6)
        if classe != "file" or meth.startswith(("read", "open")):
            out.append("cat " + _q(a))
        elif meth.startswith(("write", "append", "create")):
            out.append("tee %s > /dev/null" % _q(a))
        elif meth == "delete":
            out.append("rm " + _q(a))
        elif meth in ("copy", "move", "replace") and b:
            out.append("%s %s %s" % ("mv" if meth != "copy" else "cp", _q(a), _q(b)))
    return out


# ── l'assemblage ─────────────────────────────────────────────────────────

_REDIR = {">": ">", ">>": ">>", "2>": "2>", "2>>": "2>>", "*>": "&>", "*>>": "&>>"}
_COUPE = {";", "\n", "&&", "||", "(", ")", "$(", "@(", "@{", "{", "}"}


def _traduit(texte, prof, variables):
    if prof > 4:
        return []
    jetons = _lex(texte)
    lignes = _net(texte)
    pipeline, commande, capture_prof, pile = [], [], None, 0
    captures = []           # profondeurs où une affectation capture

    def ferme_commande():
        if commande:
            pipeline.append(list(commande))
            del commande[:]

    attente = []            # la variable d'une affectation en cours

    def ferme_pipeline(capte):
        ferme_commande()
        if attente:
            # `$x = 'litéral'` (un seul mot) : la variable est connue.
            seul = pipeline[0] if len(pipeline) == 1 else []
            if len(seul) == 1 and isinstance(seul[0], Mot) and (
                    seul[0].q or not seul[0].v.startswith(("$", "-"))):
                variables[attente[0]] = _deplie(seul[0], variables)
            del attente[:]
        if pipeline:
            b = _pipeline_bash(pipeline, prof, variables)
            if b:
                lignes.append("_=$( %s )" % b if capte else b)
        del pipeline[:]

    debut = True
    for t in jetons:
        if isinstance(t, str):
            if t == "|":
                ferme_commande()
                continue
            if t == ",":
                continue
            if t in _REDIR or t == "2>&1":
                commande.append(t)
                continue
            if t == "&":
                if commande:                # `&` en fin : arrière-plan, une coupure
                    ferme_pipeline(bool(captures))
                    debut = True
                continue                     # `&` en tête : l'opérateur d'appel
            # une coupure
            ferme_pipeline(bool(captures))
            if t in ("(", "$(", "@(", "@{", "{"):
                pile += 1
            elif t in (")", "}"):
                pile = max(0, pile - 1)
                while captures and captures[-1] > pile:
                    captures.pop()
            if t in (";", "\n", "&&", "||"):
                while captures and captures[-1] >= pile:
                    captures.pop()
            debut = True
            continue
        # un mot
        if debut and not commande and t.v.startswith("$") and t.q == "":
            commande.append(t)
            continue
        if (len(commande) == 1 and isinstance(commande[0], Mot) and commande[0].v.startswith("$")
                and t.v in ("=", "+=") and not pipeline):
            del attente[:]
            attente.append(commande[0].v[1:].strip("{}").lower())
            del commande[:]
            captures.append(pile)
            continue
        commande.append(t)
        debut = False
    ferme_pipeline(bool(captures))
    return lignes


def _pipeline_bash(pipeline, prof, variables):
    morceaux, taire = [], False
    for brut in pipeline:
        mots, redir, k = [], [], 0
        while k < len(brut):
            x = brut[k]
            if isinstance(x, str) and (x in _REDIR or x == "2>&1"):
                if x == "2>&1":
                    redir.append("2>&1")
                elif k + 1 < len(brut) and isinstance(brut[k + 1], Mot):
                    cible = _deplie(brut[k + 1], variables)
                    cible = "/dev/null" if cible.lower() == "$null" else cible
                    redir.append("%s %s" % (_REDIR[x], _q(cible)))
                    k += 1
                k += 1
                continue
            if isinstance(x, Mot):
                mots.append(_deplie(x, variables))
            k += 1
        if not mots:
            if redir and morceaux:
                morceaux[-1] += " " + " ".join(redir)
            continue
        tete = mots[0].replace("\\", "/").rsplit("/", 1)[-1]
        nom = tete.lower()
        nom = nom[:-4] if nom.endswith(".exe") else nom
        if nom in TAIRE:
            taire = True
            continue
        interieur = _deplie_lancement(nom, mots[1:], prof, variables)
        if interieur is not None:
            sous = _traduit(interieur, prof + 1, dict(variables))
            b = "; ".join(sous) if sous else "true"
        else:
            b = _cmd_bash(nom, mots[1:], prof)
            if b is None:
                b = " ".join(_q(m) for m in [nom if re.match(r"^[\w.-]+$", nom) else tete]
                             + mots[1:])
        if redir:
            b += " " + " ".join(redir)
        morceaux.append(b)
    if not morceaux:
        return ""
    texte = " | ".join(morceaux)
    if taire:
        texte += " > /dev/null"
    return texte


def en_bash(cmd):
    """La commande PowerShell, dans la forme Bash que les gardes jugent. Jamais
    d'exception : une ligne illisible rend son texte, barres inverses tournées."""
    if not isinstance(cmd, str):
        return ""
    try:
        lignes = _traduit(cmd, 0, {})
    except (RecursionError, ValueError, IndexError):
        return cmd.replace("\\", "/")
    return "\n".join(l for l in lignes if l.strip())


def lance(prog, args):
    """Le texte PowerShell (ou `cmd`) que lance `prog args` — `powershell -c X`,
    `pwsh -EncodedCommand B64`, `cmd /c X` —, ou None."""
    nom = prog.replace("\\", "/").rsplit("/", 1)[-1].lower()
    nom = nom[:-4] if nom.endswith(".exe") else nom
    try:
        return _deplie_lancement(nom, list(args), 0, {})
    except (ValueError, IndexError):
        return None


def dans_bash(cmd):
    """Les scripts PowerShell lancés depuis une commande Bash (`powershell -c "…"`,
    `pwsh -Command …`, `-EncodedCommand`)."""
    if not isinstance(cmd, str) or not re.search(r"powershell|pwsh", cmd, re.I):
        return []
    try:
        lex = shlex.shlex(cmd.replace("\\", "/"), posix=True, punctuation_chars=True)
        lex.whitespace_split = True
        lex.commenters = ""
        jetons = list(lex)
    except ValueError:
        return []
    out, k = [], 0
    while k < len(jetons):
        nom = jetons[k].rsplit("/", 1)[-1].lower()
        nom = nom[:-4] if nom.endswith(".exe") else nom
        if nom in COQUILLES:
            fin = k + 1
            while fin < len(jetons) and jetons[fin] not in ("&&", "||", ";", "|", "&", "(", ")"):
                fin += 1
            mots = jetons[k + 1:fin]
            x = _deplie_lancement(nom, mots, 0, {})
            if x:
                out.append(x)
            k = fin
            continue
        k += 1
    return out
