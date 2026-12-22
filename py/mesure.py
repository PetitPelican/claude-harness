# -*- coding: utf-8 -*-
"""LA MESURE — les chiffres du parc en une commande, datés (21/12/2026).

Les audits du CTO se refaisaient à la main, agent par agent, et ne se
comparaient pas d'une fois sur l'autre. Cette commande rend, pour chaque agent
d'un atelier, ce qui dit si le harnais tient chez lui :

- les versions : déclarée, inscrite, servie (la vue d'équipe les lit déjà) ;
- le battement de chaque crochet : dernier passage, sortie, erreur, lenteurs ;
- les renvois des sept derniers jours, garde par garde ;
- la taille de sa mémoire : état, todo, décisions, faits (et faits vides) ;
- ses savoir-faire posés ;
- l'étape en cours de son parcours, et la part des étapes closes avec une
  preuve machine (les clôtures que note la fin de tour).

Strictement en lecture. `--json` pour un programme (HUD), le terminal sinon.
Chaque chiffre dit d'où il vient ; ce qui n'a pas pu être lu se dit « pas
mesuré », jamais zéro.
"""
import datetime
import json
import os
import sys
import time

# Un crochet sans battement depuis plus longtemps est dit « muet ».
MUET_H = 48


def _lignes(p):
    try:
        with open(p, encoding="utf-8", errors="replace") as h:
            return sum(1 for _ in h)
    except OSError:
        return None


def _memoire(dossier, md):
    import memoire
    import briefing
    r = memoire.resous(dossier)
    rendu = {"state": None, "todo": None, "decisions": None, "faits": None, "faits_vides": None,
              "faits_proposes": None, "faits_lectures": None, "faits_froides": None,
              "etat_plafond": None, "decisions_a_archiver": None}
    if md:
        rendu["state"] = _lignes(os.path.join(md, "state.md"))
        rendu["todo"] = _lignes(os.path.join(md, "todo.md"))
        # Lot 3.5 : le plafond de l'état, en observation — compté, pas exigé.
        import etat
        rendu["etat_plafond"] = etat.ETAT_MAX
    # Les décisions vivent dans `docs/` du dossier de lancement ou du dépôt, ou
    # à côté de l'état : la première trouvée.
    bases = [dossier] + [b for b in (r.racine, r.projet) if b]
    cands = [os.path.join(b, "docs", "decisions.md") for b in bases]
    for cand in cands + ([os.path.join(md, "decisions.md")] if md else []):
        n = _lignes(cand)
        if n is not None:
            rendu["decisions"] = n
            # Lot 3.6 : les décisions de plus de 90 jours, encore parmi les actives.
            import decisions
            rendu["decisions_a_archiver"] = decisions.a_archiver(cand)
            break
    if r.fact and os.path.isdir(r.fact):
        fs = [os.path.join(r.fact, n) for n in sorted(os.listdir(r.fact)) if n.endswith(".md")]
        rendu["faits"] = len(fs)
        import faits
        rendu["faits_vides"] = sum(1 for f in fs if faits.jamais_remplie(f))
        # Lot 3.2 : les faits proposés par cet agent, pas encore tranchés.
        rendu["faits_proposes"] = len(faits.en_attente(r.fact, dossier))
        # Lot 3.4 : les ouvertures de fiches par cet agent ; les fiches jamais
        # lues en 60 jours d'observation (proposées au retrait ou à la fusion).
        rendu["faits_lectures"] = faits.lectures_de(r.fact, dossier)
        rendu["faits_froides"] = len(faits.froides(r.fact))
    return rendu


def _savoir_faire(dossier):
    d = os.path.join(dossier, ".claude", "skills")
    try:
        return len([n for n in os.listdir(d) if os.path.isdir(os.path.join(d, n))])
    except OSError:
        return 0


def _parcours(dossier, md):
    if not md:
        return None
    import briefing
    import memoire
    try:
        l = briefing.ligne_parcours(md, memoire.resous(dossier))
    except Exception:       # noqa — une ligne de parcours illisible n'arrête pas la mesure
        return None
    if not l:
        return None
    l = l[len("parcours: "):] if l.startswith("parcours: ") else l
    # « aucun — écris le chantier… » : le conseil est pour l'agent, pas pour la mesure.
    return "aucun" if l.startswith("aucun") else l


