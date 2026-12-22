# -*- coding: utf-8 -*-
"""LES SAVOIR-FAIRE : INUTILE OU OUBLIÉ ? (lot 2, 21/12/2026)

204 savoir-faire sur 223 ne sont jamais appelés. Avant d'élaguer, il faut
savoir lequel ne sert à rien et lequel l'agent oublie d'ouvrir. Cette commande
le mesure, agent par agent, dans ses transcriptions :

- les APPELS de l'agent (l'outil `Skill`) et ses LECTURES directes d'une notice
  (`…/skills/<nom>/SKILL.md`) ; les commandes tapées par l'humain à part : ce ne
  sont pas des réflexes de l'agent ;
- les OCCASIONS : (a) une étape commencée ou faite qui nomme le savoir-faire,
  dans la todo et son archive ; (b) une demande de l'humain qui reprend les mots
  d'une ligne de la table de métier de sa fiche ; (c) des signes dans les gestes
  — pas encore déclarés, donc dits « pas mesuré » ;
- une occasion est SERVIE quand le savoir-faire est ouvert dans le même tour
  (demande) ou dans la fenêtre (étape, qui n'a pas d'heure) ;
- la CLASSE : utilisé (ouvert), oublié (des occasions, jamais ouvert), sans
  occasion (ni l'un ni l'autre sur la fenêtre). Seul « sans occasion » s'élague.

Strictement en lecture. L'horizon réellement lu est rendu (`depuis`) : une
fenêtre de 60 jours sur 12 jours de transcriptions n'en dit que 12.
"""
import datetime
import glob
import json
import os
import re
import sys
import unicodedata

JOURS = 60

# Une notice lue directement : …/skills/<nom>/SKILL.md, sous / ou \.
_NOTICE = re.compile(r"[\\/]skills[\\/]([^\\/]+)[\\/]SKILL\.md$", re.I)
_COMMANDE = re.compile(r"<command-name>\s*/?([^<\s]+)\s*</command-name>")
_NOM = re.compile(r"[A-Za-z0-9][\w.:-]*")
_SORTI = re.compile(r"^##\s+Sorti le (\d{4}-\d{2}-\d{2})\b")
_COCHE = ("x", "X", ">", "~")

# Mots qui ne disent pas la tâche. Les mots de moins de quatre lettres sont déjà
# écartés ; un mot se compare par ses quatre premières lettres sans accent
# (« écris » et « écrire », « change » et « changer »).
_VIDES = set("""pour dans avec sans cette ceux celle celles quoi quel quelle quels quelles
sont leur leurs plus moins tout tous toute toutes faire fais fait comme mais donc elle elles
nous vous chez vers depuis entre etre avoir peut veux faut aussi bien encore alors
autre autres avant apres celui quiconque chose choses""".split())


def nom_de(brut):
    """`harnais:powerbi-pilote`, `` `tdd` `` → le nom nu du savoir-faire."""
    m = _NOM.search(str(brut or "").strip().lstrip("/").strip("`"))
    if not m:
        return None
    return m.group(0).split(":")[-1].lower() or None


def noms_dans(cellule):
    """Les savoir-faire d'une cellule : ceux entre accents graves, sinon les noms
    seuls (« tdd, relecture ») — une phrase n'en donne aucun ; « aucun » n'en est
    pas un."""
    v = re.findall(r"`([^`]+)`", cellule or "")
    if not v:
        v = [x for x in re.split(r"\s*(?:,|\bet\b|\bpuis\b|\+)\s*", (cellule or "").strip())
             if x.strip()]
        if not all(re.fullmatch(r"/?[A-Za-z0-9][\w.:-]*", x) for x in v):
            return []
    rendu = []
    for x in v:
        n = nom_de(x)
        if n and n != "aucun" and n not in rendu:
            rendu.append(n)
    return rendu


# Les fins de mot retirées pour rapprocher les formes d'un même mot (« écris »,
# « écrire », « écrit » ; « données », « donnée »), sans fondre deux mots voisins
# (« changer » et « chantier », « mode » et « modèle »).
_FINS = ("ement", "ation", "ions", "ons", "ent", "er", "ir", "is", "it", "ez", "e")


def _coupe(mot, fin):
    return mot[:-len(fin)] if fin and mot.endswith(fin) and len(mot) - len(fin) >= 4 else mot


def racine(mot):
    """Le pluriel, le « e » final, une fin de verbe ou de nom, puis « r » et « i »
    finaux ; il reste toujours quatre lettres au moins. « compare », « comparer »
    → compa ; « écris », « écrire » → ecri ; « construis », « construire » →
    constru."""
    mot = _coupe(mot, mot[-1:] if mot[-1:] in ("s", "x") else "")
    mot = _coupe(mot, "e")
    mot = _coupe(mot, next((f for f in _FINS if _coupe(mot, f) != mot), ""))
    return _coupe(_coupe(mot, "r"), "i")


