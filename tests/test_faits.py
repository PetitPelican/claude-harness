# -*- coding: utf-8 -*-
"""`harnais faits vides` (lot 3.1, 21/12/2026) : une fiche naît avec son premier
fait ; celles que l'adoption posait en gabarit sortent, et seulement elles."""
import contextlib
import io
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ICI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(ICI, "..", "py"))

import adopte  # noqa: E402
import faits  # noqa: E402


def ecris(base, rel, texte):
    p = os.path.join(base, rel)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8", newline="") as h:
        h.write(texte)
    return p


class Base(unittest.TestCase):
    def setUp(self):
        self.d = os.path.realpath(tempfile.mkdtemp(prefix="essai-faits-"))
        self.racine = os.path.join(self.d, "atelier")
        self.env = mock.patch.dict(os.environ, {
            "CLAUDE_PLUGIN_DATA": os.path.join(self.d, "data"),
            "HOME": os.path.join(self.d, "maison"), "USERPROFILE": os.path.join(self.d, "maison")})
        self.env.start()

    def tearDown(self):
        self.env.stop()
        shutil.rmtree(self.d, ignore_errors=True)

    def agent(self, nom):
        a = os.path.join(self.racine, nom)
        subprocess.run(["git", "init", "-q", "-b", "main", a], check=True)
        ecris(a, ".claude/settings.json", '{"enabledPlugins":{"harnais@atelier":true}}')
        ecris(a, "brain/fact/base.md", "---\ncap: x\n---\n\n## Nature\nx\n")
        ecris(a, "brain/mind/state.md", "---\nmaj: 2026-12-21\nsante: vert\njalon: x\n---\n")
        ecris(a, "brain/mind/todo.md", "# todo\n")
        return a

    def lance(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = faits.main(list(args))
        return code, out.getvalue(), err.getvalue()


class JamaisRemplie(Base):
    def test_le_gabarit_d_adoption_tel_quel_est_vide_quel_que_soit_le_projet(self):
        """Le nom du projet entre dans le gabarit : un autre nom ne doit pas le
        faire passer pour un fait."""
        for gab in (adopte.stack_md, adopte.architecture_md, adopte.rules_md, adopte.workflow_md):
            p = ecris(self.d, "g.md", gab("UnAutreProjet"))
            self.assertTrue(faits.jamais_remplie(p), gab.__name__)
            p = ecris(self.d, "g.md", gab("UnAutreProjet").replace("\n", "\r\n"))
            self.assertTrue(faits.jamais_remplie(p), "%s en CRLF" % gab.__name__)

    def test_vide_ou_blanc(self):
        self.assertTrue(faits.jamais_remplie(ecris(self.d, "v.md", "")))
        self.assertTrue(faits.jamais_remplie(ecris(self.d, "v.md", "  \n\n\t\n")))

    def test_un_seul_fait_ecrit_la_garde(self):
        """Une fiche à moitié remplie — le gabarit, et un fait — n'est jamais retirée."""
        p = ecris(self.d, "m.md", adopte.workflow_md("P") + "\n- Toujours relire avant de pousser.\n")
        self.assertFalse(faits.jamais_remplie(p))
        self.assertFalse(faits.jamais_remplie(ecris(self.d, "r.md", "# Stack\n\nGit.\n")))
        p = ecris(self.d, "s.md", adopte.stack_md("P").replace("## Les outils", "## Les outils : Node 22"))
        self.assertFalse(faits.jamais_remplie(p), "un fait écrit à la suite d'un titre de gabarit")

    def test_une_fiche_a_en_tete_reste(self):
        """L'en-tête de `rules.md` porte les réglages de la Production."""
        p = ecris(self.d, "e.md", "---\nproduction: main\n---\n" + adopte.rules_md("P"))
        self.assertFalse(faits.jamais_remplie(p))

    def test_illisible_ou_absente_n_est_pas_vide(self):
        """On ne retire pas ce qu'on n'a pas pu lire."""
        self.assertFalse(faits.jamais_remplie(os.path.join(self.d, "absente.md")))
        p = os.path.join(self.d, "bin.md")
        with open(p, "wb") as h:
            h.write(b"\xff\xfe\x00garbage")
        self.assertFalse(faits.jamais_remplie(p))


class Vides(Base):
    def test_la_base_n_est_jamais_listee_meme_vide(self):
        a = self.agent("Alpha")
        f = os.path.join(a, "brain/fact")
        ecris(f, "base.md", "")
        ecris(f, "stack.md", adopte.stack_md("Alpha"))
        ecris(f, "roles.md", "# Rôles\n\n- A : tout\n")
        ecris(f, "notes.txt", "")
        self.assertEqual(faits.vides(f), ["stack.md"])

    def test_dossier_absent(self):
        self.assertEqual(faits.vides(os.path.join(self.d, "rien")), [])

    def test_une_equipe_partage_un_seul_dossier_de_faits_lu_une_fois(self):
        """En équipe, tous les agents lisent le même `fact/` : relevé une fois,
        sinon `--go` verrait plusieurs projets et le total compterait double."""
        x = os.path.join(self.racine, "Equipe")
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(adopte.main([x, "--go", "--equipe", "A,B"]), 0)
        ecris(x, "fact/stack.md", adopte.stack_md("Equipe"))
        rel = [r for r in faits.releve(self.racine) if r[0] == "Equipe"]
        self.assertEqual(len(rel), 1, rel)
        self.assertEqual(rel[0][2], ["stack.md"])


class Commande(Base):
    def setUp(self):
        super().setUp()
        self.a = self.agent("Alpha")
        self.b = self.agent("Beta")
        for x, n in ((self.a, "Alpha"), (self.b, "Beta")):
            ecris(x, "brain/fact/stack.md", adopte.stack_md(n))
            ecris(x, "brain/fact/workflow.md", adopte.workflow_md(n) + "\n- un geste.\n")
            ecris(x, "brain/fact/rules.md", "")

    def existe(self, x, f):
        return os.path.isfile(os.path.join(x, "brain/fact", f))

    def test_a_blanc_rien_ne_sort(self):
        code, out, _ = self.lance("vides", "--racine", self.racine)
        self.assertEqual(code, 0)
        self.assertIn("4 fiche(s) vide(s)", out)
        self.assertIn("rules.md, stack.md", out)
        for x in (self.a, self.b):
            self.assertTrue(self.existe(x, "stack.md") and self.existe(x, "rules.md"), "le blanc a retiré")

    def test_go_exige_des_agents_arretes(self):
        code, _, err = self.lance("vides", "--racine", self.racine, "--projet", "Alpha", "--go")
        self.assertEqual(code, 2)
        self.assertIn("--agents-arretes", err)
        self.assertTrue(self.existe(self.a, "stack.md"))

    def test_go_un_projet_a_la_fois(self):
        code, _, err = self.lance("vides", "--racine", self.racine, "--go", "--agents-arretes")
        self.assertEqual(code, 2)
        self.assertIn("un projet à la fois", err)
        self.assertTrue(self.existe(self.a, "stack.md") and self.existe(self.b, "stack.md"))

    def test_go_retire_les_seules_fiches_vides_du_seul_projet_vise(self):
        code, out, _ = self.lance("vides", "--racine", self.racine, "--projet", "Alpha",
                                  "--go", "--agents-arretes")
        self.assertEqual(code, 0, out)
        self.assertFalse(self.existe(self.a, "stack.md"))
        self.assertFalse(self.existe(self.a, "rules.md"))
        self.assertTrue(self.existe(self.a, "workflow.md"), "une fiche à moitié remplie est sortie")
        self.assertTrue(self.existe(self.a, "base.md"))
        self.assertTrue(self.existe(self.b, "stack.md"), "un autre projet a été touché")
        self.assertIn("retirée : stack.md", out)

    def test_sans_sous_commande_l_aide(self):
        code, out, _ = self.lance()
        self.assertEqual(code, 0)
        self.assertIn("harnais faits vides", out)
        self.assertEqual(self.lance("autre")[0], 2)

    def test_racine_introuvable(self):
        code, _, err = self.lance("vides", "--racine", os.path.join(self.d, "nulle-part"))
        self.assertEqual(code, 2)
        self.assertIn("introuvable", err)


def transcription(chemin, *tours):
    """Écrit une transcription Claude Code : chaque tour est (type, contenu), daté de maintenant."""
    import datetime
    import json
    quand = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")
    os.makedirs(os.path.dirname(chemin), exist_ok=True)
    with open(chemin, "w", encoding="utf-8") as h:
        for t, c in tours:
            h.write(json.dumps({"type": t, "timestamp": quand, "message": {"content": c}}) + "\n")
    return chemin


REPONSE = "Le premier on le garde, le deuxième tu le rejettes"


class BaseCandidats(Base):
    def setUp(self):
        super().setUp()
        self.a = self.agent("Alpha")
        self.fact = os.path.join(self.a, "brain/fact")
        self.tr = os.path.join(self.d, "maison/.claude/projects/x/s.jsonl")
        transcription(self.tr, ("user", "Fais le point. " + REPONSE + "."))

    def propose(self, fait, fiche="stack.md", niveau="mesuré", source="`node -v` joué le 21/12"):
        return faits.propose(self.a, fiche, source, niveau, fait, jour="2026-12-21")


class Candidats(BaseCandidats):
    """Lot 3.2 : un fait proposé par l'agent, tranché par l'humain, écrit par le paquet."""

    def test_un_numero_n_est_jamais_reutilise(self):
        self.propose("Node 22 est la version servie sur le poste.")
        faits.tranche(self.a, REPONSE, ["1=rejeter"], self.tr)
        self.propose("Le dépôt se pousse sur la branche main.")
        self.assertEqual([c["n"] for c in faits.en_attente(self.fact)], [2])

    def test_proposer_n_ecrit_pas_la_fiche(self):
        code, msg = self.propose("Node 22 est la version servie sur le poste.")
        self.assertEqual(code, 0, msg)
        self.assertFalse(os.path.exists(os.path.join(self.fact, "stack.md")), "proposer a écrit")
        cs = faits.en_attente(self.fact, self.a)
        self.assertEqual([(c["n"], c["fiche"], c["niveau"]) for c in cs], [(1, "stack.md", "mesuré")])
        self.assertEqual(self.propose("Node 22 est la version   servie sur le poste.")[0], 0)
        self.assertEqual(len(faits.en_attente(self.fact)), 1, "un doublon a été déposé")

    def test_une_proposition_mal_formee_est_refusee(self):
        for args in (dict(fiche="../x.md"), dict(fiche="base.md"), dict(fiche="stack.txt"),
                     dict(niveau="certain"), dict(source="  ")):
            code, _ = self.propose("Un fait assez long pour passer.", **args)
            self.assertEqual(code, 2, args)
        self.assertEqual(self.propose("court")[0], 2)
        self.assertEqual(faits.en_attente(self.fact), [])

    def test_garder_ecrit_le_fait_date_source_et_lisible_par_la_peremption(self):
        import briefing
        self.propose("Node 22 est la version servie sur le poste.")
        code, msg = faits.tranche(self.a, REPONSE, ["1=garder"], self.tr, jour="2026-12-21")
        self.assertEqual(code, 0, msg)
        t = open(os.path.join(self.fact, "stack.md"), encoding="utf-8").read()
        self.assertTrue(t.startswith("# Stack\n"), "la fiche naît avec son premier fait")
        self.assertIn("> **mesuré** · 21/12/2026 — source : `node -v` joué le 21/12 ; validé par l'humain.", t)
        self.assertIn("\nNode 22 est la version servie sur le poste.\n", t)
        self.assertEqual([e[:2] for e in briefing.etablissements(t)],
                         [("Node 22 est la version servie sur le poste", "mesuré")])
        self.assertEqual(faits.en_attente(self.fact), [])
        j = faits.lis_magasin(self.fact)["journal"]
        self.assertEqual([(x["n"], x["geste"], x["citation"]) for x in j], [(1, "garder", REPONSE)],
                         "la décision et les mots de l'humain sont gardés")
        self.assertFalse(faits.jamais_remplie(os.path.join(self.fact, "stack.md")))

    def test_une_fiche_existante_garde_son_contenu(self):
        ecris(self.fact, "stack.md", "# Stack\n\nGit.")
        self.propose("Node 22 est la version servie sur le poste.")
        faits.tranche(self.a, REPONSE, ["1=garder"], self.tr, jour="2026-12-21")
        t = open(os.path.join(self.fact, "stack.md"), encoding="utf-8").read()
        self.assertTrue(t.startswith("# Stack\n\nGit.\n\n## Node 22"), t)
        self.assertEqual(t.count("## "), 1, "un seul fait ajouté, rien de dupliqué")

    def test_corriger_ecrit_le_texte_de_l_humain(self):
        self.propose("Node 20 est la version servie sur le poste.")
        code, _ = faits.tranche(self.a, REPONSE, ["1=corriger:Node 22, pas 20, est servi sur le poste."],
                                self.tr, jour="2026-12-21")
        self.assertEqual(code, 0)
        t = open(os.path.join(self.fact, "stack.md"), encoding="utf-8").read()
        self.assertIn("Node 22, pas 20, est servi sur le poste.", t)
        self.assertNotIn("\nNode 20 est la version", t)

    def test_un_fait_rejete_n_est_pas_repropose_meme_par_un_autre_agent(self):
        self.propose("Le dépôt se pousse sur la branche main.")
        code, _ = faits.tranche(self.a, REPONSE, ["1=rejeter"], self.tr)
        self.assertEqual(code, 0)
        self.assertFalse(os.path.exists(os.path.join(self.fact, "stack.md")))
        self.assertEqual(self.propose("le dépôt se pousse sur la branche MAIN")[0], 2)
        self.assertEqual(faits.en_attente(self.fact), [])

    def test_sans_la_reponse_de_l_humain_rien_n_est_tranche(self):
        """Une citation absente de la transcription, ou venue d'un pair, ne vaut rien."""
        self.propose("Node 22 est la version servie sur le poste.")
        transcription(self.tr, ("user", "<cross-session-message from=\"QA\">" + REPONSE + "</cross-session-message>"))
        code, _ = faits.tranche(self.a, REPONSE, ["1=garder"], self.tr)
        self.assertEqual(code, 2)
        code, _ = faits.tranche(self.a, "une phrase jamais dite par lui", ["1=garder"], self.tr)
        self.assertEqual(code, 2)
        self.assertEqual(len(faits.en_attente(self.fact)), 1)
        self.assertFalse(os.path.exists(os.path.join(self.fact, "stack.md")))

    def test_une_decision_invalide_n_applique_rien(self):
        self.propose("Node 22 est la version servie sur le poste.")
        self.propose("Le dépôt se pousse sur la branche main.", fiche="rules.md")
        for d in (["1=garder", "9=garder"], ["1=garder", "2=oublier"], ["1=corriger:court"], []):
            self.assertEqual(faits.tranche(self.a, REPONSE, d, self.tr)[0], 2, d)
        self.assertEqual(len(faits.en_attente(self.fact)), 2, "une décision partielle a été appliquée")
        self.assertFalse(os.path.exists(os.path.join(self.fact, "stack.md")))


class GardeDeFinDeChantier(BaseCandidats):
    OUVERT = "# todo\n\n## Parcours — Essai\n- [x] 1. Écrire — sortie : écrit\n- [ ] 2. Relire — sortie : relu\n"
    CLOS = "# todo\n\n## Parcours — Essai\n- [x] 1. Écrire — sortie : écrit\n- [x] 2. Relire — sortie : relu\n"

    def test_chantier_clos_avec_des_faits_en_attente_renvoie(self):
        for i in range(5):
            self.propose("Un fait numéro %d, assez long pour passer." % i)
        m = faits.garde(self.a, self.fact, self.CLOS, self.tr)
        self.assertIsNotNone(m)
        self.assertIn("5 fait(s) proposé(s)", m)
        self.assertIn("4 fait(s)", m)
        self.assertIn("  4. [stack.md]", m)
        self.assertNotIn("  5. [stack.md]", m, "plus de quatre faits dans une question")
        self.assertIn("1 autre(s) au tour suivant", m)

    def test_chantier_ouvert_ou_rien_en_attente_ne_renvoie_pas(self):
        self.assertIsNone(faits.garde(self.a, self.fact, self.CLOS, self.tr))
        self.propose("Node 22 est la version servie sur le poste.")
        self.assertIsNone(faits.garde(self.a, self.fact, self.OUVERT, self.tr))
        self.assertIsNotNone(faits.garde(self.a, self.fact, "# todo\n\n- [ ] une tâche libre\n", self.tr),
                             "sans parcours ouvert, le chantier est clos")

    def test_un_tour_ouvert_par_un_pair_ne_pose_pas_la_question(self):
        self.propose("Node 22 est la version servie sur le poste.")
        transcription(self.tr, ("user", "<cross-session-message from=\"QA\">fini</cross-session-message>"))
        self.assertIsNone(faits.garde(self.a, self.fact, self.CLOS, self.tr))
        transcription(self.tr, ("user", "<task-notification>fini</task-notification>"))
        self.assertIsNone(faits.garde(self.a, self.fact, self.CLOS, self.tr))
        self.assertIsNone(faits.garde(self.a, self.fact, self.CLOS, None))
        transcription(self.tr, ("user", [{"type": "text", "text": "on fait le point"}]),
                      ("assistant", [{"type": "tool_use", "id": "t1", "name": "Bash", "input": {}}]),
                      ("user", [{"type": "tool_result", "tool_use_id": "t1", "content": "ok"}]))
        self.assertIsNotNone(faits.garde(self.a, self.fact, self.CLOS, self.tr),
                             "un résultat d'outil n'ouvre pas un tour")
        transcription(self.tr, ("user", "<cross-session-message from=\"QA\">fini</cross-session-message>"),
                      ("user", "Stop hook feedback:\nattente : une garde renvoie."))
        self.assertIsNone(faits.garde(self.a, self.fact, self.CLOS, self.tr),
                          "le renvoi d'une garde n'ouvre pas un tour : celui-ci reste au pair")
        transcription(self.tr, ("user", "on fait le point"),
                      ("user", "Stop hook feedback:\nattente : une garde renvoie."))
        self.assertIsNotNone(faits.garde(self.a, self.fact, self.CLOS, self.tr),
                             "TÉMOIN : après un renvoi, le tour reste à l'humain")

    def test_les_faits_d_un_autre_agent_ne_sont_pas_les_siens(self):
        """En équipe, les agents partagent le dossier des faits : chacun pose SES questions."""
        autre = os.path.join(self.d, "Beta")
        os.makedirs(autre)
        with mock.patch.object(faits, "fact_de", return_value=self.fact):
            self.assertEqual(faits.propose(autre, "stack.md", "lu", "dit",
                                           "Un fait proposé par un autre agent.")[0], 0)
        self.assertEqual(len(faits.en_attente(self.fact)), 1)
        self.assertEqual(faits.en_attente(self.fact, self.a), [])
        self.assertIsNone(faits.garde(self.a, self.fact, self.CLOS, self.tr))


class LigneDeCommande(BaseCandidats):
    """`harnais faits propose | candidats | tranche`, depuis le dossier de l'agent,
    la transcription retrouvée par son dossier comme le fait Claude Code."""

    def setUp(self):
        super().setUp()
        import socle
        tr = os.path.join(self.d, "transcriptions")
        transcription(os.path.join(tr, socle.cle_memoire(os.path.realpath(self.a)), "s.jsonl"),
                      ("user", REPONSE))
        self.env2 = mock.patch.dict(os.environ, {"CLAUDE_PROJECT_DIR": self.a,
                                                 "HARNAIS_TRANSCRIPTS": tr})
        self.env2.start()

    def tearDown(self):
        self.env2.stop()
        super().tearDown()

    def fin_de_tour(self, session="s1", tr=None):
        import json
        main = os.path.join(ICI, "..", "py", "main.py")
        r = subprocess.run([sys.executable, main, "attente"], cwd=self.a, capture_output=True,
                           input=json.dumps({"session_id": session, "hook_event_name": "Stop",
                                             "transcript_path": tr or self.tr}).encode(),
                           env=dict(os.environ, PYTHONUTF8="1"))
        return r.returncode, r.stderr.decode("utf-8", "replace")

    def test_B21_la_fin_de_tour_exige_la_question_une_fois(self):
        """B21-faits-candidats, joué par le vrai crochet de fin de tour."""
        # La marque est prise dans le message lui-même : une marque absente du
        # message rendrait les vérifications négatives toujours vraies.
        marque = "proposé(s) attendent l'humain"
        self.assertIn(marque, faits.MSG_CANDIDATS.replace("%(n)d fait(s) ", ""))
        self.assertNotIn(marque, self.fin_de_tour("s0")[1], "TÉMOIN : rien en attente")
        self.propose("Node 22 est la version servie sur le poste.")
        code, err = self.fin_de_tour()
        self.assertEqual(code, 2, err)
        self.assertIn("1 fait(s) proposé(s) attendent l'humain", err)
        self.assertIn("harnais faits tranche", err)
        code, err = self.fin_de_tour()
        self.assertNotIn(marque, err, "une fois par session et par lot")
        self.assertEqual(code, 0, err)
        self.propose("Le dépôt se pousse sur la branche main.", fiche="rules.md")
        self.assertIn("2 fait(s) proposé(s) attendent l'humain", self.fin_de_tour()[1],
                      "un lot nouveau : une fois de plus")
        pair = os.path.join(self.d, "pair.jsonl")
        transcription(pair, ("user", "<cross-session-message from=\"QA\">fini</cross-session-message>"))
        code, err = self.fin_de_tour("s9", pair)
        self.assertNotIn(marque, err, "un tour ouvert par un pair")
        self.assertEqual(code, 0, err)
        code, err = self.fin_de_tour("s9", self.tr)
        self.assertIn(marque, err, "TÉMOIN : la même session, dans un tour de l'humain, la pose")

    def test_le_briefing_dit_les_faits_en_attente(self):
        import briefing
        self.assertNotIn("proposé(s) en attente", briefing.compose(self.a, self.a, "s"), "TÉMOIN")
        self.propose("Node 22 est la version servie sur le poste.")
        self.assertIn("faits  : 1 proposé(s) en attente", briefing.compose(self.a, self.a, "s"))

    def test_proposer_lister_trancher(self):
        code, out, err = self.lance("propose", "--fiche", "stack.md", "--niveau", "mesuré",
                                    "--source", "node -v", "Node", "22", "est", "servi", "ici.")
        self.assertEqual(code, 0, err)
        code, out, _ = self.lance("candidats")
        self.assertIn("1. [stack.md · mesuré · ", out)
        self.assertIn("Node 22 est servi ici. — source : node -v", out)
        code, out, err = self.lance("tranche", REPONSE, "1=garder")
        self.assertEqual(code, 0, err)
        self.assertIn("# fact-ok", out)
        self.assertIn("Node 22 est servi ici.", open(os.path.join(self.fact, "stack.md"), encoding="utf-8").read())
        self.assertIn("Aucun fait proposé", self.lance("candidats")[1])

    def test_les_refus_sortent_en_erreur(self):
        code, _, err = self.lance("propose", "--fiche", "stack.md", "--source", "x", "Un fait sans niveau donné.")
        self.assertEqual(code, 2)
        self.assertIn("--niveau", err)
        self.assertEqual(self.lance("tranche")[0], 2)
        self.lance("propose", "--fiche", "stack.md", "--niveau", "dit", "--source", "x", "Un fait sans réponse.")
        code, _, err = self.lance("tranche", "une phrase que personne n'a dite", "1=garder")
        self.assertEqual(code, 2)
        self.assertIn("pas retrouvée", err)


def il_y_a(jours, forme="%d/%m/%Y"):
    import datetime
    return (datetime.datetime.now() - datetime.timedelta(days=jours)).strftime(forme)


class PeremptionALaLecture(Base):
    """Lot 3.3 : un fait ancien se dit quand l'agent l'ouvre, une fois par session —
    plus chaque matin au briefing, où l'alarme se répétait sans effet."""

    def setUp(self):
        super().setUp()
        self.a = self.agent("Alpha")
        self.fact = os.path.join(self.a, "brain", "fact")
        self.vieux = ecris(self.a, "brain/fact/stack.md", "# s\n\n## Les outils\ncargo\n")
        self.enregistre(self.a, "brain/fact/stack.md", 40)
        self.frais = ecris(self.a, "brain/fact/rules.md", "# r\n\n## x\ny\n")
        self.enregistre(self.a, "brain/fact/rules.md", 2)

    def enregistre(self, depot, rel, jours):
        quand = il_y_a(jours, "%Y-%m-%dT12:00:00")
        git = ["git", "-c", "user.name=t", "-c", "user.email=t@t", "-c", "commit.gpgsign=false"]
        subprocess.run(git + ["add", rel], cwd=depot, check=True)
        subprocess.run(git + ["commit", "-q", "-m", rel], cwd=depot, check=True,
                       env=dict(os.environ, GIT_AUTHOR_DATE=quand, GIT_COMMITTER_DATE=quand))

    def lit(self, chemin, session="s1", outil="Read"):
        """Le vrai crochet `usage`, tel que Claude Code l'appelle après une lecture."""
        import json
        main = os.path.join(ICI, "..", "py", "main.py")
        r = subprocess.run([sys.executable, main, "usage"], cwd=self.a, capture_output=True,
                           input=json.dumps({"session_id": session, "hook_event_name": "PostToolUse",
                                             "tool_name": outil,
                                             "tool_input": {"file_path": chemin}}).encode(),
                           env=dict(os.environ, PYTHONUTF8="1"))
        self.assertEqual(r.returncode, 0, r.stderr)
        sortie = r.stdout.decode("utf-8")
        if not sortie.strip():
            return None
        import json
        j = json.loads(sortie)
        self.assertEqual(j["hookSpecificOutput"]["hookEventName"], "PostToolUse")
        return j["hookSpecificOutput"]["additionalContext"]

    def test_un_fait_ancien_se_dit_a_sa_lecture_une_fois_par_session(self):
        c = self.lit(self.vieux)
        self.assertIsNotNone(c, "un fait de 40 j, ouvert")
        self.assertIn("stack.md (40 j sans révision)", c)
        self.assertIn("revérifie avant de t'appuyer dessus", c)
        self.assertIsNone(self.lit(self.vieux), "une fois par session")
        self.assertIn("stack.md (40 j sans révision)", self.lit(self.vieux, "s2") or "",
                      "une autre session : redit")
        self.assertIn("stack.md (40 j sans révision)", self.lit(self.vieux.replace("/", "\\"), "s3") or "",
                      "le chemin natif de Windows, à barres inverses")

    def test_un_fait_frais_ou_hors_des_faits_ne_dit_rien(self):
        self.assertIsNone(self.lit(self.frais), "2 j : rien à dire")
        doc = ecris(self.a, "docs/stack.md", "# s\n\nancien\n")
        self.enregistre(self.a, "docs/stack.md", 60)
        self.assertIsNone(self.lit(doc), "un document ancien hors des faits")
        for rel in ("factures/stack.md", "brain/fact/archive/stack.md"):
            p = ecris(self.a, rel, "# s\n\nancien\n")
            self.enregistre(self.a, rel, 60)
            self.assertIsNone(self.lit(p), "« fact » dans le chemin, mais pas une fiche : %s" % rel)
        self.assertIsNone(self.lit(self.vieux, outil="Grep"), "pas une lecture du fichier")
        self.assertIsNotNone(self.lit(self.vieux, "s9"), "TÉMOIN : le même fait, lu, se dit")

    def test_une_section_etablie_dit_son_niveau_et_son_age(self):
        p = ecris(self.a, "brain/fact/architecture.md",
                  "# a\n\n## Les ports\n> **supposé** · %s — déduit\n8080\n\n"
                  "## La base\n> **mesuré** · %s — lsof\n5432\n" % (il_y_a(20), il_y_a(20)))
        self.enregistre(self.a, "brain/fact/architecture.md", 0)
        c = self.lit(p) or ""
        self.assertIn("architecture.md › Les ports (supposition, 20 j)", c)
        self.assertNotIn("La base", c, "une mesure de 20 j tient encore")

    def test_en_equipe_le_dossier_fact_aussi(self):
        eq = os.path.join(self.racine, "Equipe")
        subprocess.run(["git", "init", "-q", "-b", "main", eq], check=True)
        p = ecris(eq, "fact/stack.md", "# s\n\n## x\ny\n")
        self.enregistre(eq, "fact/stack.md", 35)
        self.assertIn("stack.md (35 j sans révision)", self.lit(p) or "")

    def test_le_briefing_ne_dit_plus_presume_faux(self):
        import briefing
        self.assertEqual(faits.perimes(self.fact), ["stack.md (40 j sans révision)"],
                         "TÉMOIN : un fait périmé existe")
        with mock.patch.dict(os.environ, {"CLAUDE_PROJECT_DIR": self.a}):
            b = briefing.compose(self.a, self.a, "s")
        self.assertIn("brain/fact/stack.md", b, "TÉMOIN : le briefing liste la fiche")
        self.assertNotIn("présumé", b)
        self.assertNotIn("sans révision", b)


def jour_plus(n):
    import datetime
    return (datetime.date.today() + datetime.timedelta(days=n)).isoformat()


class LectureMesuree(Base):
    """Lot 3.4 : chaque ouverture d'une fiche est comptée ; une fiche jamais lue en
    60 jours de compte est proposée au retrait ou à la fusion, jamais retirée."""

    lit = PeremptionALaLecture.lit
    enregistre = PeremptionALaLecture.enregistre

    def setUp(self):
        super().setUp()
        self.a = self.agent("Alpha")
        self.fact = os.path.join(self.a, "brain", "fact")
        self.stack = ecris(self.a, "brain/fact/stack.md", "# s\n\n## Les outils\ncargo\n")
        self.rules = ecris(self.a, "brain/fact/rules.md", "# r\n\n## x\ny\n")

    def test_chaque_ouverture_est_comptee_par_fiche_et_par_agent(self):
        self.assertEqual(faits.lis_lectures(self.fact), {"depuis": None, "fiches": {}}, "TÉMOIN")
        self.lit(self.rules)
        self.lit(self.rules, "s2")
        self.lit(self.stack.replace("/", "\\"))
        v = faits.lis_lectures(self.fact)
        self.assertEqual(v["depuis"], jour_plus(0))
        self.assertEqual(v["fiches"]["rules.md"]["n"], 2)
        self.assertEqual(v["fiches"]["rules.md"]["agents"], {"Alpha": 2})
        self.assertEqual(v["fiches"]["rules.md"]["derniere"], jour_plus(0))
        self.assertEqual(v["fiches"]["stack.md"]["n"], 1, "le chemin natif de Windows compte aussi")
        self.assertEqual(faits.lectures_de(self.fact, self.a), 3)
        self.assertEqual(faits.lectures_de(self.fact, os.path.join(self.racine, "Beta")), 0)
        self.lit(self.rules, outil="Grep")
        doc = ecris(self.a, "docs/rules.md", "# r\n")
        self.lit(doc)
        self.lit(os.path.join(self.fact, "absente.md"))
        self.assertEqual(faits.lis_lectures(self.fact)["fiches"]["rules.md"]["n"], 2,
                         "une recherche n'est pas une ouverture")
        self.assertEqual(sorted(faits.lis_lectures(self.fact)["fiches"]), ["rules.md", "stack.md"],
                         "ni un document hors des faits, ni une fiche absente")

    def test_rien_n_est_froid_avant_60_jours_de_compte(self):
        self.assertEqual(faits.froides(self.fact), [], "aucun compte : rien n'est froid")
        faits.note_la_lecture(self.rules, self.a, jour=jour_plus(0))
        faits.note_la_lecture(self.rules, self.a, jour=jour_plus(30))
        self.assertEqual(faits.froides(self.fact, jour_plus(59)), [], "59 jours de compte : trop tôt")
        self.assertEqual(faits.froides(self.fact, jour_plus(60)), ["stack.md"],
                         "jamais ouverte en 60 jours ; la base n'en est jamais")
        self.assertEqual(faits.froides(self.fact, jour_plus(90)), ["rules.md", "stack.md"],
                         "ouverte il y a 60 jours : froide aussi")
        self.assertEqual(faits.froides(self.fact, jour_plus(89)), ["stack.md"], "59 jours : pas encore")

    def test_la_commande_propose_sans_retirer(self):
        code, out, _ = self.lance("froides", "--racine", self.racine)
        self.assertEqual(code, 0)
        self.assertIn("aucune lecture comptée encore", out)
        faits.note_la_lecture(self.rules, self.a, jour=jour_plus(-70))
        code, out, _ = self.lance("froides", "--racine", self.racine)
        self.assertEqual(code, 0)
        self.assertIn("rules.md, stack.md", out)
        self.assertIn("(compte depuis le %s)" % jour_plus(-70), out)
        self.assertIn("2 fiche(s) jamais lue(s) en 60 jours", out)
        self.assertIn("Le paquet ne retire rien", out)
        self.assertTrue(os.path.isfile(self.stack) and os.path.isfile(self.rules), "rien n'est retiré")
        faits.note_la_lecture(self.stack, self.a)
        self.assertIn("1 fiche(s) jamais lue(s)", self.lance("froides", "--racine", self.racine)[1])

    def test_le_total_couvre_tous_les_projets_et_un_dossier_partage_compte_une_fois(self):
        b = self.agent("Beta")
        ecris(b, "brain/fact/stack.md", "# s\n\n## x\ny\n")
        for x in (self.rules, os.path.join(b, "brain", "fact", "base.md")):
            faits.note_la_lecture(x, self.a, jour=jour_plus(-70))
        out = self.lance("froides", "--racine", self.racine)[1]
        self.assertIn("3 fiche(s) jamais lue(s)", out, "Alpha : rules et stack ; Beta : stack — %s" % out)
        # En équipe, deux agents partagent un dossier de faits : il ne compte qu'une fois.
        fact_b = os.path.join(b, "brain", "fact")
        with mock.patch.object(faits, "releve", return_value=[("Alpha", self.fact, []),
                                                              ("Alpha/PO", self.fact, []),
                                                              ("Beta", fact_b, [])]):
            out = self.lance("froides", "--racine", self.racine)[1]
        self.assertEqual(out.count(self.fact), 1, out)
        self.assertIn("3 fiche(s) jamais lue(s)", out)


if __name__ == "__main__":
    unittest.main()