def _clotures(dossier, maintenant):
    """Les étapes cochées que la fin de tour a notées (lot 1.4 et 1.7), par sorte :
    preuve, preuve-perimee, sans-preuve, jugement, sans-controle ; sur tout ce qui
    est gardé et sur sept jours. `part_preuve` : la part close avec une preuve
    machine à jour, None sans clôture. Lot 2.5 : pour les étapes qui nomment un
    savoir-faire, ouvert, non ouvert, raison écrite ; `reflexe_etapes` = ouvert
    sur ouvert et non ouvert, None sans cas."""
    import parcours
    tout, semaine, sf, dem = {}, {}, {}, {}
    for c in parcours.clotures(dossier):
        s = c.get("sorte")
        if not isinstance(s, str):
            continue
        tout[s] = tout.get(s, 0) + 1
        q = c.get("quand")
        if isinstance(q, (int, float)) and q >= maintenant - 7 * 86400:
            semaine[s] = semaine.get(s, 0) + 1
        x = c.get("savoir_faire")
        if isinstance(x, dict) and isinstance(x.get("sorte"), str):
            sf[x["sorte"]] = sf.get(x["sorte"], 0) + 1
        x = c.get("demande")
        if isinstance(x, dict) and isinstance(x.get("sorte"), str):
            dem[x["sorte"]] = dem.get(x["sorte"], 0) + 1
    n = sum(tout.values())
    k = sf.get("ouvert", 0) + sf.get("non-ouvert", 0)
    # Lot 4.4. Registre vide : rien à quoi comparer, la clôture sort du taux.
    kd = sum(v for s, v in dem.items() if s != "registre-vide")
    return {"tout": tout, "7j": semaine,
            "part_preuve": round(float(tout.get("preuve", 0)) / n, 2) if n else None,
            "savoir_faire": sf,
            "reflexe_etapes": round(float(sf.get("ouvert", 0)) / k, 2) if k else None,
            "demande": dem,
            "part_citee": round(float(dem.get("citee", 0)) / kd, 2) if kd else None}


def _redites(dossier):
    """Lot 5 : les lignes du briefing que l'écart a redites plus de trois fois — des
    alarmes qui reviennent sans que rien ne les règle. `pires` : les trois plus redites."""
    import json
    try:
        with open(os.path.join(dossier, ".claude", ".briefing.json"), encoding="utf-8") as h:
            v = json.load(h)
    except (OSError, ValueError):
        return {"plus_de_3": 0, "pires": []}
    r = v.get("redites") if isinstance(v, dict) else None
    if not isinstance(r, dict):
        return {"plus_de_3": 0, "pires": []}
    trop = [x for x in r.values() if isinstance(x, dict) and isinstance(x.get("n"), int) and x["n"] > 3]
    trop.sort(key=lambda x: -x["n"])
    return {"plus_de_3": len(trop),
            "pires": [{"n": x["n"], "ligne": str(x.get("ligne", ""))} for x in trop[:3]]}


def _crochets(dossier, maintenant):
    import battement
    rendu, renvois, erreurs = {}, {}, []
    semaine = maintenant - 7 * 86400
    for nom, v in sorted(battement.de(dossier).items()):
        quand = v.get("quand") if isinstance(v.get("quand"), int) else 0
        refus = [r for r in v.get("refus", []) if isinstance(r, list) and len(r) == 2
                 and r[0] >= semaine]
        for _, g in refus:
            renvois[g] = renvois.get(g, 0) + 1
        de = v.get("derniere_erreur") if isinstance(v.get("derniere_erreur"), dict) else None
        if de and de.get("quand", 0) >= semaine:
            erreurs.append({"crochet": nom, "quand": de.get("quand"), "erreur": de.get("erreur")})
        rendu[nom] = {
            "age_h": round((maintenant - quand) / 3600.0, 1) if quand else None,
            "code": v.get("code"),
            "ms": v.get("ms"),
            "erreur": v.get("erreur"),
            "lents_7j": len([t for t in v.get("lents", []) if isinstance(t, (int, float))
                             and t >= semaine]),
            "refus_7j": len(refus),
        }
    return rendu, renvois, erreurs