def _racines(texte):
    t = unicodedata.normalize("NFKD", texte.lower())
    t = "".join(c for c in t if not unicodedata.combining(c))
    return {racine(m) for m in re.findall(r"[a-z0-9]+", t) if len(m) >= 4 and m not in _VIDES}


def table_metier(dossier):
    """[(racines de la tâche, [savoir-faire])] : la table « quel savoir-faire pour
    quelle tâche » des fiches de l'agent et de son CLAUDE.md."""
    import briefing
    import outils
    sources = list(outils.fiches_de(dossier)) + [os.path.join(dossier, "CLAUDE.md")]
    rendu, vus = [], set()
    for f in sources:
        try:
            with open(f, encoding="utf-8", errors="replace") as h:
                lignes, _ = briefing.metier_de(h.read())
        except OSError:
            continue
        for tache, cellule in lignes:
            noms = noms_dans(cellule)
            r = _racines(tache)
            if noms and r and (tache, tuple(noms)) not in vus:
                vus.add((tache, tuple(noms)))
                rendu.append((r, noms))
    return rendu


def demande_vise(texte, table):
    """Les savoir-faire dont une ligne de la table est reprise par la demande : la
    moitié au moins des mots de la tâche, et jamais moins de deux — une tâche d'un
    seul mot (« page ») ne rapproche rien, elle est trop vague."""
    r = _racines(texte)
    rendu = []
    for mots, noms in table:
        if len(mots & r) >= max(2, (len(mots) + 1) // 2):
            rendu.extend(n for n in noms if n not in rendu)
    return rendu


def etapes_nommant(md, borne_jour):
    """{savoir-faire: nombre d'étapes commencées ou faites qui le nomment}, dans la
    todo (en cours) et dans son archive (sections « Sorti le » de la fenêtre)."""
    import briefing
    compte = {}
    for nom, archive in (("todo.md", False), ("todo-fait.md", True)):
        try:
            with open(os.path.join(md, nom), encoding="utf-8", errors="replace") as h:
                lignes = h.read().replace("\r\n", "\n").split("\n")
        except OSError:
            continue
        dans = not archive
        for k, l in enumerate(lignes):
            s = _SORTI.match(l)
            if archive and s:
                dans = s.group(1) >= borne_jour
                continue
            m = briefing._ETAPE.match(l)
            if not dans or not m or m.group(1) not in _COCHE:
                continue
            e = briefing._etape(m.group(1), m.group(2), k)
            for n in noms_dans(e["savoir_faire"] or ""):
                compte[n] = compte.get(n, 0) + 1
    return compte


def poses(dossier):
    d = os.path.join(dossier, ".claude", "skills")
    try:
        return sorted(n.lower() for n in os.listdir(d) if os.path.isdir(os.path.join(d, n)))
    except OSError:
        return []


def _texte_humain(e):
    """Le texte d'un message de l'humain, ou None (résultat d'outil, méta, autre)."""
    if not isinstance(e, dict) or e.get("type") != "user" or e.get("isMeta"):
        return None
    m = e.get("message")
    c = m.get("content") if isinstance(m, dict) else None
    if isinstance(c, str):
        return c
    if isinstance(c, list):
        if any(isinstance(b, dict) and b.get("type") == "tool_result" for b in c):
            return None
        t = [b.get("text", "") for b in c if isinstance(b, dict) and b.get("type") == "text"]
        return "\n".join(t) if t else None
    return None


def _ouverts(e):
    """[(sorte, nom)] des savoir-faire ouverts par l'agent dans ce message."""
    m = e.get("message") if isinstance(e, dict) else None
    rendu = []
    for b in (m.get("content") if isinstance(m, dict) else None) or []:
        if not isinstance(b, dict) or b.get("type") != "tool_use":
            continue
        ti = b.get("input") if isinstance(b.get("input"), dict) else {}
        if b.get("name") in ("Skill", "SlashCommand"):
            n = nom_de(ti.get("skill") or ti.get("command"))
            if n:
                rendu.append(("appels", n))
        elif b.get("name") == "Read":
            x = _NOTICE.search(str(ti.get("file_path") or ""))
            if x:
                rendu.append(("lectures", x.group(1).lower()))
    return rendu


RECENT_J = 7
_MARQUES = (b'"Skill"', b'"SlashCommand"', b"SKILL.md", b"command-name")


def ouverts_recents(d, jours=RECENT_J):
    """Les savoir-faire ouverts — par l'agent ou par l'humain — dans les
    transcriptions de `d` touchées depuis `jours` jours ; None si aucune ne se lit.
    Seules les lignes qui portent une marque sont décodées : une fin de tour ne
    paie pas la lecture de dizaines de Mo."""
    import time
    borne = time.time() - jours * 86400
    vus, lu = set(), False
    for f in glob.glob(os.path.join(d, "*.jsonl")):
        try:
            if os.path.getmtime(f) < borne:
                continue
            with open(f, "rb") as h:
                lu = True
                for l in h:
                    if not any(m in l for m in _MARQUES):
                        continue
                    try:
                        e = json.loads(l.decode("utf-8", "replace"))
                    except ValueError:
                        continue
                    vus.update(n for _, n in _ouverts(e))
                    t = _texte_humain(e)
                    c = _COMMANDE.search(t) if t else None
                    if c and nom_de(c.group(1)):
                        vus.add(nom_de(c.group(1)))
        except OSError:
            continue
    return vus if lu else None


def dossier_transcriptions(dossier):
    import socle
    racine = os.environ.get("HARNAIS_TRANSCRIPTS") or os.path.join(
        socle.maison(), ".claude", "projects")
    return os.path.join(racine, socle.cle_memoire(os.path.realpath(dossier)))


def _lit(dossier, depuis, table):
    """Parcourt les transcriptions : compteurs par savoir-faire, demandes servies,
    première heure lue, nombre de sessions."""
    borne = depuis.strftime("%Y-%m-%dT%H:%M:%S")
    c = {}
    premier, sessions = None, 0

    def de(n):
        return c.setdefault(n, {"appels": 0, "lectures": 0, "par_l_humain": 0,
                                 "demandes": 0, "demandes_servies": 0})

    for f in sorted(glob.glob(os.path.join(dossier_transcriptions(dossier), "*.jsonl"))):
        try:
            if os.path.getmtime(f) < depuis.timestamp():
                continue
            h = open(f, encoding="utf-8", errors="replace")
        except OSError:
            continue
        lu, attendus = False, set()
        with h:
            for l in h:
                try:
                    e = json.loads(l)
                except ValueError:
                    continue
                q = str(e.get("timestamp", "")) if isinstance(e, dict) else ""
                if not q or q < borne:
                    continue
                lu = True
                premier = q if premier is None or q < premier else premier
                t = _texte_humain(e)
                if t is not None:
                    cmd = _COMMANDE.search(t)
                    if cmd:
                        n = nom_de(cmd.group(1))
                        if n:
                            de(n)["par_l_humain"] += 1
                        continue
                    if t.lstrip().startswith("<"):
                        continue        # sortie de commande, rappel du système : pas une demande
                    attendus = set(demande_vise(t, table))
                    for n in attendus:
                        de(n)["demandes"] += 1
                    continue
                for sorte, n in _ouverts(e):
                    de(n)[sorte] += 1
                    if n in attendus:
                        de(n)["demandes_servies"] += 1
                        attendus.discard(n)
        sessions += lu
    return c, premier, sessions


def releve_agent(dossier, jours=JOURS, md=None):
    """Le relevé d'un agent : ses savoir-faire classés, l'horizon lu, ce qui n'est
    pas mesuré."""
    if md is None:
        import memoire
        try:
            md = memoire.resous(dossier).mind
        except Exception:       # noqa — sans mémoire résolue, pas d'étapes : c'est dit
            md = None
    maintenant = datetime.datetime.now(datetime.timezone.utc)
    depuis = maintenant - datetime.timedelta(days=jours)
    table = table_metier(dossier)
    lus, premier, sessions = _lit(dossier, depuis, table)
    etapes = etapes_nommant(md, depuis.strftime("%Y-%m-%d")) if md else {}
    pose = poses(dossier)
    profil = competences_du_profil(dossier)
    dans_table = {n for _, ns in table for n in ns}
    noms = set(pose) | set(profil) | dans_table | set(etapes) | {
        n for n, v in lus.items() if v["appels"] or v["lectures"] or v["demandes"]}
    liste = []
    for n in sorted(noms):
        v = lus.get(n) or {"appels": 0, "lectures": 0, "par_l_humain": 0,
                           "demandes": 0, "demandes_servies": 0}
        ouvert = v["appels"] + v["lectures"]
        occ = v["demandes"] + etapes.get(n, 0)
        servies = v["demandes_servies"] + (etapes.get(n, 0) if ouvert else 0)
        if ouvert or v["par_l_humain"]:
            classe = "utilisé"
        elif occ:
            classe = "oublié"
        else:
            classe = "sans occasion"
        liste.append({
            "nom": n, "pose": n in pose, "dans_la_table": n in dans_table,
            "profil": profil.get(n),
            "appels": v["appels"], "lectures": v["lectures"], "par_l_humain": v["par_l_humain"],
            "occasions": {"demandes": v["demandes"], "etapes": etapes.get(n, 0), "signes": None},
            "servies": servies,
            "reflexe": round(float(servies) / occ, 2) if occ else None,
            "classe": classe,
        })
    ordre = {"oublié": 0, "utilisé": 1, "sans occasion": 2}
    liste.sort(key=lambda s: (ordre[s["classe"]], s["nom"]))
    pas = ["signes dans les gestes (un test écrit, un rapport modifié, un correctif "
           "commité) : pas encore déclarés par savoir-faire"]
    if not table:
        pas.append("table de métier : aucune fiche de l'agent n'en porte — ses demandes ne "
                   "comptent pas comme occasions")
    if md is None:
        pas.append("étapes : mémoire de l'agent introuvable")
    return {"agent": os.path.basename(os.path.normpath(dossier)), "dossier": dossier,
            "jours": jours, "depuis": premier, "sessions": sessions,
            "savoir_faire": liste, "pas_mesure": pas}


def releve(racine, un_seul="", jours=JOURS, un_agent=""):
    import vue
    d = vue.donnees(vue.scanne(racine, un_seul), racine)
    agents = []
    for p in d["projets"]:
        for a in p["agents"]:
            if a["declare"] == "non" and not a["memoire"]:
                continue
            nom = a["nom"] or p["nom"]
            if un_agent and nom.lower() != un_agent.lower():
                continue
            r = releve_agent(a["dossier"], jours, a["memoire"] or None)
            r["projet"], r["agent"] = p["nom"], nom
            agents.append(r)
    return {"format": 1, "quand": datetime.datetime.now().isoformat(timespec="seconds"),
            "racine": d["racine"], "jours": jours, "agents": agents}


# ── l'élagage (lot 2.4) ─────────────────────────────────────────────────────
#
# Seuls sortent : les doublons (même cible, ou un savoir-faire que le paquet sert
# déjà), les liens cassés sans cible dans la bibliothèque. Un lien cassé que le
# profil nomme est réparé ; un savoir-faire du profil absent est relié. L'usage ne
# fait plus rien sortir (décision de l'humain, 22/12/2026 : le peu d'appels pouvait
# venir du harnais lui-même, qui ne donnait pas le réflexe) : ce qui est hors
# métier se retire par `retire NOM`, nommé, sur un jugement de métier.
# Jamais rien d'effacé : un lien retiré est noté dans le journal de l'agent, une
# copie est déplacée ; `remet NOM` défait. Dix au plus par agent, hors ceux du
# paquet (choix de l'humain le 22/12/2026 ; huit dans le plan du 20/12) : au-delà,
# la liste est rendue à l'humain, rien n'est choisi pour lui.

PLAFOND = 10
# Hors plafond, comme ceux du paquet : la porte de la mémoire de l'agent (`/projet
# <clé>`), quand elle est la sienne (choix de l'humain le 22/12/2026). Prise dans la
# bibliothèque, elle compte comme les autres.
HORS_PLAFOND = {"projet"}
JOURNAL = os.path.join(".claude", "skills-retires.json")
RANGEMENT = os.path.join(".claude", "skills-retires")
_LISTE = re.compile(r"^competences\s*:\s*$")
_LISTE_ATELIER = re.compile(r"^competences-atelier\s*:\s*$")
_ITEM = re.compile(r"^\s+-\s+(\S+)\s*(?:#.*)?$")


def bibliotheque():
    import socle
    return os.path.join(socle.maison(), ".claude-competences")


def competences_du_profil(dossier):
    """{nom: chemin} des savoir-faire des fiches de l'agent : la liste `competences:`
    (chemin sous la bibliothèque) et la liste `competences-atelier:` (chemin
    ABSOLU, lu à côté de la fiche : ceux que l'atelier a écrits lui-même)."""
    import outils
    rendu = {}
    for f in outils.fiches_de(dossier):
        try:
            with open(f, encoding="utf-8", errors="replace") as h:
                l = h.read().replace("\r\n", "\n").split("\n")
        except OSError:
            continue
        if not l or l[0].strip() != "---":
            continue
        dans = None
        for x in l[1:]:
            if x.strip() == "---":
                break
            if _LISTE.match(x):
                dans = "bibliotheque"
                continue
            if _LISTE_ATELIER.match(x):
                dans = "atelier"
                continue
            m = _ITEM.match(x) if dans else None
            if m:
                chemin = m.group(1).strip("'\"")
                if dans == "atelier":
                    chemin = os.path.normpath(os.path.join(os.path.dirname(f), chemin))
                rendu.setdefault(os.path.basename(chemin.rstrip("/\\")).lower(), chemin)
            elif dans and x.strip() and not x.startswith(" "):
                dans = None
    return rendu


def du_paquet():
    d = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "skills")
    try:
        return {n.lower() for n in os.listdir(d) if os.path.isdir(os.path.join(d, n))}
    except OSError:
        return set()


