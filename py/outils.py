# -*- coding: utf-8 -*-
"""`harnais outils` — chaque agent ne charge que les outils de son métier.

POURQUOI (mesuré le 03/12/2026 sur 29 agents, 30 jours) : la définition de chaque
outil est renvoyée au modèle à chaque tour. Un agent en portait 50 000 tokens en
moyenne, dont 20 000 d'outils qu'il n'avait jamais appelés. Or un refus par nom
(`permissions.deny`, sans parenthèses) RETIRE la définition du contexte ; un refus
à portée (`Bash(rm *)`), un `allow` ou un `ask` ne retirent rien.

TROIS NIVEAUX, pour que la fiche de profil reste valable sur toute stack :

1. la FICHE DE PROFIL nomme des TYPES d'outils, dans son en-tête :
       outils: [navigateur, bases en lecture, sous-agents]
2. le PROJET nomme l'outil précis de chaque type qui dépend de sa stack, dans
   `.claude/outils.json` (chez l'agent, ou plus haut dans son dépôt) :
       {"types":   {"bases en lecture": ["mcp__ma-base"]},
        "en-plus": {"OPS": ["terminal"], "*": []},
        "jamais":  ["mcp__un-connecteur"]}
   `en-plus` ouvre à un agent (nom de son dossier, ou `*` pour tous) un type ou un
   outil que sa fiche ne porte pas ; `jamais` refuse un outil chez tous.
3. le PAQUET pose les refus : tout outil qu'il connaît (ceux de l'app, ceux que
   le projet déclare) et que ni la fiche ni `en-plus` n'ouvrent.

GARDE : un outil que l'agent a appelé dans les 30 derniers jours (lu dans ses
transcripts) n'est pas refusé — la commande le dit, et le projet l'ouvre par
`en-plus`. `--force` passe outre ; `jamais` aussi, c'est une décision écrite.

Ce qu'il ne connaît pas, il n'y touche pas : les refus posés par d'autres restent
à leur place. Sur les outils qu'il connaît, la fiche fait foi : un outil qu'elle
rouvre perd son refus.

    harnais outils                    ce dossier, à blanc
    harnais outils agents/OPS --go    écrire (agent arrêté : il prend ses outils
                                      à sa session suivante)
    harnais outils --fiche F DOSSIER  imposer la fiche
    harnais outils --force --go       refuser aussi ce qui a servi récemment
    harnais outils --types            les types connus

Une copie des réglages d'avant part dans le dossier d'état du paquet.
"""
import collections
import datetime
import glob
import json
import os
import re
import shutil

import socle

# Les outils de l'app : les mêmes sur toute stack. type -> noms à refuser.
# Un nom de serveur (`mcp__serveur`) vaut pour tous ses outils.
APP = collections.OrderedDict([
    ("navigateur", ["mcp__Claude_Browser"]),
    ("navigateur de l'utilisateur", ["mcp__claude-in-chrome"]),
    ("pages publiées", ["Artifact", "ArtifactData", "ArtifactComments"]),
    ("envoi de fichiers", ["SendUserFile"]),
    ("recherche web", ["WebSearch", "WebFetch"]),
    ("sous-agents", ["Agent", "Task"]),
    ("sessions:ouvrir", ["mcp__ccd_session"]),
    ("sessions:gérer", ["mcp__ccd_session_mgmt"]),
    ("terminal", ["mcp__terminal"]),
    ("schémas", ["mcp__visualize"]),
    ("shell du système", ["PowerShell"]),
    # Jamais appelés en 30 jours par aucun agent : refusés sauf fiche contraire.
    ("flux multi-agents", ["Workflow"]),
    ("réveil programmé", ["ScheduleWakeup"]),
    ("suggestions", ["SuggestPluginInstall", "SearchPlugins", "SuggestSkills"]),
    ("guide d'accueil", ["ShareOnboardingGuide"]),
    ("rapport de revue", ["ReportFindings"]),
])

