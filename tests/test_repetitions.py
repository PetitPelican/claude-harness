# -*- coding: utf-8 -*-
"""`harnais repetitions` (0.20.6) : ce qu'un agent refait d'une session à l'autre.
Il lit les transcripts sans rien écrire, et n'en montre que la forme : jamais une
chaîne, un chemin ou un nom propre au projet."""
import datetime
import io
import json
import os
import shutil
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "py"))
import repetitions  # noqa: E402
import socle  # noqa: E402

RETOUCHE = """p = "%s"
marge_client = open(p, encoding="utf-8").read()
assert marge_client.count("SECRET_LITERAL") == 1
marge_client = marge_client.replace("SECRET_LITERAL", "autre %d")
open(p, "w", encoding="utf-8").write(marge_client)
print("ok")
"""

COMMIT = ('git add a.txt && git commit -q -m "Titre du commit\n\nCorps sur deux lignes\n'
          'Co-Authored-By: Quelqu\'un <x@example.org>" && git log --oneline -1')


def _ligne(quand, contenu):
    return json.dumps({"timestamp": quand, "message": {"content": contenu}}) + "\n"


def _appel(i, nom, entree):
    return {"type": "tool_use", "id": i, "name": nom, "input": entree}


def _resultat(i, texte):
    return {"type": "tool_result", "tool_use_id": i, "content": texte}


class Base(unittest.TestCase):
    def setUp(self):
        self.racine = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.racine, True)
        self.projet = os.path.join(self.racine, "projet")
        os.makedirs(self.projet)
        self.trans = os.path.join(self.racine, "transcripts")
        self.cle = socle.cle_memoire(os.path.realpath(self.projet))
        os.makedirs(os.path.join(self.trans, self.cle))
        p = mock.patch.dict(os.environ, {"HARNAIS_TRANSCRIPTS": self.trans})
        p.start()
        self.addCleanup(p.stop)
        self.maintenant = datetime.datetime.now(datetime.timezone.utc).strftime(
            "%Y-%m-%dT%H:%M:%S.000Z")

    def session(self, nom, appels, quand=None, cle=None):
        quand = quand or self.maintenant
        f = os.path.join(self.trans, cle or self.cle, nom + ".jsonl")
        os.makedirs(os.path.dirname(f), exist_ok=True)
        with open(f, "w", encoding="utf-8") as h:
            for i, (outil, entree, sortie) in enumerate(appels):
                h.write(_ligne(quand, [_appel(nom + "-%d" % i, outil, entree)]))
                if sortie is not None:
                    h.write(_ligne(quand, [_resultat(nom + "-%d" % i, sortie)]))

    def lance(self, *args):
        out = io.StringIO()
        with redirect_stdout(out):
            code = repetitions.main(list(args))
        return code, out.getvalue()

    def trois_sessions(self):
        for n in range(3):
            self.session("s%d" % n, [
                ("Bash", {"command": "python - <<'EOF'\n" + RETOUCHE % ("/chemin/%d.md" % n, n)
                          + "EOF"}, "ok"),
                ("Bash", {"command": COMMIT}, "[main abc] Titre"),
                ("Bash", {"command": "git status"}, ""),
            ])


class LaForme(unittest.TestCase):
    def test_methodes_enchainees_reconnues(self):
        _m, appels = repetitions.signature("x = open(p).read().replace(a, b)\nopen(p, 'w').write(x)")
        self.assertEqual(appels, ["open", ".read", ".replace", ".write"])

    def test_retouche_classee_comme_travail_d_edit(self):
        _m, appels = repetitions.signature(RETOUCHE % ("p", 1))
        self.assertIn("Edit", repetitions.categorie(appels))

    def test_noms_propres_au_projet_absents_de_la_signature(self):
        m, appels = repetitions.signature(RETOUCHE % ("p", 1))
        self.assertNotIn("marge_client", " ".join(m + appels))

    def test_meme_script_aux_chaines_pres(self):
        a = repetitions.normalise(RETOUCHE % ("/a.md", 1))
        b = repetitions.normalise(RETOUCHE % ("/b.md", 2))
        self.assertEqual(a, b)

    def test_commande_simple_ignoree(self):
        self.assertIsNone(repetitions.forme_commande("git status --short"))

    def test_message_de_commit_n_est_pas_une_etape(self):
        f = repetitions.forme_commande(COMMIT)
        self.assertEqual(f, "git add ; git commit -q -m ; git log --oneline")

    def test_corps_de_heredoc_n_est_pas_une_etape(self):
        f = repetitions.forme_commande("cat > f.txt <<'EOF'\nligne ; autre\nEOF\nwc -l f.txt")
        self.assertEqual(f, "cat ; wc -l")

    def test_options_gardees_arguments_otes(self):
        f = repetitions.forme_commande("grep -n motif_du_projet fichier.py | head -20")
        self.assertEqual(f, "grep -n | head")

    def test_noms_courts(self):
        n = repetitions.noms_courts(["C--Home-A-X", "C--Home-A-Y", "C--Home-A-Z-w", "D--autre"])
        self.assertEqual(n["C--Home-A-X"], "X")
        self.assertEqual(n["C--Home-A-Z-w"], "Z-w")
        self.assertEqual(n["D--autre"], "D--autre")


