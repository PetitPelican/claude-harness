# -*- coding: utf-8 -*-
"""LE POINT D'ENTRÉE — `harnais <sous-commande>`, le même contrat que le programme d'avant.

Ce fichier doit rester LISIBLE par un Python ancien (pas de `match`, pas de
`X | Y` dans les annotations) : sa première tâche est de dire « trop vieux »
plutôt que de mourir sur une erreur de syntaxe que rien n'explique.

Les modules se chargent À LA DEMANDE. Un hook qui sort tôt (la plupart des
commandes Bash n'ont rien à garder) ne doit jamais payer l'import d'un module
qu'il n'utilisera pas : Python démarre en 14 ms, chaque import en ajoute.
"""
import sys

MINIMUM = (3, 9)
# Les hooks qui REFUSENT quand ils sont absents rendent 2 ; tous les autres 1.
_REFUSE = ("mind-guard", "consignes", "production", "coffre", "sous-agent", "garde-commande",
           "contournement")


def _trop_vieux(sous):
    sys.stderr.write(
        "harnais : Python %d.%d trouve, il faut %d.%d au moins — les gardes du paquet "
        "ne partent pas. Mettre Python a jour (macOS : brew install python · Windows : "
        "winget install Python.Python.3.13).\n" % (sys.version_info[0], sys.version_info[1],
                                                    MINIMUM[0], MINIMUM[1]))
    sys.exit(2 if sous in _REFUSE else 1)


# (module, fonction, façon de l'appeler)
#   stdin : la charge JSON du hook, lue sur l'entrée standard, passée en texte
#   args  : la liste des arguments, sans le nom de la sous-commande
#   code  : comme `args`, mais la fonction rend le code de sortie
#   stdin-code : comme `stdin`, mais la fonction rend le code de sortie
TABLE = {
    "garde-commande": ("garde_commande", "main", "stdin-code"),
    "usage":         ("usage", "main", "stdin"),
    "refus-auto":    ("refus_auto", "main", "stdin"),
    "journal":       ("journal", "main", "stdin"),
    "attente":       ("attente", "main", "stdin"),
    "briefing":      ("briefing", "main", "stdin"),
    "projets":       ("projets", "main", "stdin"),
    "mind-guard":    ("mind_guard", "main", "stdin"),
    "consignes":     ("consignes", "main", "stdin"),
    "contournement": ("contournement", "main", "stdin"),
    "laissez-passer-contournement": ("contournement", "laissez_passer", "code"),
    "production":    ("production", "main", "stdin"),
    "laissez-passer": ("production", "laissez_passer", "code"),
    "coffre":        ("coffre", "main", "stdin"),
    "coffre-temoin": ("coffre", "temoin", "stdin"),
    "artefacts":     ("artefacts", "main", "stdin"),
    "artefacts-releve": ("artefacts", "apres", "stdin"),
    "taches":        ("taches", "main", "stdin"),
    "sous-agent":    ("sous_agent", "main", "stdin"),
    "laissez-passer-lot": ("sous_agent", "laissez_passer", "code"),
    "ouverture":     ("ouverture", "main", "stdin"),
    "questions":     ("questions", "main", "stdin"),
    "accuse":        ("accuse", "main", "stdin"),
    "envoi":         ("envoi", "main", "stdin"),
    "rafale":        ("rafale", "main", "stdin"),
    "blocage":       ("blocage", "main", "stdin"),
    "droits":        ("droits", "main", "stdin"),
    "carnet":        ("carnet", "main", "args"),
    "carnet-essai":  ("carnet", "essai", "args"),
    "equipe-amorce": ("carnet", "amorce_cli", "code"),
    "memoire":       ("memoire", "main", "args"),
    "resolution":    ("memoire", "resolution_json", "code"),
    "todo-blocs":    ("attente", "todo_blocs", "code"),
    "parcours":      ("parcours", "main", "code"),
    "curateur":      ("curateur", "main", "code"),
    "relecture":     ("relecture", "main", "args"),
    "relis":         ("relecture", "relis", "code"),
    "diagnostic":    ("diagnostic", "main", "args"),
    "adopte":        ("adopte", "main", "code"),
    "menage":        ("menage", "main", "code"),
    "atelier-monte": ("atelier", "main", "code"),
    "equipe":        ("equipe", "main", "code"),
    "equipe-vue":    ("vue", "main", "code"),
    "brain-migre":   ("migration", "main", "code"),
    "mise-a-niveau": ("niveau", "main", "code"),
    "demenage":      ("demenage", "main", "code"),
    "bascule":       ("bascule", "main", "code"),
    "versions":      ("versions", "main", "code"),
    "verifie":       ("verifie", "main", "code"),
    "mesure":       ("mesure", "main", "code"),
    "demandes":      ("demandes", "main", "code"),
    "savoir-faire":  ("savoir_faire", "main", "code"),
    "faits":         ("faits", "main", "code"),
    "etat":          ("etat", "main", "code"),
    "decisions":     ("decisions", "main", "code"),
    "leurre":        ("leurre", "main", "code"),
    "catalogue":     ("catalogue", "main", "code"),
    "aligne":        ("aligne", "main", "code"),
    "outils":        ("outils", "main", "code"),
    "repetitions":   ("repetitions", "main", "code"),
    "ecart":         ("ecart", "main", "code"),
    "pbi":           ("pbi", "main", "code"),
    "antigravity-manifeste": ("antigravity", "ecrit", "code"),
}

