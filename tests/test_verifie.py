# -*- coding: utf-8 -*-
"""`harnais verifie` (22/12/2026) : la forme commune des résultats, réglée avec HUD
pour sa section Monitoring, et les vérifications n° 1 (versions) et 2 (marché)."""
import json
import os
import shutil
import sys
import tempfile
import time
import unittest

ICI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(ICI, "..", "py"))

import verifie

CLES = {"numero", "nom", "etat", "quand", "duree_s", "paquet", "claude_code", "ecarts", "pas_mesure"}


def trace(dossier, version, il_y_a_j=1):
    t = time.localtime(time.time() - il_y_a_j * 86400)
    return {"dossier": dossier, "version": version, "demarre": time.strftime("%Y-%m-%dT%H:%M:%S", t)}


class Forme(unittest.TestCase):

    def test_la_forme_commune(self):
        r = verifie.resultat(2, "marche", [], [], time.time())
        self.assertEqual(set(r), CLES)
        self.assertEqual(r["etat"], "bon")
        # HUD lit la date par `Date.parse` : le décalage s'écrit « +01:00 ».
        self.assertRegex(r["quand"], r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d[+-]\d\d:\d\d$")
        r = verifie.resultat(2, "marche", [{"agent": "a", "constat": "c", "geste": "g",
                                            "destinataire": "Harness"}], [], time.time())
        self.assertEqual(r["etat"], "mauvais")
        self.assertEqual(verifie.resultat(2, "marche", [], ["x"], time.time(), False)["etat"], "pas_mesure")

    def test_le_dernier_resultat_et_l_historique(self):
        d = tempfile.mkdtemp(prefix="harnais-verifie-")
        self.addCleanup(shutil.rmtree, d, True)
        for etat in ([], [{"agent": "a", "constat": "c", "geste": "g", "destinataire": "agent"}]):
            verifie.ecris(verifie.resultat(1, "versions", etat, [], time.time()), d)
        with open(os.path.join(d, "versions.json"), encoding="utf-8") as f:
            self.assertEqual(json.load(f)["etat"], "mauvais")
        with open(os.path.join(d, "historique.jsonl"), encoding="utf-8") as f:
            self.assertEqual([json.loads(l)["etat"] for l in f], ["bon", "mauvais"])


class Versions(unittest.TestCase):

    def setUp(self):
        self.d = os.path.realpath(tempfile.mkdtemp(prefix="agents-"))
        self.addCleanup(shutil.rmtree, self.d, True)
        self.ancien = os.environ.get("TEMP")
        os.environ["TEMP"] = os.path.join(self.d, "ailleurs")   # les dossiers d'essai ne sont pas exclus ici
        self.addCleanup(lambda: os.environ.__setitem__("TEMP", self.ancien) if self.ancien
                        else os.environ.pop("TEMP", None))
        self.a, self.b = os.path.join(self.d, "A"), os.path.join(self.d, "B")

    def test_un_agent_actif_en_retard_est_un_ecart(self):
        e, p, m = verifie.verifie_versions([trace(self.a, "0.21.3"), trace(self.b, "0.20.15")], {}, "0.21.3")
        self.assertTrue(m)
        self.assertEqual(len(e), 1)
        self.assertIn("0.20.15", e[0]["constat"])
        self.assertEqual(e[0]["destinataire"], "agent")

    def test_l_inscription_en_retard_va_a_harness(self):
        cle = os.path.normcase(os.path.abspath(self.a))
        e, _, _ = verifie.verifie_versions([trace(self.a, "0.21.3")], {cle: "0.21.2"}, "0.21.3")
        self.assertEqual([x["destinataire"] for x in e], ["Harness"])

    def test_un_agent_endormi_depuis_longtemps_n_est_pas_jugé(self):
        e, _, _ = verifie.verifie_versions([trace(self.a, "0.19.6", il_y_a_j=40)], {}, "0.21.3")
        self.assertEqual(e, [])

    def test_sans_version_installee_rien_n_est_mesure(self):
        e, p, m = verifie.verifie_versions([trace(self.a, "0.21.3")], {}, None)
        self.assertFalse(m)
        self.assertTrue(p)


class Marche(unittest.TestCase):

    def test_l_etiquette_presente(self):
        e, p, m = verifie.verifie_marche("depot", "0.21.3", lambda d, v: ["abc\trefs/tags/v0.21.3"])
        self.assertEqual((e, p, m), ([], [], True))

    def test_l_etiquette_absente_est_un_ecart(self):
        e, p, m = verifie.verifie_marche("depot", "0.21.3", lambda d, v: [])
        self.assertTrue(m)
        self.assertIn("v0.21.3", e[0]["constat"])

    def test_injoignable_ou_non_declare_n_est_pas_mesure(self):
        for depot, lire in (("depot", lambda d, v: None), (None, lambda d, v: [])):
            e, p, m = verifie.verifie_marche(depot, "0.21.3", lire)
            self.assertFalse(m)
            self.assertEqual(e, [])
            self.assertTrue(p)


class PourHud(unittest.TestCase):
    """Ce que la section Monitoring de HUD demande (22/12/2026)."""

    def lance(self, *args):
        import io
        from unittest import mock
        out = io.StringIO()
        d = tempfile.mkdtemp(prefix="harnais-verifie-")
        self.addCleanup(shutil.rmtree, d, True)
        with mock.patch("sys.stdout", out), mock.patch.object(verifie, "dossier", lambda: d), \
                mock.patch.object(verifie, "etiquettes", lambda depot, v, timeout=30: []), \
                mock.patch.object(verifie, "depot_du_marche", lambda: "depot"):
            code = verifie.main(list(args))
        return code, out.getvalue(), d

    def test_la_liste_des_quatorze(self):
        code, out, _ = self.lance("--liste", "--json")
        l = json.loads(out)
        self.assertEqual(code, 0)
        self.assertEqual([x["numero"] for x in l], list(range(1, 15)))
        self.assertEqual({k for x in l for k in x}, {"numero", "nom", "libelle", "frequence_h", "livree", "duree_max_s"})
        self.assertEqual({x["nom"] for x in l if x["livree"]}, set(verifie.NOMS))
        self.assertTrue(all(x["duree_max_s"] for x in l if x["livree"]))

    def test_le_dossier(self):
        code, out, d = self.lance("--dossier")
        self.assertEqual((code, out.strip()), (0, os.path.abspath(d)))

    def test_un_resultat_mauvais_sort_en_zero_et_s_ecrit(self):
        code, out, d = self.lance("marche", "--json")
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)["etat"], "mauvais")
        self.assertTrue(os.path.isfile(os.path.join(d, "marche.json")))

    def test_un_nom_inconnu_est_une_erreur_de_l_outil(self):
        code, _, _ = self.lance("nimporte")
        self.assertNotEqual(code, 0)


if __name__ == "__main__":
    unittest.main()
