# -*- coding: utf-8 -*-
"""L'index du dossier partagé d'une équipe (lot 4.3, 21/12/2026) : écrit par le
paquet, à jour à chaque fin de tour où le dossier a bougé."""
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

ICI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(ICI, "..", "py"))

import partage  # noqa: E402


def ecris(base, rel, texte, quand=None):
    p = os.path.join(base, rel)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8", newline="") as h:
        h.write(texte)
    if quand is not None:
        os.utime(p, (quand, quand))
    return p


class Index(unittest.TestCase):
    def setUp(self):
        self.d = os.path.realpath(tempfile.mkdtemp(prefix="essai-partage-"))
        self.addCleanup(shutil.rmtree, self.d, True)
        t = time.mktime((2026, 12, 20, 12, 0, 0, 0, 0, -1))
        ecris(self.d, "trame-PO.md", "# La trame du double run\n\nx\n", t)
        ecris(self.d, "notes-sans-titre.md", "rien de plus\n", t - 86400)
        ecris(self.d, "captures/ecran.png", "x", t - 2 * 86400)
        ecris(self.d, "2026-12-PO.md", "# Carnet d'équipe — PO · December 2026\n", t)
        ecris(self.d, "2026-11-OPS.md", "# Carnet d'équipe — OPS · November 2026\n", t)
        ecris(self.d, "LISEZMOI.md", "# Le carnet d'équipe\n", t)
        ecris(self.d, ".etat/PO-s.lu", "abc", t)

    def lis(self):
        with open(os.path.join(self.d, partage.NOM), encoding="utf-8") as h:
            return h.read()

    def test_l_index_dit_chaque_fichier_son_titre_et_sa_date(self):
        self.assertTrue(partage.index(self.d))
        t = self.lis()
        self.assertIn("| `trame-PO.md` | La trame du double run | 20/12/2026 |", t)
        self.assertIn("| `notes-sans-titre.md` | — | 19/12/2026 |", t)
        self.assertIn("| `captures/ecran.png` | — | 18/12/2026 |", t)
        self.assertLess(t.index("trame-PO.md"), t.index("notes-sans-titre.md"), "le plus récent d'abord")
        self.assertIn("Le carnet : 2 page(s), de 2026-11 à 2026-12", t)
        self.assertNotIn("2026-12-PO.md`", t, "les pages du carnet sont résumées, pas listées")
        self.assertNotIn(".etat", t)
        self.assertNotIn("`%s`" % partage.NOM, t, "l'index ne se liste pas lui-même")
        self.assertIn("3 fichier(s)", t)

    def test_rien_n_a_bouge_rien_n_est_reecrit(self):
        self.assertTrue(partage.index(self.d))
        avant = os.path.getmtime(os.path.join(self.d, partage.NOM))
        os.utime(os.path.join(self.d, partage.NOM), (avant - 100, avant - 100))
        self.assertFalse(partage.index(self.d))
        self.assertEqual(os.path.getmtime(os.path.join(self.d, partage.NOM)), avant - 100)
        ecris(self.d, "nouveau.md", "# Un nouveau\n")
        self.assertTrue(partage.index(self.d))
        self.assertIn("| `nouveau.md` | Un nouveau |", self.lis())

    def test_a_jour(self):
        self.assertFalse(partage.a_jour(self.d), "pas d'index")
        partage.index(self.d)
        self.assertTrue(partage.a_jour(self.d))
        futur = time.time() + 100
        ecris(self.d, "trame-PO.md", "# Retouchée\n", futur)
        self.assertFalse(partage.a_jour(self.d), "un fichier plus récent que l'index")
        self.assertTrue(partage.index(self.d))
        self.assertIn("Retouchée", self.lis())

    def test_un_titre_se_cherche_dans_les_premieres_lignes_et_un_binaire_n_en_a_pas(self):
        ecris(self.d, "loin.md", "\n" * 30 + "# Trop loin\n")
        ecris(self.d, "tableau.csv", "# pas un titre de markdown\n")
        ecris(self.d, "intertitre.md", "## Une section\n#collé\n# Le vrai titre\n")
        partage.index(self.d)
        t = self.lis()
        self.assertIn("| `loin.md` | — |", t)
        self.assertIn("| `tableau.csv` | — |", t)
        self.assertIn("| `intertitre.md` | Le vrai titre |", t, "un `## ` ni un `#` collé ne sont un titre")

    def test_une_page_du_carnet_allongee_redate_l_index_sans_le_reecrire(self):
        partage.index(self.d)
        with open(os.path.join(self.d, partage.NOM), encoding="utf-8", newline="") as h:
            avant = h.read()
        ecris(self.d, "2026-12-PO.md", "# Carnet d'équipe — PO · December 2026\n\n## une entrée\n",
              time.time() + 100)
        self.assertFalse(partage.a_jour(self.d), "TÉMOIN : la page est plus récente")
        self.assertFalse(partage.index(self.d), "le texte ne change pas : pas réécrit")
        self.assertEqual(self.lis(), avant)
        self.assertTrue(partage.a_jour(self.d), "mais redaté : la fin de tour suivante ne recompose pas")
        ecris(self.d, "2027-01-OPS.md", "# Carnet\n", time.time() + 200)
        self.assertFalse(partage.a_jour(self.d), "une page neuve rend l'index en retard")
        self.assertTrue(partage.index(self.d))
        self.assertIn("Le carnet : 3 page(s), de 2026-11 à 2027-01", self.lis())

    def test_au_dela_du_plafond_le_reste_est_compte(self):
        ancien = partage.MAXI
        partage.MAXI = 2
        self.addCleanup(setattr, partage, "MAXI", ancien)
        partage.index(self.d)
        t = self.lis()
        self.assertIn("3 fichier(s)", t)
        self.assertIn("`trame-PO.md`", t)
        self.assertIn("`notes-sans-titre.md`", t)
        self.assertNotIn("`captures/ecran.png`", t, "le plus ancien sort de la liste")
        self.assertIn("… et 1 autre(s), plus ancien(s).", t)

    def test_les_caches_et_les_barres_des_titres(self):
        ecris(self.d, "captures/.cache/x.md", "# caché\n")
        ecris(self.d, ".brouillon.md", "# caché aussi\n")
        ecris(self.d, "sous/LISEZMOI.md", "# Le lisezmoi d'un sous-dossier\n")
        ecris(self.d, "sous/2026-12-PO.md", "# pas une page du carnet\n")
        ecris(self.d, "barre.md", "# A | B\n")
        partage.index(self.d)
        t = self.lis()
        self.assertNotIn("caché", t)
        self.assertIn("| `sous/LISEZMOI.md` | Le lisezmoi d'un sous-dossier |", t,
                      "seuls ceux de la racine sont exclus")
        self.assertIn("| `sous/2026-12-PO.md` | pas une page du carnet |", t)
        self.assertIn("| `barre.md` | A \\| B |", t, "une barre ne casse pas le tableau")
        self.assertIn("6 fichier(s)", t, "trois de plus : barre et les deux du sous-dossier")
        self.assertFalse(os.path.exists(os.path.join(self.d, ".index.tmp")))

    def test_l_index_n_est_pas_versionne_dans_la_copie_qui_porte_le_dossier(self):
        """Banc du 21/12/2026, « mémoire partagée à deux » : commité, l'index de
        deux postes se heurtait et la fusion s'arrêtait."""
        depot = os.path.realpath(tempfile.mkdtemp(prefix="essai-partage-git-"))
        self.addCleanup(shutil.rmtree, depot, True)

        def git(*a):
            return subprocess.run(["git"] + list(a), cwd=depot, capture_output=True, text=True)
        git("init", "-q")
        esp = os.path.join(depot, "equipe", "shared")
        ecris(esp, "trame.md", "# Trame\n")
        self.assertTrue(partage.index(esp))
        self.assertTrue(os.path.exists(os.path.join(esp, partage.NOM)))
        statut = git("status", "--porcelain", "--untracked-files=all").stdout
        self.assertIn("equipe/shared/trame.md", statut, "TÉMOIN : le dossier, lui, se versionne")
        self.assertNotIn(partage.NOM, statut, "l'index ne doit jamais partir dans un commit")
        self.assertEqual(git("check-ignore", "-q", "equipe/shared/" + partage.NOM).returncode, 0)
        self.assertEqual(git("check-ignore", "-q", "equipe/shared/.index.tmp").returncode, 0)
        self.assertNotEqual(git("check-ignore", "-q", "equipe/shared/trame.md").returncode, 0)
        self.assertNotEqual(git("check-ignore", "-q", "equipe/" + partage.NOM).returncode, 0,
                            "seul l'index de CE dossier est exclu")
        exclude = os.path.join(depot, ".git", "info", "exclude")
        with open(exclude, encoding="utf-8") as h:
            avant = h.read()
        ecris(esp, "autre.md", "# Autre\n")
        self.assertTrue(partage.index(esp))
        with open(exclude, encoding="utf-8") as h:
            self.assertEqual(h.read(), avant, "l'exclusion ne s'écrit qu'une fois")
        self.assertFalse(os.path.exists(os.path.join(depot, ".gitignore")), "aucun fichier partagé touché")

    def test_l_index_a_la_racine_d_un_depot(self):
        depot = os.path.realpath(tempfile.mkdtemp(prefix="essai-partage-racine-"))
        self.addCleanup(shutil.rmtree, depot, True)
        subprocess.run(["git", "init", "-q"], cwd=depot)
        ecris(depot, "trame.md", "# Trame\n")
        partage.index(depot)
        r = subprocess.run(["git", "check-ignore", "-q", partage.NOM], cwd=depot)
        self.assertEqual(r.returncode, 0)

    def test_hors_d_un_depot_l_index_s_ecrit_quand_meme(self):
        self.assertFalse(partage.hors_git(self.d), "pas de dépôt : rien à exclure")
        self.assertTrue(partage.index(self.d))

    def test_un_dossier_absent(self):
        self.assertFalse(partage.index(os.path.join(self.d, "absent")))
        self.assertFalse(partage.index(None))


if __name__ == "__main__":
    unittest.main()