def _a_soi(vraie, biblio):
    """Le chemin réel est hors de la bibliothèque, du paquet et du cache des paquets :
    c'est un savoir-faire de l'agent ou de l'atelier."""
    paquet = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "skills")
    v = vraie.replace("\\", "/").lower()
    for racine in (biblio, paquet):
        r = os.path.normcase(os.path.realpath(racine)).replace("\\", "/").lower().rstrip("/")
        if v == r or v.startswith(r + "/"):
            return False
    return "/plugins/cache/" not in v and "/.claude-competences/" not in v


def cible(p):
    """La cible d'un lien (symbolique ou jonction), ou None pour un vrai dossier."""
    try:
        t = os.readlink(p)
    except (OSError, ValueError, NotImplementedError):
        return None
    return t[4:] if t.startswith("\\\\?\\") else t


def lie(vers, lien):
    """Un lien de dossier : une jonction sous Windows (sans droit d'administrateur),
    un lien symbolique ailleurs."""
    if os.name == "nt":
        import _winapi
        _winapi.CreateJunction(vers, lien)
    else:
        os.symlink(vers, lien, target_is_directory=True)


def _delie(lien):
    # Une jonction se retire comme un dossier vide ; sa cible reste intacte.
    if os.name == "nt":
        os.rmdir(lien)
    else:
        os.unlink(lien)


