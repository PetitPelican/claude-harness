# -*- coding: utf-8 -*-
"""`harnais pbi` (0.20.8) : la carte d'un rapport PBIR, la recherche d'un champ et la
connexion retrouvée. Tout se fait sur un faux rapport fabriqué ici : aucun vrai
rapport, aucune donnée."""
import contextlib
import io
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ICI = os.path.dirname(os.path.abspath(__file__))
RACINE = os.path.dirname(ICI)
sys.path.insert(0, os.path.join(RACINE, "py"))
sys.path.insert(0, ICI)
import pbi  # noqa: E402

LANCEUR = os.path.join(RACINE, "bin", "harnais")


def _ecris(p, contenu):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8") as f:
        f.write(contenu if isinstance(contenu, str) else json.dumps(contenu))


def _col(table, prop):
    return {"Column": {"Expression": {"SourceRef": {"Entity": table}}, "Property": prop}}


def _mes(table, prop):
    return {"Measure": {"Expression": {"SourceRef": {"Entity": table}}, "Property": prop}}


def _visuel(nom, type_, roles=None, titre=None, pos=(0, 0, 100, 50), **plus):
    v = {"visualType": type_}
    if roles:
        v["query"] = {"queryState": {r: {"projections": [{"field": f, "queryRef": "x"} for f in l]}
                                     for r, l in roles.items()}}
    if titre:
        v["visualContainerObjects"] = {"title": [{"properties": {"text": {"expr": {
            "Literal": {"Value": "'%s'" % titre}}}}}]}
    d = {"name": nom, "position": dict(zip(("x", "y", "width", "height"), pos)), "visual": v}
    d.update(plus)
    return d


TMDL_VENTES = """table Ventes
\tlineageTag: 1

\tmeasure 'Nb Leads' = COUNTROWS(Ventes)
\t\tformatString: 0
\t\tlineageTag: 2

\tmeasure 'Taux d''essai' =
\t\t\tDIVIDE(
\t\t\t\t[Nb Leads],
\t\t\t\tCOUNTROWS(Visites)
\t\t\t)
\t\tlineageTag: 3

\tmeasure Panier = ```
\t\t\tVAR n = [Nb Leads]
\t\t\tRETURN n * 2
\t\t\t```

\tcolumn Pays
\t\tdataType: string
\t\tsummarizeBy: none

\tcolumn 'Date de vente'
\t\tdataType: dateTime

\tpartition Ventes = m
\t\tmode: import
\t\tsource = ...
"""

TMDL_VISITES = """table 'Visites web'
\tmeasure Visites = COUNTROWS('Visites web')

\tmeasure Mix =
\t\t\t// [Visites] en commentaire
\t\t\t[Panier] + [Taux d'essai] + MAX('Ventes'[Pays]) + LEN("[Visites]")
\t\tformatString: 0

\tcolumn Canal
"""


def _zone(nom, paragraphes, pos):
    v = _visuel(nom, "textbox", pos=pos)
    v["visual"]["objects"] = {"general": [{"properties": {"paragraphs": [
        {"textRuns": [{"value": t, "textStyle": {"fontSize": "12pt"}}]} for t in paragraphes]}}]}
    return v


