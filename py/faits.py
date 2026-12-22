# -*- coding: utf-8 -*-
"""LES FAITS (lot 3, 21/12/2026).

`harnais faits vides` — les fiches de faits jamais remplies sortent (lot 3.1).
Une fiche naît désormais avec son premier fait ; celles que l'adoption posait en
gabarit « À REMPLIR » (39 % des fiches du parc) ne disent rien et sonnaient
chaque matin. Une fiche n'est retirée que si CHACUNE de ses lignes vient d'un
gabarit d'adoption, ou si elle est vide : un seul fait écrit la garde. La base
reste toujours, et une fiche à en-tête (les réglages de la Production vivent
dans celui de `rules.md`) aussi.

À blanc par défaut. `--go --agents-arretes` sur un seul projet.
"""
import os
import re
import sys

_NOM = "\x00NOM\x00"


_CACHE = []


def _motifs():
    """Les lignes des gabarits d'adoption, le nom du projet en joker (calculées une fois)."""
    if _CACHE:
        return _CACHE[0]
    _CACHE.append(_compile())
    return _CACHE[0]


def _compile():
    import adopte
    rendu = set()
    for f in (adopte.stack_md, adopte.architecture_md, adopte.rules_md, adopte.workflow_md):
        for l in f(_NOM).split("\n"):
            l = l.strip()
            if l:
                rendu.add(l)
    return [re.compile("^" + re.escape(l).replace(re.escape(_NOM), ".+") + "$") for l in rendu]


def jamais_remplie(p, motifs=None):
    """Vrai si la fiche est vide, ou n'est faite que de lignes de gabarit."""
    try:
        with open(p, "rb") as h:
            t = h.read().decode("utf-8")
    except (OSError, UnicodeDecodeError):
        return False
    lignes = [l.strip() for l in t.split("\n") if l.strip()]      # `strip` ôte aussi le `\r`
    if not lignes:
        return True
    if lignes[0] == "---":
        # Un en-tête porte des réglages : on n'y touche pas. Aucune ligne de
        # gabarit n'est « --- » aujourd'hui, la règle tiendrait sans ce test ;
        # il reste pour le jour où un gabarit aurait une ligne faite du seul nom.
        return False
    motifs = _motifs() if motifs is None else motifs
    return all(any(m.match(l) for m in motifs) for l in lignes)


def vides(fact):
    """Les fiches jamais remplies d'un dossier de faits, la base exceptée."""
    import socle
    try:
        noms = sorted(n for n in os.listdir(fact) if n.endswith(".md"))
    except OSError:
        return []
    m = _motifs()
    return [n for n in noms if n not in socle.FAITS_NAISSANCE
            and jamais_remplie(os.path.join(fact, n), m)]


def releve(racine, un_seul=""):
    """[(projet, dossier des faits, [fiches vides])], un dossier de faits une fois."""
    import memoire
    import vue
    d = vue.donnees(vue.scanne(racine, un_seul), racine)
    rendu, vus = [], set()
    for p in d["projets"]:
        for a in p["agents"]:
            try:
                f = memoire.resous(a["dossier"]).fact
            except Exception:       # noqa — une mémoire illisible ne bloque pas le relevé
                f = None
            if not f or not os.path.isdir(f):
                continue
            k = os.path.normcase(os.path.realpath(f))
            if k in vus:
                continue
            vus.add(k)
            rendu.append((p["nom"], f, vides(f)))
    return rendu


AIDE = (
    "harnais faits vides [--racine R] [--projet NOM] [--go --agents-arretes]\n"
    "harnais faits propose --fiche F --niveau N --source S [--titre T] \"le fait\"\n"
    "harnais faits candidats\n"
    "harnais faits tranche \"<la réponse de l'humain, citée>\" 1=garder 2=rejeter 3=corriger:<texte>\n"
    "harnais faits froides [--racine R] [--projet NOM]\n\n"
    "vides : les fiches de faits jamais remplies (vides, ou faites des seules lignes d'un\n"
    "gabarit d'adoption) ; à blanc, la liste ; `--go --agents-arretes` les retire d'un\n"
    "seul projet. La base et une fiche à en-tête restent toujours.\n"
    "propose : dépose un fait pendant le travail — sa fiche, son niveau (mesuré, observé,\n"
    "supposé, dit, lu), sa source. Rien n'est écrit dans la fiche.\n"
    "candidats : les faits proposés par cet agent, en attente.\n"
    "tranche : en fin de chantier, après UNE question groupée aux boutons (quatre faits au\n"
    "plus), applique la réponse citée — vérifiée dans la transcription. Le paquet écrit\n"
    "les faits gardés, datés et sourcés ; un fait rejeté n'est plus reproposé.\n"
    "froides : les fiches jamais ouvertes en 60 jours de compte, proposées au retrait ou\n"
    "à la fusion — la décision reste à l'humain, rien n'est retiré.\n")