def plan_elagage(r, jours_min=None):
    """Les gestes proposés pour un agent, depuis son relevé : [{geste, nom, raison,
    …}] et ce qui reste au-delà du plafond. Pur sur le disque : lecture seule."""
    dossier = r["dossier"]
    d = os.path.join(dossier, ".claude", "skills")
    biblio = bibliotheque()
    paquet = du_paquet()
    ec = ecartes(dossier)
    # Ce que l'humain a écarté chez cet agent ne se relie ni ne se répare plus, même
    # si sa fiche le nomme : la fiche sert d'autres agents.
    profil = {k: v for k, v in competences_du_profil(dossier).items() if k not in ec}
    lu_j = None
    if r["depuis"]:
        try:
            t = datetime.datetime.strptime(r["depuis"][:19], "%Y-%m-%dT%H:%M:%S").replace(
                tzinfo=datetime.timezone.utc)
            lu_j = (datetime.datetime.now(datetime.timezone.utc) - t).days
        except ValueError:
            lu_j = None
    jours_min = int(r["jours"] * 0.9) if jours_min is None else jours_min
    horizon_court = lu_j is None or lu_j < jours_min
    gestes, gardes, cibles, hors = [], [], {}, []
    try:
        noms = os.listdir(d)
    except OSError:
        noms = []
    # Entre deux entrées de même cible, celle qui porte le nom de la cible reste.
    noms.sort(key=lambda b: (os.path.basename(os.path.realpath(os.path.join(d, b))).lower() != b.lower(),
                             b.lower()))
    for brut in noms:
        p = os.path.join(d, brut)
        if not os.path.isdir(p) and cible(p) is None:
            continue
        n = brut.lower()
        t = cible(p)
        voulu = os.path.join(biblio, profil[n]) if n in profil else None
        if t is not None and not os.path.isdir(p):
            if voulu and os.path.isdir(voulu):
                gestes.append({"geste": "réparer", "nom": brut, "raison": "lien cassé ; le profil le nomme",
                               "vers": voulu})
                gardes.append(n)
            else:
                gestes.append({"geste": "retirer", "nom": brut, "raison": "lien cassé, sans cible"})
            continue
        vraie = os.path.normcase(os.path.realpath(p))
        if n in paquet:
            if t is not None and _a_soi(vraie, biblio):
                # Un lien vers un savoir-faire de l'agent lui-même (22/12/2026 : la
                # contre-expertise d'un agent n'était pas celle du paquet). Gardé, signalé.
                gestes.append({"geste": "conflit", "nom": brut,
                               "raison": "même nom qu'un savoir-faire du paquet, mais le sien "
                                         "(%s) : gardé ; à renommer" % t})
                cibles[vraie] = brut
                gardes.append(n)
                continue
            gestes.append({"geste": "retirer", "nom": brut, "raison": "doublon : le paquet le sert déjà"})
            continue
        if vraie in cibles:
            gestes.append({"geste": "retirer", "nom": brut,
                           "raison": "doublon de %s (même cible)" % cibles[vraie]})
            continue
        cibles[vraie] = brut
        if t is None and voulu and os.path.isdir(voulu):
            gestes.append({"geste": "remplacer", "nom": brut,
                           "raison": "copie locale ; la bibliothèque tient la version à jour",
                           "vers": voulu})
        if n in HORS_PLAFOND and _a_soi(vraie, biblio):
            hors.append(n)
        gardes.append(n)
    for n, chemin in sorted(profil.items()):
        if n in gardes or any(g["nom"].lower() == n for g in gestes) or n in paquet:
            continue
        voulu = os.path.join(biblio, chemin)
        if os.path.isdir(voulu):
            gestes.append({"geste": "relier", "nom": n, "raison": "nommé par le profil, absent",
                           "vers": voulu})
            gardes.append(n)
        else:
            gestes.append({"geste": "profil", "nom": n,
                           "raison": "nommé par le profil, introuvable dans la bibliothèque"})
    return {"projet": r.get("projet"), "agent": r.get("agent"), "dossier": dossier,
            "lu_jours": lu_j, "horizon_court": horizon_court, "gestes": gestes,
            "gardes": sorted(gardes), "hors_plafond": sorted(hors), "ecartes": sorted(ec),
            "au_dela": max(0, len(gardes) - len(hors) - PLAFOND)}