def faux_projet(racine, nom="Essai"):
    """Un projet PBIP complet : rapport de 3 pages, modèle de 2 tables."""
    rep = os.path.join(racine, nom + ".Report")
    mod = os.path.join(racine, nom + ".SemanticModel")
    _ecris(os.path.join(racine, nom + ".pbip"), {"artifacts": [{"report": {"path": nom + ".Report"}}]})
    _ecris(os.path.join(rep, "definition.pbir"),
           {"version": "4.0", "datasetReference": {"byPath": {"path": "../%s.SemanticModel" % nom}}})
    d = os.path.join(rep, "definition")
    _ecris(os.path.join(d, "report.json"), {"filterConfig": {"filters": [{"name": "f0", "field": _col("Ventes", "Pays")}]}})
    # L'ordre des pages n'est pas l'ordre alphabétique des dossiers.
    _ecris(os.path.join(d, "pages", "pages.json"), {"pageOrder": ["p_zeta", "p_alpha", "p_cache"],
                                                    "activePageName": "p_zeta"})
    _ecris(os.path.join(d, "pages", "p_zeta", "page.json"),
           {"name": "p_zeta", "displayName": "Synthèse", "width": 1280, "height": 720,
            "filterConfig": {"filters": [{"name": "f1", "field": _col("Visites web", "Canal"),
                                          "filter": {"Where": [{"Condition": {"In": {"Values": [[{"Literal": {"Value": "'SECRET-VALEUR'"}}]]}}}]}}]}})
    vd = os.path.join(d, "pages", "p_zeta", "visuals")
    _ecris(os.path.join(vd, "v1", "visual.json"), _visuel(
        "v1", "card", {"Values": [_mes("Ventes", "Nb Leads")]}, titre="Leads du mois", pos=(10, 20, 200, 100)))
    _ecris(os.path.join(vd, "v2", "visual.json"), _visuel(
        "v2", "clusteredBarChart",
        {"Category": [_col("Ventes", "Pays")],
         "Y": [_mes("Ventes", "Taux d'essai"),
               {"Aggregation": {"Expression": _col("Visites web", "Canal"), "Function": 2}}]},
        pos=(10, 200, 600, 300),
        filterConfig={"filters": [{"name": "f2", "field": _mes("Ventes", "Panier")}]}))
    _ecris(os.path.join(vd, "g1", "visual.json"),
           {"name": "g1", "position": {"x": 700, "y": 20, "width": 300, "height": 300},
            "visualGroup": {"displayName": "Bloc droit", "groupMode": "ScaleMode"}})
    _ecris(os.path.join(vd, "v3", "visual.json"), _visuel(
        "v3", "lineChart",
        {"Category": [{"HierarchyLevel": {"Expression": {"Hierarchy": {
            "Expression": {"SourceRef": {"Entity": "Ventes"}}, "Hierarchy": "Date de vente Hiérarchie"}},
            "Level": "Année"}}],
         "Y": [_mes("Visites web", "Visites")]},
        pos=(700, 20, 300, 150), parentGroupName="g1"))
    _ecris(os.path.join(vd, "v4", "visual.json"), _visuel("v4", "textbox", isHidden=True, pos=(0, 0, 50, 50)))
    # Le titre lu à l'écran d'un visuel sans titre : une zone de texte juste au-dessus.
    _ecris(os.path.join(vd, "z1", "visual.json"), _zone("z1", ["Taux d'essai", "par pays"], (10, 170, 400, 25)))
    # Au-dessus du visuel groupé v3, mais hors de son groupe : ne le coiffe pas.
    _ecris(os.path.join(vd, "z0", "visual.json"), _zone("z0", ["Hors groupe"], (700, 0, 300, 15)))
    _ecris(os.path.join(vd, "casse", "visual.json"), "{ pas du json")
    _ecris(os.path.join(d, "pages", "p_alpha", "page.json"), {"name": "p_alpha", "displayName": "Détail"})
    _ecris(os.path.join(d, "pages", "p_alpha", "visuals", "t1", "visual.json"), _visuel(
        "t1", "tableEx", {"Values": [_col("Ventes", "Pays"), _mes("Ventes", "Nb Leads")]}))
    _ecris(os.path.join(d, "pages", "p_alpha", "visuals", "z3", "visual.json"),
           _zone("z3", ["Nb Leads : le nombre de leads"], (0, 600, 400, 40)))
    _ecris(os.path.join(d, "pages", "p_cache", "page.json"),
           {"name": "p_cache", "displayName": "Brouillon", "visibility": "HiddenInViewMode"})
    _ecris(os.path.join(mod, "definition", "tables", "Ventes.tmdl"), TMDL_VENTES)
    _ecris(os.path.join(mod, "definition", "tables", "Visites web.tmdl"), TMDL_VISITES)
    _ecris(os.path.join(mod, "definition", "cultures", "fr-FR.tmdl"),
           "cultureInfo fr-FR\n\tlinguisticMetadata =\n\t\t\t{\"Nb Leads\": {}}\n")
    # Le cache de données d'un modèle : jamais ouvert.
    _ecris(os.path.join(mod, ".pbi", "cache.abf"), "DONNEES")
    return rep


class _Base(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.rep = faux_projet(self.dir)

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)


class Trouver(_Base):
    def test_depuis_le_projet_le_pbip_le_rapport_ou_un_sous_dossier(self):
        for p in (self.dir, os.path.join(self.dir, "Essai.pbip"), self.rep,
                  os.path.join(self.rep, "definition", "pages", "p_zeta")):
            self.assertEqual(pbi.rapports(p), [self.rep], p)

    def test_saute_git_et_node_modules(self):
        faux_projet(os.path.join(self.dir, "node_modules"), "Leurre")
        faux_projet(os.path.join(self.dir, ".git"), "Leurre")
        self.assertEqual(pbi.rapports(self.dir), [self.rep])

    def test_plusieurs_rapports_sont_tous_rendus(self):
        autre = faux_projet(os.path.join(self.dir, "b"), "Autre")
        self.assertEqual(sorted(pbi.rapports(self.dir)), sorted([self.rep, autre]))

    def test_le_modele_relie(self):
        self.assertEqual(pbi.modele_de(self.rep), os.path.join(self.dir, "Essai.SemanticModel"))