def _option(args, nom):
    if nom in args:
        i = args.index(nom)
        if i + 1 < len(args):
            v = args[i + 1]
            del args[i:i + 2]
            return v
        del args[i]
    return None


def main_propose(args):
    args = list(args)
    fiche, niveau = _option(args, "--fiche"), _option(args, "--niveau")
    source, titre = _option(args, "--source"), _option(args, "--titre")
    code, msg = propose(_agent(), fiche or "", source, niveau, " ".join(args), titre)
    (sys.stdout if code == 0 else sys.stderr).write(msg + "\n")
    return code


def main_candidats(args):
    agent = _agent()
    fact = fact_de(agent)
    cs = en_attente(fact, agent) if fact else []
    if not cs:
        sys.stdout.write("Aucun fait proposé en attente.\n")
        return 0
    for c in cs:
        sys.stdout.write("%d. [%s · %s · %s] %s — source : %s\n" % (
            c["n"], c["fiche"], c["niveau"], c["jour"], c["fait"], c["source"]))
    return 0


def main_tranche(args):
    if not args:
        sys.stderr.write(AIDE)
        return 2
    code, msg = tranche(_agent(), args[0], list(args[1:]))
    (sys.stdout if code == 0 else sys.stderr).write(msg + "\n")
    return code


def main(args):
    if args and args[0] in ("propose", "candidats", "tranche", "froides") and not ("-h" in args or "--help" in args):
        return {"propose": main_propose, "candidats": main_candidats,
                "tranche": main_tranche, "froides": main_froides}[args[0]](args[1:])
    if not args or args[0] != "vides" or "-h" in args or "--help" in args:
        sys.stdout.write(AIDE)
        return 0 if args and args[0] in ("-h", "--help") else (0 if not args else 2)
    import vue
    reste = args[1:]
    racine = vue.valeur(reste, "--racine")
    racine = vue.resous(vue.developpe("~/Agentic" if racine is None else racine))
    if not vue.est_dir(racine):
        sys.stderr.write("harnais faits : racine introuvable : %s\n" % racine)
        return 2
    rel = releve(racine, vue.valeur(reste, "--projet") or "")
    go = "--go" in reste
    if go and "--agents-arretes" not in reste:
        sys.stderr.write("harnais faits vides : `--agents-arretes` manque — un agent ouvert "
                         "garde la liste de ses fiches en tête ; arrête-le d'abord.\n")
        return 2
    if go and len(rel) != 1:
        sys.stderr.write("harnais faits vides : un projet à la fois (%d visés) — `--projet`.\n" % len(rel))
        return 2
    total = 0
    for projet, fact, v in rel:
        total += len(v)
        sys.stdout.write("%s — %s : %s\n" % (projet, fact, ", ".join(v) if v else "aucune fiche vide"))
        if go:
            for n in v:
                os.remove(os.path.join(fact, n))
                sys.stdout.write("  retirée : %s\n" % n)
    if not go:
        sys.stdout.write("\n%d fiche(s) vide(s). À blanc : rien n'est retiré. `--go --agents-arretes` "
                         "sur un projet (`--projet`).\n" % total)
    return 0


# ── LES FAITS PROPOSÉS (lot 3.2, plan approuvé le 20/12/2026) ─────────────────
#
# « Faits : proposés par l'agent, validés par l'humain aux boutons, en une
# question groupée à la fin d'un chantier » (décision de l'humain, 20/12/2026).
# Pendant le travail, l'agent DÉPOSE un fait (`harnais faits propose`) : le fait,
# sa source, sa fiche, son niveau. À la clôture du chantier, la garde de fin de
# tour exige UNE question groupée (quatre faits au plus) ; l'agent rapporte la
# réponse, citée (`harnais faits tranche`), et c'est le paquet qui écrit le fait
# gardé, daté et sourcé, sous la forme que la péremption sait lire. Un fait
# rejeté n'est pas reproposé. La citation est vérifiée dans la transcription,
# comme celle d'un laissez-passer : un pair ou un sous-agent ne tranche pas.
#
# Le magasin vit dans `~/.claude/faits/` (écrit depuis le shell de l'agent, relu
# par la garde : voir `socle.partage`), un fichier par dossier de faits — les
# agents d'une équipe partagent les faits, donc les rejets.

