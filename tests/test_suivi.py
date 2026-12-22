# -*- coding: utf-8 -*-
"""`harnais parcours etat` (lot S, 22/12/2026) : le suivi d'un agent, lu par le paquet."""
import io
import json
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

ICI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(ICI, "..", "py"))

import suivi

TODO = ("# todo\n\n"
        "## Parcours — Premier chantier\n"
        "- [x] 1. Mesurer — sortie : chiffres\n"
        "- [>] 2. Corriger — sortie : essais verts — contrôle : `make test`\n"
        "- [ ] 3. Publier — sortie : en ligne\n\n"
        "## Parcours — Fini\n"
        "- [x] 1. Seule étape\n\n"
        "## Parcours — Second chantier\n"
        "- [ ] 1. Lire\n"
        "- [ ] 2. Écrire\n\n"
        "## Ouvert\n"
        "- [ ] @user **Je publie ? 1 oui / 2 non**\n"
        "- [x] @CTO tâche faite, pas en attente\n"
        "- [ ] tâche sans destinataire\n")


class Etat(unittest.TestCase):

    def setUp(self):
        self.d = os.path.realpath(tempfile.mkdtemp(prefix="essai-suivi-"))
        os.makedirs(os.path.join(self.d, "brain", "mind"))
        os.makedirs(os.path.join(self.d, "docs"))
        with open(os.path.join(self.d, "brain", "mind", "todo.md"), "w", encoding="utf-8", newline="\r\n") as h:
            h.write(TODO)
        with open(os.path.join(self.d, "docs", "decisions.md"), "w", encoding="utf-8") as h:
            h.write("# Décisions\n\n## 20/12 — Un\n\nx\n\n## 21/12 — Deux\n\n## 22/12 — Trois\n")

    def tearDown(self):
        shutil.rmtree(self.d, ignore_errors=True)

    def test_chaque_parcours_ses_etapes_l_en_cours_et_la_suivante(self):
        e = suivi.etat(self.d)
        noms = [p["nom"] for p in e["parcours"]]
        self.assertEqual(noms, ["Premier chantier", "Fini", "Second chantier"])
        p = e["parcours"][0]
        self.assertEqual((p["faites"], p["total"], p["en_cours"], p["suivante"]), (1, 3, 2, 3))
        self.assertEqual(p["etapes"][1]["etat"], "en cours")
        self.assertEqual(p["etapes"][1]["sortie"], "essais verts")
        self.assertEqual(p["etapes"][1]["controle"], "make test")
        self.assertTrue(e["parcours"][1]["fini"])
        # Sans étape marquée, la première à faire est en cours, la suivante après elle.
        s = e["parcours"][2]
        self.assertEqual((s["en_cours"], s["suivante"]), (1, 2))

    def test_les_attentes_ouvertes_seulement(self):
        e = suivi.etat(self.d)
        self.assertEqual([(a["qui"], a["libelle"][:9]) for a in e["attentes"]], [("user", "Je publie")])

    def test_les_dernieres_decisions_d_abord(self):
        self.assertEqual(suivi.etat(self.d)["decisions"], ["22/12 — Trois", "21/12 — Deux", "20/12 — Un"])

    def test_sans_todo_rien_n_est_invente(self):
        vide = tempfile.mkdtemp(prefix="essai-suivi-vide-")
        try:
            e = suivi.etat(vide)
            self.assertIsNone(e["todo"])
            self.assertEqual(e["parcours"], [])
            self.assertEqual(e["attentes"], [])
        finally:
            shutil.rmtree(vide, ignore_errors=True)

    def test_json_lisible(self):
        out = io.StringIO()
        with mock.patch("sys.stdout", out):
            self.assertEqual(suivi.main([self.d, "--json"]), 0)
        d = json.loads(out.getvalue())
        self.assertEqual(d["parcours"][0]["nom"], "Premier chantier")


if __name__ == "__main__":
    unittest.main()
