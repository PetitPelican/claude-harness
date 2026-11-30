# -*- coding: utf-8 -*-
"""Un expert, plusieurs projets : chaque cas porte son contre-exemple."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

ICI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(ICI, "..", "py"))
import projets  # noqa: E402


class Essais(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.d, True)
        os.makedirs(os.path.join(self.d, "fiches"))
        os.makedirs(os.path.join(self.d, "carnets"))
        self.ecris("fiches/alpha.md", "# Alpha\nCharte : vert sauge.")
        self.ecris("fiches/petit-pelican.md", "# Pelican\nCharte : bleu.")
        self.ecris("fiches/LISEZMOI.md", "liste")
        self.ecris("carnets/alpha.md", "## entrée alpha : TEMOIN-ALPHA")
        self.ecris("carnets/petit-pelican.md", "## entrée pelican : TEMOIN-PELICAN")
        self.tr = os.path.join(self.d, "transcripts")
        os.makedirs(self.tr)

    def ecris(self, rel, t):
        with open(os.path.join(self.d, rel), "w", encoding="utf-8") as f:
            f.write(t)

    def transcript(self, sid):
        p = os.path.join(self.tr, sid + ".jsonl")
        open(p, "w").close()
        return p

    def tour(self, sid, prompt, t=1000):
        ctx, r = projets.decide(self.d, sid, prompt, self.transcript(sid), t)
        if r is not None:
            projets.ecris_registre(self.d, r)
        return ctx or ""

    def test_premier_message_donne_fiche_et_carnet_du_projet_seul(self):
        c = self.tour("s1", "alpha : quelle couleur ?")
        self.assertIn("vert sauge", c)
        self.assertIn("TEMOIN-ALPHA", c)
        self.assertNotIn("TEMOIN-PELICAN", c)  # contre-exemple : jamais l'autre carnet
        r = projets.lis_registre(self.d)
        self.assertEqual(r["courante"], {"session": "s1", "projet": "alpha"})
        self.assertEqual(r["projets"]["alpha"]["ouvert_par"], projets.HUMAIN)

    def test_en_tete_signe_et_nom_a_espaces_et_accents(self):
        c = self.tour("s1", "[de PO] Petit Pélican : une affiche ?")
        self.assertIn("TEMOIN-PELICAN", c)
        self.assertEqual(projets.lis_registre(self.d)["projets"]["petit-pelican"]["ouvert_par"], "PO")

    def test_meme_projet_rien_ne_bouge(self):
        self.tour("s1", "alpha : un")
        c = self.tour("s1", "et la typo ?", 2000)
        self.assertEqual(c, "Projet de cette conversation : alpha.")
        self.assertNotIn("BASCULE", c)
        self.assertEqual(projets.lis_registre(self.d)["projets"]["alpha"]["dernier"], 2000)

    def test_autre_projet_dans_la_conversation_demande_la_bascule(self):
        self.tour("s1", "alpha : un")
        c = self.tour("s1", "petit-pelican : deux")
        self.assertIn("BASCULE", c)
        self.assertNotIn("TEMOIN-PELICAN", c)
        # le registre n'a pas lié s1 à l'autre projet
        self.assertEqual(projets.lis_registre(self.d)["projets"]["alpha"]["session"], "s1")
        self.assertNotIn("petit-pelican", projets.lis_registre(self.d)["projets"])

    def test_projet_qui_a_deja_sa_conversation_se_reprend_pas_se_double(self):
        self.tour("s1", "alpha : un")
        c = self.tour("s2", "alpha : deux")
        self.assertIn("BASCULE", c)
        self.assertEqual(projets.lis_registre(self.d)["projets"]["alpha"]["session"], "s1")
        # contre-exemple : la conversation d'alpha a disparu (durée de conservation)
        os.remove(os.path.join(self.tr, "s1.jsonl"))
        c = projets.decide(self.d, "s3", "alpha : trois", os.path.join(self.tr, "s3.jsonl"), 3000)[0]
        self.assertIn("TEMOIN-ALPHA", c)

    def test_sans_projet_ou_projet_inconnu(self):
        c = self.tour("s1", "quelle couleur ?")
        self.assertIn("Aucun projet", c)
        self.assertIn("alpha, petit-pelican", c)
        self.assertNotIn("lisezmoi", c.lower())
        self.assertEqual(self.tour("s1", "et encore ?"), "Conversation sans projet.")
        c = self.tour("s9", "gamma : palette ?")
        self.assertIn("Aucun projet", c)

    def test_notifications_et_commandes_ignorees(self):
        for p in ("<task-notification>x</task-notification>", "/clear alpha", ""):
            self.assertEqual(projets.decide(self.d, "s1", p, None, 1), (None, None))

    def test_sans_la_variable_rien(self):
        env = dict(os.environ); env.pop("HARNAIS_PROJETS", None)
        out = subprocess.run([sys.executable, os.path.join(ICI, "..", "py", "main.py"), "projets"],
                             input=json.dumps({"cwd": self.d, "session_id": "s", "prompt": "alpha : x"}),
                             capture_output=True, text=True, env=env)
        self.assertEqual(out.stdout, "")
        self.assertFalse(os.path.exists(os.path.join(self.d, "carnets", ".conversations.json")))

    def test_dossier_sans_fiches_reste_muet(self):
        vide = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, vide, True)
        os.makedirs(os.path.join(vide, "carnets"))  # un carnets/ seul ne suffit pas
        out = subprocess.run([sys.executable, os.path.join(ICI, "..", "py", "main.py"), "projets"],
                             input=json.dumps({"cwd": vide, "session_id": "s", "prompt": "alpha : x"}),
                             capture_output=True, text=True, env=dict(os.environ, HARNAIS_PROJETS="oui"))
        self.assertEqual(out.stdout, "")
        self.assertEqual(os.listdir(os.path.join(vide, "carnets")), [])
        # contre-exemple : le dossier de l'expert, lui, reçoit le contexte
        out = subprocess.run([sys.executable, os.path.join(ICI, "..", "py", "main.py"), "projets"],
                             input=json.dumps({"cwd": self.d, "session_id": "s", "prompt": "alpha : x"}),
                             capture_output=True, text=True, env=dict(os.environ, HARNAIS_PROJETS="oui"))
        self.assertIn("TEMOIN-ALPHA", json.loads(out.stdout)["hookSpecificOutput"]["additionalContext"])

    def test_registre_casse_ne_bloque_rien(self):
        self.ecris("carnets/.conversations.json", "{pas du json")
        c = self.tour("s1", "alpha : un")
        self.assertIn("TEMOIN-ALPHA", c)


if __name__ == "__main__":
    unittest.main()