NIVEAUX = ("mesuré", "observé", "supposé", "dit", "lu")
QUESTION_MAX = 4
FAIT_MIN = 12
_FICHE = re.compile(r"^[^\W][\w.-]*\.md$")
TITRES = {"base.md": "Base", "stack.md": "Stack", "rules.md": "Règles",
          "architecture.md": "Architecture", "workflow.md": "Façon de procéder",
          "roles.md": "Rôles", "sources.md": "Sources"}


def _agent():
    return os.path.abspath(os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd())


def fact_de(agent):
    import memoire
    try:
        f = memoire.resous(agent).fact
    except Exception:       # noqa — une mémoire illisible : pas de faits
        return None
    return f if f and os.path.isdir(f) else None


def _magasin(fact):
    import socle
    d = socle.partage("faits")
    try:
        os.makedirs(d, exist_ok=True)
    except OSError:
        pass
    cle = socle.cle_memoire(os.path.realpath(fact)).strip("-") or "faits"
    return os.path.join(d, cle + ".json")


def lis_magasin(fact):
    import json
    try:
        with open(_magasin(fact), encoding="utf-8") as h:
            v = json.load(h)
    except (OSError, ValueError):
        v = {}
    if not isinstance(v, dict):
        v = {}
    for k, vide in (("candidats", []), ("rejetes", []), ("journal", [])):
        if not isinstance(v.get(k), type(vide)):
            v[k] = vide
    v["candidats"] = [c for c in v["candidats"] if isinstance(c, dict) and isinstance(c.get("n"), int)]
    return v


def _ecris_magasin(fact, v):
    import socle
    v["journal"] = v["journal"][-200:]
    socle.ecrire_json(_magasin(fact), v)


def _empreinte(texte):
    import hashlib
    import contournement
    return hashlib.sha256(contournement._normal(texte).encode("utf-8")).hexdigest()[:16]


def en_attente(fact, agent=None):
    """Les faits proposés et pas encore tranchés ; ceux d'un agent si nommé."""
    cs = lis_magasin(fact)["candidats"]
    if agent is not None:
        cle = os.path.normcase(os.path.realpath(agent))
        cs = [c for c in cs if os.path.normcase(os.path.realpath(c.get("agent") or "")) == cle]
    return cs


def propose(agent, fiche, source, niveau, fait, titre=None, jour=None):
    """(code, message). Dépose un fait proposé ; refuse un fait déjà rejeté."""
    import datetime
    fait = " ".join((fait or "").split())
    source = " ".join((source or "").split())
    titre = " ".join((titre or "").split())
    if not _FICHE.match(fiche or "") or fiche.lower() in ("base.md",):
        return 2, ("faits propose : `--fiche` nomme une fiche du dossier des faits (`stack.md`, "
                   "`rules.md`…) ; la base se change à la demande de l'humain, pas par proposition.")
    if niveau not in NIVEAUX:
        return 2, "faits propose : `--niveau` parmi %s." % ", ".join(NIVEAUX)
    if len(fait) < FAIT_MIN:
        return 2, "faits propose : le fait tient en une phrase complète (%d caractères au moins)." % FAIT_MIN
    if not source:
        return 2, ("faits propose : `--source` dit d'où vient le fait (une commande jouée, un "
                   "fichier lu, la phrase de l'humain).")
    fact = fact_de(agent)
    if fact is None:
        return 2, "faits propose : pas de dossier des faits pour %s." % agent
    v = lis_magasin(fact)
    e = _empreinte(fait)
    if e in v["rejetes"]:
        return 2, ("faits propose : ce fait a été REJETÉ par l'humain ; il n'est pas reproposé. "
                   "Si la situation a changé, propose le fait nouveau, avec sa source nouvelle.")
    for c in v["candidats"]:
        if _empreinte(c.get("fait", "")) == e:
            return 0, "faits propose : déjà proposé (n° %d), en attente de l'humain." % c["n"]
    # Un numéro jamais réutilisé, même après tranchage : la réponse de l'humain
    # cite des numéros, un numéro recyclé lui ferait trancher un autre fait.
    n = 1 + max([0] + [c["n"] for c in v["candidats"]]
                + [x["n"] for x in v["journal"] if isinstance(x, dict) and isinstance(x.get("n"), int)])
    jour = jour or datetime.date.today().isoformat()
    v["candidats"].append({"n": n, "fait": fait, "source": source, "fiche": fiche,
                           "niveau": niveau, "titre": titre or fait[:60].rstrip(" ,;:."),
                           "jour": jour, "agent": os.path.realpath(agent)})
    _ecris_magasin(fact, v)
    return 0, ("Fait proposé, n° %d (%s). Il sera tranché par l'humain en fin de chantier, avec "
               "les autres, en une question groupée aux boutons." % (n, fiche))