def _journal(dossier):
    p = os.path.join(dossier, JOURNAL)
    try:
        with open(p, encoding="utf-8") as h:
            v = json.load(h)
        return v if isinstance(v, list) else []
    except (OSError, ValueError):
        return []


def _note(dossier, entree):
    v = _journal(dossier)
    v.append(entree)
    p = os.path.join(dossier, JOURNAL)
    tmp = p + ".tmp"
    with open(tmp, "w", encoding="utf-8") as h:
        json.dump(v, h, ensure_ascii=False, indent=1)
    os.replace(tmp, p)


def applique(plan):
    """Joue les gestes d'un plan sur le disque. Rend [(geste, nom, fait ou motif)]."""
    import shutil
    dossier = plan["dossier"]
    d = os.path.join(dossier, ".claude", "skills")
    jour = datetime.date.today().isoformat()
    rendu = []
    for g in plan["gestes"]:
        p = os.path.join(d, g["nom"])
        try:
            ecart = {"ecarte": True} if g.get("ecarte") else {}
            if g["geste"] == "retirer":
                t = cible(p)
                if t is not None:
                    _note(dossier, dict({"quand": jour, "nom": g["nom"], "cible": t,
                                         "raison": g["raison"]}, **ecart))
                    _delie(p)
                else:
                    ou = os.path.join(dossier, RANGEMENT, jour, g["nom"])
                    os.makedirs(os.path.dirname(ou), exist_ok=True)
                    shutil.move(p, ou)
                    _note(dossier, dict({"quand": jour, "nom": g["nom"], "copie": ou,
                                         "raison": g["raison"]}, **ecart))
                rendu.append((g["geste"], g["nom"], "fait"))
            elif g["geste"] == "écarter":
                _note(dossier, {"quand": jour, "nom": g["nom"], "raison": g["raison"], "ecarte": True})
                rendu.append((g["geste"], g["nom"], "fait (noté, rien n'était posé)"))
            elif g["geste"] == "réparer":
                t = cible(p)
                _note(dossier, {"quand": jour, "nom": g["nom"], "cible": t, "raison": g["raison"]})
                _delie(p)
                lie(g["vers"], p)
                rendu.append((g["geste"], g["nom"], "fait"))
            elif g["geste"] == "remplacer":
                ou = os.path.join(dossier, RANGEMENT, jour, g["nom"])
                os.makedirs(os.path.dirname(ou), exist_ok=True)
                shutil.move(p, ou)
                _note(dossier, {"quand": jour, "nom": g["nom"], "copie": ou, "raison": g["raison"]})
                lie(g["vers"], p)
                rendu.append((g["geste"], g["nom"], "fait"))
            elif g["geste"] == "relier":
                os.makedirs(d, exist_ok=True)
                lie(g["vers"], p)
                rendu.append((g["geste"], g["nom"], "fait"))
            else:
                rendu.append((g["geste"], g["nom"], "à faire à la main : " + g["raison"]))
        except OSError as e:
            rendu.append((g["geste"], g["nom"], "ÉCHEC : %s" % e))
    return rendu