class Lire(_Base):
    def setUp(self):
        super().setUp()
        self.r = pbi.lis_rapport(self.rep)

    def test_pages_dans_l_ordre_du_rapport(self):
        self.assertEqual([p["nom"] for p in self.r["pages"]], ["Synthèse", "Détail", "Brouillon"])
        self.assertEqual([p["cachee"] for p in self.r["pages"]], [False, False, True])

    def test_champs_par_nature(self):
        v = {x["id"]: x for x in self.r["pages"][0]["visuels"]}
        self.assertEqual(v["v1"]["roles"], {"Values": ["Ventes.Nb Leads"]})
        self.assertEqual(v["v1"]["titre"], "Leads du mois")
        self.assertEqual(v["v1"]["position"], [10, 20, 200, 100])
        self.assertEqual(v["v2"]["roles"]["Y"], ["Ventes.Taux d'essai", "Visites web.Canal"])
        self.assertEqual(v["v2"]["mesures"], ["Ventes.Taux d'essai"])
        self.assertEqual(v["v3"]["roles"]["Category"], ["Ventes.Date de vente Hiérarchie.Année"])
        self.assertEqual(v["v3"]["groupe"], "g1")
        self.assertEqual((v["g1"]["type"], v["g1"]["titre"]), ("groupe", "Bloc droit"))
        self.assertTrue(v["v4"]["cache"])
        self.assertNotIn("casse", v)  # un visual.json illisible est sauté, pas fatal

    def test_filtres_par_champ_jamais_par_valeur(self):
        self.assertEqual(self.r["filtres"], ["Ventes.Pays"])
        self.assertEqual(self.r["pages"][0]["filtres"], ["Visites web.Canal"])
        self.assertNotIn("SECRET-VALEUR", json.dumps(self.r, ensure_ascii=False))
        self.assertNotIn("SECRET-VALEUR", pbi.texte_carte(self.r, tout=True))

    def test_le_modele_tmdl(self):
        t = self.r["modele"]["tables"]
        self.assertEqual(sorted(t), ["Ventes", "Visites web"])
        self.assertEqual(sorted(t["Ventes"]["mesures"]), ["Nb Leads", "Panier", "Taux d'essai"])
        self.assertEqual(t["Ventes"]["colonnes"], ["Pays", "Date de vente"])
        self.assertEqual(t["Ventes"]["mesures"]["Nb Leads"], "COUNTROWS(Ventes)")
        self.assertIn("[Nb Leads],", t["Ventes"]["mesures"]["Taux d'essai"])
        self.assertNotIn("lineageTag", t["Ventes"]["mesures"]["Taux d'essai"])
        self.assertIn("VAR n = [Nb Leads]", t["Ventes"]["mesures"]["Panier"])
        self.assertNotIn("```", t["Ventes"]["mesures"]["Panier"])

    def test_le_cache_de_donnees_n_est_jamais_ouvert(self):
        vrai = open
        ouverts = []

        def espion(p, *a, **k):
            ouverts.append(str(p))
            return vrai(p, *a, **k)
        with mock.patch("builtins.open", espion):
            pbi.lis_rapport(self.rep)
        self.assertTrue(ouverts)
        self.assertFalse([p for p in ouverts if p.endswith(".abf")])

    def test_format_d_avant(self):
        vieux = os.path.join(self.dir, "Vieux.Report")
        _ecris(os.path.join(vieux, "report.json"), {"sections": []})
        r = pbi.lis_rapport(vieux)
        self.assertEqual(r["format"], "ancien")
        self.assertIn("format d'avant PBIR", pbi.texte_carte(r))


class Carte(_Base):
    def setUp(self):
        super().setUp()
        self.r = pbi.lis_rapport(self.rep)

    def test_vue_d_ensemble(self):
        t = pbi.texte_carte(self.r)
        self.assertIn("Rapport « Essai » — 3 pages, 9 visuels ; modèle « Essai » : 2 tables, 5 mesures", t)
        self.assertIn("page 1/3 « Synthèse » (p_zeta) 1280×720", t)
        self.assertIn("page 3/3 « Brouillon » [cachée]", t)
        self.assertIn("mesures montrées (3) : Ventes.Nb Leads, Ventes.Taux d'essai, Visites web.Visites", t)
        self.assertIn("filtres de page : Visites web.Canal", t)
        self.assertNotIn("«Leads du mois»", t)  # le détail n'est que sur demande

    def test_une_page_par_nom_partiel_ou_identifiant(self):
        for nom in ("synth", "p_zeta", "Synthèse"):
            t = pbi.texte_carte(self.r, nom)
            self.assertIn("«Leads du mois»", t, nom)
            self.assertNotIn("« Détail »", t, nom)
        t = pbi.texte_carte(self.r, "synth")
        self.assertIn("filtres: Ventes.Panier", t)
        self.assertIn("[caché]", t)
        self.assertIn("[dans Bloc droit]", t)
        self.assertIn(os.path.join("definition", "pages", "p_zeta", "visuals", "v1"), t)

    def test_le_nom_exact_l_emporte_sur_le_partiel(self):
        _ecris(os.path.join(self.rep, "definition", "pages", "p_x", "page.json"),
               {"displayName": "Détail produit"})
        t = pbi.texte_carte(pbi.lis_rapport(self.rep), "Détail")
        self.assertIn("« Détail »", t)
        self.assertNotIn("« Détail produit »", t)

    def test_page_inconnue_liste_les_pages(self):
        t = pbi.texte_carte(self.r, "nulle part")
        self.assertIn("aucune page ne s'appelle « nulle part » ; pages : Synthèse · Détail · Brouillon", t)