def _jj(jour_iso):
    a, m, j = jour_iso.split("-")
    return "%s/%s/%s" % (j, m, a)


def ecris_fait(fact, c, texte, jour_iso):
    """Écrit le fait gardé, en section datée et sourcée — la forme que la
    péremption lit (`> **niveau** · JJ/MM/AAAA`). Une fiche absente naît ici,
    avec son premier fait (lot 3.1)."""
    p = os.path.join(fact, c["fiche"])
    try:
        with open(p, encoding="utf-8", newline="") as h:
            t = h.read()
        t = (t if t.endswith("\n") else t + "\n") + "\n"
    except OSError:
        t = "# %s\n\n" % TITRES.get(c["fiche"], c["fiche"][:-3].replace("-", " ").capitalize())
    t += "## %s\n> **%s** · %s — source : %s ; validé par l'humain.\n\n%s\n" % (
        c["titre"], c["niveau"], _jj(jour_iso), c["source"], texte)
    with open(p, "w", encoding="utf-8", newline="") as h:
        h.write(t)
    return p


_DECISION = re.compile(r"^(\d+)=(garder|rejeter|corriger:(.+))$", re.S)


def transcription_de(agent):
    """La transcription de la session en cours : la plus récente du dossier de l'agent."""
    import savoir_faire
    d = savoir_faire.dossier_transcriptions(agent)
    try:
        js = [os.path.join(d, n) for n in os.listdir(d) if n.endswith(".jsonl")]
    except OSError:
        return None
    return max(js, key=os.path.getmtime) if js else None


def tranche(agent, citation, decisions, transcription=None, jour=None):
    """(code, message). Applique la réponse de l'humain, citée et vérifiée."""
    import datetime
    import contournement
    fact = fact_de(agent)
    if fact is None:
        return 2, "faits tranche : pas de dossier des faits pour %s." % agent
    if not decisions:
        return 2, "faits tranche : au moins une décision, `N=garder`, `N=rejeter` ou `N=corriger:<texte>`."
    transcription = transcription or transcription_de(agent)
    if not contournement.citation_valide(citation, transcription):
        return 2, ("faits tranche : la réponse de l'humain n'est pas retrouvée dans ce qu'il a tapé "
                   "ou répondu aux boutons depuis moins de 3 h. Cite-la telle qu'il l'a écrite ; "
                   "un pair ou un sous-agent ne tranche pas.")
    v = lis_magasin(fact)
    par_n = {c["n"]: c for c in v["candidats"]}
    plan = []
    for d in decisions:
        m = _DECISION.match(d.strip())
        if m is None:
            return 2, "faits tranche : « %s » — attendu `N=garder`, `N=rejeter` ou `N=corriger:<texte>`." % d
        n = int(m.group(1))
        if n not in par_n:
            return 2, "faits tranche : pas de fait proposé n° %d en attente." % n
        texte = " ".join(m.group(3).split()) if m.group(3) else None
        if texte is not None and len(texte) < FAIT_MIN:
            return 2, "faits tranche : la correction du n° %d est trop courte." % n
        plan.append((n, m.group(2).split(":")[0], texte))
    jour = jour or datetime.date.today().isoformat()
    sortie = []
    for n, geste, texte in plan:
        c = par_n[n]
        if geste == "rejeter":
            e = _empreinte(c["fait"])
            if e not in v["rejetes"]:
                v["rejetes"].append(e)
            sortie.append("n° %d rejeté — il ne sera pas reproposé." % n)
        else:
            p = ecris_fait(fact, c, texte or c["fait"], jour)
            sortie.append("n° %d %s → %s" % (n, "corrigé et écrit" if texte else "écrit", p))
        v["journal"].append({"n": n, "geste": geste, "jour": jour, "citation": citation[:200],
                             "fiche": c["fiche"]})
        v["candidats"] = [x for x in v["candidats"] if x["n"] != n]
    _ecris_magasin(fact, v)
    sortie.append("Enregistre les fiches écrites avec ` # fact-ok` : l'humain l'a décidé.")
    return 0, "\n".join(sortie)