AIDE = """harnais — le socle agentique

POSER LE HARNAIS SUR UN PROJET — le seul geste à connaître pour démarrer :
  adopte       pose la mémoire du projet et branche le paquet.
               `--go` pour écrire · `--equipe A,B,C [--modeles ops,po,qa] [--code D]` :
               une équipe neuve, un dossier par agent
  brain-migre  déplace une mémoire de l'ancienne organisation vers `brain/`
  mise-a-niveau  amène un projet, mono ou équipe, à la forme actuelle — `--atelier` pour tous
  demenage     passe une équipe `brain/` à « un dossier par agent » (code et mémoire)
               à blanc par défaut · `--apply --agents-arretes`
  equipe-vue   l'état de tous les projets d'un atelier — terminal ou `--html`
  mesure       les chiffres du parc, agent par agent : versions, battement des crochets,
               renvois par garde, mémoire, savoir-faire, parcours · `--json` (0.21.0)
  savoir-faire chaque savoir-faire d'un agent : appels, occasions, réflexe ; utilisé,
               oublié ou sans occasion · `--jours 60` `--json` (0.21.0)
  demandes     les mots que l'humain a tapés dans ce projet, tous agents, le plus récent
               d'abord : la demande d'origine à citer · `--cherche` `--jours` `--json` (0.21.0)
  faits vides  les fiches de faits jamais remplies (gabarits d'adoption, vides) · à blanc
  etat range   l'état au-delà de 40 lignes : ses dernières sections en archive · à blanc
  decisions range  les décisions de plus de 90 jours en archive par année, l'index reste · à blanc
               par défaut · `--go --agents-arretes --projet P` les retire (0.21.0)
  catalogue    les commandes et les savoir-faire de ce paquet, tirés de l'aide et des
               `SKILL.md` — `--json` pour HUD (0.21.2)
  leurre       joue chaque garde sur un cas piégé (refusé) et un cas légitime (passe), par
               la commande que ses crochets déclarent · `--paquet R` pour une version installée
  equipe       passe un projet en équipe, ou lui ajoute un agent
               `--agents A,B` · à blanc par défaut · `--apply`
  atelier-monte  la méthode à la racine, puis le poste du CTO et son harnais
               à blanc par défaut · `--go` · `--racine R --utilisateur P`
  menage       caches à supprimer, résidus et mémoires trop grosses à signaler
               à blanc par défaut · `--apply` · `--racine R` pour un atelier

À LA MAIN, pour comprendre ce que je vois :
  curateur     la mémoire auto de ce projet : ce qui sert, ce qui dort,
               ce qu'un résultat a démenti · `--appliquer` pour ranger
  resolution   où vit la mémoire de ce dossier (JSON complet)
  memoire      la même, restreinte — sert à comparer deux versions
  bascule      bascule un projet d'un canal de hooks à l'autre
  aligne       les agents d'un même dépôt que `claude plugin update` laisse sur l'ancienne
               version, alignés dans le registre · à blanc par défaut · `--go` (0.19.19)
  outils       les outils de l'agent d'après sa fiche de profil : la fiche nomme des types,
               le projet nomme l'outil précis (`.claude/outils.json`), le paquet refuse le
               reste · à blanc par défaut · `--go` · `--types` (0.19.27)
  repetitions  ce que l'agent refait d'une session à l'autre et qui pourrait devenir un
               outil rangé — la forme seulement, jamais le contenu · `--tous` (0.20.6)
  ecart        AVANT.png APRES.png — ce qui change entre deux captures, dit en texte ;
               seules les zones qui changent sont écrites en petites images (0.20.7)
  pbi          carte | cherche | connexion — un rapport Power BI (PBIR) lu en texte : pages,
               visuels, champs, où sert une mesure ; la connexion retrouvée (0.20.8)
  antigravity-manifeste  le manifeste natif d'Antigravity, tiré de celui de Claude Code
               à blanc par défaut · `--go` (0.20.0)
  version      la version du paquet, et l'état du code qui l'a produite
  laissez-passer  « <le oui de l'humain> » — ouvre la Production à l'agent nommé,
               pour la durée réglée ; journalisé
  laissez-passer-lot  « <le oui de l'humain> » — laisse partir, 120 min, les sous-agents
               qui lisent du visuel, par lots de 30 au plus ; journalisé
  laissez-passer-contournement  « <le oui de l'humain> » — 30 min pour un geste que la
               garde des contournements refuse ; la citation est vérifiée dans la
               transcription (ce que l'humain a tapé ou répondu aux boutons) ; journalisé

APPELÉES PAR LE HARNAIS (chacune lit sa charge JSON sur l'entrée standard) :
  usage        PostToolUse/Read — note qu'une note de mémoire a servi ; dit la péremption d'un fait ouvert
  refus-auto   PermissionDenied — note qu'un geste a été refusé par le mode auto
  journal      PostToolUse/Bash — écrit ce qui a été commité
  attente   Stop — ce qui attend le commanditaire, et les gardes
  briefing  SessionStart/UserPromptSubmit — le briefing d'entrée
  projets   UserPromptSubmit — un expert, plusieurs projets : fiche, carnet, bascule
  artefacts PreToolUse/Artifact — reprendre un artefact plutôt qu'en créer un neuf
  artefacts-releve PostToolUse/Artifact — inscrit les artefacts publiés au registre de l'agent
  carnet    lecture du carnet d'équipe (JSON, pour comparer)
  equipe-amorce  crée le carnet d'équipe — appelé UNE fois, à la conversion
  garde-commande PreToolUse/Bash, PowerShell — UN Python pour les gardes des commandes :
               mind-guard, production, coffre, consignes, contournement, rafale,
               envoi, dans cet ordre ;
               le premier refus l'emporte ; refuse lui-même au-delà de 20 s (0.19.22)
  mind-guard PreToolUse/Bash — garde les faits du projet et la déclaration d'état
  consignes  PreToolUse — seuls le CTO, Harness et Archi écrivent un CLAUDE.md (14/10, 18/11)
  contournement PreToolUse/Bash, PowerShell, Edit, Write — pas d'essai affaibli, de
               vérification sautée ou maquillée, d'erreur avalée (0.20.7)
  rafale       PreToolUse/Bash, PowerShell — pas de copie git allégée (--filter), pas de
               retour de l'entretien automatique de git sur le poste (0.21.1)
  production PreToolUse/Bash — rien ne part en Production sans laissez-passer (0.19)
  coffre       PreToolUse/Bash, Read, Grep — aucun outil n'affiche une valeur de secret (0.19.1)
  coffre-temoin PostToolUse — une clé passée en clair se signale : à refaire (0.19.1)
  droits       PreToolUse, sous Antigravity seulement — les refus des réglages du projet (0.20.2)
  taches       Stop — les tâches Notion citées par les commits du tour sont à jour (0.19.2)
  sous-agent   PreToolUse/Agent, Task, Workflow — pas de sous-agent qui lit des images ou un
               lot de plus de 30 éléments sans l'accord de l'humain (0.19.3)
  ouverture    PreToolUse/start_session, hand_off_to_session — un agent qui a déjà une
               session, on lui écrit ; on ne lui en ouvre pas une seconde (0.19.10)
  questions    PreToolUse/AskUserQuestion — une question sans `Motif → …` de la liste
               fermée ne part pas : l'agent décide seul (0.19.17)
  accuse       PreToolUse/SendMessage, send_message — un message à un agent qui n'est qu'un
               accusé de réception ne part pas : il coûte deux tours (0.21.2)
  envoi        PreToolUse/Bash, PowerShell — un push, ou un merge vers la branche
               principale, attend le clic de l'humain ; le commit reste libre (0.19.18)
  blocage      Notification — une fenêtre de confirmation qui attend : une ligne à l'agent
               nommé par HARNAIS_GUICHET, s'il veille (0.20.5)
  versions   la version du harnais chargée par chaque agent à son démarrage
  verifie      [versions|marche] [--json] — une vérification de la liste du CTO, résultat
               daté dans ~/.claude/verifications/ (forme commune avec HUD) (0.21.3)
  relecture    lance le juge sur les demandes en attente
  relis        [--base REF] [-- CHEMIN…] — relecture du code à contexte neuf : le contrôle
               de l'étape « Contre-expertise » des parcours de code (0 = CONFIRME)
  diagnostic   ce que je trouve, ce que je ne trouve pas, et par quel shell
  carnet-essai un banc du carnet, pour les contrôles
  todo-blocs   les blocs du todo tels que la fin de tour les lit (JSON)
  parcours     [range [TODO] [--go] | etat [DOSSIER] [--json]] — l'étape en cours du parcours de la todo ; `range` sort
               les tâches faites et un parcours fini vers todo-fait.md (à blanc par défaut)
"""


