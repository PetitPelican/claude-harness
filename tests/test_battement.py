# -*- coding: utf-8 -*-
"""Le battement des crochets (21/12/2026) : chaque crochet note qu'il a tourné."""
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import types
import unittest
from unittest import mock

ICI = os.path.dirname(os.path.abspath(__file__))
PY = os.path.join(ICI, "..", "py")
sys.path.insert(0, PY)

import battement
import main


class Bac(unittest.TestCase):

    def setUp(self):
        self.d = tempfile.mkdtemp(prefix="essai-battement-")
        self.projet = os.path.join(self.d, "AGENT")
        os.makedirs(self.projet)
        self.env = mock.patch.dict(os.environ, {"CLAUDE_PLUGIN_DATA": os.path.join(self.d, "data"),
                                                "CLAUDE_PROJECT_DIR": self.projet})
        self.env.start()
        battement.GARDE[0] = None
        main._ERREUR[0] = None

    def tearDown(self):
        self.env.stop()
        battement.GARDE[0] = None
        main._ERREUR[0] = None
        shutil.rmtree(self.d, ignore_errors=True)

    def lis(self, crochet):
        with open(os.path.join(battement.dossier(self.projet), crochet + ".json"),
                  encoding="utf-8") as h:
            return json.load(h)


class Ecriture(Bac):

    def test_un_crochet_lance_pour_de_vrai_laisse_son_battement(self):
        e = dict(os.environ, PYTHONUTF8="1")
        r = subprocess.run([sys.executable, os.path.join(PY, "main.py"), "usage"],
                           input="{}", capture_output=True, text=True, env=e)
        self.assertEqual(r.returncode, 0, r.stderr)
        b = self.lis("usage")
        self.assertEqual(b["code"], 0)
        self.assertEqual(b["crochet"], "usage")
        self.assertEqual(b["projet"], self.projet)
        self.assertIsNone(b["erreur"])
        self.assertGreaterEqual(b["ms"], 0)

    def test_une_sous_commande_a_la_main_n_en_laisse_pas(self):
        # `version`, `aide`, les commandes de l'humain : pas des crochets.
        r = subprocess.run([sys.executable, os.path.join(PY, "main.py"), "version"],
                           capture_output=True, text=True, env=dict(os.environ))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertFalse(os.path.exists(os.path.join(self.d, "data", "battement")))

    def test_un_passage_ordinaire_ne_reecrit_qu_une_fois_par_minute(self):
        import time
        t = time.time()
        battement.note("usage", t, t + 0.01, 0)
        t0 = os.stat(os.path.join(battement.dossier(), "usage.json")).st_mtime
        battement.note("usage", t + 1, t + 1.01, 0)
        self.assertEqual(self.lis("usage")["quand"], int(t + 0.01),
                         "un passage ordinaire moins d'une minute après le précédent ne réécrit pas")
        self.assertEqual(os.stat(os.path.join(battement.dossier(), "usage.json")).st_mtime, t0)

    def test_ce_qui_sort_de_l_ordinaire_s_ecrit_toujours(self):
        battement.note("attente", 1000.0, 1000.01, 0)
        battement.note("attente", 1001.0, 1001.01, 2)
        self.assertEqual(self.lis("attente")["code"], 2, "un code non nul s'écrit même à 1 s")

    def test_la_garde_qui_mord_est_nommee_et_son_refus_survit(self):
        import time
        t = time.time()
        battement.GARDE[0] = "B1-code-sans-todo"
        battement.note("attente", t, t + 0.5, 2)
        battement.GARDE[0] = None
        battement.note("attente", t + 100, t + 100.5, 0)
        b = self.lis("attente")
        self.assertIsNone(b["garde"])
        self.assertEqual(b["refus"], [[int(t + 0.5), "B1-code-sans-todo"]])

    def test_les_refus_de_plus_de_sept_jours_sortent(self):
        import time
        t = time.time()
        battement.GARDE[0] = "B5-carnet"
        battement.note("attente", t - 8 * 86400, t - 8 * 86400 + 1, 2)
        battement.GARDE[0] = "B1-code-sans-todo"
        battement.note("attente", t, t + 1, 2)
        self.assertEqual([g for _, g in self.lis("attente")["refus"]], ["B1-code-sans-todo"])

    def test_une_fin_de_tour_lente_est_comptee(self):
        import time
        t = time.time()
        battement.note("attente", t - 31, t, 0)
        b = self.lis("attente")
        self.assertEqual(len(b["lents"]), 1)
        self.assertGreaterEqual(b["ms"], 30000)
        # TÉMOIN : un passage rapide garde le compte, sans l'augmenter.
        battement.note("attente", t + 100, t + 100.2, 2)
        self.assertEqual(len(self.lis("attente")["lents"]), 1)

    def test_une_ecriture_impossible_ne_fait_jamais_tomber_le_crochet(self):
        bloque = os.path.join(self.d, "fichier")
        with open(bloque, "w") as h:
            h.write("x")
        with mock.patch.dict(os.environ, {"CLAUDE_PLUGIN_DATA": bloque}):
            battement.note("usage", 1.0, 2.0, 0)     # ne lève rien


