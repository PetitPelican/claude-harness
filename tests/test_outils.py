# -*- coding: utf-8 -*-
"""`harnais outils` (0.19.27) : la fiche de profil nomme des TYPES d'outils, le projet
nomme l'outil précis de chaque type, le paquet refuse le reste dans les réglages de
l'agent. À blanc par défaut ; chaque refus a son témoin qui reste ouvert."""
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "py"))
import outils  # noqa: E402

LANCEUR = os.path.join(os.path.dirname(__file__), "..", "bin", "harnais")

FICHE_OPS = """---
profil: ops
titre: OPS
classe: executants   # le travail vit dans des fichiers
outils: [shell du système, bases en lecture, cloud en lecture, sous-agents]
competences:
  - x/y
---

# Profil OPS
"""

FICHE_QA = """---
profil: qa
outils:
  - sessions (ouvrir, gérer)
  - pages publiées
  - bases en lecture
  - sous-agents
---
"""

PROJET = {
    "types": {
        "bases en lecture": ["mcp__base-a", "mcp__base-b"],
        "cloud en lecture": ["mcp__nuage"],
        "outil de tableaux de bord": ["mcp__rapports"],
    },
    "en-plus": {"PO": ["outil de tableaux de bord"], "OPS": ["mcp__terminal"]},
    "jamais": ["mcp__courrier"],
}