class LaLecture(Base):
    def test_trois_sessions_font_un_candidat(self):
        self.trois_sessions()
        gestes, totaux = repetitions.lit(repetitions.dossiers(self.projet))
        self.assertEqual(totaux["scripts"], 3)
        self.assertEqual(totaux["reecrits"], 2)
        c = repetitions.candidats(gestes)
        familles = sorted(x["famille"] for x in c)
        self.assertEqual(familles, ["commande", "enchainement", "famille", "script"])
        s = [x for x in c if x["famille"] == "script"][0]
        self.assertEqual((s["fois"], s["sessions"]), (3, 3))
        self.assertGreater(s["jetons_lus"], 0)

    def test_deux_sessions_ne_suffisent_pas(self):
        self.trois_sessions()
        os.remove(os.path.join(self.trans, self.cle, "s2.jsonl"))
        gestes, _t = repetitions.lit(repetitions.dossiers(self.projet))
        self.assertEqual(repetitions.candidats(gestes), [])

    def test_plus_vieux_que_la_fenetre_ignore(self):
        self.trois_sessions()
        vieux = (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=40))
        self.session("s2", [("Bash", {"command": "python - <<'EOF'\n" + RETOUCHE % ("x", 9)
                                      + "EOF"}, "ok")], quand=vieux.strftime("%Y-%m-%dT%H:%M:%S.000Z"))
        gestes, totaux = repetitions.lit(repetitions.dossiers(self.projet))
        self.assertEqual(totaux["scripts"], 2)

    def test_script_ecrit_par_write_dans_un_dossier_temporaire(self):
        for n in range(3):
            self.session("w%d" % n, [("Write", {"file_path": "C:\\Users\\u\\Temp\\scratchpad\\a.py",
                                                "content": RETOUCHE % ("q", n)}, "ok"),
                                     ("Write", {"file_path": "/projet/src/module.py",
                                                "content": RETOUCHE % ("q", n)}, "ok")])
        _g, totaux = repetitions.lit(repetitions.dossiers(self.projet))
        self.assertEqual(totaux["scripts"], 3)  # le fichier du projet n'est pas un script jetable

    def test_historique_recopie_compte_une_fois(self):
        self.trois_sessions()
        # Une session ouverte depuis s0 recopie son historique : mêmes identifiants.
        shutil.copy(os.path.join(self.trans, self.cle, "s0.jsonl"),
                    os.path.join(self.trans, self.cle, "copie.jsonl"))
        gestes, totaux = repetitions.lit(repetitions.dossiers(self.projet))
        self.assertEqual(totaux["scripts"], 3)
        self.assertEqual(totaux["copies"], 3)
        s = [x for x in repetitions.candidats(gestes) if x["famille"] == "script"][0]
        self.assertEqual((s["fois"], s["sessions"]), (3, 3))

    def test_tous_les_dossiers(self):
        self.trois_sessions()
        self.session("autre", [("Bash", {"command": COMMIT}, "")], cle="C--ailleurs")
        self.assertEqual(len(repetitions.dossiers(tous=True)), 2)


LIT_VISUEL = """import json
v = json.load(open("C:/rapports/Ventes.Report/definition/pages/p1/visuals/v%d/visual.json"))
print(v.get("visual", {}).get("visualType"))
"""