class Chercher(_Base):
    def setUp(self):
        super().setUp()
        self.r = pbi.lis_rapport(self.rep)

    def test_visuels_filtres_et_formules(self):
        vis, filtres, formules, _ = pbi.cherche(self.r, "[Nb Leads]")
        self.assertEqual(sorted((p, v["id"], role) for p, v, role, _ in vis),
                         [("Détail", "t1", "Values"), ("Synthèse", "v1", "Values")])
        self.assertEqual(filtres, [])
        self.assertEqual(sorted(formules), [("Ventes", "Nb Leads", True), ("Ventes", "Panier", False),
                                            ("Ventes", "Taux d'essai", False)])

    def test_un_filtre_de_visuel_et_de_rapport(self):
        _, filtres, _, _ = pbi.cherche(self.r, "panier")
        self.assertEqual([f for _, f in filtres], ["Ventes.Panier"])
        _, filtres, _, _ = pbi.cherche(self.r, "Pays")
        self.assertIn(("rapport", "Ventes.Pays"), filtres)

    def test_texte(self):
        t = pbi.texte_cherche(self.r, "Nb Leads")
        self.assertIn("2 visuel(s)", t)
        self.assertIn("Ventes[Nb Leads]  (porte ce nom)", t)
        self.assertIn("Ventes[Taux d'essai]  (le nomme dans sa formule)", t)