def ecartes(dossier):
    """Les noms écartés chez CET agent par l'humain alors que sa fiche les nomme : la
    dernière entrée du journal pour ce nom porte `ecarte`, et `remet` ne l'a pas levé."""
    dernier = {}
    for e in _journal(dossier):
        if e.get("nom"):
            dernier[e["nom"].lower()] = e
    return {n for n, e in dernier.items() if e.get("ecarte")}


def plan_retrait(dossier, nom, raison, ecarte=False):
    """Le plan qui retire UN savoir-faire nommé, jugé hors métier par l'humain.
    Si le profil le nomme, il reviendrait au prochain élagage : sans `ecarte`, lève
    ValueError ; avec, l'écart est noté pour cet agent seul (une fiche sert plusieurs
    agents, 22/12/2026), qu'il soit posé ou pas encore. OSError s'il n'y a rien à faire."""
    d = os.path.join(dossier, ".claude", "skills")
    try:
        brut = next(b for b in os.listdir(d) if b.lower() == nom.lower())
    except (OSError, StopIteration):
        brut = None
    profil = competences_du_profil(dossier)
    nomme = (brut or nom).lower() in profil
    if brut is None:
        if ecarte and nomme:
            return {"dossier": dossier, "gestes": [{"geste": "écarter", "nom": nom.lower(),
                                                     "raison": raison, "ecarte": True}]}
        raise OSError("%s n'est pas posé chez cet agent" % nom)
    if nomme and not ecarte:
        raise ValueError("%s est nommé par le profil de l'agent : `--ecarte` l'écarte chez cet "
                         "agent seul, sinon il revient au prochain élagage" % brut)
    g = {"geste": "retirer", "nom": brut, "raison": raison}
    if nomme:
        g["ecarte"] = True
    return {"dossier": dossier, "gestes": [g]}