# Les types qui dépendent de la stack : seul le projet sait quel outil les remplit.
STACK = ["bases en lecture", "cloud en lecture", "outil de tableaux de bord",
         "stockage de documents"]

# Poids des définitions, en tokens. Indicatif : mesuré le 03/12/2026, il vieillit.
POIDS = {"Artifact": 11200, "ArtifactData": 3800, "mcp__Claude_Browser": 6800,
         "mcp__claude-in-chrome": 4800, "mcp__ccd_session": 2900,
         "mcp__ccd_session_mgmt": 2400, "PowerShell": 2700, "Workflow": 1700,
         "Agent": 1500, "ScheduleWakeup": 1400, "mcp__visualize": 1200,
         "mcp__terminal": 1100, "SendUserFile": 1000, "SuggestPluginInstall": 800,
         "ReportFindings": 700, "SearchPlugins": 500, "SuggestSkills": 500,
         "WebSearch": 400, "ShareOnboardingGuide": 400}

DECLARATION = os.path.join(".claude", "outils.json")
_ENTETE = re.compile(r"\A\s*---\s*\n(.*?)\n---\s*(\n|\Z)", re.S)
_CHEMIN = re.compile(r"[~\w./\\:-]+\.md")

Plan = collections.namedtuple("Plan", "deny ajoutes rouverts ouverts inconnus sans_outil")


# ── la fiche ────────────────────────────────────────────────────────────────

def _coupe(texte):
    """Découpe sur les virgules, sans entrer dans les parenthèses."""
    out, cur, n = [], "", 0
    for c in texte:
        if c == "(":
            n += 1
        elif c == ")":
            n = max(0, n - 1)
        if c == "," and n == 0:
            out.append(cur)
            cur = ""
        else:
            cur += c
    out.append(cur)
    return [x.strip() for x in out if x.strip()]


def _type(brut):
    """« sessions (ouvrir, gérer) » -> les deux types ; toute autre parenthèse est
    un commentaire de la fiche."""
    m = re.match(r"\s*([^()]*?)\s*(?:\((.*)\))?\s*$", brut)
    nom, entre = (m.group(1).strip(" \"'"), m.group(2)) if m else (brut.strip(), None)
    if nom.lower() == "sessions":
        voulus = [x.strip().lower() for x in (entre or "ouvrir, gérer").split(",")]
        return ["sessions:" + v for v in ("ouvrir", "gérer") if v in voulus]
    return [nom] if nom else []


def types_de(texte):
    """Les types du champ `outils` de la fiche, ou None si elle n'a pas ce champ."""
    m = _ENTETE.match(texte)
    if m is None:
        return None
    lignes = m.group(1).split("\n")
    for i, l in enumerate(lignes):
        if not re.match(r"outils\s*:", l):
            continue
        reste = l.split(":", 1)[1].split(" #")[0].strip()
        if reste.startswith("["):
            bruts = _coupe(reste.strip("[]"))
        elif reste:
            bruts = _coupe(reste)
        else:
            bruts = []
            for s in lignes[i + 1:]:
                if not re.match(r"\s+-\s", s):
                    break
                bruts.append(s.split("-", 1)[1].split(" #")[0].strip())
        out = []
        for b in bruts:
            for t in _type(b):
                if t not in out:
                    out.append(t)
        return out
    return None


def _lis(p):
    with open(p, encoding="utf-8") as f:
        return f.read()


def fiche_de(dossier):
    """La fiche de profil que cite le `CLAUDE.md` du dossier (« Ton métier :
    `…/qa.md` »), ou None. Le chemin se lit depuis le dossier, ses parents, ou la
    maison."""
    f = fiches_de(dossier)
    return f[0] if f else None


