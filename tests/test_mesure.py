# -*- coding: utf-8 -*-
"""`harnais mesure` (21/12/2026) : les chiffres du parc en une commande."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

ICI = os.path.dirname(os.path.abspath(__file__))
PY = os.path.join(ICI, "..", "py")
sys.path.insert(0, PY)

import battement
import mesure


def ecris(base, rel, texte):
    p = os.path.join(base, rel)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8") as h:
        h.write(texte)
    return p


class Atelier(unittest.TestCase):

    def setUp(self):
        self.d = os.path.realpath(tempfile.mkdtemp(prefix="essai-mesure-"))
        self.racine = os.path.join(self.d, "atelier")
        self.agent = os.path.join(self.racine, "Alpha")
        subprocess.run(["git", "init", "-q", "-b", "main", self.agent], check=True)
        ecris(self.agent, ".claude/settings.json", '{"enabledPlugins":{"harnais@atelier":true}}')
        ecris(self.agent, "brain/fact/base.md", "---\ncap: x\n---\n\n## Nature\nx\n")
        ecris(self.agent, "brain/fact/stack.md", "")
        ecris(self.agent, "brain/mind/state.md", "---\nmaj: 2026-12-21\nsante: vert\njalon: x\n---\n")
        ecris(self.agent, "brain/mind/todo.md",
              "# todo\n\n## Parcours — Essai\n- [~] 1. Écrire — sortie : écrit\n- [ ] 2. Relire — sortie : relu\n")
        ecris(self.agent, "docs/decisions.md", "# Décisions\n\n- une\n- deux\n")
        os.makedirs(os.path.join(self.agent, ".claude", "skills", "parcours"))
        # Un dossier sans paquet ni mémoire : pas un agent.
        os.makedirs(os.path.join(self.racine, "rangement"))
        self.env = mock.patch.dict(os.environ, {
            "CLAUDE_PLUGIN_DATA": os.path.join(self.d, "data"),
            "HOME": os.path.join(self.d, "maison"), "USERPROFILE": os.path.join(self.d, "maison")})
        self.env.start()
        battement.GARDE[0] = None

    def tearDown(self):
        self.env.stop()
        battement.GARDE[0] = None
        shutil.rmtree(self.d, ignore_errors=True)

    def un(self):
        m = mesure.releve(self.racine)
        noms = [a["agent"] for a in m["agents"]]
        self.assertEqual(noms, ["Alpha"], "un dossier sans paquet ni mémoire n'est pas un agent")
        return m, m["agents"][0]

    def test_sans_battement_l_agent_est_dit_jamais(self):
        _, a = self.un()
        self.assertEqual(a["battement"], "jamais")
        self.assertEqual(a["crochets"], {})

    def test_la_memoire_le_savoir_faire_et_le_parcours(self):
        m, a = self.un()
        self.assertEqual(a["memoire"]["faits"], 2)
        self.assertEqual(a["memoire"]["faits_vides"], 1)
        self.assertEqual(a["memoire"]["faits_proposes"], 0)
        import faits
        self.assertEqual(faits.propose(self.agent, "rules.md", "lu", "dit", "Un fait proposé ici.")[0], 0)
        self.assertEqual(self.un()[1]["memoire"]["faits_proposes"], 1)
        # Lot 3.4 : les ouvertures de fiches par cet agent, et les fiches froides.
        self.assertEqual(a["memoire"]["faits_lectures"], 0)
        self.assertEqual(a["memoire"]["faits_froides"], 0)
        import memoire
        fact = memoire.resous(self.agent).fact
        lue = sorted(n for n in os.listdir(fact) if n.endswith(".md"))[0]
        faits.note_la_lecture(os.path.join(fact, lue), self.agent)
        self.assertEqual(self.un()[1]["memoire"]["faits_lectures"], 1)
        self.assertEqual(a["memoire"]["decisions"], 4)
        self.assertEqual(a["memoire"]["state"], 5)
        # Lot 3.5 : le plafond de l'état, en observation — dit, pas exigé.
        self.assertEqual(a["memoire"]["etat_plafond"], 40)
        # Lot 3.6 : les décisions de plus de 90 jours, encore parmi les actives.
        self.assertEqual(a["memoire"]["decisions_a_archiver"], 0)
        ecris(self.agent, "docs/decisions.md", "# Décisions\n\n## 2020-01-02 — Ancienne\n\nx\n")
        self.assertEqual(self.un()[1]["memoire"]["decisions_a_archiver"], 1)
        import contextlib as _cl
        import io as _io
        sortie = _io.StringIO()
        with _cl.redirect_stdout(sortie):
            mesure.terminal(mesure.releve(self.racine))
        self.assertIn("décisions 5 l. (1 à archiver)", sortie.getvalue())
        import contextlib
        import io
        for lignes, dit in ((5, False), (41, True)):
            ecris(self.agent, "brain/mind/state.md",
                  "---\nmaj: 2026-12-21\nsante: vert\njalon: x\n---\n" + "x\n" * (lignes - 5))
            sortie = io.StringIO()
            with contextlib.redirect_stdout(sortie):
                mesure.terminal(mesure.releve(self.racine))
            self.assertEqual("état %d l. (plafond 40 dépassé)" % lignes in sortie.getvalue(), dit,
                             sortie.getvalue())
            self.assertIn("état %d l." % lignes, sortie.getvalue())
        self.assertEqual(a["savoir_faire"], 1)
        self.assertIn("Essai", a["parcours"])
        self.assertIn("1/2", a["parcours"])
        self.assertEqual(a["versions"]["declare"], "paquet")
        self.assertRegex(m["quand"], r"^\d{4}-\d{2}-\d{2}T")

    def test_le_carnet_d_un_agent_d_equipe(self):
        """Lot 4.2 : les annonces adressées, servies, acquittées — hors équipe, rien."""
        self.assertIsNone(self.un()[1]["carnet"], "un agent seul n'a pas de carnet")
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import banc_equipe
        import carnet
        x = os.path.join(self.racine, "Equipe")
        os.makedirs(x)
        banc_equipe.construis(x, code=False)
        po = os.path.join(x, "agents", "PO")
        esp = carnet.espace(po, True)
        self.assertIsNotNone(esp, "TÉMOIN : l'équipe a un carnet")
        self.assertEqual(mesure._carnet(po), {"adressees": 0, "servies": 0, "acquittees": 0})
        i = carnet.ecrire(esp, "OPS", "le socle a bougé", "réussi", pour=[("PO", "à relire")])
        carnet.sert(esp, "PO", "s1", [i])
        self.assertEqual(mesure._carnet(po), {"adressees": 1, "servies": 1, "acquittees": 0})
        self.assertEqual(mesure._carnet(os.path.join(x, "agents", "OPS"))["adressees"], 0,
                         "l'auteur n'est pas le destinataire")
        m = mesure.releve(self.racine)
        par = {g["agent"]: g["carnet"] for g in m["agents"]}
        self.assertEqual(par.get("PO"), {"adressees": 1, "servies": 1, "acquittees": 0}, par)

    def test_les_clotures_d_etapes(self):
        """Lot 1.7 et 1.10 : la part des étapes closes avec preuve machine."""
        import parcours
        _, a = self.un()
        self.assertEqual(a["clotures"]["tout"], {}, "rien de noté : vide, pas une erreur")
        self.assertIsNone(a["clotures"]["part_preuve"], "aucune clôture : pas de part, pas zéro")
        t, vieux = time.time(), time.time() - 10 * 86400
        v = parcours._lis_preuves(self.agent)
        v["clotures"] = [{"quand": vieux, "sorte": "preuve"}, {"quand": t, "sorte": "preuve"},
                         {"quand": t, "sorte": "sans-preuve"}, {"quand": t, "sorte": "jugement"},
                         {"quand": t, "sorte": "preuve-perimee"}, "illisible", {"quand": t}]
        parcours._ecris_preuves(self.agent, v)
        _, a = self.un()
        c = a["clotures"]
        self.assertEqual(c["tout"], {"preuve": 2, "sans-preuve": 1, "jugement": 1, "preuve-perimee": 1})
        self.assertEqual(c["7j"], {"preuve": 1, "sans-preuve": 1, "jugement": 1, "preuve-perimee": 1})
        self.assertEqual(c["part_preuve"], 0.4)
        self.assertIsNone(c["reflexe_etapes"], "aucune étape ne nommait de savoir-faire")
        v = parcours._lis_preuves(self.agent)
        v["clotures"] += [{"quand": t, "sorte": "jugement", "savoir_faire": {"sorte": "ouvert"}},
                          {"quand": t, "sorte": "jugement", "savoir_faire": {"sorte": "ouvert"}},
                          {"quand": t, "sorte": "jugement", "savoir_faire": {"sorte": "non-ouvert"}},
                          {"quand": t, "sorte": "jugement", "savoir_faire": {"sorte": "raison"}},
                          {"quand": t, "sorte": "jugement", "savoir_faire": "illisible"},
                          {"quand": t, "sorte": "jugement", "savoir_faire": {}}]
        parcours._ecris_preuves(self.agent, v)
        _, a = self.un()
        self.assertEqual(a["clotures"]["savoir_faire"], {"ouvert": 2, "non-ouvert": 1, "raison": 1})
        self.assertEqual(a["clotures"]["reflexe_etapes"], 0.67, "la raison écrite n'entre pas au taux")
        self.assertEqual(a["clotures"]["demande"], {}, "aucune contre-expertise : vide")
        # Lot 5 : les lignes du briefing redites plus de trois fois, les trois pires.
        self.assertEqual(a["redites"], {"plus_de_3": 0, "pires": []}, "rien de noté : zéro")
        import json as _json
        ecris(self.agent, ".claude/.briefing.json", _json.dumps({"redites": {
            "a": {"n": 3, "ligne": "trois"}, "b": {"n": 4, "ligne": "quatre"},
            "c": {"n": 9, "ligne": "neuf"}, "d": {"n": 5, "ligne": "cinq"},
            "e": {"n": 7, "ligne": "sept"}, "f": "illisible"}}))
        r = self.un()[1]["redites"]
        self.assertEqual(r["plus_de_3"], 4)
        self.assertEqual([x["n"] for x in r["pires"]], [9, 7, 5], "les trois pires, la pire d'abord")
        self.assertIsNone(a["clotures"]["part_citee"])
        # Lot 4.4 : la demande d'origine citée, ou pas, dans les contre-expertises.
        v = parcours._lis_preuves(self.agent)
        v["clotures"] += [{"quand": t, "sorte": "jugement", "demande": {"sorte": "citee"}},
                          {"quand": t, "sorte": "jugement", "demande": {"sorte": "citee"}},
                          {"quand": t, "sorte": "jugement", "demande": {"sorte": "introuvable"}},
                          {"quand": t, "sorte": "jugement", "demande": {"sorte": "sans-citation"}},
                          {"quand": t, "sorte": "jugement", "demande": {"sorte": "registre-vide"}},
                          {"quand": t, "sorte": "jugement", "demande": "illisible"}]
        parcours._ecris_preuves(self.agent, v)
        _, a = self.un()
        self.assertEqual(a["clotures"]["demande"], {"citee": 2, "introuvable": 1, "sans-citation": 1,
                                                    "registre-vide": 1})
        self.assertEqual(a["clotures"]["part_citee"], 0.5,
                         "registre vide : rien à quoi comparer, hors du taux")

    def test_battements_renvois_et_erreurs_de_l_agent(self):
        t = time.time()
        battement.note("usage", t - 10, t - 9.9, 0, projet=self.agent)
        battement.GARDE[0] = "B1-code-sans-todo"
        battement.note("attente", t - 5, t - 4, 2, projet=self.agent)
        battement.note("attente", t - 3, t - 2, 2, projet=self.agent)
        battement.GARDE[0] = None
        battement.note("coffre", t - 1, t, 1, erreur="ValueError: x (coffre.py:3)", projet=self.agent)
        battement.note("attente", t - 40, t, 0, projet=self.agent)   # lente
        # TÉMOIN : le battement d'un AUTRE agent ne compte pas ici.
        autre = os.path.join(self.d, "ailleurs", "Alpha")
        os.makedirs(autre)
        battement.GARDE[0] = "B5-carnet"
        battement.note("attente", t, t + 1, 2, projet=autre)
        battement.GARDE[0] = None
        _, a = self.un()
        self.assertEqual(a["battement"], "vivant")
        self.assertEqual(sorted(a["crochets"]), ["attente", "coffre", "usage"])
        self.assertEqual(a["renvois_7j"], {"B1-code-sans-todo": 2})
        self.assertEqual(a["crochets"]["attente"]["lents_7j"], 1)
        self.assertEqual([e["crochet"] for e in a["erreurs_7j"]], ["coffre"])

    def test_l_essai_sur_leurre_de_la_version_servie(self):
        import leurre
        _, a = self.un()
        self.assertIsNone(a["leurre"], "version servie inconnue : aucun essai à montrer")
        racine = os.path.realpath(os.path.join(PY, ".."))
        # La trace d'entrée que le briefing écrit, d'où la vue lit la version servie.
        ecris(self.agent, ".claude/.briefing.json",
              json.dumps({"derniere": time.time(), "version": leurre.version_de(racine)}))
        leurre.note(racine, {"coffre": {"verdict": "ÉCHEC", "detail": "x"},
                             "questions": {"verdict": "OK", "detail": ""},
                             "taches": {"verdict": "PAS MESURÉ", "detail": "y"}})
        _, a = self.un()
        self.assertEqual(a["versions"]["servie"], leurre.version_de(racine))
        self.assertEqual(a["leurre"]["echecs"], ["coffre"])
        self.assertEqual(a["leurre"]["ok"], ["questions"])
        self.assertEqual(a["leurre"]["pas_mesure"], ["taches"])

    def test_un_battement_vieux_dit_muet(self):
        t = time.time() - 72 * 3600
        battement.note("attente", t, t + 1, 2, projet=self.agent)
        _, a = self.un()
        self.assertEqual(a["battement"], "muet")

    def test_la_commande_rend_du_json_et_dit_ce_qu_elle_ne_mesure_pas(self):
        r = subprocess.run([sys.executable, os.path.join(PY, "main.py"), "mesure",
                            "--racine", self.racine, "--json"],
                           capture_output=True, text=True, env=dict(os.environ, PYTHONUTF8="1"))
        self.assertEqual(r.returncode, 0, r.stderr)
        m = json.loads(r.stdout)
        self.assertEqual([a["agent"] for a in m["agents"]], ["Alpha"])
        self.assertTrue(m["pas_mesure"])
        r = subprocess.run([sys.executable, os.path.join(PY, "main.py"), "mesure",
                            "--racine", self.racine],
                           capture_output=True, text=True, env=dict(os.environ, PYTHONUTF8="1"))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("JAMAIS", r.stdout)
        self.assertIn("PAS MESURÉ", r.stdout)

    def test_une_racine_absente_est_une_erreur_dite(self):
        r = subprocess.run([sys.executable, os.path.join(PY, "main.py"), "mesure",
                            "--racine", os.path.join(self.d, "nulle-part")],
                           capture_output=True, text=True, env=dict(os.environ, PYTHONUTF8="1"))
        self.assertEqual(r.returncode, 2)
        self.assertIn("introuvable", r.stderr)


if __name__ == "__main__":
    unittest.main()