def remet(dossier, nom):
    """Défait le dernier retrait de `nom` noté au journal : le lien est recréé, ou
    la copie remise en place. Rend un message, ou lève OSError."""
    import shutil
    v = [e for e in _journal(dossier) if e.get("nom", "").lower() == nom.lower()]
    if not v or v[-1].get("remis"):
        raise OSError("rien au journal pour %s" % nom)
    e = v[-1]
    leve = {"quand": datetime.date.today().isoformat(), "nom": e["nom"], "remis": True}
    if not e.get("copie") and not e.get("cible"):
        # Un écart sans rien de posé : le lever suffit, l'élagage le reliera.
        _note(dossier, leve)
        return "%s : écart levé ; le prochain élagage le relie" % e["nom"]
    p = os.path.join(dossier, ".claude", "skills", e["nom"])
    if os.path.lexists(p):
        if cible(p) is None:
            raise OSError("%s existe déjà, rien n'est écrasé" % p)
        _delie(p)
    if e.get("copie"):
        shutil.move(e["copie"], p)
        _note(dossier, leve)
        return "%s : copie remise en place" % e["nom"]
    lie(e["cible"], p)
    _note(dossier, leve)
    return "%s : lien remis vers %s" % (e["nom"], e["cible"])


def _taux(x):
    return "—" if x is None else "%d %%" % round(100 * x)


def terminal(m, out=None):
    out = out or sys.stdout
    out.write("Savoir-faire — fenêtre de %d jours · %s\n\n" % (m["jours"], m["quand"]))
    for a in m["agents"]:
        lu = ("lu depuis %s, %d session(s)" % (a["depuis"][:10], a["sessions"])
              if a["depuis"] else "aucune transcription lue")
        out.write("%s / %s — %s\n" % (a["projet"], a["agent"], lu))
        for s in a["savoir_faire"]:
            o = s["occasions"]
            out.write("  %-14s %-28s ouvert %d (+%d par l'humain) · occasions %d (demandes %d, "
                      "étapes %d) · réflexe %s%s\n" % (
                          s["classe"], s["nom"], s["appels"] + s["lectures"], s["par_l_humain"],
                          o["demandes"] + o["etapes"], o["demandes"], o["etapes"],
                          _taux(s["reflexe"]), "" if s["pose"] else " · pas posé chez lui"))
        for x in a["pas_mesure"]:
            out.write("  PAS MESURÉ : %s\n" % x)
        out.write("\n")


def terminal_elagage(plans, go, out=None):
    out = out or sys.stdout
    for p in plans:
        out.write("%s / %s — %s\n" % (
            p["projet"], p["agent"],
            ("lu sur %d jours" % p["lu_jours"]) if p["lu_jours"] is not None else "aucune transcription lue"))
        for g in p["gestes"]:
            out.write("  %-9s %-30s %s%s\n" % (g["geste"], g["nom"], g["raison"],
                                              (" — " + g["profil"]) if g.get("profil") else ""))
        out.write("  gardés : %d (plafond %d, hors paquet%s)%s\n\n" % (
            len(p["gardes"]), PLAFOND,
            "".join(" et hors " + n for n in p["hors_plafond"]),
            (" — %d de trop : à choisir avec l'humain, rien n'est choisi pour lui" % p["au_dela"])
            if p["au_dela"] else ""))
    if not go:
        out.write("À blanc : rien n'est écrit. `--go --agents-arretes` sur UN agent "
                  "(`--projet`, `--agent`) pour jouer ses gestes ; `remet NOM` défait.\n")


def _options(args, quoi):
    import vue
    racine = vue.valeur(args, "--racine")
    racine = vue.resous(vue.developpe("~/Agentic" if racine is None else racine))
    if not vue.est_dir(racine):
        sys.stderr.write("harnais savoir-faire : racine introuvable : %s\n" % racine)
        return None
    j = vue.valeur(args, "--jours")
    try:
        jours = int(j) if j is not None else JOURS
    except ValueError:
        sys.stderr.write("harnais savoir-faire : --jours attend un nombre\n")
        return None
    return racine, vue.valeur(args, "--projet") or "", jours, vue.valeur(args, "--agent") or ""


