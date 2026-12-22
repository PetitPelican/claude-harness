# -*- coding: utf-8 -*-
"""Le garde des questions aux boutons (0.19.17) : une question sans motif de la
liste fermée ne part pas ; avec son motif, elle part ; un agent dont le métier est
de questionner (`HARNAIS_QUESTIONS=libres`) n'est pas filtré."""
import json
import os
import subprocess
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "py"))
import questions  # noqa: E402

LANCEUR = os.path.join(os.path.dirname(__file__), "..", "bin", "harnais")


def appel(*textes):
    return {"tool_name": "AskUserQuestion", "tool_input": {"questions": [
        {"header": "Q%d" % i, "question": t, "multiSelect": False,
         "options": [{"label": "Oui", "description": "x"}, {"label": "Non", "description": "y"}]}
        for i, t in enumerate(textes)]}}


class Garde(unittest.TestCase):
    def setUp(self):
        p = mock.patch.dict(os.environ, {"HARNAIS_QUESTIONS": ""})
        p.start()
        self.addCleanup(p.stop)

    def test_sans_motif_elle_ne_part_pas(self):
        m = questions.juge(appel("J'envoie le code en revue sur la branche de travail ?"))
        self.assertIsNotNone(m)
        self.assertIn("Motif →", m)
        self.assertIn("décide toi-même", m)

    def test_avec_son_motif_elle_part(self):
        for t in ("Je publie la version ? Motif → production.",
                  "Copie complète des classeurs, noms et ventes compris : as-tu l'accord du "
                  "propriétaire ? Motif → données",
                  "On supprime l'ancien dépôt ? motif: irréversible",
                  "Je l'ouvre au public ? Motif -> périmètre"):
            self.assertIsNone(questions.juge(appel(t)), t)

    def test_un_mot_hors_liste_ne_vaut_pas_motif(self):
        self.assertIsNotNone(questions.juge(appel("On garde le prénom ? Motif → confort")))

    def test_dans_un_lot_seules_les_questions_sans_motif_sont_nommees(self):
        m = questions.juge(appel("Je publie ? Motif → production", "Quel nom pour la branche ?"))
        self.assertIn("[Q1]", m)
        self.assertNotIn("[Q0]", m)

    def test_un_agent_qui_questionne_par_metier(self):
        with mock.patch.dict(os.environ, {"HARNAIS_QUESTIONS": "libres"}):
            self.assertIsNone(questions.juge(appel("Python : où en es-tu ?")))

    def test_autre_outil_ou_entree_bizarre(self):
        self.assertIsNone(questions.juge({"tool_name": "Bash", "tool_input": {"command": "ls"}}))
        self.assertIsNone(questions.juge({"tool_name": "AskUserQuestion", "tool_input": {}}))


AVEC_MOTIF = "Je pousse le correctif ? Motif → irréversible"


def humain(texte):
    return {"type": "user", "origin": {"kind": "human"}, "message": {"role": "user", "content": texte}}


def pense(texte):
    return {"type": "assistant", "message": {"role": "assistant", "content": [
        {"type": "thinking", "thinking": texte}]}}


def dit(texte):
    return {"type": "assistant", "message": {"role": "assistant", "content": [{"type": "text", "text": texte}]}}


def outil(id_, nom):
    return {"type": "assistant", "message": {"role": "assistant", "content": [
        {"type": "tool_use", "id": id_, "name": nom, "input": {}}]}}


def resultat(id_, texte):
    return {"type": "user", "message": {"role": "user", "content": [
        {"type": "tool_result", "tool_use_id": id_, "content": texte}]}}


