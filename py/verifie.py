# -*- coding: utf-8 -*-
"""`harnais verifie NOM [--json]` — une vérification du harnais, un résultat daté.

Liste du CTO (22/12/2026, `CTO/docs/verifications-harnais.md`) : le savoir-faire
« vérifier le harnais » du CTO et la section Monitoring de HUD lancent les MÊMES
commandes, et chacune écrit un résultat daté, dans une forme commune réglée avec
HUD :

    {"numero", "nom", "etat": "bon" | "mauvais" | "pas_mesure", "quand", "duree_s",
     "paquet", "claude_code", "ecarts": [{"agent", "constat", "geste",
     "destinataire"}], "pas_mesure": [...]}

Le dernier résultat va dans `~/.claude/verifications/<nom>.json`, chaque passage
ajoute une ligne à `historique.jsonl`. « Jamais lancé » (pas de fichier) et « sans
résultat récent » se calculent chez qui lit. Aucun modèle, aucun envoi à un agent,
aucun texte de conversation.

Livrées : 1 `versions` (servie et inscrite contre la dernière version du poste),
2 `marche` (l'étiquette de la version du paquet dans le dépôt que lit le marché).
"""
import json
import os
import subprocess
import sys
import time

import socle

ACTIF_J = 14          # un agent démarré dans les 14 derniers jours est « actif »


def dossier():
    return socle.partage("verifications")


def version_paquet():
    racine = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    try:
        with open(os.path.join(racine, ".claude-plugin", "plugin.json"), encoding="utf-8") as f:
            return json.load(f).get("version")
    except (OSError, ValueError):
        return None


def version_claude_code():
    v = os.environ.get("CLAUDE_CODE_VERSION") or ""
    return v or None


def _iso():
    """ISO 8601 avec le décalage en `+01:00`, que `Date.parse` lit partout."""
    z = time.strftime("%z")
    return time.strftime("%Y-%m-%dT%H:%M:%S") + (z[:3] + ":" + z[3:] if len(z) == 5 else "")


def resultat(numero, nom, ecarts, pas_mesure, debut, mesure=True):
    """La forme commune. `mesure=False` : rien n'a pu être jugé."""
    if not mesure:
        etat = "pas_mesure"
    else:
        etat = "mauvais" if ecarts else "bon"
    return {"numero": numero, "nom": nom, "etat": etat,
            "quand": _iso(),
            "duree_s": round(time.time() - debut, 2),
            "paquet": version_paquet(), "claude_code": version_claude_code(),
            "ecarts": ecarts, "pas_mesure": pas_mesure}