class LesTroisRegards(Base):
    """Une seule longue session, un objet, des connecteurs et des captures : ce que le
    travail sur un rapport Power BI montrait sans que le veilleur le voie (16/12/2026)."""

    def test_dix_fois_dans_une_seule_session(self):
        self.session("longue", [("Bash", {"command": "python - <<'EOF'\n" + RETOUCHE % ("p", n)
                                          + "EOF"}, "ok") for n in range(10)])
        gestes, _t = repetitions.lit(repetitions.dossiers(self.projet))
        c = [x for x in repetitions.candidats(gestes) if x["famille"] == "script"]
        self.assertEqual((c[0]["fois"], c[0]["sessions"]), (10, 1))
        self.assertEqual([x for x in repetitions.candidats(gestes, fois=11) if x["famille"] == "script"], [])

    def test_l_objet_du_geste_sans_son_chemin(self):
        self.assertEqual(repetitions.objet("C:/x/Ventes.Report/definition/pages/p/visuals/v/visual.json"),
                         "visual.json")
        self.assertEqual(repetitions.objet("/x/Mon.SemanticModel/definition/tables/T.tmdl"),
                         "modèle Power BI (.tmdl)")
        self.assertEqual(repetitions.objet("/tmp/ecran.PNG"), "capture d'écran")
        self.assertEqual(repetitions.objets_dans("json.load(open(p)); os.path.join(a)"), [])
        self.assertEqual(repetitions.objets_dans('open("/a/b/visual.json"); open("c.csv")'),
                         ["*.csv", "visual.json"])

    def test_meme_forme_autre_objet_autre_famille(self):
        for n in range(3):
            self.session("v%d" % n, [
                ("Bash", {"command": "python - <<'EOF'\n" + LIT_VISUEL % n + "EOF"}, "x"),
                ("Bash", {"command": "python - <<'EOF'\n" + LIT_VISUEL.replace(
                    "C:/rapports/Ventes.Report/definition/pages/p1/visuals/v%d/visual.json", "r%d.toml")
                    % n + "EOF"}, "x")])
        gestes, _t = repetitions.lit(repetitions.dossiers(self.projet))
        fam = [x for x in repetitions.candidats(gestes) if x["famille"] == "famille"]
        self.assertEqual(sorted(x["categorie"] for x in fam),
                         ["lecture de JSON sur *.toml", "lecture de JSON sur visual.json"])

    def test_connecteur_et_capture(self):
        appels = []
        for n in range(10):
            appels.append(("mcp__powerbi-lecture__dax_query_operations",
                           {"operation": "Execute", "query": "EVALUATE SECRET_LITERAL"}, "ligne"))
            appels.append(("Read", {"file_path": "C:/Users/u/capture%d.png" % n},
                           [{"type": "image", "source": {"data": "A" * 50000}}]))
        self.session("pbi", appels)
        gestes, totaux = repetitions.lit(repetitions.dossiers(self.projet))
        self.assertEqual((totaux["connecteurs"], totaux["captures"]), (10, 10))
        out = {x["forme"]: x for x in repetitions.candidats(gestes) if x["famille"] == "outil"}
        self.assertIn("powerbi-lecture : dax_query_operations (Execute)", out)
        cap = out["lecture d'une capture d'écran"]
        # une image compte pour ~1 600 jetons, pas pour la longueur de son encodage
        self.assertEqual(cap["jetons_lus"] // 1000, 16)
        _c, txt = self.lance(self.projet)
        self.assertNotIn("SECRET_LITERAL", txt)
        self.assertNotIn("capture0", txt)

    def test_enchainement_et_gestes_de_l_app_ignores(self):
        appels = []
        for n in range(11):  # 10 enchaînements complets
            appels += [("Read", {"file_path": "/a/e%d.png" % n}, None),
                       ("mcp__ccd_turn__update_plan", {"advance": True}, None),
                       ("Bash", {"command": "python - <<'EOF'\nfrom PIL import Image\n"
                                            "Image.open('/a/e.png').crop((0, 0, %d, 9))\nEOF" % n}, None),
                       ("ToolSearch", {"query": "x"}, None)]
        self.session("boucle", appels)
        gestes, _t = repetitions.lit(repetitions.dossiers(self.projet))
        ench = [x["forme"] for x in repetitions.candidats(gestes) if x["famille"] == "enchainement"]
        self.assertIn("lecture d'une capture d'écran → script calcul sur capture d'écran → "
                      "lecture d'une capture d'écran", ench)
        self.assertFalse(any("update_plan" in e or "ToolSearch" in e for e in ench))


class LeRapport(Base):
    def test_rien_du_contenu_ne_sort(self):
        self.trois_sessions()
        code, txt = self.lance(self.projet)
        self.assertEqual(code, 0)
        self.assertIn("retouche de fichier", txt)
        for secret in ("SECRET_LITERAL", "marge_client", "/chemin/", "Titre du commit",
                       "example.org", "Co-Authored-By"):
            self.assertNotIn(secret, txt)

    def test_extrait_sans_chaines(self):
        self.trois_sessions()
        code, txt = self.lance(self.projet, "--extrait")
        self.assertEqual(code, 0)
        self.assertIn("| marge_client", txt)
        self.assertNotIn("SECRET_LITERAL", txt)
        self.assertNotIn("/chemin/", txt)

    def test_extrait_refuse_avec_tous(self):
        code, txt = self.lance("--tous", "--extrait")
        self.assertEqual(code, 1)

    def test_json(self):
        self.trois_sessions()
        code, txt = self.lance(self.projet, "--json")
        self.assertEqual(code, 0)
        d = json.loads(txt)
        self.assertEqual(d["totaux"]["scripts"], 3)
        self.assertTrue(all("extrait" not in c for c in d["candidats"]))

    def test_seuil_de_sessions_reglable(self):
        self.trois_sessions()
        _c, txt = self.lance(self.projet, "--sessions", "4")
        self.assertIn("Aucun geste revenu dans 4 sessions, ni 10 fois", txt)

    def test_option_inconnue(self):
        code, _t = self.lance("--rien")
        self.assertEqual(code, 1)

    def test_n_ecrit_rien(self):
        self.trois_sessions()
        avant = sorted(os.walk(self.racine))
        self.lance(self.projet)
        self.lance("--tous", "--json")
        self.assertEqual(sorted(os.walk(self.racine)), avant)


if __name__ == "__main__":
    unittest.main()
