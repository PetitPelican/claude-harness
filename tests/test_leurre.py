# -*- coding: utf-8 -*-
"""L'essai sur leurre (21/12/2026) : une garde cassée exprès est signalée au premier essai."""
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ICI = os.path.dirname(os.path.abspath(__file__))
RACINE = os.path.realpath(os.path.join(ICI, ".."))
sys.path.insert(0, os.path.join(RACINE, "py"))

import leurre


class CopieDuPaquet(unittest.TestCase):
    """Chaque essai casse une COPIE du paquet, jamais le paquet lui-même."""

    @classmethod
    def setUpClass(cls):
        cls.d = tempfile.mkdtemp(prefix="essai-leurre-")
        cls.sain = os.path.join(cls.d, "sain")
        for n in ("py", "bin", "hooks", ".claude-plugin"):
            shutil.copytree(os.path.join(RACINE, n), os.path.join(cls.sain, n),
                            ignore=shutil.ignore_patterns("__pycache__"))
        cls.res_sain = leurre.essaie(cls.sain)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.d, ignore_errors=True)

    def copie(self, nom):
        p = os.path.join(self.d, nom)
        shutil.copytree(self.sain, p)
        return p

    def remplace(self, f, avant, apres):
        with io.open(f, encoding="utf-8", newline="") as h:
            s = h.read()
        self.assertEqual(s.count(avant), 1, avant)
        with io.open(f, "w", encoding="utf-8", newline="") as h:
            h.write(s.replace(avant, apres))

    def test_le_paquet_sain_passe_chaque_garde_essayable(self):
        echecs = {c: r for c, r in self.res_sain.items() if r["verdict"] == "ÉCHEC"}
        self.assertEqual(echecs, {})
        self.assertGreaterEqual(len([r for r in self.res_sain.values() if r["verdict"] == "OK"]), 10)
        self.assertEqual(self.res_sain["avant-commit"]["verdict"], "OK")
        # Ce qui ne peut pas être essayé le dit, au lieu de passer pour bon.
        self.assertEqual(self.res_sain["taches"]["verdict"], "PAS MESURÉ")

    def test_une_garde_qui_ne_refuse_plus_est_signalee(self):
        p = self.copie("coffre-muet")
        self.remplace(os.path.join(p, "py", "coffre.py"), "    motif = juge(d)\n",
                      "    motif = None\n")
        r = leurre.essaie(p)
        self.assertEqual(r["coffre"]["verdict"], "ÉCHEC")
        self.assertIn("pas refusé", r["coffre"]["detail"])
        self.assertEqual(r["consignes"]["verdict"], "OK", "les autres gardes ne sont pas touchées")

    def test_le_crochet_avant_commit_muet_est_signale(self):
        """Lot 6 : servi par `garde-commande`, il a son propre cas — sinon le
        couper laisserait `garde-commande` au vert."""
        p = self.copie("avant-commit-muet")
        self.remplace(os.path.join(p, "py", "mind_guard.py"),
                      "    motif = juge_contenu(g, cmd)\n", "    motif = None\n")
        r = leurre.essaie(p)
        self.assertEqual(r["avant-commit"]["verdict"], "ÉCHEC")
        self.assertIn("pas refusé", r["avant-commit"]["detail"])
        self.assertEqual(r["garde-commande"]["verdict"], "OK")

    def test_une_garde_qui_plante_est_un_echec_pas_un_passage(self):
        p = self.copie("questions-plante")
        self.remplace(os.path.join(p, "py", "main.py"),
                      '    "questions":     ("questions", "main", "stdin"),\n',
                      '    "questions":     ("questions", "n_existe_pas", "stdin"),\n')
        r = leurre.essaie(p)
        self.assertEqual(r["questions"]["verdict"], "ÉCHEC")
        self.assertIn("planté", r["questions"]["detail"])

    def test_une_garde_qui_n_est_plus_declaree_est_signalee(self):
        p = self.copie("consignes-retiree")
        f = os.path.join(p, "hooks", "hooks.json")
        with open(f, encoding="utf-8") as h:
            hj = json.load(h)
        for bloc in hj["hooks"]["PreToolUse"]:
            bloc["hooks"] = [x for x in bloc["hooks"] if "\" consignes" not in x["command"]]
        with open(f, "w", encoding="utf-8") as h:
            json.dump(hj, h)
        r = leurre.essaie(p)
        self.assertEqual(r["consignes"]["verdict"], "ÉCHEC")
        self.assertIn("aucun crochet", r["consignes"]["detail"])

    def test_une_garde_qui_refuse_tout_est_signalee(self):
        p = self.copie("questions-refuse-tout")
        self.remplace(os.path.join(p, "py", "questions.py"), "def main(entree):\n",
                      "def main(entree):\n    entree = entree.replace('Motif', 'Mot')\n")
        r = leurre.essaie(p)
        self.assertEqual(r["questions"]["verdict"], "ÉCHEC")
        self.assertIn("légitime", r["questions"]["detail"])

    def test_un_lanceur_absent_est_signale(self):
        p = self.copie("sans-lanceur")
        os.remove(os.path.join(p, "bin", "harnais"))
        r = leurre.essaie(p)
        self.assertEqual(r["attente"]["verdict"], "ÉCHEC")
        self.assertEqual(r["coffre"]["verdict"], "ÉCHEC")


class Ecriture(unittest.TestCase):

    def test_le_resultat_est_ecrit_par_version_et_relu(self):
        d = tempfile.mkdtemp(prefix="essai-leurre-note-")
        self.addCleanup(shutil.rmtree, d, True)
        with mock.patch.dict(os.environ, {"CLAUDE_PLUGIN_DATA": os.path.join(d, "data"),
                                          "HOME": os.path.join(d, "maison"),
                                          "USERPROFILE": os.path.join(d, "maison")}):
            leurre.note(RACINE, {"coffre": {"verdict": "OK", "detail": ""}})
            v = leurre.derniers()
        self.assertEqual(list(v), [leurre.version_de(RACINE)])
        self.assertEqual(v[leurre.version_de(RACINE)]["resultats"]["coffre"]["verdict"], "OK")


if __name__ == "__main__":
    unittest.main()