def main(args):
    if "-h" in args or "--help" in args:
        sys.stdout.write(
            "harnais savoir-faire [--racine R] [--projet NOM] [--agent NOM] [--jours 60] [--json]\n"
            "harnais savoir-faire elague [mêmes options] [--go --agents-arretes]\n"
            "harnais savoir-faire retire NOM --projet P [--agent A] --raison \"…\" --agents-arretes [--ecarte]\n"
            "harnais savoir-faire remet NOM --projet P [--agent A] [--racine R]\n\n"
            "Pour chaque agent, ses savoir-faire : appels, lectures, occasions (étapes,\n"
            "demandes reprises de la table de métier), taux de réflexe, et la classe :\n"
            "utilisé, oublié, sans occasion. Strictement en lecture.\n\n"
            "`elague` propose, à blanc, ce qui sort (doublons, liens cassés) et ce qui se\n"
            "relie ou se répare d'après les fiches de l'agent ; l'usage ne fait rien sortir.\n"
            "`--go --agents-arretes` le joue sur un seul agent. `retire` sort UN savoir-faire\n"
            "jugé hors métier, avec sa raison (refusé si sa fiche le nomme, sauf `--ecarte` :\n"
            "l'écart vaut pour cet agent seul, et l'élagage ne le relie plus). Rien n'est\n"
            "effacé : chaque retrait est noté dans `.claude/skills-retires.json`, et\n"
            "`remet NOM` le défait.\n")
        return 0
    sous = args[0] if args and args[0] in ("elague", "remet", "retire") else None
    reste = args[1:] if sous else args
    o = _options(reste, sous)
    if o is None:
        return 2
    racine, projet, jours, agent = o
    if sous == "retire":
        import vue
        nom = reste[0] if reste and not reste[0].startswith("--") else None
        raison = (vue.valeur(reste, "--raison") or "").strip()
        if not nom or not projet:
            sys.stderr.write("harnais savoir-faire retire NOM --projet P [--agent A] --raison \"…\" "
                             "--agents-arretes\n")
            return 2
        if "--agents-arretes" not in reste:
            sys.stderr.write("harnais savoir-faire retire : `--agents-arretes` manque — un agent ouvert "
                             "garde ses savoir-faire en tête ; arrête-le d'abord.\n")
            return 2
        if not raison:
            sys.stderr.write("harnais savoir-faire retire : `--raison` manque — le journal la garde, "
                             "pour qu'on sache plus tard pourquoi il est sorti.\n")
            return 2
        m = releve(racine, projet, jours, agent)
        if len(m["agents"]) != 1:
            sys.stderr.write("harnais savoir-faire retire : %d agent(s) trouvés, il en faut un "
                             "(`--agent`)\n" % len(m["agents"]))
            return 2
        try:
            plan = plan_retrait(m["agents"][0]["dossier"], nom, raison, "--ecarte" in reste)
        except ValueError as e:
            sys.stderr.write("harnais savoir-faire retire : %s\n" % e)
            return 2
        except OSError as e:
            sys.stderr.write("harnais savoir-faire retire : %s\n" % e)
            return 1
        faits = applique(plan)
        for g, n, x in faits:
            sys.stdout.write("  %-9s %-30s %s\n" % (g, n, x))
        return 1 if any(x.startswith("ÉCHEC") for _, _, x in faits) else 0
    if sous == "remet":
        nom = reste[0] if reste and not reste[0].startswith("--") else None
        if not nom or not projet:
            sys.stderr.write("harnais savoir-faire remet NOM --projet P [--agent A]\n")
            return 2
        m = releve(racine, projet, jours, agent)
        if len(m["agents"]) != 1:
            sys.stderr.write("harnais savoir-faire remet : %d agent(s) trouvés, il en faut un "
                             "(`--agent`)\n" % len(m["agents"]))
            return 2
        try:
            sys.stdout.write(remet(m["agents"][0]["dossier"], nom) + "\n")
        except OSError as e:
            sys.stderr.write("harnais savoir-faire remet : %s\n" % e)
            return 1
        return 0
    m = releve(racine, projet, jours, agent)
    if sous == "elague":
        plans = [plan_elagage(a) for a in m["agents"]]
        go = "--go" in reste
        if go and "--agents-arretes" not in reste:
            sys.stderr.write("harnais savoir-faire elague : `--agents-arretes` manque — un agent "
                             "ouvert garde ses savoir-faire en tête ; arrête-le d'abord.\n")
            return 2
        if go and len(plans) != 1:
            sys.stderr.write("harnais savoir-faire elague : un agent à la fois (%d visés) — "
                             "`--projet` et `--agent`.\n" % len(plans))
            return 2
        if "--json" in reste and not go:
            sys.stdout.write(json.dumps({"format": 1, "plans": plans}, ensure_ascii=True) + "\n")
            return 0
        terminal_elagage(plans, go)
        if go:
            faits = applique(plans[0])
            for g, n, x in faits:
                sys.stdout.write("  %-9s %-30s %s\n" % (g, n, x))
            return 1 if any(x.startswith("ÉCHEC") for _, _, x in faits) else 0
        return 0
    if "--json" in reste:
        sys.stdout.write(json.dumps(m, ensure_ascii=True) + "\n")
    else:
        terminal(m)
    return 0
