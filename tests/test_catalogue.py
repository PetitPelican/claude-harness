# -*- coding: utf-8 -*-
"""`harnais catalogue` (22/12/2026) : la liste des commandes et des savoir-faire,
tirée du paquet lui-même, pour que HUD ne la tienne plus en dur."""
import os
import sys
import unittest

ICI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(ICI, "..", "py"))

import catalogue
import main

# Écrite dans l'aide mais servie avant la table (`main.main`).
HORS_TABLE = {"version"}


class Catalogue(unittest.TestCase):

    def test_chaque_commande_de_l_aide_existe_dans_le_paquet(self):
        c = catalogue.catalogue()
        self.assertGreater(len(c["commandes"]), 40)
        for x in c["commandes"]:
            tete = x["nom"].split()[0]
            with self.subTest(nom=x["nom"]):
                self.assertTrue(tete in main.TABLE or tete in HORS_TABLE, x["nom"])
                self.assertTrue(x["aide"], "une commande sans aide : " + x["nom"])

    def test_les_sous_commandes_gardent_leur_nom(self):
        noms = {x["nom"] for x in catalogue.catalogue()["commandes"]}
        for n in ("etat range", "decisions range", "faits vides", "savoir-faire", "parcours"):
            self.assertIn(n, noms)

    def test_une_ligne_de_suite_complete_l_aide_sans_devenir_une_commande(self):
        c = catalogue.commandes("TITRE :\n  un           premier\n               suite\n  deux  x\n")
        self.assertEqual([(x["nom"], x["aide"]) for x in c], [("un", "premier suite"), ("deux", "x")])
        self.assertEqual(c[0]["section"], "TITRE")

    def test_savoir_faire_et_version(self):
        c = catalogue.catalogue()
        self.assertTrue(c["version"])
        noms = {x["nom"] for x in c["savoir_faire"]}
        self.assertIn("parcours", noms)
        self.assertTrue(all(x["description"] for x in c["savoir_faire"]))


if __name__ == "__main__":
    unittest.main()
