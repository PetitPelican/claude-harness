# -*- coding: utf-8 -*-
"""LE RELECTEUR — un juge qui n'a pas écrit ce qu'il relit.

Port de `harnais/src/relecture.rs` (Rust, 0.12.8).

Aucun des quatre systèmes étudiés le 09/09/2026 n'a de juge du fond qui se
déclenche tout seul. ECC énonce le principe mieux que nous — « le relecteur
n'a jamais écrit le code qu'il relit, c'est ce qui élimine le biais
d'auteur » — et ne le câble pas : sa commande de revue relit dans le fil qui
vient d'écrire. mattpocock le dit aussi — « un même contexte qui se relit
lui-même n'est pas une relecture, c'est du biais de confirmation » — et sa
compétence d'implémentation appelle la revue dans sa propre session.

Ils ont la doctrine, nous avons la gâchette : un hook de fin de tour
déterministe. Ce programme est ce qu'il déclenche.

LA BARRIÈRE N'EST PAS UNE PERMISSION, C'EST L'IGNORANCE. Le juge reçoit
l'affirmation, ce qui l'établit et sa vérification. Rien du raisonnement qui
y a mené. Il ne peut pas confirmer ce qu'il n'a pas vu.
"""
import os
import re
import subprocess
import sys
import time

import socle

# Plafond journalier. Le reproche que mattpocock fait à sa propre revue est
# qu'elle s'appelle elle-même : « un rapport a atteint plus de 50 agents ».
# Ici le nombre d'ouvriers lancés dans la journée est borné, point.
PLAFOND_JOUR = 12

# Un seul ouvrier à la fois. Le verrou porte l'heure de pose : un verrou
# oublié par un processus tué ne doit pas bloquer le dispositif pour toujours.
VERROU_PERIME_S = 900

# Le modèle du juge. Le socle de la machine impose sonnet par défaut pour tout
# ce qui n'est pas l'agent lui-même ; un autre modèle demande une consigne.
MODELE = "claude-sonnet-5"

# `harnais relis` (lot 6) : un diff plus long se relit en morceaux (`-- CHEMIN`),
# et un juge qui ne répond pas rend la main avant le délai d'un contrôle d'étape
# (`parcours.DELAI_S`, 600 s).
DIFF_MAX = 120000
DELAI_JUGE_S = 480

# `str::trim` du Rust : les caractères White_Space d'Unicode. `str.strip()`
# retirerait aussi \x1c à \x1f, que le Rust laisse.
_BLANCS = "\t\n\x0b\x0c\r \x85\xa0        " \
          "        　"


def _trim(s):
    return s.strip(_BLANCS)


def _lignes(t):
    """`str::lines` du Rust : coupe sur `\\n`, retire un `\\r` qui précède le
    `\\n`, et ne compte pas de ligne vide après le dernier `\\n`."""
    parts = t.split("\n")
    fin = parts.pop()
    out = [p[:-1] if p.endswith("\r") else p for p in parts]
    if fin != "":
        out.append(fin)
    return out


def _u64(s):
    """`str::parse::<u64>` : chiffres ASCII, un `+` facultatif, pas de débordement."""
    if re.fullmatch(r"\+?[0-9]+", s) is None:
        return None
    v = int(s)
    return v if v < 2 ** 64 else None


def maintenant():
    return int(time.time())