def _flux_utf8():
    # Windows écrit en cp1252 par défaut : un « é » du briefing deviendrait autre
    # chose, ou lèverait une erreur dans un hook. Les trois flux, en UTF-8.
    for f in (sys.stdin, sys.stdout, sys.stderr):
        try:
            f.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass


def _identite():
    """`version` : <version du paquet> <empreinte du code qui tourne>.

    L'empreinte est celle des fichiers de `py/`, calculée ICI, à l'appel : un
    paquet périmé par rapport à son source ne peut plus se faire passer pour lui.
    """
    import hashlib
    import json
    import os
    ici = os.path.dirname(os.path.abspath(__file__))
    racine = os.path.dirname(ici)
    version = "inconnue"
    try:
        with open(os.path.join(racine, ".claude-plugin", "plugin.json"), encoding="utf-8") as f:
            version = json.load(f).get("version", version)
    except (OSError, ValueError):
        pass
    h = hashlib.sha1()
    for nom in sorted(os.listdir(ici)):
        if nom.endswith(".py"):
            h.update(nom.encode("utf-8") + b"\0")
            with open(os.path.join(ici, nom), "rb") as f:
                h.update(f.read())
    return "%s %s" % (version, h.hexdigest()[:12])


def main(argv):
    sous = argv[0] if argv else ""
    if sys.version_info < MINIMUM:
        _trop_vieux(sous)
    _flux_utf8()
    if sous in ("version", "--version", "-V"):
        print(_identite())
        return 0
    if sous in ("", "-h", "--help", "aide"):
        sys.stdout.write(AIDE)
        return 0
    cible = TABLE.get(sous)
    if cible is None:
        # On le DIT, mais on ne bloque pas : un hook mal câblé ne doit pas
        # arrêter l'agent, il doit se voir dans le journal de débogage.
        sys.stderr.write("harnais : sous-commande inconnue « %s »\n" % sous)
        return 0
    nom_module, nom_fonction, facon = cible
    if facon not in ("stdin", "stdin-code"):
        return _joue(sous, nom_module, nom_fonction, facon, argv)
    # UN CROCHET LAISSE SON BATTEMENT (21/12/2026) : quand il a tourné, combien
    # de temps, comment il est sorti, où il a planté. Voir `battement.py`.
    import time
    debut = time.time()
    code = 1
    try:
        code = _joue(sous, nom_module, nom_fonction, facon, argv)
        return code
    except SystemExit as e:
        code = e.code if isinstance(e.code, int) else (0 if e.code is None else 1)
        raise
    finally:
        import battement
        battement.note(sous, debut, time.time(), code, _ERREUR[0])


