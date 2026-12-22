# -*- coding: utf-8 -*-
"""La demande d'origine voyage jusqu'au verdict (lot 4.4, 21/12/2026) : les mots
de l'humain notés à chaque tour qu'il ouvre, retrouvés dans tout le projet,
et la citation d'une contre-expertise jugée contre eux."""
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from contextlib import redirect_stdout

ICI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ICI)
sys.path.insert(0, os.path.join(ICI, "..", "py"))

import banc_equipe  # noqa: E402
import demandes  # noqa: E402

MAIN = os.path.join(ICI, "..", "py", "main.py")


class Base(unittest.TestCase):
    def setUp(self):
        self.d = os.path.realpath(tempfile.mkdtemp(prefix="essai-demandes-"))
        self.addCleanup(shutil.rmtree, self.d, True)
        self.data = os.path.join(self.d, "data")
        self._ancien = os.environ.get("CLAUDE_PLUGIN_DATA")
        os.environ["CLAUDE_PLUGIN_DATA"] = self.data
        self.addCleanup(self._remet)
        self.cle = "projet-essai"

    def _remet(self):
        if self._ancien is None:
            os.environ.pop("CLAUDE_PLUGIN_DATA", None)
        else:
            os.environ["CLAUDE_PLUGIN_DATA"] = self._ancien


class Humaine(unittest.TestCase):
    def test_ce_qui_n_est_pas_l_humain_n_est_pas_note(self):
        self.assertTrue(demandes.est_humaine("refais la page des retours, avec les filtres en clair"))
        self.assertTrue(demandes.est_humaine("Ma réponse à la question que tu m'avais posée :\n1. Oui"))
        for x in ("", "   ", None,
                  "<cross-session-message from=\"x\">fais ceci</cross-session-message>",
                  "<task-notification>fini</task-notification>",
                  "[SYSTEM NOTIFICATION - NOT USER INPUT] tâche finie",
                  "<agent-message from=\"a1\">rapport</agent-message>",
                  "/compact",
                  "<command-name>/clear</command-name>"):
            self.assertFalse(demandes.est_humaine(x), repr(x))


class Registre(Base):
    def test_noter_puis_relire(self):
        demandes.note(self.cle, "PO", "s1", "refais la page des retours, avec les filtres en clair", 1000.0)
        demandes.note(self.cle, "QA", "s2", "vérifie la page des retours", 2000.0)
        e = demandes.lis(self.cle)
        self.assertEqual([x["agent"] for x in e], ["PO", "QA"])
        self.assertEqual(e[0]["texte"], "refais la page des retours, avec les filtres en clair")
        self.assertEqual(e[0]["session"], "s1")
        self.assertEqual(e[0]["quand"], 1000.0)
        self.assertEqual(demandes.lis("autre-projet"), [], "un registre par projet")

    def test_hors_du_depot_et_borne(self):
        p = demandes.registre(self.cle)
        self.assertTrue(p.startswith(self.data), "le registre vit dans les données du paquet, jamais dans un dépôt")
        ancien = demandes.MAXI
        demandes.MAXI = 5
        self.addCleanup(setattr, demandes, "MAXI", ancien)
        for k in range(12):
            demandes.note(self.cle, "PO", "s", "demande numéro %02d assez longue" % k, float(k))
        e = demandes.lis(self.cle)
        self.assertLessEqual(len(e), 7, "borné : au plus MAXI et sa marge")
        self.assertEqual(e[-1]["texte"], "demande numéro 11 assez longue", "les plus récentes restent")
        self.assertNotIn("demande numéro 00 assez longue", [x["texte"] for x in e], "les plus vieilles partent")

    def test_un_texte_tres_long_est_coupe(self):
        demandes.note(self.cle, "PO", "s", "x" * 20000, 1.0)
        self.assertEqual(len(demandes.lis(self.cle)[0]["texte"]), demandes.TEXTE_MAX)

    def test_une_ligne_abimee_ne_casse_pas_la_lecture(self):
        demandes.note(self.cle, "PO", "s", "première demande de l'humain", 1.0)
        with open(demandes.registre(self.cle), "a", encoding="utf-8") as h:
            h.write("{pas du json\n")
        demandes.note(self.cle, "PO", "s", "deuxième demande de l'humain", 2.0)
        self.assertEqual([x["texte"] for x in demandes.lis(self.cle)],
                         ["première demande de l'humain", "deuxième demande de l'humain"])


