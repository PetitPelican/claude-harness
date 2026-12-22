# -*- coding: utf-8 -*-
"""`harnais/src/menage.rs` n'a AUCUN `#[test]` (0 test Rust) : il est jugé par
`controles/menage.sh` et par comparaison à l'oracle. Les 3 essais ci-dessous sont
des AJOUTS DU PORTAGE, sans équivalent Rust — à retirer si le compte doit égaler 0."""
import contextlib
import io
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "py"))
import menage  # noqa: E402


def lance(args):
    sortie = io.StringIO()
    with contextlib.redirect_stdout(sortie):
        rc = menage.main(args)
    return rc, sortie.getvalue()


class Essais(unittest.TestCase):
    def dossier(self):
        d = os.path.realpath(tempfile.mkdtemp(prefix="menage-"))
        self.addCleanup(shutil.rmtree, d, True)
        return d

    def test_dry_run_garde_et_apply_supprime_un_cache_ignore(self):
        d = self.dossier()
        subprocess.run(["git", "init", "-q", "-b", "main"], cwd=d, stdout=subprocess.PIPE)
        with open(os.path.join(d, ".gitignore"), "w") as h:
            h.write("node_modules/\n")
        os.makedirs(os.path.join(d, "node_modules"))
        with open(os.path.join(d, "node_modules/gros"), "wb") as h:
            h.write(b"\0" * (2 * 1048576))
        rc, sortie = lance(["--projet", d])
        self.assertEqual(rc, 0)
        self.assertIn("node_modules", sortie)
        self.assertTrue(os.path.isdir(os.path.join(d, "node_modules")), "le dry-run a supprimé")
        lance(["--projet", d, "--apply"])      # témoin négatif du précédent
        self.assertFalse(os.path.exists(os.path.join(d, "node_modules")))

    def test_la_plus_ancienne_date_se_trie_comme_du_texte(self):
        d = self.dossier()
        os.makedirs(os.path.join(d, ".fact"))
        os.makedirs(os.path.join(d, "docs"))
        with open(os.path.join(d, "docs/long.md"), "w") as h:
            h.write("2026-03-04\n12/05/2026\n" + "x\n" * 600)
        _, sortie = lance(["--projet", d])
        self.assertIn("la plus ancienne entrée datée : 12/05/2026", sortie)

    def test_un_projet_brain_voit_ses_docs_trop_gros(self):
        # 26/11/2026 : la forme `brain/` (celle de tous les projets) cherchait sa
        # mémoire dans `.memory/` et taisait un `docs/` de 5 000 lignes.
        d = self.dossier()
        os.makedirs(os.path.join(d, "brain/fact"))
        os.makedirs(os.path.join(d, "docs"))
        with open(os.path.join(d, "docs/journal.md"), "w") as h:
            h.write("x\n" * 600)
        _, sortie = lance(["--projet", d])
        self.assertIn("docs/journal.md", sortie)
        # témoin négatif : un journal sous le seuil se tait
        with open(os.path.join(d, "docs/journal.md"), "w") as h:
            h.write("x\n" * 10)
        _, sortie = lance(["--projet", d])
        self.assertNotIn("docs/journal.md", sortie)

    def test_lignes_comme_str_lines_de_rust(self):
        self.assertEqual(menage.lignes("a\r\nb\n"), ["a", "b"])
        self.assertEqual(menage.lignes("a b\n"), ["a b"])



class Poids(unittest.TestCase):
    """UN FICHIER RELIÉ DEUX FOIS SE COMPTE UNE FOIS — sur tout système (21/12/2026).

    Le dédoublonnage des liens durs n'était fait que sous POSIX. Mesuré sous
    Windows : Python y rend un `st_ino` et un `st_nlink` justes, et un fichier
    de 3 Mo relié dans deux dossiers comptait 6 Mo."""

    def test_un_lien_dur_ne_se_compte_qu_une_fois(self):
        d = tempfile.mkdtemp(prefix="harnais-poids-")
        self.addCleanup(shutil.rmtree, d, True)
        a, b = os.path.join(d, "a"), os.path.join(d, "b")
        os.makedirs(a)
        os.makedirs(b)
        with open(os.path.join(a, "f"), "wb") as h:
            h.write(b"x" * 4096)
        try:
            os.link(os.path.join(a, "f"), os.path.join(b, "f"))
        except (OSError, NotImplementedError) as e:
            self.skipTest("liens durs refusés par ce système de fichiers : %s" % e)
        vus = set()
        self.assertEqual(menage.poids(a, vus), 4096)
        self.assertEqual(menage.poids(b, vus), 0, "le même fichier, déjà compté")
        # TÉMOIN : sans registre partagé, chaque dossier compte son fichier.
        self.assertEqual(menage.poids(b, set()), 4096)
        # TÉMOIN : deux fichiers distincts se comptent deux fois.
        with open(os.path.join(b, "g"), "wb") as h:
            h.write(b"y" * 100)
        self.assertEqual(menage.poids(b, vus), 100)


if __name__ == "__main__":
    unittest.main()