class ParLeRepartiteur(Bac):
    """Le répartiteur écrit le battement, quel que soit le chemin de sortie."""

    def joue(self, fonction):
        mod = types.ModuleType("essai_crochet")
        mod.main = fonction
        with mock.patch.dict(sys.modules, {"essai_crochet": mod}), \
                mock.patch.dict(main.TABLE, {"essai": ("essai_crochet", "main", "stdin")}), \
                mock.patch.object(sys, "stdin", io.StringIO("{}")), \
                mock.patch.object(sys, "stderr", io.StringIO()):
            try:
                return main.main(["essai"])
            except SystemExit as e:
                return ("exit", e.code)

    def test_une_erreur_interne_est_ecrite_avec_son_lieu(self):
        def plante(_):
            raise ValueError("cassé exprès")
        self.assertEqual(self.joue(plante), 1)
        b = self.lis("essai")
        self.assertEqual(b["code"], 1)
        self.assertIn("ValueError: cassé exprès", b["erreur"])
        self.assertIn("test_battement.py", b["erreur"])
        self.assertIn("cassé exprès", b["derniere_erreur"]["erreur"])

    def test_une_sortie_par_exit_garde_son_code(self):
        def refuse(_):
            sys.exit(2)
        self.assertEqual(self.joue(refuse), ("exit", 2))
        self.assertEqual(self.lis("essai")["code"], 2)

    def test_la_fin_de_tour_nomme_la_garde_qui_refuse(self):
        import attente

        def fin(_):
            attente.sortie(2, "message\n", "B5-carnet", "1")
        with mock.patch.object(attente, "recidive", return_value=0), \
                mock.patch.object(attente, "journal"), \
                mock.patch.object(attente, "resultat"):
            self.assertEqual(self.joue(fin), ("exit", 2))
        b = self.lis("essai")
        self.assertEqual(b["garde"], "B5-carnet")
        self.assertEqual(b["code"], 2)


class Lecture(Bac):

    def test_lis_tout_rend_chaque_projet_et_chaque_crochet(self):
        battement.note("usage", 1.0, 1.1, 0)
        battement.note("attente", 1.0, 1.1, 2)
        autre = os.path.join(self.d, "AUTRE")
        os.makedirs(autre)
        battement.note("briefing", 1.0, 1.1, 0, projet=autre)
        t = battement.lis_tout()
        self.assertEqual(len(t), 2)
        cles = {k: sorted(v) for k, v in t.items()}
        self.assertIn(["attente", "usage"], cles.values())
        self.assertIn(["briefing"], cles.values())

    def test_le_dossier_d_etat_est_celui_du_socle(self):
        import socle
        self.assertEqual(battement._socle(), socle.socle())
        sans = {k: v for k, v in os.environ.items() if k != "CLAUDE_PLUGIN_DATA"}
        with mock.patch.dict(os.environ, sans, clear=True):
            self.assertEqual(battement._socle(), socle.socle())

    def test_deux_projets_de_meme_nom_ne_se_melent_pas(self):
        a = os.path.join(self.d, "x", "OPS")
        b = os.path.join(self.d, "y", "OPS")
        os.makedirs(a)
        os.makedirs(b)
        self.assertNotEqual(battement.dossier(a), battement.dossier(b))


if __name__ == "__main__":
    unittest.main()