def tour_de_l_humain(transcription):
    """Vrai si le tour en cours a été ouvert par l'humain, pas par un pair, une
    tâche programmée ou une notification. Sans transcription lisible : faux (on
    ne demande pas une question dans un tour dont on ne sait pas qui l'a ouvert)."""
    import json
    import attente
    import contournement
    if not isinstance(transcription, str) or not transcription:
        return False
    try:
        with open(transcription, "rb") as f:
            taille = os.fstat(f.fileno()).st_size
            f.seek(max(0, taille - 2000000))
            brut = f.read().decode("utf-8", "replace")
    except (OSError, ValueError):
        return False
    dernier = None
    for l in brut.split("\n"):
        try:
            e = json.loads(l)
        except ValueError:
            continue
        if not isinstance(e, dict) or e.get("type") != "user":
            continue
        m = e.get("message")
        c = m.get("content") if isinstance(m, dict) else None
        if isinstance(c, list) and c and all(isinstance(x, dict) and x.get("type") == "tool_result"
                                             for x in c):
            continue
        if attente.renvoi_de_garde(c):
            continue
        if isinstance(c, str):
            dernier = c
        elif isinstance(c, list):
            dernier = " ".join(x.get("text", "") for x in c
                               if isinstance(x, dict) and isinstance(x.get("text"), str))
    return bool(dernier) and not any(h in dernier for h in contournement._HORS)


def chantier_clos(texte_todo):
    """Pas de parcours ouvert : aucune section, ou toutes ses étapes cochées."""
    import briefing
    p = briefing.etapes_todo(texte_todo or "")
    if p is None:
        return True
    return all(e["etat"] in ("x", "X") for e in p[1])


def garde(agent, fact, texte_todo, transcription):
    """Le message de renvoi de fin de chantier, ou None."""
    cs = en_attente(fact, agent)
    if not cs or not chantier_clos(texte_todo) or not tour_de_l_humain(transcription):
        return None
    lot = cs[:QUESTION_MAX]
    lignes = ["  %d. [%s] %s — source : %s" % (c["n"], c["fiche"], c["fait"], c["source"]) for c in lot]
    return MSG_CANDIDATS % {
        "n": len(cs), "lot": len(lot), "liste": "\n".join(lignes),
        "reste": ("\n(%d autre(s) au tour suivant.)" % (len(cs) - len(lot))) if len(cs) > len(lot) else ""}


MSG_CANDIDATS = (
    "attente : le chantier est clos et %(n)d fait(s) proposé(s) attendent l'humain. Pose-lui UNE "
    "question groupée aux boutons de l'app (AskUserQuestion), %(lot)d fait(s) : pour chacun, "
    "garder, corriger ou rejeter.\n\n%(liste)s%(reste)s\n\n"
    "Puis rapporte sa réponse, citée telle qu'il l'a écrite : "
    "`harnais faits tranche \"<sa réponse>\" 1=garder 2=rejeter 3=corriger:<texte>`. "
    "Le paquet écrit les faits gardés, datés et sourcés ; un fait rejeté n'est pas reproposé.")


# ── LA PÉREMPTION DITE À LA LECTURE (lot 3.3, plan approuvé le 20/12/2026) ────
#
# « Un fait non revérifié depuis 4 semaines est présumé faux » : la loi est
# codée depuis le 11/09/2026, mais elle sonnait au briefing, à chaque message,
# pour tous les faits anciens à la fois — une alarme répétée sans effet (5
# « présumés faux » dans le briefing du Harness, chaque tour). Elle se dit
# désormais là où elle sert : quand l'agent OUVRE la fiche pour s'appuyer
# dessus, une fois par session et par fiche, par le crochet qui compte déjà les
# lectures (`usage`, après chaque `Read`). Les règles n'ont pas bougé : une
# section qui porte sa ligne d'établissement vieillit depuis ce jour-là (une
# supposition deux fois plus vite), un fichier sans elle depuis son dernier
# enregistrement, et un fichier jamais enregistré n'a pas d'âge.