def jour():
    # Pas de dépendance pour une date : le compteur journalier n'a besoin que
    # d'une clé qui change chaque jour, pas d'un calendrier.
    return "%d" % (maintenant() // 86400)


def decoupe(t):
    """Lecture d'un fichier « clé: valeur » suivi de sections `--- nom ---`.
    Format volontairement lisible à l'œil : une demande de relecture doit
    pouvoir être ouverte et comprise sans outil."""
    tetes, sections = {}, {}
    courante, tampon = "", ""
    for l in _lignes(t):
        n = _trim(l)
        if n.startswith("--- ") and n.endswith(" ---"):
            if courante != "":
                sections[courante] = _trim(tampon)
            courante = _trim(n[4:len(n) - 4])
            tampon = ""
        elif courante == "":
            if ":" in n:
                k, v = n.split(":", 1)
                tetes[_trim(k)] = _trim(v)
        else:
            tampon += l + "\n"
    if courante != "":
        sections[courante] = _trim(tampon)
    return tetes, sections


def _majuscule_ascii(s):
    # `char::to_ascii_uppercase` : « é » reste « é » (`str.upper()` en ferait « É »).
    return "".join(chr(ord(c) - 32) if "a" <= c <= "z" else c for c in s)


def _apres_octets(s, n):
    # `s[n.min(s.len())..]` du Rust : l'index est en OCTETS UTF-8.
    return _trim(s.encode("utf-8")[n:].decode("utf-8", "replace"))


def normalise(sortie):
    """Le jeu fermé. Toute réponse qui n'y entre pas devient INSUFFISANT — jamais
    CONFIRME. Un juge qu'on ne comprend pas ne vaut pas un accord."""
    brut = _trim(sortie)
    premiere = ""
    for l in _lignes(brut):
        if _trim(l) != "":
            premiere = _trim(l)
            break
    haut = _majuscule_ascii(premiere)
    # On retire les accents des trois mots attendus plutôt que d'espérer que le
    # modèle les pose : « CONFIRMÉ » et « CONFIRME » doivent valoir pareil.
    sans = haut.replace("É", "E").replace("È", "E")
    if sans.startswith("CONFIRME"):
        return "CONFIRME"
    elif sans.startswith("CONTREDIT"):
        return "CONTREDIT " + _apres_octets(premiere, 9)
    elif sans.startswith("INSUFFISANT"):
        return "INSUFFISANT " + _apres_octets(premiere, 11)
    else:
        # LE POINT LE PLUS IMPORTANT DU PROGRAMME. Un juge muet, coupé,
        # hors-sujet ou bavard n'est PAS un accord. C'est la même règle que
        # MUET pour les vérifications : un contrôle qui n'aboutit pas ne se lit
        # jamais comme un constat confirmé.
        return ("INSUFFISANT le relecteur n'a pas rendu un verdict lisible (%s)"
                % premiere[:80])


def invite(criteres, demande):
    return (
        "Tu es un relecteur. Tu n'as PAS écrit ce qui suit et tu n'as accès à "
        "rien d'autre que ce message : ni la conversation, ni le dépôt, ni le "
        "raisonnement qui a mené à cette affirmation.\n\n"
        "Tes critères, que tu ne peux pas modifier :\n\n" + criteres + "\n\n"
        "=== CE QUE TU DOIS JUGER ===\n\n" + demande + "\n\n=== FIN ===\n\n"
        "Réponds par UNE SEULE LIGNE, commençant par exactement l'un de ces trois "
        "mots : CONFIRME, ou CONTREDIT suivi du motif en une phrase, ou INSUFFISANT "
        "suivi de ce qui manque. Aucun préambule, aucune explication au-delà de cette "
        "ligne. Dans le doute, INSUFFISANT."
    )


def _erreur_io(e):
    # Le texte de `io::Error` du Rust : « No such file or directory (os error 2) ».
    return "%s (os error %s)" % (e.strerror or "erreur", e.errno)


def executable():
    """Le CLI `claude`, ou None. Celui du PROCESSUS d'abord (`CLAUDE_CODE_EXECPATH`,
    posé par Claude Code pour ses crochets et son shell) : sous Windows il n'est ni
    dans le PATH ni dans `~/.local/bin` — mesuré le 21/12/2026, le juge n'aurait
    jamais pu démarrer. Puis `~/.local/bin/claude` : sur macOS, `claude` est une
    fonction zsh qui casse hors d'un shell interactif, on appelle le binaire. Puis
    le PATH."""
    import shutil
    local = os.path.join(socle.maison(), ".local", "bin", "claude")
    for c in (os.environ.get("CLAUDE_CODE_EXECPATH"), local + ".exe", local):
        if c and os.path.isfile(c):
            return c
    return shutil.which("claude")


def modele():
    """Le modèle du forfait du poste (décision du 04/12/2026 : les sous-agents
    prennent celui du forfait), `MODELE` quand le forfait est inconnu."""
    import sous_agent
    return sous_agent.MODELE_DU_FORFAIT.get(sous_agent.forfait(), MODELE)


def _lance(argv, texte, cwd, env, delai):
    """Le seul appel au juge — remplacé dans les essais."""
    r = subprocess.run(argv, input=texte.encode("utf-8"), cwd=cwd, env=env,
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=delai)
    return r.returncode, r.stdout.decode("utf-8", "replace")


def juge_brut(invite_, delai=DELAI_JUGE_S):
    """`(verdict normalisé, réponse entière, lancé)` — `lancé` faux quand aucun juge
    n'a tourné (il ne compte pas au plafond du jour). Jamais une erreur silencieuse : un
    échec d'exécution est un INSUFFISANT explicite.

    L'invite passe par l'ENTRÉE, jamais en argument : la ligne de commande de
    Windows s'arrête à 32 767 caractères, et un diff les dépasse vite. Le juge
    tourne dans un dépôt git VIDE et neuf, sans outil, sans serveur MCP, sans les
    réglages de l'utilisateur ni aucun CLAUDE.md — la barrière, c'est l'ignorance.
    Mesuré le 21/12/2026 : lancé dans le dossier temporaire (qui est, sur ce
    poste, sous un dépôt git), il recevait le CLAUDE.md de la machine et la
    mémoire rattachée à ce dépôt ; un dépôt neuf est sa propre racine, donc sans
    mémoire, et `CLAUDE_CODE_DISABLE_CLAUDE_MDS` coupe les CLAUDE.md (« AUCUNE »
    au lieu d'une citation). `--bare` couperait tout, mais n'accepte qu'une clé
    d'API : le poste se connecte par abonnement. `HARNAIS_JUGE` fait taire les
    crochets de l'agent chez lui (10/09). CLAUDE_CONFIG_DIR est retiré : le
    socle interdit de le poser."""
    import tempfile
    claude = executable()
    if claude is None:
        v = "INSUFFISANT le relecteur n'a pas pu être lancé (claude introuvable)"
        return v, v, False
    env = dict(os.environ)
    env.pop("CLAUDE_CONFIG_DIR", None)
    # Le dossier de l'agent ne le suit pas : rien ne doit lui permettre de
    # retrouver le projet.
    env.pop("CLAUDE_PROJECT_DIR", None)
    env["HARNAIS_JUGE"] = "1"
    env["CLAUDE_CODE_DISABLE_CLAUDE_MDS"] = "1"
    neutre = None
    try:
        neutre = tempfile.mkdtemp(prefix="harnais-juge-")
        # SANS SON PROPRE DÉPÔT, PAS DE JUGE : le dossier temporaire peut être sous
        # un dépôt (c'est le cas sur ce poste), et le juge y prendrait sa mémoire.
        try:
            g = subprocess.run(["git", "init", "-q", neutre], stdin=subprocess.DEVNULL,
                               capture_output=True, timeout=30)
            rc_init = g.returncode
        except subprocess.TimeoutExpired:
            rc_init = -1
        if rc_init != 0:
            v = "INSUFFISANT le relecteur n'a pas pu être isolé (git init, code %d)" % rc_init
            return v, v, False
        rc, out = _lance([claude, "-p", "--model", modele(), "--tools", "",
                          "--strict-mcp-config", "--setting-sources", "project,local"],
                         invite_, neutre, env, delai)
    except subprocess.TimeoutExpired:
        v = "INSUFFISANT le relecteur n'a pas répondu en %d s" % delai
        return v, v, True
    except OSError as e:
        v = "INSUFFISANT le relecteur n'a pas pu être lancé (%s)" % _erreur_io(e)
        return v, v, False
    finally:
        if neutre is not None:
            _efface(neutre)
    if rc == 0:
        return normalise(out), out, True
    v = "INSUFFISANT le relecteur n'a pas abouti (code %d)" % (rc if rc >= 0 else -1)
    return v, v, True


def _efface(d):
    """Le dossier du juge, `.git` compris (lecture seule sous Windows). Un reste
    se dit, il ne bloque pas : c'est un dossier du temporaire."""
    import shutil
    import stat

    def reprend(f, p, _):
        os.chmod(p, stat.S_IWRITE)
        f(p)
    try:
        if sys.version_info >= (3, 12):
            shutil.rmtree(d, onexc=reprend)
        else:
            shutil.rmtree(d, onerror=reprend)
    except OSError as e:
        sys.stderr.write("relecture : dossier du juge laissé (%s) : %s\n" % (d, _erreur_io(e)))


def juge(invite_, delai=DELAI_JUGE_S):
    """Le verdict seul (les demandes de la fin de tour)."""
    return juge_brut(invite_, delai)[0]


def _lire(p):
    try:
        with open(p, "rb") as f:
            return f.read().decode("utf-8")
    except (OSError, UnicodeDecodeError):
        return None


def criteres(nom="criteres-relecture.md"):
    """LES CRITÈRES SONT LIVRÉS, JAMAIS ÉCRITS PAR L'AGENT — et il faut donc les
    trouver là où ils sont livrés, pas là où l'agent écrit. Deux endroits, dans
    cet ordre : le dossier du plugin quand on tourne en plugin, et **à côté du
    programme** sinon — c'est le cas du CTO, qui appelle le programme par son
    chemin sans passer par le plugin. Sans cette seconde adresse, le relecteur
    se serait tu pour toujours chez lui, en annonçant « critères introuvables ».

    « À côté du programme » : le lanceur (`bin/`) et la racine du dépôt, comme
    le binaire Rust cherchait à côté de lui et dans son parent.

    Ce qu'on NE cherche PAS : le dossier d'état de l'agent. Y mettre les
    critères reviendrait à laisser celui qu'on juge écrire les conditions de son
    acceptation. La barrière n'est pas un droit de fichier — le dépôt
    m'appartient — c'est que les changer laisse une trace dans l'historique."""
    cands = []
    r = socle.livre()
    if r is not None:
        cands.append(os.path.join(r, nom))
    racine = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    cands.append(os.path.join(racine, "bin", nom))
    cands.append(os.path.join(racine, nom))
    for c in cands:
        t = _lire(c)
        if t is not None and _trim(t) != "":
            return t
    return ""


def compteur_jour(dossier):
    f = os.path.join(dossier, ".compteur")
    j = jour()
    vu, n = "", 0
    t = _lire(f)
    if t is not None:
        t = _trim(t)
        if " " in t:
            a, b = t.split(" ", 1)
            vu = a
            v = _u64(b)
            n = v if v is not None else 0
    if vu != j:
        n = 0
    return j, n


def _ecrire(p, texte):
    try:
        with open(p, "w", encoding="utf-8", newline="") as f:
            f.write(texte)
        return True
    except OSError:
        return False


def _supprimer(p):
    try:
        os.remove(p)
    except OSError:
        pass


def main(args):
    dossier = os.path.join(socle.socle(), "relecture")
    try:
        os.makedirs(dossier, exist_ok=True)
    except OSError:
        return  # fail-open : un relecteur qui empêche de travailler est pire que pas de relecteur
    sec = "--sec" in args

    # ── un seul ouvrier à la fois ─────────────────────────────────────────
    verrou = os.path.join(dossier, ".verrou")
    t = _lire(verrou)
    if t is not None:
        pose = _u64(_trim(t))
        pose = pose if pose is not None else 0
        if max(maintenant() - pose, 0) < VERROU_PERIME_S:
            print("un relecteur tourne déjà")
            return

    try:
        attente = sorted(
            os.path.join(dossier, nom) for nom in os.listdir(dossier)
            if os.path.splitext(nom)[1] == ".demande")
    except OSError:
        attente = []
    if not attente:
        print("rien à relire")
        return

    j, n = compteur_jour(dossier)
    if n >= PLAFOND_JOUR:
        print("plafond journalier atteint (%d relectures)" % n)
        return

    crit = criteres()
    if _trim(crit) == "":
        # SANS CRITÈRES, PAS DE JUGEMENT. On ne se rabat pas sur « le bon sens
        # du modèle » : c'est précisément ce que les critères remplacent.
        print("critères introuvables — aucune relecture (et c'est voulu)")
        return

    _ecrire(verrou, str(maintenant()))
    faits = 0
    for d in attente[:PLAFOND_JOUR - n]:
        brut = _lire(d)
        if brut is None:
            continue
        tetes, _ = decoupe(brut)
        # ON NE RELIT JAMAIS UNE RELECTURE. Une demande qui porterait un verdict
        # serait une revue de revue — le chemin par lequel mattpocock est monté
        # à cinquante agents.
        if "verdict_relecteur" in tetes:
            _supprimer(d)
            continue
        if sec:
            verdict = "CONFIRME (simulation, aucun juge lancé)"
        else:
            verdict = juge(invite(crit, brut))
        cible = os.path.splitext(d)[0] + ".verdict"
        _ecrire(cible, "verdict_relecteur: %s\nrendu_le: %d\nsur: %s\n"
                % (verdict, maintenant(), tetes.get("id", "?")))
        _supprimer(d)
        faits += 1
        print("%s → %s" % (os.path.basename(d), verdict))
        sys.stdout.flush()
    _ecrire(os.path.join(dossier, ".compteur"), "%s %d" % (j, n + faits))
    _supprimer(verrou)


# ── `harnais relis` : LA RELECTURE DU CODE À CONTEXTE NEUF (lot 6, 21/12/2026) ──
#
# L'étape « Contre-expertise » des parcours de code disait « contrôle : aucun
# (relecture) » : rien ne vérifiait qu'elle avait eu lieu, ni par qui. Et le juge
# ci-dessus n'avait jamais servi sur le poste — mesuré le 21/12/2026 : aucune
# ligne `?constat` dans aucune todo, aucune demande, aucun verdict. `relis` le
# met au service du parcours : c'est le CONTRÔLE de l'étape, lancé par l'agent
# (`harnais parcours controle`), qui écrit la preuve si le juge confirme.
#
# Le juge reçoit le diff, la section du parcours (ce que le changement devait
# faire) et ses critères livrés — rien de la conversation. Synchrone : l'agent
# attend son verdict, c'est le but de l'étape.

def _git_relis(depot, *a):
    try:
        o = subprocess.run(["git", "-C", depot, "-c", "core.quotepath=off"] + list(a),
                           stdin=subprocess.DEVNULL, capture_output=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired):
        return 1, ""
    return o.returncode, o.stdout.decode("utf-8", "replace")


def _parcours_de(todo):
    """La première section « Parcours » de la todo, ou None."""
    if not todo:
        return None
    import parcours
    t = _lire(todo)
    if t is None:
        return None
    lignes = t.replace("\r\n", "\n").split("\n")
    secs = parcours.sections_parcours(lignes)
    if not secs:
        return None
    a, b = secs[0]
    return "\n".join(lignes[a:b]).strip()


def _todo_du(depot):
    """La todo de l'agent dont `depot` est le dossier, ou None."""
    import briefing
    import memoire
    try:
        return os.path.join(briefing.mind_de(depot, memoire.resous(depot)), "todo.md")
    except (OSError, ValueError, TypeError) as e:
        sys.stderr.write("relis : todo introuvable pour %s (%s)\n" % (depot, e))
        return None


def invite_code(crit, ce_qu_il_fallait, diff, non_suivis):
    return (
        "Tu es un relecteur de code. Tu n'as PAS écrit ce changement et tu n'as accès "
        "à rien d'autre que ce message : ni la conversation, ni le dépôt, ni le "
        "raisonnement de son auteur.\n\n"
        "Tes critères, que tu ne peux pas modifier :\n\n" + crit + "\n\n"
        "=== CE QUE LE CHANGEMENT DEVAIT FAIRE ===\n\n" + ce_qu_il_fallait + "\n\n"
        "=== LE CHANGEMENT (git diff) ===\n\n" + diff + "\n"
        + ("\nFichiers neufs non suivis, NON fournis : %s\n" % ", ".join(non_suivis)
           if non_suivis else "")
        + "\n=== FIN ===\n\n"
        "Réponds d'abord par UNE ligne commençant par exactement l'un de ces trois mots : "
        "CONFIRME, ou CONTREDIT suivi du défaut principal en une phrase, ou INSUFFISANT "
        "suivi de ce qui manque. Puis au plus dix lignes « - fichier:ligne — retour », "
        "les plus graves d'abord. Aucun préambule."
    )


def relis(args):
    """`harnais relis [--base REF] [--todo FICHIER] [--depot DOSSIER] [-- CHEMIN…]`.

    Relit ce qui a changé depuis `REF` (sa base commune avec HEAD), commité ou
    non ; sans `--base`, ce qui n'est pas commité. Code 0 : CONFIRME. 1 : le juge
    contredit, ou ne peut pas juger. 2 : rien n'a été relu (rien à relire, trop
    long, plafond du jour, erreur d'usage)."""
    args = list(args)
    chemins = []
    if "--" in args:
        k = args.index("--")
        chemins, args = args[k + 1:], args[:k]
    opts = {}
    for o in ("--base", "--todo", "--depot"):
        if o in args:
            k = args.index(o)
            if k + 1 >= len(args):
                print("relis : %s attend une valeur" % o)
                return 2
            opts[o] = args[k + 1]
            del args[k:k + 2]
    if args:
        print("relis : argument inconnu : %s" % " ".join(args))
        return 2
    depot = os.path.abspath(opts.get("--depot") or os.getcwd())
    point = "HEAD"
    base = opts.get("--base")
    if base:
        rc, mb = _git_relis(depot, "merge-base", base, "HEAD")
        if rc != 0 or not _trim(mb):
            print("relis : base introuvable dans %s : %s" % (depot, base))
            return 2
        point = _trim(mb)
    rc, diff = _git_relis(depot, "diff", "--no-color", "--no-ext-diff", "--no-textconv",
                          point, "--", *chemins)
    if rc != 0:
        print("relis : `git diff` a échoué dans %s" % depot)
        return 2
    rc, autres = _git_relis(depot, "ls-files", "--others", "--exclude-standard", "--", *chemins)
    non_suivis = [x for x in _lignes(autres) if _trim(x)] if rc == 0 else []
    if non_suivis:
        print("relis : non suivis, non relus : %s — `git add` pour les faire relire"
              % ", ".join(non_suivis[:10]) + (", …" if len(non_suivis) > 10 else ""))
    if not _trim(diff):
        print("relis : rien à relire depuis %s — ce n'est pas une relecture faite"
              % (base or "le dernier commit"))
        return 2
    if len(diff) > DIFF_MAX:
        print("relis : diff trop long (%d caractères, %d au plus) — relis par morceaux : "
              "`harnais relis … -- <dossier>`" % (len(diff), DIFF_MAX))
        return 2

    dossier = os.path.join(socle.socle(), "relecture")
    try:
        os.makedirs(dossier, exist_ok=True)
    except OSError as e:
        print("relis : dossier d'état inaccessible (%s)" % _erreur_io(e))
        return 2
    j, n = compteur_jour(dossier)
    if n >= PLAFOND_JOUR:
        print("relis : plafond journalier atteint (%d relectures) — demain, ou une "
              "relecture par un sous-agent, notée dans l'étape" % n)
        return 2
    crit = criteres("criteres-relecture-code.md")
    if _trim(crit) == "":
        print("relis : critères introuvables — aucune relecture (et c'est voulu)")
        return 2
    if "--todo" in opts:
        todo = opts["--todo"]
    elif "--depot" in opts:
        todo = _todo_du(depot)
    else:
        import parcours
        todo = parcours._todo_par_defaut()
    voulu = _parcours_de(todo) or "(aucun parcours en cours : juge le changement pour lui-même)"

    verdict, reponse, lance = juge_brut(invite_code(crit, voulu, diff, non_suivis))
    if lance:
        _ecrire(os.path.join(dossier, ".compteur"), "%s %d" % (j, n + 1))
    try:
        with open(os.path.join(dossier, "relis.log"), "a", encoding="utf-8") as h:
            h.write("%s\t%s\t%s\t%s\n" % (time.strftime("%Y-%m-%d %H:%M:%S"), depot,
                                          base or "HEAD", verdict[:120]))
    except OSError as e:
        sys.stderr.write("relis : journal non écrit (%s)\n" % _erreur_io(e))
    print("relis : %s" % verdict)
    retours = [l.strip() for l in _lignes(reponse)[1:] if l.strip().startswith("-")][:10]
    for r in retours:
        print("  " + r[:300])
    return 0 if verdict == "CONFIRME" else 1