class ReponseMuette(unittest.TestCase):
    """21/12/2026 : l'humain demande « c'est valable pour tous les agents ? », la
    réponse reste dans la réflexion de l'agent, et l'humain ne reçoit que la
    question suivante (mesuré dans la base de HUD : 3 questions sur 45)."""

    def setUp(self):
        p = mock.patch.dict(os.environ, {"HARNAIS_QUESTIONS": ""})
        p.start()
        self.addCleanup(p.stop)
        import tempfile
        self.dossier = tempfile.mkdtemp()
        self.addCleanup(lambda: __import__("shutil").rmtree(self.dossier, ignore_errors=True))

    def juge(self, *lignes, texte=AVEC_MOTIF):
        t = os.path.join(self.dossier, "t.jsonl")
        with open(t, "w", encoding="utf-8") as h:
            for l in lignes:
                h.write(json.dumps(l, ensure_ascii=False) + "\n")
        d = appel(texte)
        d["transcript_path"] = t
        return questions.juge(d)

    def test_une_question_de_l_humain_sans_reponse_ecrite_ne_part_pas(self):
        m = self.juge(humain("c'est valable pour tous les agents ?"), outil("b", "Bash"),
                      resultat("b", "ok"), pense("Oui, le paquet vaut partout."))
        self.assertIsNotNone(m)
        self.assertIn("réponse muette", m)
        self.assertIn("valable pour tous les agents", m)

    def test_une_reponse_ecrite_laisse_partir_la_question(self):
        self.assertIsNone(self.juge(humain("c'est valable pour tous ?"), pense("oui"),
                                    dit("Oui : le paquet vaut partout.")))

    def test_un_ordre_sans_question_laisse_partir_la_question(self):
        self.assertIsNone(self.juge(humain("poursuis le lot 6"), outil("b", "Bash"), resultat("b", "ok")))

    def test_la_reponse_ecrite_avant_le_dernier_message_ne_compte_pas(self):
        m = self.juge(dit("Ancienne réponse."), humain("et pourquoi ?"), pense("parce que"))
        self.assertIsNotNone(m)

    def test_une_question_posee_dans_la_reponse_aux_boutons_compte_comme_message(self):
        m = self.juge(humain("poursuis"), outil("q", "AskUserQuestion"),
                      resultat("q", 'The user answered: "Q"="on est d\'accord que ça vaut partout ?"'),
                      pense("oui"))
        self.assertIsNotNone(m)
        self.assertIsNone(self.juge(humain("poursuis"), outil("q", "AskUserQuestion"),
                                    resultat("q", 'The user answered: "Q"="1. Oui"')))

    def test_le_texte_de_ses_propres_questions_ne_compte_pas(self):
        # Rejeu du 21/12 : le résultat recopie la question de l'agent (« … ? ») avant la réponse.
        for r in ('The user answered: "Je mets en ligne la page ?"="1. Oui"',
                  'Your questions have been answered: "Je publie ?"="Oui", "Quel nom pour la rubrique ?"="Outils". '
                  'You can now continue with the user\'s answers in mind.'):
            self.assertIsNone(self.juge(humain("poursuis"), outil("q", "AskUserQuestion"), resultat("q", r)), r)
        m = self.juge(humain("poursuis"), outil("q", "AskUserQuestion"),
                      resultat("q", 'Your questions have been answered: "Je publie ?"="Oui", '
                                    '"Quel nom ?"="pourquoi pas Outils ?". You can now continue.'))
        self.assertIsNotNone(m)
        self.assertIn("pourquoi pas Outils", m)

    def test_un_texte_injecte_marque_humain_ne_compte_pas(self):
        # Rejeu du 21/12 : la reprise de conversation de HUD et les rappels système.
        for t in ('<reprise-conversation vers="Claude"> Tu reprends ? </reprise-conversation>',
                  "<system-reminder> The session you started finished ? </system-reminder>"):
            self.assertIsNone(self.juge(humain(t), pense("x")), t)

    def test_le_refus_d_une_autre_garde_n_est_pas_un_message(self):
        refus = "PreToolUse:AskUserQuestion hook error: questions : 1 question(s) ne disent pas pourquoi ?"
        self.assertIsNone(self.juge(humain("poursuis"), outil("q", "AskUserQuestion"), resultat("q", refus)))

    def test_renvoyee_une_seule_fois(self):
        refus = "PreToolUse:AskUserQuestion hook error: questions : réponse muette — x"
        self.assertIsNone(self.juge(humain("pourquoi ?"), pense("parce que"),
                                    outil("q", "AskUserQuestion"), resultat("q", refus)))

    def test_les_messages_qui_ne_sont_pas_de_l_humain_ne_comptent_pas(self):
        avis = {"type": "user", "isMeta": True, "message": {"role": "user", "content": "Stop hook feedback: pourquoi ?"}}
        self.assertIsNone(self.juge(humain("poursuis"), dit("Fait."), avis, pense("x")))

    def test_transcription_absente_ou_illisible_la_question_part(self):
        self.assertIsNone(questions.juge(appel(AVEC_MOTIF)))
        d = appel(AVEC_MOTIF)
        d["transcript_path"] = os.path.join(self.dossier, "absent.jsonl")
        self.assertIsNone(questions.juge(d))
        t = os.path.join(self.dossier, "t.jsonl")
        with open(t, "w", encoding="utf-8") as h:
            h.write("{pas du json\n" + json.dumps(humain("ok ?")) + "\n")
        d["transcript_path"] = t
        self.assertIsNotNone(questions.juge(d))  # une ligne cassée n'efface pas les autres


class Lanceur(unittest.TestCase):
    def lance(self, entree, **env):
        return subprocess.run(["sh", LANCEUR, "questions"], input=json.dumps(entree).encode("utf-8"),
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              env=dict(os.environ, HARNAIS_QUESTIONS="", **env), timeout=30)

    def test_sans_motif_refus(self):
        o = self.lance(appel("Quel nom pour la branche ?"))
        self.assertEqual(o.returncode, 0, o.stderr)
        self.assertEqual(json.loads(o.stdout.decode("utf-8"))["hookSpecificOutput"]["permissionDecision"],
                         "deny")

    def test_avec_motif_rien(self):
        o = self.lance(appel("Je publie ? Motif → production"))
        self.assertEqual((o.returncode, o.stdout), (0, b""), o.stderr)


if __name__ == "__main__":
    unittest.main()