MSG_PERIME = ("faits : ce que tu viens d'ouvrir date — %s. Un fait non revérifié depuis "
              "4 semaines est présumé faux, une supposition dès 2 : revérifie avant de "
              "t'appuyer dessus.")


def perimes(ou, noms=None):
    """Les faits périmés du dossier `ou` (toutes les fiches connues, ou `noms`) :
    « fiche › section (établi|supposition, N j) » ou « fiche (N j sans révision) ».
    UN SEUL processus git pour tous les fichiers."""
    import briefing
    import nature
    noms = [n for n in (briefing.fact() if noms is None else noms)
            if os.path.isfile(os.path.join(ou, n))]
    if not noms:
        return []
    dates = briefing.derniers_enregistrements(ou, noms)
    aujd = briefing._aujourdhui()
    out = []
    for nom in noms:
        for (titre, niveau, quand) in briefing.etablissements(briefing.lis(os.path.join(ou, nom))):
            nat = nature.de(nature.Maison.Faits, niveau, None)[0]
            age = aujd - quand
            if float(age) > nature.duree(nat, nature.PEREMPTION_FAIT_J):
                quoi = "supposition" if nat == nature.Nature.Croyance else "établi"
                out.append("%s › %s (%s, %d j)" % (nom, titre, quoi, age))
        d = dates.get(nom)
        if d is not None:
            age = aujd - d
            if float(age) > nature.PEREMPTION_FAIT_J:
                out.append("%s (%d j sans révision)" % (nom, age))
    return out


def est_une_fiche(chemin):
    """Une fiche de faits : un `.md` posé directement dans un dossier `fact/`
    (`brain/fact/` seul, `fact/` en équipe). Les deux séparateurs : sous Windows
    le chemin lu arrive à barres inverses."""
    if not isinstance(chemin, str):
        return False
    parties = chemin.replace("\\", "/").split("/")
    return (len(parties) >= 2 and parties[-2] == "fact" and parties[-1].endswith(".md")
            and not parties[-1].startswith("."))


def dit_a_la_lecture(chemin, session):
    """Le message à joindre à la lecture d'une fiche périmée, une fois par
    session et par fiche ; None sinon."""
    if not est_une_fiche(chemin):
        return None
    p = os.path.realpath(chemin)
    if not os.path.isfile(p):
        return None
    ps = perimes(os.path.dirname(p), [os.path.basename(p)])
    if not ps:
        return None
    import json
    import socle
    s = "".join(c if (c.isascii() and (c.isalnum() or c in "_-")) else "-"
                for c in (session or "sans-session"))
    temoin = os.path.join(socle.socle(), "attente", s + ".perimes")
    try:
        with open(temoin, encoding="utf-8") as h:
            deja = json.load(h)
    except (OSError, ValueError):
        deja = []
    if not isinstance(deja, list):
        deja = []
    cle = os.path.normcase(p)
    if cle in deja:
        return None
    deja.append(cle)
    os.makedirs(os.path.dirname(temoin), exist_ok=True)
    with open(temoin, "w", encoding="utf-8") as h:
        json.dump(deja, h)
    return MSG_PERIME % " · ".join(ps)


# ── LA LECTURE DES FAITS, MESURÉE (lot 3.4, plan approuvé le 20/12/2026) ──────
#
# Personne ne savait si une fiche de faits servait : le compteur d'usage ne
# voyait que les notes de mémoire. Chaque OUVERTURE d'une fiche (`Read`, par le
# même crochet que la péremption) est désormais comptée, par fiche et par agent,
# dans `~/.claude/faits/<clé>.lectures.json`, à côté du magasin des faits
# proposés. Une fiche jamais lue en 60 jours d'observation est PROPOSÉE au
# retrait ou à la fusion (`harnais faits froides`) : la décision reste à
# l'humain, le paquet ne retire rien. La base n'est jamais proposée : c'est
# l'identité du projet, servie par le briefing.
#
# Avant 60 jours de compte, rien n'est froid : l'absence de mesure n'est pas
# une absence de lecture.