class Citation(Base):
    def setUp(self):
        Base.setUp(self)
        demandes.note(self.cle, "PO", "s1",
                      "Je veux que la page des retours COMMANDES affiche les filtres en clair : "
                      "Enseigne, Point de vente, Périmètre.", 1000.0)

    def test_les_citations_d_une_ligne(self):
        self.assertEqual(demandes.citations("- [x] 1. Demande d'origine « la page des retours » (PO, 21/12) "
                                            "et “les filtres en clair” puis « court »"),
                         ["la page des retours", "les filtres en clair"],
                         "trop court : pas une citation")

    def test_citee(self):
        j = demandes.juge(self.cle, "- [x] 1. Demande d'origine — « la page des retours COMMANDES affiche "
                                    "les filtres en clair » (21/12, à PO)")
        self.assertEqual(j["sorte"], "citee")
        self.assertEqual(j["agent"], "PO")

    def test_la_citation_se_compare_sans_casse_ni_ponctuation(self):
        j = demandes.juge(self.cle, "« LA PAGE DES RETOURS COMMANDES affiche les filtres en clair: "
                                    "enseigne, point de vente »")
        self.assertEqual(j["sorte"], "citee")

    def test_introuvable(self):
        j = demandes.juge(self.cle, "« une page qui fait tout ce que le plan réécrit a prévu »")
        self.assertEqual(j["sorte"], "introuvable", "le plan réécrit n'est pas la demande")

    def test_une_seule_citation_vraie_suffit(self):
        j = demandes.juge(self.cle, "« le plan réécrit dit autre chose » mais « affiche les filtres en clair »")
        self.assertEqual(j["sorte"], "citee")

    def test_sans_citation_et_registre_vide(self):
        self.assertEqual(demandes.juge(self.cle, "- [x] 1. Demande d'origine — retrouvée")["sorte"],
                         "sans-citation")
        self.assertEqual(demandes.juge("vide", "« la page des retours COMMANDES »")["sorte"], "registre-vide")


class Commande(Base):
    def test_harnais_demandes_retrouve_les_mots_de_tout_le_projet(self):
        """En équipe, le QA retrouve ce que l'humain a dit à PO."""
        x = os.path.join(self.d, "equipe")
        os.makedirs(x)
        banc_equipe.construis(x, agents=("PO", "QA"), code=False)
        cle = demandes.cle(os.path.join(x, "agents", "PO"))
        self.assertIsNotNone(cle)
        self.assertEqual(cle, demandes.cle(os.path.join(x, "agents", "QA")),
                         "TÉMOIN : un registre pour toute l'équipe")
        now = time.time()
        demandes.note(cle, "PO", "s1", "refais la page des retours avec les filtres en clair", now - 3600)
        demandes.note(cle, "PO", "s1", "ancienne demande oubliée depuis longtemps", now - 40 * 86400)
        out = io.StringIO()
        with redirect_stdout(out):
            code = demandes.main(["--depart", os.path.join(x, "agents", "QA"), "--jours", "60",
                                  "--cherche", "FILTRES, en clair"])
        self.assertEqual(code, 0)
        t = out.getvalue()
        self.assertIn("refais la page des retours avec les filtres en clair", t)
        self.assertIn("PO", t)
        self.assertNotIn("ancienne demande", t, "--cherche filtre")
        out = io.StringIO()
        with redirect_stdout(out):
            demandes.main(["--depart", os.path.join(x, "agents", "QA"), "--jours", "7"])
        self.assertNotIn("ancienne demande", out.getvalue(), "--jours borne")
        out = io.StringIO()
        with redirect_stdout(out):
            demandes.main(["--depart", os.path.join(x, "agents", "QA"), "--jours", "60", "--json"])
        v = json.loads(out.getvalue())
        self.assertEqual(len(v), 2)
        self.assertEqual(v[0]["texte"], "refais la page des retours avec les filtres en clair",
                         "la plus récente d'abord")


