# -*- coding: utf-8 -*-
"""Le lanceur et le relais de Windows (0.20.3).

Mesuré le 08/12/2026 sur un poste Windows où Python vient du gestionnaire
d'installation : `python`, `python3` et `py` y sont des relais (dossier
WindowsApps), 340 à 400 ms par démarrage, contre 65 à 85 ms pour l'interpréteur
lancé par son chemin. Le lanceur écartait les deux premiers et tombait sur le
troisième. Il va maintenant chercher l'interpréteur là où ce gestionnaire le
pose, sans sous-processus, et ne revient au relais que faute de mieux.

Les interpréteurs sont ici de faux programmes qui disent leur nom : on vérifie
LEQUEL le lanceur lance, pas ce que Python fait ensuite."""
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest

RACINE = os.path.join(os.path.dirname(__file__), "..")
LANCEUR = os.path.join(RACINE, "bin", "harnais")


def faux(chemin, nom):
    os.makedirs(os.path.dirname(chemin), exist_ok=True)
    with open(chemin, "w", encoding="utf-8", newline="\n") as f:
        f.write('#!/bin/sh\necho %s "$@"\n' % nom)
    os.chmod(chemin, os.stat(chemin).st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)


class RelaisDeWindows(unittest.TestCase):
    def setUp(self):
        self.h = os.path.realpath(tempfile.mkdtemp(prefix="lanceur-"))
        self.addCleanup(shutil.rmtree, self.h, True)
        self.relais = os.path.join(self.h, "Microsoft", "WindowsApps")
        for nom in ("python3", "python", "py"):
            faux(os.path.join(self.relais, nom), "RELAIS-" + nom)
        self.local = os.path.join(self.h, "Local")
        outils = []
        for o in ("sh", "dirname"):
            d = os.path.dirname(shutil.which(o) or "")
            if d and d not in outils:
                outils.append(d)
        self.chemin = os.pathsep.join([self.relais] + outils)
        # Hors Windows, le dossier de `sh` peut porter un vrai Python : l'essai
        # ne dirait alors rien du relais.
        for nom in ("python3", "python"):
            vrai = shutil.which(nom, path=os.pathsep.join(outils))
            if vrai and vrai != "/usr/bin/python3":
                self.skipTest("un vrai %s est à côté de sh : %s" % (nom, vrai))

    def pose(self, *versions):
        for v in versions:
            faux(os.path.join(self.local, "Python", "pythoncore-%s-64" % v, "python.exe"), "REEL-" + v)

    def lance(self, **env):
        e = {k: v for k, v in os.environ.items()
             if k not in ("HARNAIS_PYTHON", "LOCALAPPDATA", "CLAUDE_PLUGIN_DATA", "PLUGIN_ROOT")}
        e.update(PATH=self.chemin, HOME=self.h, USERPROFILE=self.h)
        e.update(env)
        o = subprocess.run(["sh", LANCEUR, "versions"], env=e, stdin=subprocess.DEVNULL,
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=60)
        return o.stdout.decode("utf-8", "replace").strip(), o

    def test_l_interpreteur_reel_passe_devant_le_relais(self):
        self.pose("3.12")
        sorti, o = self.lance(LOCALAPPDATA=self.local)
        self.assertTrue(sorti.startswith("REEL-3.12 "), (sorti, o.stderr))
        # Lancé comme l'aurait été le relais : mêmes options, même programme, même sous-commande.
        self.assertIn(" -S -E -X pycache_prefix=", sorti)
        self.assertTrue(sorti.replace(chr(92), "/").endswith("/py/main.py versions"), sorti)

    def test_la_version_la_plus_haute_par_son_numero_pas_par_l_alphabet(self):
        self.pose("3.9", "3.12", "3.14t")
        sorti, o = self.lance(LOCALAPPDATA=self.local)
        self.assertTrue(sorti.startswith("REEL-3.12 "), sorti)
        # Une version qui n'est pas un nombre (« 3.14t ») est sautée sans bruit.
        self.assertEqual(o.stderr, b"")

    def test_temoin_sans_ce_dossier_le_relais_reste_la_voie(self):
        self.pose("3.12")
        sorti, _ = self.lance()
        self.assertTrue(sorti.startswith("RELAIS-py -3 "), sorti)
        vide = os.path.join(self.h, "Vide")
        os.makedirs(vide)
        sorti, _ = self.lance(LOCALAPPDATA=vide)
        self.assertTrue(sorti.startswith("RELAIS-py -3 "), sorti)

    def test_temoin_un_python_du_chemin_garde_la_priorite(self):
        self.pose("3.12")
        faux(os.path.join(self.h, "bin", "python3"), "CHEMIN")
        sorti, _ = self.lance(LOCALAPPDATA=self.local,
                              PATH=os.path.join(self.h, "bin") + os.pathsep + self.chemin)
        self.assertTrue(sorti.startswith("CHEMIN "), sorti)

    def test_temoin_un_interpreteur_impose_n_est_pas_remplace(self):
        """`HARNAIS_PYTHON` inutilisable : on le DIT, on ne cherche pas ailleurs."""
        self.pose("3.12")
        sorti, o = self.lance(LOCALAPPDATA=self.local, HARNAIS_PYTHON=os.path.join(self.h, "nulle-part"))
        self.assertEqual(sorti, "")
        self.assertEqual(o.returncode, 1)
        self.assertIn(b"HARNAIS_PYTHON", o.stderr)

    def test_un_dossier_sans_programme_est_saute(self):
        self.pose("3.12")
        os.makedirs(os.path.join(self.local, "Python", "pythoncore-3.13-64"))
        sorti, _ = self.lance(LOCALAPPDATA=self.local)
        self.assertTrue(sorti.startswith("REEL-3.12 "), sorti)


if __name__ == "__main__":
    unittest.main()