class Atelier(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.t = os.path.realpath(t.name)
        self.profils = os.path.join(self.t, "profils")
        os.makedirs(self.profils)
        self.ecris(os.path.join(self.profils, "ops.md"), FICHE_OPS)
        self.ecris(os.path.join(self.profils, "qa.md"), FICHE_QA)
        self.ecris(os.path.join(self.profils, "sans.md"), "---\nprofil: sans\n---\n")
        self.equipe = os.path.join(self.t, "Equipe")
        self.agents = {}
        for nom, fiche in (("OPS", "ops"), ("QA", "qa"), ("PO", "sans")):
            d = os.path.join(self.equipe, "agents", nom)
            os.makedirs(os.path.join(d, ".claude"))
            self.ecris(os.path.join(d, "CLAUDE.md"),
                       "# %s\n\nTon métier : `profils/%s.md`.\n" % (nom, fiche))
            self.agents[nom] = d
        os.makedirs(os.path.join(self.equipe, ".claude"))
        self.ecris(os.path.join(self.equipe, ".claude", "outils.json"), json.dumps(PROJET))
        self.reglages(self.agents["OPS"], {
            "env": {"X": "1"},
            "permissions": {"deny": ["Read(**/.env*)", "EnterWorktree",
                                     "mcp__ccd_session__start_session"],
                            "ask": ["Bash(git remote add:*)"]},
            "model": "sonnet"})
        env = mock.patch.dict(os.environ, {"HOME": self.t, "USERPROFILE": self.t,
                                           "CLAUDE_PLUGIN_DATA": os.path.join(self.t, "data")})
        env.start()
        self.addCleanup(env.stop)

    def ecris(self, p, texte):
        with open(p, "w", encoding="utf-8") as f:
            f.write(texte)

    def reglages(self, d, v=None):
        p = os.path.join(d, ".claude", "settings.json")
        if v is not None:
            self.ecris(p, json.dumps(v, indent=2))
        with open(p, encoding="utf-8") as f:
            return json.load(f)

    def lance(self, *args):
        out = io.StringIO()
        with redirect_stdout(out):
            code = outils.main(list(args))
        return code, out.getvalue()


class Fiche(Atelier):
    def test_la_fiche_se_trouve_par_le_claude_md(self):
        self.assertEqual(outils.fiche_de(self.agents["OPS"]),
                         os.path.join(self.profils, "ops.md"))

    def test_chemin_depuis_la_maison(self):
        d = os.path.join(self.t, "Seul")
        os.makedirs(d)
        self.ecris(os.path.join(d, "CLAUDE.md"), "Ton métier : `~/profils/qa.md`.\n")
        self.assertEqual(outils.fiche_de(d), os.path.join(self.profils, "qa.md"))

    def test_plusieurs_fiches_dans_l_ordre_sans_doublon(self):
        """0.20.15 : le briefing redit TOUTES les fiches citées, pas la première seule."""
        d = os.path.join(self.t, "Double")
        os.makedirs(d)
        self.ecris(os.path.join(d, "CLAUDE.md"),
                   "Ton métier : `~/profils/qa.md` et `~/profils/ops.md`.\n"
                   "Rappel : `~/profils/qa.md`, et `docs/decisions.md`.\n")
        self.assertEqual(outils.fiches_de(d), [os.path.join(self.profils, "qa.md"),
                                               os.path.join(self.profils, "ops.md")])
        self.assertEqual(outils.fiche_de(d), os.path.join(self.profils, "qa.md"))

    def test_la_fiche_citee_par_les_consignes_locales(self):
        """Lot 2.6 (21/12/2026) : trois agents de l'atelier citent leur fiche dans
        `CLAUDE.local.md` (les imports `@` du `CLAUDE.md` ne s'y chargent pas) ;
        le paquet ne lisait que `CLAUDE.md` et leur table de métier n'était
        jamais redite. Le `CLAUDE.md` d'abord, puis le local, sans doublon."""
        d = os.path.join(self.t, "Local")
        os.makedirs(d)
        self.ecris(os.path.join(d, "CLAUDE.local.md"), "Ton métier : lis `~/profils/qa.md`.\n")
        self.assertEqual(outils.fiches_de(d), [os.path.join(self.profils, "qa.md")])
        self.ecris(os.path.join(d, "CLAUDE.md"), "Ton métier : `~/profils/ops.md` et `~/profils/qa.md`.\n")
        self.assertEqual(outils.fiches_de(d), [os.path.join(self.profils, "ops.md"),
                                               os.path.join(self.profils, "qa.md")])

    def test_une_fiche_citee_sans_chemin_se_cherche_a_cote_de_la_precedente(self):
        """22/12/2026 : les quatre PO de données écrivent « `…/po.md` (hors mobile) et
        `bi.md` » ; `bi.md` était cherché dans le dossier de l'agent et ses parents,
        jamais trouvé : ses savoir-faire n'ont jamais été posés chez eux."""
        d = os.path.join(self.t, "Court")
        os.makedirs(d)
        self.ecris(os.path.join(d, "CLAUDE.md"),
                   "Ton métier : `~/profils/qa.md` (hors mobile) et `ops.md`.\n")
        self.assertEqual(outils.fiches_de(d), [os.path.join(self.profils, "qa.md"),
                                               os.path.join(self.profils, "ops.md")])

    def test_sans_fiche(self):
        d = os.path.join(self.t, "Nu")
        os.makedirs(d)
        self.assertEqual(outils.fiches_de(d), [])
        self.assertIsNone(outils.fiche_de(d))
        self.ecris(os.path.join(d, "CLAUDE.md"), "Voir `docs/decisions.md`.\n")
        self.assertIsNone(outils.fiche_de(d))

    def test_types_en_ligne_et_en_bloc(self):
        self.assertEqual(outils.types_de(FICHE_OPS),
                         ["shell du système", "bases en lecture", "cloud en lecture", "sous-agents"])
        self.assertEqual(outils.types_de(FICHE_QA),
                         ["sessions:ouvrir", "sessions:gérer", "pages publiées",
                          "bases en lecture", "sous-agents"])

    def test_parenthese_et_sessions(self):
        f = "---\noutils: [sessions (gérer), bases en lecture (commande sur une donnée), sessions]\n---\n"
        self.assertEqual(outils.types_de(f),
                         ["sessions:gérer", "bases en lecture", "sessions:ouvrir"])

    def test_fiche_sans_champ(self):
        self.assertIsNone(outils.types_de("---\nprofil: x\n---\n"))
        self.assertEqual(outils.types_de("---\noutils: []\n---\n"), [])


class Plan(Atelier):
    def plan(self, types, agent="OPS", deny=()):
        return outils.plan(types, PROJET, agent, list(deny))

    def test_un_outil_de_l_app_hors_fiche_est_refuse_et_son_temoin_reste(self):
        p = self.plan(outils.types_de(FICHE_OPS))
        for refuse in ("Artifact", "mcp__Claude_Browser", "WebSearch", "SendUserFile",
                       "mcp__visualize", "mcp__ccd_session", "mcp__ccd_session_mgmt"):
            self.assertIn(refuse, p.deny, refuse)
        for ouvert in ("PowerShell", "Agent"):
            self.assertNotIn(ouvert, p.deny, ouvert)

    def test_le_socle_inutile_est_refuse_chez_tous(self):
        for fiche in (FICHE_OPS, FICHE_QA):
            p = self.plan(outils.types_de(fiche))
            for o in ("Workflow", "ScheduleWakeup", "SuggestPluginInstall", "SearchPlugins",
                      "SuggestSkills", "ShareOnboardingGuide", "ReportFindings"):
                self.assertIn(o, p.deny, o)

    def test_sauf_si_la_fiche_le_demande(self):
        p = self.plan(["flux multi-agents"])
        self.assertNotIn("Workflow", p.deny)
        self.assertIn("ScheduleWakeup", p.deny)

    def test_le_projet_nomme_l_outil_precis_de_chaque_type(self):
        p = self.plan(outils.types_de(FICHE_OPS))
        for ouvert in ("mcp__base-a", "mcp__base-b", "mcp__nuage"):
            self.assertNotIn(ouvert, p.deny, ouvert)
        self.assertIn("mcp__rapports", p.deny)      # type déclaré par le projet, hors fiche
        self.assertIn("mcp__courrier", p.deny)      # « jamais » : refusé chez tous

    def test_en_plus_par_agent(self):
        self.assertNotIn("mcp__terminal", self.plan(outils.types_de(FICHE_OPS)).deny)
        self.assertIn("mcp__terminal", self.plan(outils.types_de(FICHE_QA), "QA").deny)
        self.assertNotIn("mcp__rapports", self.plan([], "PO").deny)
        self.assertIn("mcp__courrier", self.plan([], "PO").deny)

    def test_sessions_separees(self):
        p = self.plan(["sessions:gérer"])
        self.assertIn("mcp__ccd_session", p.deny)
        self.assertNotIn("mcp__ccd_session_mgmt", p.deny)
        p = self.plan(outils.types_de(FICHE_QA), "QA")
        self.assertNotIn("mcp__ccd_session", p.deny)
        self.assertNotIn("Artifact", p.deny)

    def test_les_refus_des_autres_ne_bougent_pas(self):
        avant = ["Read(**/.env*)", "EnterWorktree", "mcp__ccd_session__start_session",
                 "Edit(~/x/**)", "Agent(isolation:worktree)"]
        p = self.plan(outils.types_de(FICHE_OPS), deny=avant)
        self.assertEqual(p.deny[:len(avant)], avant)

    def test_un_outil_rouvert_par_la_fiche_perd_son_refus(self):
        p = self.plan(outils.types_de(FICHE_OPS), deny=["Read(x)", "Agent", "PowerShell", "Artifact"])
        self.assertEqual(p.deny[0], "Read(x)")
        self.assertNotIn("Agent", p.deny)
        self.assertNotIn("PowerShell", p.deny)
        self.assertEqual(sorted(p.rouverts), ["Agent", "PowerShell"])
        self.assertNotIn("Artifact", p.ajoutes)     # déjà refusé : rien de neuf
        self.assertIn("Artifact", p.deny)

    def test_un_type_que_personne_ne_connait_se_dit(self):
        p = self.plan(["bases en lecture", "téléscope", "stockage de documents"])
        self.assertEqual(p.inconnus, ["téléscope"])
        self.assertEqual(p.sans_outil, ["stockage de documents"])

    def test_sans_declaration_de_projet_les_outils_de_l_app_seuls(self):
        p = outils.plan(outils.types_de(FICHE_OPS), {}, "OPS", [])
        self.assertIn("Artifact", p.deny)
        self.assertFalse([x for x in p.deny if x.startswith("mcp__base")])
        self.assertEqual(sorted(p.sans_outil), ["bases en lecture", "cloud en lecture"])


class Commande(Atelier):
    def test_a_blanc_rien_n_est_ecrit(self):
        avant = self.reglages(self.agents["OPS"])
        code, sortie = self.lance(self.agents["OPS"])
        self.assertEqual(code, 0)
        self.assertEqual(self.reglages(self.agents["OPS"]), avant)
        self.assertIn("à blanc", sortie)
        self.assertIn("Artifact", sortie)
        self.assertIn("ops.md", sortie)

    def test_go_ecrit_les_refus_et_garde_le_reste(self):
        code, sortie = self.lance(self.agents["OPS"], "--go")
        self.assertEqual(code, 0, sortie)
        r = self.reglages(self.agents["OPS"])
        d = r["permissions"]["deny"]
        self.assertEqual(d[:3], ["Read(**/.env*)", "EnterWorktree", "mcp__ccd_session__start_session"])
        self.assertIn("Artifact", d)
        self.assertIn("mcp__rapports", d)
        self.assertNotIn("PowerShell", d)
        self.assertNotIn("mcp__terminal", d)
        self.assertEqual(r["permissions"]["ask"], ["Bash(git remote add:*)"])
        self.assertEqual((r["env"], r["model"]), ({"X": "1"}, "sonnet"))
        copies = os.listdir(os.path.join(self.t, "data", "outils"))
        self.assertEqual(len(copies), 1)
        with open(os.path.join(self.t, "data", "outils", copies[0]), encoding="utf-8") as f:
            self.assertNotIn("Artifact", json.load(f)["permissions"]["deny"])

    def test_deux_fois_ne_change_plus_rien(self):
        self.lance(self.agents["OPS"], "--go")
        avant = self.reglages(self.agents["OPS"])
        code, sortie = self.lance(self.agents["OPS"], "--go")
        self.assertEqual(code, 0)
        self.assertEqual(self.reglages(self.agents["OPS"]), avant)
        self.assertIn("rien à changer", sortie)
        self.assertEqual(len(os.listdir(os.path.join(self.t, "data", "outils"))), 1)

    def test_un_agent_sans_reglages_les_recoit(self):
        code, _ = self.lance(self.agents["QA"], "--go")
        self.assertEqual(code, 0)
        d = self.reglages(self.agents["QA"])["permissions"]["deny"]
        self.assertIn("mcp__Claude_Browser", d)
        self.assertNotIn("Artifact", d)
        self.assertNotIn("mcp__ccd_session", d)

    def test_fiche_sans_champ_outils_rien_ne_bouge(self):
        code, sortie = self.lance(self.agents["PO"], "--go")
        self.assertEqual(code, 0)
        self.assertFalse(os.path.exists(os.path.join(self.agents["PO"], ".claude", "settings.json")))
        self.assertIn("pas de champ", sortie)

    def test_sans_fiche_on_le_dit(self):
        d = os.path.join(self.t, "Nu")
        os.makedirs(d)
        code, sortie = self.lance(d, "--go")
        self.assertEqual(code, 1)
        self.assertIn("aucune fiche", sortie)

    def test_fiche_imposee(self):
        d = os.path.join(self.t, "Nu2")
        os.makedirs(d)
        code, sortie = self.lance(d, "--fiche", os.path.join(self.profils, "qa.md"))
        self.assertEqual(code, 0)
        self.assertIn("qa.md", sortie)

    def test_reglages_illisibles_on_n_ecrit_pas(self):
        p = os.path.join(self.agents["OPS"], ".claude", "settings.json")
        self.ecris(p, "{ pas du json")
        code, sortie = self.lance(self.agents["OPS"], "--go")
        self.assertEqual(code, 1)
        with open(p, encoding="utf-8") as f:
            self.assertEqual(f.read(), "{ pas du json")
        self.assertIn("illisible", sortie)

    def test_plusieurs_dossiers(self):
        code, sortie = self.lance(self.agents["OPS"], self.agents["QA"])
        self.assertEqual(code, 0)
        self.assertIn("ops.md", sortie)
        self.assertIn("qa.md", sortie)

    def test_les_types_se_listent(self):
        code, sortie = self.lance("--types")
        self.assertEqual(code, 0)
        for t in ("navigateur", "pages publiées", "sessions (ouvrir)", "bases en lecture"):
            self.assertIn(t, sortie)

    def transcrit(self, d, appels):
        cle = outils.socle.cle_memoire(os.path.realpath(d))
        dossier = os.path.join(self.t, ".claude", "projects", cle)
        os.makedirs(dossier, exist_ok=True)
        with open(os.path.join(dossier, "s.jsonl"), "w", encoding="utf-8") as f:
            for quand, nom in appels:
                f.write(json.dumps({"type": "assistant", "timestamp": quand, "message": {
                    "content": [{"type": "tool_use", "id": "t", "name": nom, "input": {}}]}}) + "\n")
            f.write("pas du json \"tool_use\"\n")

    def test_un_outil_appele_recemment_n_est_pas_refuse(self):
        import datetime as dt
        hier = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=1)).strftime("%Y-%m-%dT%H:%M:%S.000Z")
        vieux = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=60)).strftime("%Y-%m-%dT%H:%M:%S.000Z")
        self.transcrit(self.agents["OPS"], [(hier, "Artifact"), (hier, "Artifact"),
                                           (hier, "mcp__Claude_Browser__navigate"),
                                           (vieux, "WebSearch"), (hier, "Bash")])
        vus = outils.appels(self.agents["OPS"])
        self.assertEqual((vus["Artifact"], vus["mcp__Claude_Browser"], vus["WebSearch"]), (2, 1, 0))
        code, sortie = self.lance(self.agents["OPS"], "--go")
        self.assertEqual(code, 0, sortie)
        self.assertIn("Artifact : appelé 2 fois", sortie)
        d = self.reglages(self.agents["OPS"])["permissions"]["deny"]
        self.assertNotIn("Artifact", d)
        self.assertNotIn("mcp__Claude_Browser", d)
        self.assertIn("WebSearch", d)               # témoin : appelé il y a 60 jours
        self.assertIn("ArtifactData", d)            # témoin : jamais appelé

    def test_force_refuse_quand_meme(self):
        import datetime as dt
        hier = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=1)).strftime("%Y-%m-%dT%H:%M:%S.000Z")
        self.transcrit(self.agents["OPS"], [(hier, "Artifact")])
        code, _ = self.lance(self.agents["OPS"], "--go", "--force")
        self.assertEqual(code, 0)
        self.assertIn("Artifact", self.reglages(self.agents["OPS"])["permissions"]["deny"])

    def test_jamais_prime_sur_la_garde(self):
        import datetime as dt
        hier = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=1)).strftime("%Y-%m-%dT%H:%M:%S.000Z")
        self.transcrit(self.agents["OPS"], [(hier, "mcp__courrier__envoyer"), (hier, "Artifact")])
        code, sortie = self.lance(self.agents["OPS"], "--go")
        self.assertEqual(code, 0, sortie)
        d = self.reglages(self.agents["OPS"])["permissions"]["deny"]
        self.assertIn("mcp__courrier", d)
        self.assertNotIn("Artifact", d)             # témoin : la garde joue toujours

    def test_par_le_lanceur(self):
        env = dict(os.environ, PYTHONIOENCODING="utf-8")
        o = subprocess.run(["sh", LANCEUR, "outils", self.agents["OPS"]], env=env,
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=60)
        self.assertEqual(o.returncode, 0, o.stderr)
        self.assertIn("à blanc", o.stdout.decode("utf-8"))


if __name__ == "__main__":
    unittest.main()