class RetoursDuPremierEssai(_Base):
    """0.20.9 : ce qu'a relevé le premier essai sur un rapport réel (17/12/2026)."""

    def setUp(self):
        super().setUp()
        self.r = pbi.lis_rapport(self.rep)
        self.v = {x["id"]: x for p in self.r["pages"] for x in p["visuels"]}

    def test_le_texte_des_zones_et_le_titre_lu_au_dessus(self):
        self.assertEqual(self.v["z1"]["texte"], "Taux d'essai / par pays")
        self.assertEqual(self.v["v2"]["legende"], "Taux d'essai / par pays")
        # Un visuel groupé ne prend pas le texte posé hors de son groupe : le nom du groupe.
        self.assertEqual(self.v["v3"]["legende"], "Bloc droit")
        # Un visuel titré garde son titre ; un texte loin en dessous ne coiffe rien.
        self.assertIsNone(self.v["v1"]["legende"])
        self.assertIsNone(self.v["t1"]["legende"])

    def test_un_texte_a_cote_ne_coiffe_pas(self):
        def zone(x, y, w, h):
            return {"id": "z", "type": "textbox", "titre": None, "groupe": None, "texte": "À côté",
                    "cache": False, "position": [x, y, w, h], "legende": None}
        carte = {"id": "c", "type": "card", "titre": None, "groupe": None, "texte": None,
                 "cache": False, "position": [0, 100, 100, 50], "legende": None}
        pbi._legendes([zone(300, 80, 100, 15), carte])
        self.assertIsNone(carte["legende"], "aucun recouvrement")
        pbi._legendes([zone(60, 80, 100, 15), carte])
        self.assertIsNone(carte["legende"], "recouvre moins de la moitié")
        pbi._legendes([zone(40, 80, 100, 15), carte])
        self.assertEqual(carte["legende"], "À côté")
        t = pbi.texte_carte(self.r, "synth")
        self.assertIn("≈«Taux d'essai / par pays»", t)
        self.assertIn("«Hors groupe»", t)

    def test_un_nom_de_groupe_par_defaut_ne_dit_rien(self):
        vis = [{"id": "g", "type": "groupe", "titre": "Group 5", "groupe": None, "texte": None,
                "cache": False, "position": [0, 0, 10, 10], "legende": None},
               {"id": "c", "type": "card", "titre": None, "groupe": "g", "texte": None,
                "cache": False, "position": [0, 0, 10, 10], "legende": None}]
        pbi._legendes(vis)
        self.assertIsNone(vis[1]["legende"])
        vis[0]["titre"] = "Ventes du mois"
        pbi._legendes(vis)
        self.assertEqual(vis[1]["legende"], "Ventes du mois")

    def test_donnees_seules_et_mesures_entieres(self):
        t = pbi.texte_carte(self.r, "synth", donnees=True)
        self.assertNotIn("textbox", t.split("visuels :", 1)[1].split("\n", 1)[1])
        self.assertIn("4 visuel(s) d'habillage masqué(s)", t)  # 3 zones de texte et le groupe
        self.assertIn("clusteredBarCh", t)
        self.assertIn("lineChart", t)
        # En vue d'ensemble, la liste est coupée ; en détail, entière.
        long = dict(self.r, pages=[dict(self.r["pages"][0], visuels=[
            dict(self.v["v1"], mesures=["T.m%02d" % i for i in range(20)])])])
        self.assertIn("+8", pbi.texte_carte(long))
        self.assertIn("T.m19", pbi.texte_carte(long, tout=True))

    def test_cherche_les_mentions_en_texte(self):
        _, _, _, mentions = pbi.cherche(self.r, "Nb Leads")
        ou = [(a, b) for a, b, _ in mentions]
        self.assertIn(("page « Détail » · textbox z3 (texte)",
                       os.path.join("definition", "pages", "p_alpha", "visuals", "z3")), ou)
        self.assertIn(("modèle", os.path.join("definition", "cultures", "fr-FR.tmdl")), ou)
        t = pbi.texte_cherche(self.r, "Nb Leads")
        self.assertIn("2 mention(s) en texte", t)
        self.assertIn("1 ligne(s)", t)
        # Les fichiers des tables ne sont pas des mentions : ce sont les formules.
        self.assertNotIn(os.path.join("tables", "Ventes.tmdl"), t)

    def test_une_mesure_sa_formule_et_son_arbre(self):
        t = pbi.texte_mesure(self.r, "Mix")
        self.assertIn("Visites web[Mix]", t)
        self.assertIn("[Panier] + [Taux d'essai]", t)
        arbre = t.split("dépend de :\n", 1)[1].split("\n  utilisée", 1)[0].split("\n")
        self.assertEqual(arbre, ["    Ventes[Pays]", "    [Panier]", "      [Nb Leads]",
                                 "        table Ventes",
                                 "    [Taux d'essai]", "      [Nb Leads]  (déjà vue)"])
        self.assertNotIn("[Visites]", "\n".join(arbre), "ni chaîne ni commentaire ne sont des références")
        t = pbi.texte_mesure(self.r, "[Nb Leads]")
        self.assertIn("dépend de :\n    table Ventes\n", t)
        self.assertIn("utilisée par 2 mesure(s) : Ventes[Panier], Ventes[Taux d'essai]", t)
        self.assertIn("montrée par 2 visuel(s)", t)
        self.assertIn("card «Leads du mois»", t)
        self.assertIn("aucune mesure « Leads » ; proches : Nb Leads", pbi.texte_mesure(self.r, "Leads"))
        seule = {"modele": {"tables": {"T": {"colonnes": [], "mesures": {"Un": "1"}}}}, "pages": []}
        self.assertIn("dépend de :\n    (aucun champ)", pbi.texte_mesure(seule, "Un"))

    def test_references(self):
        idx = pbi._index_mesures(self.r["modele"])
        tables = sorted(self.r["modele"]["tables"])
        self.assertEqual(pbi.references("'Ventes'[Nb Leads] + Ventes[Pays] + [Inconnue]", idx, tables),
                         (["Nb Leads"], ["Ventes[Pays]"], []))
        # Une mesure qualifiée par une autre table n'est pas cette mesure.
        self.assertEqual(pbi.references("'Visites web'[Nb Leads]", idx), ([], ["Visites web[Nb Leads]"], []))
        # Une table nommée seule compte, citée ou non, quelle que soit la casse.
        self.assertEqual(pbi.references("CALCULATE([Nb Leads], REMOVEFILTERS('Visites web'), ALL(ventes))",
                                        idx, tables)[2], ["Ventes", "Visites web"])
        # Ni un nom plus long, ni une fonction, ni une colonne, ni une chaîne ne sont la table.
        for f in ("[Ventes Totales]", "VentesNettes", "Ventes(1)", "'Ventes'[Pays]", '"Ventes"',
                  "x.Ventes", "// Ventes"):
            self.assertEqual(pbi.references(f, idx, tables)[2], [], f)


def _v(id_, type_, pos, texte=None, groupe=None):
    return {"id": id_, "type": type_, "titre": None, "groupe": groupe, "texte": texte,
            "cache": False, "position": list(pos), "legende": None}