def ecris(res, d=None):
    d = d or dossier()
    os.makedirs(d, exist_ok=True)
    tmp = os.path.join(d, res["nom"] + ".json.tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, indent=1)
    os.replace(tmp, os.path.join(d, res["nom"] + ".json"))
    with open(os.path.join(d, "historique.jsonl"), "a", encoding="utf-8") as f:
        f.write(json.dumps(res, ensure_ascii=False) + "\n")


def _nom_agent(chemin):
    base = os.path.join(socle.maison(), "Documents", "CLAUDE")
    try:
        r = os.path.relpath(chemin, base)
    except ValueError:
        return chemin
    return chemin if r.startswith("..") else r.replace("\\", "/").replace("/agents/", "/")


def _hors_essais(chemin):
    t = os.path.realpath(os.environ.get("TEMP") or os.environ.get("TMPDIR") or "/tmp").lower()
    return not os.path.realpath(chemin).lower().startswith(t)


def inscrites():
    """{dossier: version} des inscriptions du paquet en portée projet ou locale."""
    f = os.path.join(socle.maison(), ".claude", "plugins", "installed_plugins.json")
    try:
        with open(f, encoding="utf-8") as h:
            d = json.load(h)
    except (OSError, ValueError):
        return None
    out = {}
    for cle, es in (d.get("plugins") or {}).items():
        if not cle.startswith("harnais@"):
            continue
        for e in es if isinstance(es, list) else []:
            p = e.get("projectPath")
            if p and e.get("scope") in ("project", "local"):
                out[os.path.normcase(os.path.abspath(p))] = e.get("version")
    return out


def verifie_versions(servies, inscrit, derniere, maintenant=None):
    """Vérification n° 1. `servies` : les traces de démarrage (`versions.releve`)."""
    maintenant = maintenant or time.time()
    ecarts, pas_mesure = [], []
    if not derniere:
        return [], ["aucune version installée sur le poste"], False
    if inscrit is None:
        pas_mesure.append("registre des inscriptions illisible : « inscrit » pas jugé")
    for x in sorted(servies, key=lambda x: x.get("dossier", "")):
        d = str(x.get("dossier") or "")
        if not d or not _hors_essais(d):
            continue
        try:
            t = time.mktime(time.strptime(str(x.get("demarre"))[:19], "%Y-%m-%dT%H:%M:%S"))
        except ValueError:
            continue
        if maintenant - t > ACTIF_J * 86400:
            continue
        agent = _nom_agent(d)
        if x.get("version") != derniere:
            ecarts.append({"agent": agent, "constat": "sert la %s, la dernière est la %s"
                           % (x.get("version"), derniere),
                           "geste": "relancer l'agent au repos (il prend la version inscrite)",
                           "destinataire": "agent"})
        v = (inscrit or {}).get(os.path.normcase(os.path.abspath(d)))
        if inscrit is not None and v is not None and v != derniere:
            ecarts.append({"agent": agent, "constat": "inscrit en %s, la dernière est la %s" % (v, derniere),
                           "geste": "poser la dernière version chez cet agent", "destinataire": "Harness"})
    return ecarts, pas_mesure, True


def depot_du_marche(nom="atelier"):
    f = os.path.join(socle.maison(), ".claude", "plugins", "known_marketplaces.json")
    try:
        with open(f, encoding="utf-8") as h:
            src = (json.load(h).get(nom) or {}).get("source") or {}
    except (OSError, ValueError):
        return None
    if src.get("source") == "github" and src.get("repo"):
        return "https://github.com/%s.git" % src["repo"]
    return src.get("url")


def etiquettes(depot, version, timeout=30):
    """Les références de l'étiquette `v<version>` dans le dépôt, ou None si injoignable."""
    try:
        r = subprocess.run(["git", "ls-remote", "--tags", depot, "refs/tags/v%s" % version],
                           capture_output=True, text=True, timeout=timeout)
    except (OSError, subprocess.TimeoutExpired):
        return None
    if r.returncode != 0:
        return None
    return [l for l in r.stdout.splitlines() if l.strip()]


def verifie_marche(depot, version, lire=etiquettes):
    """Vérification n° 2 : la version du paquet est étiquetée dans le dépôt du marché."""
    if not depot:
        return [], ["le marché « atelier » n'est pas déclaré sur ce poste"], False
    if not version:
        return [], ["version du paquet illisible"], False
    refs = lire(depot, version)
    if refs is None:
        return [], ["dépôt du marché injoignable (%s)" % depot], False
    if not refs:
        return [{"agent": "poste", "constat": "l'étiquette v%s manque dans %s" % (version, depot),
                 "geste": "publier la version dans le dépôt que lit le marché",
                 "destinataire": "Harness"}], [], True
    return [], [], True


def joue(nom):
    debut = time.time()
    if nom == "versions":
        import versions
        e, p, m = verifie_versions(versions.releve(), inscrites(), versions.derniere_installee())
        return resultat(1, "versions", e, p, debut, m)
    if nom == "marche":
        e, p, m = verifie_marche(depot_du_marche(), version_paquet(), etiquettes)
        return resultat(2, "marche", e, p, debut, m)
    raise KeyError(nom)


NOMS = ("versions", "marche")

# La liste du CTO (CTO/docs/verifications-harnais.md, 22/12/2026), pour qu'une
# application de suivi montre aussi celles jamais lancées sans la recopier en dur.
# `frequence_h` : 24 quotidienne, 168 hebdomadaire, 0 « à chaque passage ».
# `duree_max_s` : au-delà, qui lance peut abandonner l'attente.
LISTE = (
    (1, "versions", "Version du paquet par agent : déclarée, inscrite, servie", 24, 30),
    (2, "marche", "Le marché pointe sur le dépôt où la version est publiée", 24, 45),
    (3, "battements", "Battement de chaque garde, par agent actif", 24, None),
    (4, "leurre", "Leurre en matrice (garde × voie × variante × panne)", 24, None),
    (5, "regles", "Règles deny en place, disableAllHooks absent", 24, None),
    (6, "claude-code", "Version de Claude Code comparée au dernier leurre vert", 0, None),
    (7, "refus", "Refus par garde sur 7 jours, fausses alertes", 168, None),
    (8, "renvois", "Renvois de fin de tour par garde", 168, None),
    (9, "todo", "État des todo par agent", 24, None),
    (10, "briefing", "Taille du briefing par agent", 168, None),
    (11, "faits", "Fiches de faits vides ou froides, plafonds", 168, None),
    (12, "parcours", "Étapes closes sans preuve ou preuve masquée", 168, None),
    (13, "tokens", "Part du harnais dans la dépense (lourd, jamais en continu)", 168, None),
    (14, "retention", "Transcriptions plus vieilles que le réglage", 168, None),
)


def liste():
    return [{"numero": n, "nom": nom, "libelle": lib, "frequence_h": f,
             "livree": nom in NOMS, "duree_max_s": d} for n, nom, lib, f, d in LISTE]


def main(args):
    """Sort en 0 quel que soit l'état de la vérification ; ≠ 0 seulement si l'outil
    lui-même échoue (nom inconnu, erreur). Ne pose jamais de question."""
    if "--dossier" in args:
        print(os.path.abspath(dossier()))
        return 0
    if "--liste" in args:
        if "--json" in args:
            print(json.dumps(liste(), ensure_ascii=False, indent=1))
        else:
            for x in liste():
                print("%2d %-12s %s%s" % (x["numero"], x["nom"], x["libelle"],
                                          "" if x["livree"] else " (pas encore livrée)"))
        return 0
    noms = [a for a in args if not a.startswith("-")] or list(NOMS)
    inconnus = [n for n in noms if n not in NOMS]
    if inconnus:
        sys.stderr.write("harnais verifie : inconnue(s) %s — livrées : %s\n" % (", ".join(inconnus), ", ".join(NOMS)))
        return 2
    res = [joue(n) for n in noms]
    for r in res:
        ecris(r)
    if "--json" in args:
        print(json.dumps(res if len(res) > 1 else res[0], ensure_ascii=False, indent=1))
    else:
        for r in res:
            print("%-2d %-10s %-10s %s" % (r["numero"], r["nom"], r["etat"], r["quand"]))
            for e in r["ecarts"]:
                print("     ✗ %s — %s → %s (%s)" % (e["agent"], e["constat"], e["geste"], e["destinataire"]))
            for p in r["pas_mesure"]:
                print("     ? %s" % p)
    return 0