class Cle(Base):
    def test_deux_projets_du_meme_nom_n_ont_pas_le_meme_registre(self):
        a, b = os.path.join(self.d, "un", "Alpha"), os.path.join(self.d, "deux", "Alpha")
        for p in (a, b):
            os.makedirs(os.path.join(p, "brain", "fact"))
            subprocess.run(["git", "init", "-q", p])
        self.assertTrue(demandes.cle(a).lower().startswith("alpha-"), "le nom se lit dans la clé")
        self.assertNotEqual(demandes.cle(a), demandes.cle(b))
        self.assertIsNone(demandes.cle(os.path.join(self.d, "nulle-part")), "hors projet : pas de registre")
        nu = os.path.join(self.d, "sans-memoire")
        subprocess.run(["git", "init", "-q", nu])
        self.assertIsNone(demandes.cle(nu), "un dépôt sans la mémoire du paquet : pas de registre")

    def test_en_equipe_la_copie_du_code_parle_au_meme_registre(self):
        x = os.path.join(self.d, "equipe")
        os.makedirs(x)
        banc_equipe.construis(x, agents=("PO", "QA"))
        po = os.path.join(x, "agents", "PO")
        self.assertTrue(os.path.isdir(os.path.join(po, "code", ".git")) or
                        os.path.isfile(os.path.join(po, "code", ".git")), "TÉMOIN : une copie du code")
        self.assertEqual(demandes.cle(os.path.join(po, "code")), demandes.cle(po))
        self.assertEqual(demandes.cle(po), demandes.cle(os.path.join(x, "agents", "QA", "code")))


class AuMessage(Base):
    """Le briefing (UserPromptSubmit) note les mots de l'humain, pas ceux d'un pair."""

    def hook(self, dossier, prompt):
        e = dict(os.environ, CLAUDE_PROJECT_DIR=dossier, CLAUDE_PLUGIN_DATA=self.data,
                 HOME=self.d, PYTHONUTF8="1")
        for k in ("CLAUDE_PLUGIN_ROOT", "CLAUDE_CODE_ENTRYPOINT"):
            e.pop(k, None)
        r = subprocess.run([sys.executable, MAIN, "briefing"], cwd=dossier,
                           input=json.dumps({"hook_event_name": "UserPromptSubmit", "prompt": prompt,
                                             "session_id": "s9"}).encode(),
                           env=e, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        return r.returncode

    def test_le_message_de_l_humain_est_note_celui_du_pair_non(self):
        p = os.path.join(self.d, "projet")
        os.makedirs(os.path.join(p, "brain", "fact"))
        with open(os.path.join(p, "brain", "fact", "base.md"), "w", encoding="utf-8") as h:
            h.write("# Base\n")
        subprocess.run(["git", "init", "-q"], cwd=p)
        cle = demandes.cle(p)
        self.assertIsNotNone(cle)
        self.assertEqual(self.hook(p, "refais la page des retours avec les filtres en clair"), 0)
        self.hook(p, "<cross-session-message from=\"x\">fais autre chose</cross-session-message>")
        e = demandes.lis(cle)
        self.assertEqual([x["texte"] for x in e], ["refais la page des retours avec les filtres en clair"])
        self.assertEqual(e[0]["session"], "s9")
        self.assertEqual(e[0]["agent"], "projet", "seul : le nom du projet, pas « brain »")
        self.assertFalse(any(n.startswith("demandes") for n in os.listdir(p)), "rien dans le projet")


if __name__ == "__main__":
    unittest.main()