class Etiquettes(unittest.TestCase):
    """Deuxième essai sur un rapport réel (17/12/2026) : trois façons de désigner un
    visuel à l'écran."""

    def test_titre_et_sous_titre_empiles(self):
        t = _v("t", "tableEx", (40, 300, 600, 300))
        vis = [_v("a", "textbox", (40, 240, 600, 30), "Avis par pays"),
               _v("b", "textbox", (40, 272, 600, 24), "plus loin d'abord"),
               _v("p", "textbox", (40, 20, 600, 40), "Titre de la page"), t]
        pbi._legendes(vis)
        self.assertEqual(t["legende"], "Avis par pays · plus loin d'abord")

    def test_trois_zones_empilees_deux_seulement(self):
        t = _v("t", "tableEx", (40, 300, 600, 300))
        vis = [_v("z", "textbox", (40, 210, 600, 28), "Section"),
               _v("a", "textbox", (40, 240, 600, 30), "Titre"),
               _v("b", "textbox", (40, 272, 600, 24), "Sous-titre"), t]
        pbi._legendes(vis)
        self.assertEqual(t["legende"], "Titre · Sous-titre")

    def test_un_titre_haut_colle_a_son_sous_titre(self):
        """Le titre finit à plus de 40 px du visuel : il compte quand même, collé
        au sous-titre qui, lui, touche le visuel."""
        t = _v("t", "tableEx", (40, 300, 600, 300))
        vis = [_v("a", "textbox", (40, 200, 600, 50), "Titre haut"),
               _v("b", "textbox", (40, 255, 600, 40), "Sous-titre long"), t]
        pbi._legendes(vis)
        self.assertEqual(t["legende"], "Titre haut · Sous-titre long")

    def test_deux_zones_cote_a_cote_ne_s_empilent_pas(self):
        t = _v("t", "tableEx", (40, 300, 600, 300))
        vis = [_v("a", "textbox", (40, 260, 300, 30), "Gauche"),
               _v("b", "textbox", (340, 260, 300, 30), "Droite"), t]
        pbi._legendes(vis)
        self.assertEqual(t["legende"], "Gauche")

    def test_rien_a_plus_de_40_px(self):
        t = _v("t", "tableEx", (40, 300, 600, 300))
        pbi._legendes([_v("a", "textbox", (40, 200, 600, 50), "Trop haut"), t])
        self.assertIsNone(t["legende"])

    def test_une_zone_eloignee_n_est_pas_empilee(self):
        t = _v("t", "tableEx", (40, 300, 600, 300))
        vis = [_v("a", "textbox", (40, 200, 600, 30), "Loin"),
               _v("b", "textbox", (40, 272, 600, 24), "Sous-titre"), t]
        pbi._legendes(vis)
        self.assertEqual(t["legende"], "Sous-titre")

    def test_l_etiquette_a_gauche_passe_avant_le_dessus(self):
        s = _v("s", "slicer", (86, 100, 200, 40))
        vis = [_v("titre", "textbox", (0, 50, 1200, 40), "Titre de la page"),
               _v("g", "textbox", (44, 105, 40, 30), "Période"), s]
        pbi._legendes(vis)
        self.assertEqual(s["legende"], "Période")
        # Troisième essai : l'étiquette d'un segment compact est plus large que lui,
        # et le touche de quelques pixels.
        for gx, gw, sx, sw in ((572, 82, 652, 76), (756, 114, 868, 64), (572, 90, 652, 76)):
            s2 = _v("s", "slicer", (sx, 100, sw, 40))
            pbi._legendes([_v("titre", "textbox", (0, 50, 1200, 40), "Titre de la page"),
                           _v("g", "textbox", (gx, 105, gw, 30), "Étiquette"), s2])
            self.assertEqual(s2["legende"], "Étiquette", (gx, gw))
        # Trop loin, mord trop, commence après lui, autre ligne, corps de texte trop
        # haut : ce n'est pas son étiquette.
        for z in (_v("g", "textbox", (0, 105, 20, 30), "Loin"),
                  _v("g", "textbox", (20, 105, 80, 30), "Mord trop"),
                  _v("g", "textbox", (90, 105, 20, 30), "Après"),
                  _v("g", "textbox", (44, 200, 40, 30), "Autre ligne"),
                  _v("g", "textbox", (44, 60, 40, 120), "Corps de texte")):
            s["legende"] = None
            pbi._legendes([z, s])
            self.assertIsNone(s["legende"], z["texte"])

    def test_l_etiquette_posee_dans_le_haut_de_la_carte(self):
        c = _v("c", "card", (48, 214, 200, 120))
        vis = [_v("e", "textbox", (52, 198, 150, 40), "Nouveaux avis"), c]
        pbi._legendes(vis)
        self.assertEqual(c["legende"], "Nouveaux avis")
        # Un texte qui commence sous le quart haut, ou qui descend sous la moitié,
        # n'est pas son étiquette.
        for z in (_v("m", "textbox", (52, 250, 150, 20), "Commence trop bas"),
                  _v("m", "textbox", (52, 220, 150, 80), "Descend trop bas")):
            c["legende"] = None
            pbi._legendes([z, c])
            self.assertIsNone(c["legende"], z["texte"])

    def test_geometrie_du_troisieme_essai(self):
        """La page rejouée telle que mesurée (17/12/2026), textes anonymisés : le
        sous-titre du graphique finit 56 px avant le tableau, sur ses lignes, et
        chaque titre chevauche son sous-titre de 8 px."""
        t = _v("t", "tableEx", (872, 372, 356, 304))
        b = _v("b", "barChart", (454, 584, 370, 96))
        pbi._legendes([_v("A", "textbox", (872, 324, 356, 30), "Titre tableau"),
                       _v("B", "textbox", (872, 346, 356, 28), "Sous-titre tableau"),
                       _v("C", "textbox", (462, 536, 354, 30), "Titre barres"),
                       _v("D", "textbox", (462, 558, 354, 28), "Sous-titre barres"), t, b])
        self.assertEqual(t["legende"], "Titre tableau · Sous-titre tableau")
        self.assertEqual(b["legende"], "Titre barres · Sous-titre barres")

    def test_un_visuel_haut_n_a_pas_d_etiquette_a_gauche(self):
        # Trois fois la hauteur de la zone, 80 px au moins : au-delà, rien à gauche.
        for h, zh, attendu in ((85, 30, "Gauche"), (70, 20, "Gauche"), (100, 30, None)):
            v = _v("v", "slicer", (500, 100, 300, h))
            pbi._legendes([_v("g", "textbox", (420, 110, 70, zh), "Gauche"), v])
            self.assertEqual(v["legende"], attendu, (h, zh))

    def test_un_titre_qui_chevauche_trop_n_est_pas_empile(self):
        t = _v("t", "tableEx", (40, 300, 600, 300))
        for chevauche, attendu in ((12, "Titre · Sous-titre"), (14, "Sous-titre")):
            t["legende"] = None
            pbi._legendes([_v("a", "textbox", (40, 272 + chevauche - 30, 600, 30), "Titre"),
                           _v("b", "textbox", (40, 272, 600, 24), "Sous-titre"), t])
            self.assertEqual(t["legende"], attendu, chevauche)


