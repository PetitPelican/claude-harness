# -*- coding: utf-8 -*-
"""LE CARNET D'ÉQUIPE DE BOUT EN BOUT, dans la forme « un dossier par agent ».

Mesuré le 20/12/2026 sur un poste réel : cinq équipes, des centaines de lignes
`↗` sous des tâches cochées, et AUCUN carnet. La fin de tour cherchait l'espace
commun depuis la copie du code de l'agent ; quand cette copie est un arbre de
travail d'un dépôt NU rangé hors du projet, elle ne le trouvait pas et sautait
tout le bloc, sans un mot. Le briefing, lui, le cherchait depuis le dossier de
l'agent et le trouvait : la lecture marchait, l'écriture ne partait jamais.

Ces essais passent par le lanceur des hooks (`main.py attente`, `main.py
briefing`), pas par les fonctions : c'est le chemin entier qui était cassé.
"""
import glob
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

ICI = os.path.dirname(__file__)
sys.path.insert(0, ICI)
import banc_equipe  # noqa: E402

sys.path.insert(0, os.path.join(ICI, "..", "py"))
import attente  # noqa: E402

MAIN = os.path.abspath(os.path.join(ICI, "..", "py", "main.py"))

ANCIENNE = "- [x] ancien lot livré\n      ↗ OPS : la table des magasins a changé de clé\n"
NEUVE = "- [x] colonne renommée\n      ↗ OPS : la colonne ville devient commune\n"


