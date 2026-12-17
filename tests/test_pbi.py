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

\tcolumn Canal
"""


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
    _ecris(os.path.join(vd, "casse", "visual.json"), "{ pas du json")
    _ecris(os.path.join(d, "pages", "p_alpha", "page.json"), {"name": "p_alpha", "displayName": "Détail"})
    _ecris(os.path.join(d, "pages", "p_alpha", "visuals", "t1", "visual.json"), _visuel(
        "t1", "tableEx", {"Values": [_col("Ventes", "Pays"), _mes("Ventes", "Nb Leads")]}))
    _ecris(os.path.join(d, "pages", "p_cache", "page.json"),
           {"name": "p_cache", "displayName": "Brouillon", "visibility": "HiddenInViewMode"})
    _ecris(os.path.join(mod, "definition", "tables", "Ventes.tmdl"), TMDL_VENTES)
    _ecris(os.path.join(mod, "definition", "tables", "Visites web.tmdl"), TMDL_VISITES)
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
        self.assertIn("Rapport « Essai » — 3 pages, 6 visuels ; modèle « Essai » : 2 tables, 4 mesures", t)
        self.assertIn("page 1/3 « Synthèse » (p_zeta) 1280×720", t)
        self.assertIn("page 3/3 « Brouillon » [cachée]", t)
        self.assertIn("mesures montrées : Ventes.Nb Leads, Ventes.Taux d'essai, Visites web.Visites", t)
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
        self.assertIn("[dans g1]", t)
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
        vis, filtres, formules = pbi.cherche(self.r, "[Nb Leads]")
        self.assertEqual(sorted((p, v["id"], role) for p, v, role, _ in vis),
                         [("Détail", "t1", "Values"), ("Synthèse", "v1", "Values")])
        self.assertEqual(filtres, [])
        self.assertEqual(sorted(formules), [("Ventes", "Nb Leads", True), ("Ventes", "Panier", False),
                                            ("Ventes", "Taux d'essai", False)])

    def test_un_filtre_de_visuel_et_de_rapport(self):
        _, filtres, _ = pbi.cherche(self.r, "panier")
        self.assertEqual([f for _, f in filtres], ["Ventes.Panier"])
        _, filtres, _ = pbi.cherche(self.r, "Pays")
        self.assertIn(("rapport", "Ventes.Pays"), filtres)

    def test_texte(self):
        t = pbi.texte_cherche(self.r, "Nb Leads")
        self.assertIn("2 visuel(s)", t)
        self.assertIn("Ventes[Nb Leads]  (porte ce nom)", t)
        self.assertIn("Ventes[Taux d'essai]  (le nomme dans sa formule)", t)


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
        o = self._lance("carte", "--json")
        self.assertEqual(json.loads(o.stdout.decode("utf-8"))["nom"], "Essai")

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
        self.assertEqual(self._lance("inconnue").returncode, 2)
        self.assertEqual(self._lance().returncode, 2)


if __name__ == "__main__":
    unittest.main()