def releve(racine, un_seul=""):
    import vue
    maintenant = time.time()
    d = vue.donnees(vue.scanne(racine, un_seul), racine)
    import leurre
    essais = leurre.derniers()
    agents = []
    for p in d["projets"]:
        for a in p["agents"]:
            # Un dossier sans paquet déclaré ni mémoire n'est pas un agent.
            if a["declare"] == "non" and not a["memoire"]:
                continue
            crochets, renvois, erreurs = _crochets(a["dossier"], maintenant)
            muets = sorted(n for n, c in crochets.items()
                           if c["age_h"] is not None and c["age_h"] > MUET_H)
            agents.append({
                "projet": p["nom"],
                "agent": a["nom"] or p["nom"],
                "dossier": a["dossier"],
                "versions": {"declare": a["declare"], "inscrit": a["inscrit"],
                             "inscrite": a["inscrite"],
                             "servie": (a["trace"] or {}).get("version")},
                "crochets": crochets,
                "battement": "jamais" if not crochets else ("muet" if len(muets) == len(crochets)
                                                            else "vivant"),
                "renvois_7j": renvois,
                "erreurs_7j": erreurs,
                "memoire": _memoire(a["dossier"], a["memoire"]),
                "savoir_faire": _savoir_faire(a["dossier"]),
                "parcours": _parcours(a["dossier"], a["memoire"]),
                "clotures": _clotures(a["dossier"], maintenant),
                "redites": _redites(a["dossier"]),
                "carnet": _carnet(a["dossier"]),
                "leurre": _leurre(essais.get((a["trace"] or {}).get("version"))),
            })
    return {"format": 1, "quand": datetime.datetime.now().isoformat(timespec="seconds"),
            "paquet": d["paquet"], "racine": d["racine"], "agents": agents,
            "pas_mesure": ["questions par motif : aucune trace des questions posées n'est tenue"]}


def _carnet(dossier):
    """Lot 4.2 : les annonces du carnet adressées à cet agent — versées, servies,
    acquittées. None hors équipe (pas de carnet)."""
    import briefing
    import carnet
    try:
        esp = carnet.espace(dossier, False)
    except Exception:       # noqa — un dossier illisible : pas de carnet
        return None
    return carnet.bilan(esp, briefing._nom(dossier))


def _leurre(essai):
    """Le dernier essai sur leurre de la version SERVIE à l'agent, ou None si
    cette version n'a jamais été essayée (`harnais leurre --paquet <cache>`)."""
    if not essai:
        return None
    r = essai.get("resultats") or {}
    return {"quand": essai.get("quand"),
            "ok": sorted(c for c, v in r.items() if v.get("verdict") == "OK"),
            "echecs": sorted(c for c, v in r.items() if v.get("verdict") == "ÉCHEC"),
            "pas_mesure": sorted(c for c, v in r.items() if v.get("verdict") == "PAS MESURÉ")}


def _txt(v):
    return "—" if v is None else str(v)


