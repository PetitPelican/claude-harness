# -*- coding: utf-8 -*-
"""La garde des artefacts : chaque cas porte son contre-exemple."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

ICI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(ICI, "..", "py"))
import artefacts  # noqa: E402

L1 = "https://claude.ai/artifact/AAAAaaaa1111"
L2 = "https://claude.ai/code/artifact/0b1c2d3e-4f50-6172-8394-a5b6c7d8e9f0"


class Essais(unittest.TestCase):
    def setUp(self):
        self.etat = tempfile.mkdtemp()
        self.cwd = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.etat, True)
        self.addCleanup(shutil.rmtree, self.cwd, True)
        self.env = os.environ.get("CLAUDE_PLUGIN_DATA")
        os.environ["CLAUDE_PLUGIN_DATA"] = self.etat
        self.addCleanup(self._remet)
        self.page = os.path.join(self.cwd, "page.html")
        with open(self.page, "w", encoding="utf-8") as f:
            f.write("<!doctype html><title>Graphiques du padel</title><p>x</p>")

    def _remet(self):
        if self.env is None:
            os.environ.pop("CLAUDE_PLUGIN_DATA", None)
        else:
            os.environ["CLAUDE_PLUGIN_DATA"] = self.env

    def pre(self, sid, ti):
        motif, r = artefacts.juge({"cwd": self.cwd, "session_id": sid, "tool_input": ti})
        if r is not None:
            artefacts.ecris(self.cwd, r)
        return motif

    def post(self, sid, ti, rep):
        r = artefacts.releve({"cwd": self.cwd, "session_id": sid, "tool_input": ti, "tool_response": rep})
        if r is not None:
            artefacts.ecris(self.cwd, r)

    def test_creation_arretee_une_fois_puis_confirmee(self):
        ti = {"action": "publish", "file_path": self.page, "icon": "chart"}
        m = self.pre("s1", ti)
        self.assertIn("action list", m)  # registre vide : liste du compte
        self.assertIsNone(self.pre("s1", ti))  # contre-exemple : le second essai passe

    def test_la_liste_donne_les_artefacts_de_l_agent(self):
        ti = {"file_path": self.page}
        self.pre("s1", ti); self.pre("s1", ti)
        self.post("s1", ti, "Published https://claude.ai/artifact/AAAAaaaa1111 (private)")
        autre = os.path.join(self.cwd, "autre.html")
        open(autre, "w").close()
        m = self.pre("s2", {"file_path": autre})
        self.assertIn("Graphiques du padel", m)
        self.assertIn(L1, m)
        self.assertIn("url", m)
        # contre-exemple : un autre dossier de lancement ne voit pas ce registre
        ailleurs = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, ailleurs, True)
        m2, _ = artefacts.juge({"cwd": ailleurs, "session_id": "s9", "tool_input": {"file_path": autre}})
        self.assertNotIn(L1, m2)

    def test_meme_fichier_meme_conversation_passe(self):
        ti = {"file_path": self.page}
        self.pre("s1", ti); self.pre("s1", ti)
        self.post("s1", ti, {"url": L1})
        self.assertIsNone(self.pre("s1", ti))
        # contre-exemple : dans une autre conversation, le même fichier renvoie à son lien
        m = self.pre("s2", ti)
        self.assertIn("url=" + L1, m)

    def test_mise_a_jour_et_lecture_ne_sont_jamais_arretees(self):
        for ti in ({"url": L1, "file_path": self.page}, {"action": "read", "url": L1},
                   {"action": "list"}, {"action": "delete", "url": L1},
                   {"asset": True, "url": L1, "file_path": self.page}):
            self.assertIsNone(self.pre("s1", ti), ti)
        # contre-exemple : la même publication sans url, elle, est arrêtée
        self.assertIsNotNone(self.pre("s1", {"file_path": self.page}))

    def test_releve_lien_code_et_titre_du_champ(self):
        ti = {"file_path": self.page, "title": "Tri des artefacts"}
        self.post("s1", ti, [{"type": "text", "text": "ok " + L2}])
        r = artefacts.lis(self.cwd)
        self.assertEqual(r["publies"][-1]["lien"], L2)
        self.assertEqual(r["publies"][-1]["titre"], "Tri des artefacts")
        # contre-exemple : une liste (action list) n'inscrit rien, même pleine de liens
        self.post("s1", {"action": "list"}, "- x — " + L1)
        self.assertEqual(len(artefacts.lis(self.cwd)["publies"]), 1)

    def test_registre_hors_du_dossier_de_l_agent(self):
        ti = {"file_path": self.page}
        self.pre("s1", ti)
        self.post("s1", ti, L1)
        self.assertEqual(sorted(os.listdir(self.cwd)), ["page.html"])
        self.assertTrue(os.path.isdir(os.path.join(self.etat, "harnais-artefacts")))

    def test_registre_casse_laisse_passer_par_le_programme(self):
        f = artefacts._fichier(self.cwd)
        os.makedirs(os.path.dirname(f), exist_ok=True)
        with open(f, "w") as h:
            h.write("{cassé")
        env = dict(os.environ, CLAUDE_PLUGIN_DATA=self.etat)
        entree = json.dumps({"cwd": self.cwd, "session_id": "s1", "tool_input": {"file_path": self.page}})
        out = subprocess.run([sys.executable, os.path.join(ICI, "..", "py", "main.py"), "artefacts"],
                             input=entree, capture_output=True, text=True, env=env)
        self.assertEqual(out.returncode, 0)
        self.assertIn("deny", out.stdout)  # registre illisible = vide, la garde parle quand même
        out = subprocess.run([sys.executable, os.path.join(ICI, "..", "py", "main.py"), "artefacts"],
                             input="pas du json", capture_output=True, text=True, env=env)
        self.assertEqual((out.returncode, out.stdout), (0, ""))  # contre-exemple : entrée illisible, rien


if __name__ == "__main__":
    unittest.main()