class CarnetEnEquipe(unittest.TestCase):

    def setUp(self):
        self.d = os.path.realpath(tempfile.mkdtemp(prefix="carnet-equipe-"))
        self.addCleanup(shutil.rmtree, self.d, True)

    def equipe(self, nom, nu):
        x = os.path.join(self.d, nom)
        os.makedirs(x)
        if nu:
            banc_equipe.construis(x, code=False)
            banc_equipe.code_d_un_depot_nu(self.d, x)
        else:
            banc_equipe.construis(x)
        return x

    def env(self, dossier):
        e = dict(os.environ, CLAUDE_PROJECT_DIR=dossier,
                 CLAUDE_PLUGIN_DATA=os.path.join(self.d, "data"),
                 HOME=self.d, HARNAIS_RELECTURE_SIMULEE="1", PYTHONUTF8="1")
        for k in ("CLAUDE_PLUGIN_ROOT", "CLAUDE_CODE_ENTRYPOINT", "HARNAIS_JUGE"):
            e.pop(k, None)
        return e

    def hook(self, sous, dossier, entree):
        r = subprocess.run([sys.executable, MAIN, sous], cwd=dossier,
                           input=json.dumps(entree).encode(), env=self.env(dossier),
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        return r.returncode, r.stdout.decode("utf-8", "replace"), r.stderr.decode("utf-8", "replace")

    def fin_de_tour(self, dossier, session="s"):
        return self.hook("attente", dossier, {"session_id": session})

    def todo(self, x, agent, texte):
        with open(os.path.join(x, "agents", agent, "todo.md"), "w", encoding="utf-8") as h:
            h.write("# Ce qui attend\n\n" + texte)

    def carnets(self, x, agent):
        tout = []
        for f in sorted(glob.glob(os.path.join(x, "shared", "*-%s.md" % agent))):
            with open(f, encoding="utf-8") as h:
                tout.append(h.read())
        return "".join(tout)

    def verse_et_sert(self, nu):
        x = self.equipe("alpha", nu)
        po, ops = os.path.join(x, "agents", "PO"), os.path.join(x, "agents", "OPS")
        # Première rencontre : le passif est amnistié, rien n'est versé.
        self.todo(x, "PO", ANCIENNE)
        code, _, err = self.fin_de_tour(po)
        self.assertEqual(code, 0, err)
        self.assertEqual(self.carnets(x, "PO"), "", "le passif ne se déverse pas")
        # Une annonce neuve, sous une tâche cochée : elle part au carnet.
        self.todo(x, "PO", ANCIENNE + NEUVE)
        code, _, err = self.fin_de_tour(po)
        self.assertEqual(code, 0, err)
        versé = self.carnets(x, "PO")
        self.assertIn("la colonne ville devient commune", versé)
        self.assertNotIn("magasins", versé)
        # Et le destinataire la reçoit à son briefing.
        code, sortie, err = self.hook("briefing", ops, {"session_id": "b", "hook_event_name": "SessionStart",
                                                         "source": "startup"})
        self.assertEqual(code, 0, err)
        self.assertIn("la colonne ville devient commune", sortie)

    def test_l_annonce_est_versee_et_servie_copie_d_un_depot_ordinaire(self):
        self.verse_et_sert(nu=False)

    def test_l_annonce_est_versee_et_servie_copie_d_un_depot_nu_hors_du_projet(self):
        self.verse_et_sert(nu=True)

    def test_le_dossier_partage_a_son_index_a_jour_en_fin_de_tour(self):
        """Lot 4.3 : chaque dossier partagé a son index, tenu par la fin de tour."""
        x = self.equipe("gamma", False)
        po = os.path.join(x, "agents", "PO")
        idx = os.path.join(x, "shared", "INDEX.md")
        self.assertFalse(os.path.exists(idx), "TÉMOIN : pas d'index avant le premier tour")
        with open(os.path.join(x, "shared", "trame.md"), "w", encoding="utf-8") as h:
            h.write("# La trame commune\n")
        code, _, err = self.fin_de_tour(po)
        self.assertEqual(code, 0, err)
        with open(idx, encoding="utf-8") as h:
            self.assertIn("| `trame.md` | La trame commune |", h.read())
        r = subprocess.run(["git", "check-ignore", "-q", os.path.join("shared", "INDEX.md")], cwd=x)
        self.assertEqual(r.returncode, 0, "l'index n'est pas versionné : deux postes ne s'y heurtent pas")
        suivis = subprocess.run(["git", "ls-files"], cwd=x, capture_output=True, text=True).stdout
        self.assertNotIn("INDEX.md", suivis)

    def ancien_temoin(self, agent, blocs):
        """Le témoin d'avant, au seul nom de l'agent — partagé par tous les
        projets du poste qui ont un agent de ce nom."""
        f = os.path.join(self.d, "data", "attente", agent + ".carnet")
        os.makedirs(os.path.dirname(f), exist_ok=True)
        with open(f, "w", encoding="utf-8") as h:
            h.write("\n".join(sorted(attente.sha16(b.strip()) for b in blocs)))

    def test_le_temoin_est_par_projet_un_homonyme_ne_deverse_pas_son_passif(self):
        """Deux équipes ont chacune un « PO ». La première rencontre du second
        doit amnistier SON passif, même si le premier a déjà son témoin — celui
        d'avant, au nom seul, compris."""
        a, b = self.equipe("alpha", True), self.equipe("beta", True)
        self.ancien_temoin("PO", [])
        self.todo(a, "PO", ANCIENNE)
        self.assertEqual(self.fin_de_tour(os.path.join(a, "agents", "PO"))[0], 0)
        self.todo(b, "PO", ANCIENNE)
        code, _, err = self.fin_de_tour(os.path.join(b, "agents", "PO"), session="t")
        self.assertEqual(code, 0, err)
        self.assertEqual(self.carnets(b, "PO"), "", "le passif de l'homonyme ne se déverse pas")
        self.assertEqual(self.carnets(a, "PO"), "", "ni celui du premier")
        # TÉMOIN : après son amnistie, l'homonyme verse bien ses annonces neuves.
        self.todo(b, "PO", ANCIENNE + NEUVE)
        self.assertEqual(self.fin_de_tour(os.path.join(b, "agents", "PO"), session="t")[0], 0)
        self.assertIn("la colonne ville devient commune", self.carnets(b, "PO"))

    def test_l_ancien_temoin_est_repris_la_ou_le_carnet_etait_deja_tenu(self):
        """Une équipe dont le carnet marchait ne repasse PAS par l'amnistie : une
        annonce cochée entre deux versions du paquet serait perdue, sans un mot.
        La preuve que l'ancien témoin était le sien : son carnet porte déjà des
        annonces de cet agent."""
        x = self.equipe("alpha", False)
        with open(os.path.join(x, "shared", "2026-11-PO.md"), "w", encoding="utf-8") as h:
            h.write("# Carnet d'équipe — PO · November 2026\n")
        self.ancien_temoin("PO", [ANCIENNE])
        self.todo(x, "PO", ANCIENNE + NEUVE)
        code, _, err = self.fin_de_tour(os.path.join(x, "agents", "PO"))
        self.assertEqual(code, 0, err)
        versé = self.carnets(x, "PO")
        self.assertIn("la colonne ville devient commune", versé)
        self.assertNotIn("magasins", versé)


if __name__ == "__main__":
    unittest.main()