def fiches_de(dossier):
    """Toutes les fiches de profil que citent le `CLAUDE.md` du dossier puis son
    `CLAUDE.local.md`, dans l'ordre, sans doublon (« Ton métier : `…/po.md` et
    `bi.md` »). Le local : trois agents y citent leur fiche, les imports `@` du
    `CLAUDE.md` ne s'y chargeant pas (lot 2.6, 21/12/2026)."""
    morceaux = []
    for nom in ("CLAUDE.md", "CLAUDE.local.md"):
        try:
            morceaux.append(_lis(os.path.join(dossier, nom)))
        except OSError:
            pass
    if not morceaux:
        return []
    texte = "\n".join(morceaux)
    vues = []
    bases, d = [], os.path.abspath(dossier)
    for _ in range(5):
        bases.append(d)
        parent = os.path.dirname(d)
        if parent == d:
            break
        d = parent
    for brut in _CHEMIN.findall(texte):
        if brut.startswith("~"):
            candidats = [os.path.join(socle.maison(), brut[1:].lstrip("/\\"))]
        elif os.path.isabs(brut):
            candidats = [brut]
        else:
            candidats = [os.path.join(b, brut) for b in bases]
            if not re.search(r"[/\\]", brut):
                # « `…/po.md` et `bi.md` » : un nom nu se lit aussi à côté des fiches
                # déjà trouvées (22/12/2026 : bi.md jamais trouvé chez quatre PO).
                candidats += [os.path.join(os.path.dirname(v), brut) for v in vues]
        for c in candidats:
            try:
                m = _ENTETE.match(_lis(c))
            except OSError:
                continue
            if m and re.search(r"^profil\s*:", m.group(1), re.M):
                c = os.path.normpath(c)
                if c not in vues:
                    vues.append(c)
                break
    return vues


# ── le projet ───────────────────────────────────────────────────────────────

def declaration_de(dossier):
    """(chemin, contenu) de la déclaration du projet, cherchée chez l'agent puis
    dans ses trois dossiers parents ; (None, {}) sans elle."""
    d = os.path.abspath(dossier)
    for _ in range(4):
        p = os.path.join(d, DECLARATION)
        if os.path.isfile(p):
            try:
                v = json.loads(_lis(p))
            except ValueError:
                return p, None
            return p, (v if isinstance(v, dict) else None)
        parent = os.path.dirname(d)
        if parent == d:
            break
        d = parent
    return None, {}


def _liste(v):
    return [x for x in v if isinstance(x, str) and x.strip()] if isinstance(v, list) else []


# ── le plan ─────────────────────────────────────────────────────────────────

def plan(types, projet, agent, deny):
    """Ce que les réglages de `agent` doivent refuser, d'après les types de sa
    fiche et la déclaration de son projet. `deny` : ses refus d'aujourd'hui."""
    projet = projet or {}
    du_projet = collections.OrderedDict(
        (t, _liste(o)) for t, o in (projet.get("types") or {}).items() if isinstance(t, str))
    jamais = _liste(projet.get("jamais"))
    plus = projet.get("en-plus") or {}
    en_plus = _liste(plus.get("*")) + _liste(plus.get(agent)) if isinstance(plus, dict) else []

    catalogue = collections.OrderedDict(APP)
    for t, o in du_projet.items():
        catalogue[t] = list(catalogue.get(t, [])) + [x for x in o if x not in catalogue.get(t, [])]
    univers = []
    for o in list(catalogue.values()) + [jamais]:
        for x in o:
            if x not in univers:
                univers.append(x)

    voulus, ouverts, inconnus, sans_outil = list(types), collections.OrderedDict(), [], []
    outils_en_plus = []
    for e in en_plus:
        (voulus if e in catalogue or e in STACK else outils_en_plus).append(e)
    for t in voulus:
        if t in catalogue and catalogue[t]:
            ouverts[t] = [x for x in catalogue[t] if x not in jamais]
        elif t in STACK or t in catalogue:
            if t not in sans_outil:
                sans_outil.append(t)
        elif t not in inconnus:
            inconnus.append(t)
    if outils_en_plus:
        ouverts["en plus"] = [x for x in outils_en_plus if x not in jamais]
    libres = {x for o in ouverts.values() for x in o}

    voulu_deny = [x for x in univers if x not in libres]
    garde = [r for r in deny if r not in univers or r in voulu_deny]
    ajoutes = [r for r in voulu_deny if r not in deny]
    rouverts = [r for r in deny if r in univers and r not in voulu_deny]
    return Plan(garde + ajoutes, ajoutes, rouverts, ouverts, inconnus, sans_outil)