# La dernière erreur interne d'un crochet, pour son battement.
_ERREUR = [None]


def _joue(sous, nom_module, nom_fonction, facon, argv):
    # Le dossier de ce fichier est déjà en tête de sys.path (c'est le script) :
    # `import usage` trouve py/usage.py, sans paquet ni installation.
    try:
        if facon in ("stdin", "stdin-code"):
            try:
                texte = sys.stdin.read()
            except (OSError, UnicodeDecodeError):
                texte = ""
            # Un autre hôte que Claude Code (0.20.0) : Antigravity donne et attend une
            # autre forme. Le traducteur rejoue la garde au format Claude, une seule
            # fois (`HARNAIS_TRADUIT` : la garde rejouée ne se retraduit pas).
            if '"hookEventName"' in texte:
                import os
                if not os.environ.get("HARNAIS_TRADUIT"):
                    import antigravity
                    if antigravity.est_de_lui(texte):
                        return antigravity.joue(sous, texte)
            rendu = getattr(__import__(nom_module), nom_fonction)(texte)
        else:
            rendu = getattr(__import__(nom_module), nom_fonction)(argv[1:])
    except SystemExit:
        raise
    except Exception as e:      # noqa — un hook ne doit jamais mourir en silence
        # Jamais muet (un garde qui plante ressemble à un garde qui laisse passer).
        # UNE GARDE QUI REFUSE ET QUI PLANTE REFUSE (audits du CTO et d'Archi,
        # 22/12/2026) : code 2, le geste ne part pas, l'erreur est dite. Avant, code
        # 1 : le geste passait sans jugement, et une entrée qui faisait planter une
        # garde ouvrait le passage. Les autres crochets gardent le code 1.
        import traceback
        ou = traceback.extract_tb(e.__traceback__)[-1]
        _ERREUR[0] = "%s: %s (%s:%s)" % (type(e).__name__, str(e)[:200],
                                         ou.filename.replace("\\", "/").rsplit("/", 1)[-1],
                                         ou.lineno)
        sys.stderr.write("harnais : erreur interne dans « %s » — %s: %s (%s:%s). "
                         "Le garde n'a pas jugé.%s\n" % (
                             sous, type(e).__name__, e, ou.filename.rsplit("/", 1)[-1], ou.lineno,
                             " Le geste est refusé par précaution : dis-le à l'humain."
                             if sous in _REFUSE else ""))
        return 2 if sous in _REFUSE else 1
    return rendu if (facon in ("code", "stdin-code") and isinstance(rendu, int)) else 0


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except BrokenPipeError:
        # `harnais ... | head` : le lecteur est parti, ce n'est pas une panne.
        sys.exit(0)