FROIDE_J = 60


def _lectures(fact):
    return _magasin(fact)[:-len(".json")] + ".lectures.json"


def lis_lectures(fact):
    import json
    try:
        with open(_lectures(fact), encoding="utf-8") as h:
            v = json.load(h)
    except (OSError, ValueError):
        v = {}
    if not isinstance(v, dict):
        v = {}
    if not isinstance(v.get("depuis"), str):
        v["depuis"] = None
    if not isinstance(v.get("fiches"), dict):
        v["fiches"] = {}
    return v


def note_la_lecture(chemin, agent, jour=None):
    """Compte une ouverture de la fiche `chemin` par `agent` (son dossier)."""
    import datetime
    import socle
    p = os.path.realpath(chemin)
    fact, nom = os.path.dirname(p), os.path.basename(p)
    jour = jour or datetime.date.today().isoformat()
    v = lis_lectures(fact)
    if v["depuis"] is None:
        v["depuis"] = jour
    f = v["fiches"].get(nom)
    if not isinstance(f, dict):
        f = {}
    f["n"] = (f.get("n") if isinstance(f.get("n"), int) else 0) + 1
    f["derniere"] = jour
    ag = f.get("agents") if isinstance(f.get("agents"), dict) else {}
    qui = os.path.basename(os.path.normpath(agent)) if agent else "?"
    ag[qui] = (ag.get(qui) if isinstance(ag.get(qui), int) else 0) + 1
    f["agents"] = ag
    v["fiches"][nom] = f
    socle.ecrire_json(_lectures(fact), v)


def _jours(depuis_iso, jour_iso):
    import datetime
    try:
        a = datetime.date.fromisoformat(depuis_iso)
        b = datetime.date.fromisoformat(jour_iso)
    except (TypeError, ValueError):
        return None
    return (b - a).days


def froides(fact, jour=None):
    """Les fiches jamais lues depuis FROIDE_J jours — seulement après FROIDE_J
    jours de compte. La base n'en est jamais."""
    import datetime
    jour = jour or datetime.date.today().isoformat()
    v = lis_lectures(fact)
    obs = _jours(v["depuis"], jour)
    if obs is None or obs < FROIDE_J:
        return []
    try:
        noms = sorted(n for n in os.listdir(fact) if n.endswith(".md") and not n.startswith("."))
    except OSError:
        return []
    out = []
    for n in noms:
        if n.lower() == "base.md":
            continue
        f = v["fiches"].get(n)
        d = f.get("derniere") if isinstance(f, dict) else None
        age = _jours(d, jour) if d else None
        if age is None or age >= FROIDE_J:
            out.append(n)
    return out


def lectures_de(fact, agent):
    """Le nombre d'ouvertures de fiches par cet agent (son dossier), depuis le début du compte."""
    qui = os.path.basename(os.path.normpath(agent))
    total = 0
    for f in lis_lectures(fact)["fiches"].values():
        if isinstance(f, dict) and isinstance(f.get("agents"), dict):
            n = f["agents"].get(qui)
            total += n if isinstance(n, int) else 0
    return total


def main_froides(args):
    import vue
    racine = vue.valeur(args, "--racine")
    racine = vue.resous(vue.developpe("~/Agentic" if racine is None else racine))
    if not vue.est_dir(racine):
        sys.stderr.write("harnais faits : racine introuvable : %s\n" % racine)
        return 2
    total = 0
    vus = set()
    for projet, fact, _ in releve(racine, vue.valeur(args, "--projet") or ""):
        if fact in vus:
            continue
        vus.add(fact)
        v = lis_lectures(fact)
        fr = froides(fact)
        total += len(fr)
        if v["depuis"] is None:
            etat = "aucune lecture comptée encore"
        else:
            etat = ", ".join(fr) if fr else "aucune fiche froide"
            etat += " (compte depuis le %s)" % v["depuis"]
        sys.stdout.write("%s — %s : %s\n" % (projet, fact, etat))
    sys.stdout.write("\n%d fiche(s) jamais lue(s) en %d jours : à retirer ou à fusionner, sur la "
                     "décision de l'humain. Le paquet ne retire rien.\n" % (total, FROIDE_J))
    return 0