# ── ce que l'agent a appelé ─────────────────────────────────────────────────

JOURS = 30


def appels(dossier, jours=JOURS):
    """{nom d'outil ou de serveur: nombre d'appels} sur `jours` jours, lu dans les
    transcripts de l'agent. Un outil `mcp__serveur__x` compte aussi pour son
    serveur. `HARNAIS_TRANSCRIPTS` impose le dossier des transcripts (essais)."""
    racine = os.environ.get("HARNAIS_TRANSCRIPTS") or os.path.join(
        socle.maison(), ".claude", "projects")
    d = os.path.join(racine, socle.cle_memoire(os.path.realpath(dossier)))
    depuis = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=jours)
    borne, vus = depuis.strftime("%Y-%m-%dT%H:%M:%S"), collections.Counter()
    for f in glob.glob(os.path.join(d, "*.jsonl")):
        try:
            if os.path.getmtime(f) < depuis.timestamp():
                continue
            with open(f, encoding="utf-8", errors="replace") as h:
                for l in h:
                    if '"tool_use"' not in l:
                        continue
                    try:
                        e = json.loads(l)
                    except ValueError:
                        continue
                    if not isinstance(e, dict) or str(e.get("timestamp", "")) < borne:
                        continue
                    m = e.get("message")
                    for b in (m.get("content") if isinstance(m, dict) else None) or []:
                        if isinstance(b, dict) and b.get("type") == "tool_use":
                            nom = str(b.get("name", ""))
                            vus[nom] += 1
                            if nom.startswith("mcp__") and nom.count("__") >= 2:
                                vus["__".join(nom.split("__")[:2])] += 1
        except OSError:
            continue
    return vus


def garde_des_appels(p, vus, jamais=()):
    """Le plan sans les refus d'outils appelés récemment, et ces outils-là ; ce que le
    projet a écrit dans `jamais` reste refusé."""
    retenus = [r for r in p.ajoutes if vus.get(r) and r not in jamais]
    if not retenus:
        return p, []
    return p._replace(deny=[r for r in p.deny if r not in retenus],
                      ajoutes=[r for r in p.ajoutes if r not in retenus]), retenus


# ── la commande ─────────────────────────────────────────────────────────────

def _nom_type(t):
    return "sessions (%s)" % t.split(":", 1)[1] if t.startswith("sessions:") else t


def _types():
    print("Types d'outils qu'une fiche de profil peut nommer (champ `outils`) :\n")
    print("  les mêmes sur toute stack — le paquet sait quoi refuser :")
    for t, o in APP.items():
        print("    %-30s %s" % (_nom_type(t), ", ".join(o)))
    print("\n  selon la stack — le projet nomme l'outil dans %s :" % DECLARATION.replace("\\", "/"))
    for t in STACK:
        print("    %s" % t)
    print("\n  Un projet peut déclarer d'autres types dans la même table.")
    return 0