class Connexion(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def test_port_en_utf16_comme_desktop_l_ecrit(self):
        f = os.path.join(self.dir, "msmdsrv.port.txt")
        with open(f, "wb") as h:
            h.write("54321".encode("utf-16"))
        self.assertEqual(pbi._port(f), 54321)
        with open(f, "wb") as h:
            h.write(b"pas un port")
        self.assertIsNone(pbi._port(f))

    def test_seul_un_moteur_qui_repond_est_rendu(self):
        vivant = socket.socket()
        vivant.bind(("127.0.0.1", 0))
        vivant.listen(1)
        mort = socket.socket()
        mort.bind(("127.0.0.1", 0))
        p_mort = mort.getsockname()[1]
        mort.close()
        try:
            esp = []
            for n, port in (("AnalysisServicesWorkspace_1", vivant.getsockname()[1]),
                            ("AnalysisServicesWorkspace_2", p_mort)):
                f = os.path.join(self.dir, n, "Data", "msmdsrv.port.txt")
                os.makedirs(os.path.dirname(f))
                with open(f, "wb") as h:
                    h.write(str(port).encode("utf-16"))
                esp.append((os.path.join(self.dir, n), f))
            proc = {esp[0][0].lower(): (4242, r"C:\rapports\Essai.pbip")}
            with mock.patch.object(pbi, "_espaces_locaux", return_value=esp), \
                    mock.patch.object(pbi, "_processus_desktop", return_value=proc):
                l = pbi.instances_locales()
        finally:
            vivant.close()
        self.assertEqual(len(l), 1)
        self.assertEqual((l[0]["pid"], l[0]["fichier"]), (4242, r"C:\rapports\Essai.pbip"))
        t = pbi.texte_connexion(l, None)
        self.assertIn('connectionString "Data Source=localhost:%d"' % l[0]["port"], t)
        self.assertIn("lecture seule", t)
        self.assertIn("Aucune connexion Fabric retenue", t)

    def test_retenir_puis_oublier(self):
        with mock.patch.dict(os.environ, {"CLAUDE_PROJECT_DIR": self.dir}), \
                mock.patch.object(pbi, "instances_locales", return_value=[]):
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                self.assertEqual(pbi.main(["connexion", "--retiens", "Espace A", "Modèle B"]), 0)
            self.assertEqual(pbi.retenue(), {"espace": "Espace A", "modele": "Modèle B"})
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                pbi.main(["connexion"])
            self.assertIn('workspaceName "Espace A", semanticModelName "Modèle B"', out.getvalue())
            self.assertIn("Aucun Power BI Desktop", out.getvalue())
            with contextlib.redirect_stdout(io.StringIO()):
                pbi.main(["connexion", "--oublie"])
            self.assertIsNone(pbi.retenue())

    def test_retiens_sans_les_deux_noms(self):
        with mock.patch.dict(os.environ, {"CLAUDE_PROJECT_DIR": self.dir}), \
                contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(pbi.main(["connexion", "--retiens", "seul"]), 2)
        self.assertFalse(os.path.exists(os.path.join(self.dir, ".claude")), "rien d'écrit")

    def test_processus_lus_et_relies(self):
        cim = [{"ProcessId": 10, "ParentProcessId": 1, "Name": "PBIDesktop.exe",
                "CommandLine": '"C:\\PBI\\PBIDesktop.exe" "C:\\rapports\\Essai.pbip"'},
               {"ProcessId": 11, "ParentProcessId": 10, "Name": "msmdsrv.exe",
                "CommandLine": '"msmdsrv.exe" -c -n x -s "C:\\WS\\AnalysisServicesWorkspace_7\\Data"'}]
        fini = subprocess.CompletedProcess([], 0, json.dumps(cim).encode(), b"")
        with mock.patch.object(pbi.os, "name", "nt"), \
                mock.patch("subprocess.run", return_value=fini):
            self.assertEqual(pbi._processus_desktop(),
                             {"c:\\ws\\analysisservicesworkspace_7": (10, "C:\\rapports\\Essai.pbip")})


class Commande(_Base):
    def _lance(self, *args, cwd=None):
        return subprocess.run(["sh", LANCEUR, "pbi"] + list(args), capture_output=True,
                              cwd=cwd or self.dir, timeout=60,
                              env=dict(os.environ, CLAUDE_PROJECT_DIR=cwd or self.dir))

    def test_par_le_lanceur(self):
        o = self._lance("carte")
        self.assertEqual(o.returncode, 0, o.stderr)
        self.assertIn("Rapport « Essai » — 3 pages", o.stdout.decode("utf-8"))
        o = self._lance("cherche", "Visites")
        self.assertIn("Visites web.Visites", o.stdout.decode("utf-8"))
        o = self._lance("mesure", "Mix")
        self.assertIn("Visites web[Mix]", o.stdout.decode("utf-8"))
        o = self._lance("carte", "--page", "Synthèse", "--donnees")
        self.assertIn("habillage masqué", o.stdout.decode("utf-8"))
        o = self._lance("carte", "--json")
        self.assertEqual(json.loads(o.stdout.decode("utf-8"))["nom"], "Essai")

    def test_json_suit_page_et_donnees(self):
        """Quatrième essai (17/12/2026) : `--json` rendait toutes les pages malgré `--page`."""
        o = self._lance("carte", "--json", "--page", "Détail")
        self.assertEqual(o.returncode, 0, o.stderr)
        r = json.loads(o.stdout.decode("utf-8"))
        self.assertEqual([p["id"] for p in r["pages"]], ["p_alpha"])
        self.assertIn("modele", r)
        r = json.loads(self._lance("carte", "--json", "--donnees").stdout.decode("utf-8"))
        types = {v["type"] for p in r["pages"] for v in p["visuels"]}
        self.assertTrue(types)
        self.assertFalse(types & pbi.DECOR, types)
        o = self._lance("carte", "--json", "--page", "Inconnue")
        self.assertEqual(o.returncode, 1)
        self.assertEqual(o.stdout, b"")
        self.assertIn("aucune page ne s'appelle « Inconnue »", o.stderr.decode("utf-8"))

    def test_plusieurs_rapports_demandent_lequel(self):
        faux_projet(os.path.join(self.dir, "b"), "Autre")
        o = self._lance("carte")
        self.assertEqual(o.returncode, 1)
        self.assertIn("2 rapports", o.stderr.decode("utf-8"))

    def test_aucun_rapport(self):
        vide = tempfile.mkdtemp()
        try:
            o = self._lance("carte", cwd=vide)
        finally:
            shutil.rmtree(vide)
        self.assertEqual(o.returncode, 1)
        self.assertIn("aucun dossier", o.stderr.decode("utf-8"))

    def test_mauvais_usage(self):
        self.assertEqual(self._lance("carte", "--page").returncode, 2)
        self.assertEqual(self._lance("cherche").returncode, 2)
        self.assertEqual(self._lance("mesure").returncode, 2)
        self.assertEqual(self._lance("inconnue").returncode, 2)
        self.assertEqual(self._lance().returncode, 2)


if __name__ == "__main__":
    unittest.main()