def terminal(m):
    out = sys.stdout
    out.write("Mesure du %s · paquet %s · %s\n\n" % (m["quand"], _txt(m["paquet"]), m["racine"]))
    for a in m["agents"]:
        v = a["versions"]
        out.write("%s / %s\n" % (a["projet"], a["agent"]))
        out.write("  versions   déclaré %s · inscrit %s (%s) · servie %s\n" % (
            _txt(v["declare"]), _txt(v["inscrit"]), _txt(v["inscrite"]), _txt(v["servie"])))
        if not a["crochets"]:
            out.write("  battement  JAMAIS — aucun crochet n'a laissé de trace\n")
        else:
            lents = sum(c["lents_7j"] for c in a["crochets"].values())
            age = min(c["age_h"] for c in a["crochets"].values() if c["age_h"] is not None)
            out.write("  battement  %s · %d crochet(s) · dernier il y a %s h · fins de tour > 30 s (7 j) : %d\n"
                      % (a["battement"], len(a["crochets"]), age, lents))
        if a["erreurs_7j"]:
            for e in a["erreurs_7j"]:
                out.write("  ERREUR     %s : %s\n" % (e["crochet"], e["erreur"]))
        if a["renvois_7j"]:
            out.write("  renvois    %s\n" % " · ".join(
                "%s %d" % (g, n) for g, n in sorted(a["renvois_7j"].items(), key=lambda x: -x[1])))
        lr = a["leurre"]
        if lr is None:
            out.write("  leurre     version servie jamais essayée\n")
        else:
            out.write("  leurre     %d garde(s) OK%s, essai du %s\n" % (
                len(lr["ok"]), (" · ÉCHEC : " + ", ".join(lr["echecs"])) if lr["echecs"] else "",
                time.strftime("%d/%m %H:%M", time.localtime(lr["quand"] or 0))))
        mm = a["memoire"]
        out.write("  mémoire   état %s l.%s · todo %s l. · décisions %s l.%s · faits %s (vides %s, proposés %s, lus %s, froides %s)\n" % (
            _txt(mm["state"]),
            (" (plafond %d dépassé)" % mm["etat_plafond"]) if (mm.get("etat_plafond") and mm["state"]
                                                              and mm["state"] > mm["etat_plafond"]) else "",
            _txt(mm["todo"]), _txt(mm["decisions"]),
            (" (%d à archiver)" % mm["decisions_a_archiver"]) if mm.get("decisions_a_archiver") else "",
            _txt(mm["faits"]),
            _txt(mm["faits_vides"]), _txt(mm["faits_proposes"]),
            _txt(mm["faits_lectures"]), _txt(mm["faits_froides"])))
        out.write("  savoir-faire %d · parcours %s\n" % (a["savoir_faire"], _txt(a["parcours"])))
        c = a.get("carnet")
        if c is not None:
            out.write("  carnet     %d annonce(s) pour lui · servies %d · acquittées %d\n"
                      % (c["adressees"], c["servies"], c["acquittees"]))
        rd = a.get("redites")
        if rd and rd["plus_de_3"]:
            out.write("  briefing  %d ligne(s) redite(s) plus de trois fois · la pire : %d× « %s »\n"
                      % (rd["plus_de_3"], rd["pires"][0]["n"], rd["pires"][0]["ligne"][:70]))
        cl = a["clotures"]
        out.write("  clôtures  %s%s%s\n\n" % (
            "aucune notée" if cl["part_preuve"] is None else "%d %% avec preuve machine · %s" % (
                round(100 * cl["part_preuve"]),
                ", ".join("%s %d" % (k, v) for k, v in sorted(cl["tout"].items()))),
            "" if cl["reflexe_etapes"] is None else
            " · savoir-faire de l'étape ouvert %d %%" % round(100 * cl["reflexe_etapes"]),
            "" if not cl["demande"] else " · demande d'origine citée %s (%s)" % (
                "—" if cl["part_citee"] is None else "%d %%" % round(100 * cl["part_citee"]),
                ", ".join("%s %d" % (k, v) for k, v in sorted(cl["demande"].items())))))
    for x in m["pas_mesure"]:
        out.write("PAS MESURÉ : %s\n" % x)


def main(args):
    if "-h" in args or "--help" in args:
        sys.stdout.write(
            "harnais mesure [--racine R] [--projet NOM] [--json]\n\n"
            "Les chiffres du parc, agent par agent : versions, battement des crochets,\n"
            "renvois par garde (7 j), taille de la mémoire, savoir-faire, parcours.\n"
            "Strictement en lecture.\n")
        return 0
    import vue
    racine = vue.valeur(args, "--racine")
    racine = vue.resous(vue.developpe("~/Agentic" if racine is None else racine))
    if not vue.est_dir(racine):
        sys.stderr.write("harnais mesure : racine introuvable : %s\n" % racine)
        return 2
    m = releve(racine, vue.valeur(args, "--projet") or "")
    if "--json" in args:
        sys.stdout.write(json.dumps(m, ensure_ascii=True) + "\n")
    else:
        terminal(m)
    return 0