def _un(dossier, fiche, go, force=False):
    nom = os.path.basename(os.path.abspath(dossier))
    fiche = fiche or fiche_de(dossier)
    if fiche is None:
        print("%s : aucune fiche de profil citée dans son CLAUDE.md — rien à faire "
              "(`--fiche F` pour l'imposer)" % dossier)
        return 1
    try:
        types = types_de(_lis(fiche))
    except OSError:
        print("%s : fiche illisible (%s)" % (dossier, fiche))
        return 1
    print("%s — fiche %s (%s)" % (dossier, os.path.basename(fiche), fiche))
    if types is None:
        print("  la fiche n'a pas de champ `outils` : rien ne bouge")
        return 0
    ou, projet = declaration_de(dossier)
    if projet is None:
        print("  déclaration du projet illisible (%s) — rien d'écrit" % ou)
        return 1
    print("  projet : %s" % (ou or "aucune déclaration — outils de l'app seulement"))
    f = os.path.join(dossier, ".claude", "settings.json")
    existe = os.path.isfile(f)
    reglages = {}
    if existe:
        try:
            reglages = json.loads(_lis(f))
            if not isinstance(reglages, dict):
                raise ValueError("pas un objet")
        except (OSError, ValueError):
            print("  réglages illisibles (%s) — rien d'écrit" % f)
            return 1
    perms = reglages.get("permissions")
    perms = perms if isinstance(perms, dict) else {}
    deny = _liste(perms.get("deny"))
    p = plan(types, projet, nom, deny)
    vus = appels(dossier)
    retenus = []
    if not force:
        p, retenus = garde_des_appels(p, vus, _liste(projet.get("jamais")))

    for t, o in p.ouverts.items():
        print("  ouvert  : %-28s %s" % (_nom_type(t), ", ".join(o) or "—"))
    if p.ajoutes:
        print("  à refuser (%d) : %s" % (len(p.ajoutes), ", ".join(p.ajoutes)))
    if p.rouverts:
        print("  à rouvrir (%d) : %s" % (len(p.rouverts), ", ".join(p.rouverts)))
    for r in retenus:
        print("  ⚠ %s : appelé %d fois en %d jours — non refusé. L'ouvrir : `en-plus` "
              "du projet ; le refuser quand même : `--force`" % (r, vus[r], JOURS))
    for t in p.sans_outil:
        print("  ⚠ type « %s » : le projet ne nomme pas son outil (%s)"
              % (_nom_type(t), DECLARATION.replace("\\", "/")))
    for t in p.inconnus:
        print("  ⚠ type « %s » : inconnu du paquet et du projet — `harnais outils --types`" % t)
    gain = sum(POIDS.get(x, 0) for x in p.ajoutes) - sum(POIDS.get(x, 0) for x in p.rouverts)
    if gain:
        print("  ≈ %s%d tokens de définitions par tour au plus, si ces outils étaient tous "
              "chargés (mesure indicative du 03/12/2026)" % ("-" if gain > 0 else "+", abs(gain)))
    if not p.ajoutes and not p.rouverts:
        print("  rien à changer")
        return 0
    if not go:
        return 0
    if existe:
        etat = os.path.join(socle.socle(), "outils")
        os.makedirs(etat, exist_ok=True)
        copie = os.path.join(etat, "%s-%s.json" % (
            datetime.datetime.now().strftime("%Y%m%d-%H%M%S-%f"), nom))
        shutil.copy2(f, copie)
        print("  copie des réglages d'avant : %s" % copie)
    reglages.setdefault("permissions", perms)
    reglages["permissions"]["deny"] = p.deny
    os.makedirs(os.path.dirname(f), exist_ok=True)
    with open(f, "w", encoding="utf-8", newline="\n") as h:
        json.dump(reglages, h, ensure_ascii=False, indent=2)
        h.write("\n")
    print("  écrit : %s" % f)
    return 0


def main(args):
    args = list(args)
    if "--types" in args:
        return _types()
    go = "--go" in args
    force = "--force" in args
    fiche = None
    if "--fiche" in args:
        i = args.index("--fiche")
        if i + 1 >= len(args):
            print("outils : `--fiche` attend un chemin")
            return 1
        fiche = os.path.abspath(args[i + 1])
        del args[i:i + 2]
    dossiers = [a for a in args if a not in ("--go", "--force")] or [os.getcwd()]
    code = 0
    for d in dossiers:
        code = max(code, _un(d, fiche, go, force))
    if not go:
        print("à blanc : rien d'écrit — `--go` pour écrire, agent arrêté")
    else:
        print("chaque agent prend ses outils à sa session suivante")
    return code
