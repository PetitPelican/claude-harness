# -*- coding: utf-8 -*-
"""PowerShell jugé comme Bash (lot B des audits du 22/12/2026).

Le constat (CTO et Archi, chacun de son côté) : sous l'outil PowerShell, seules
la Production, les contournements et les envois jugeaient. `Get-Content .env`,
`Set-Content CLAUDE.md`, un commit de faits passaient, alors que Bash les
refusait. PowerShell est le shell principal du poste.

Le contrat : une commande PowerShell est traduite dans la forme Bash que les
gardes savent juger ; ce que Bash refuse, sa forme PowerShell le refuse aussi,
et ce que Bash laisse passer passe aussi."""
import os
import sys
import unittest
from unittest import mock

ICI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(ICI), "py"))
import coffre  # noqa: E402
import consignes  # noqa: E402
import powershell  # noqa: E402


def coffre_ps(cmd):
    return coffre.juge({"tool_name": "Bash", "tool_input": {"command": powershell.en_bash(cmd)}})


def consignes_ps(cmd):
    with mock.patch.dict(os.environ, {"CLAUDE_PROJECT_DIR": os.path.join(os.sep, "x", "PO")}):
        return consignes.juge({"tool_name": "Bash",
                               "tool_input": {"command": powershell.en_bash(cmd)}})


class Coffre(unittest.TestCase):
    REFUS = (
        "Get-Content .env", "gc .env", "cat .env", "type .env", "Get-Content -Path .\\.env",
        "Get-Content -LiteralPath 'C:\\p\\.env' -Raw", "Get-Content -Path:.env",
        "GET-CONTENT .ENV", "Get-Content .env.local -Tail 3",
        "Select-String -Path .env -Pattern KEY", "sls KEY .env",
        "[IO.File]::ReadAllText('.env')", "[System.IO.File]::ReadAllLines(\".env\")",
        "Get-Content .env | Select-Object -First 3", "cmd /c type .env",
        "powershell -c \"gc .env\"", "pwsh -NoProfile -Command 'Get-Content .env'",
        "iex 'gc .env'", "Invoke-Expression \"Get-Content .env\"", "Get-Content .mcp.json",
        "gh auth token", "gh.exe auth token", "doppler secrets", "Write-Output (Get-Content .env)",
        "$f = '.env'; Get-Content $f", "$f = \".env\"; Get-Content \"$f\"",
        "Get-ChildItem . | ForEach-Object { gc .env }", "& gc .env",
        "Start-Process gh -ArgumentList 'auth','token' -NoNewWindow -Wait",
        "Import-Csv .env", "Get-Content .env; Write-Output fini",
        "Write-Output debut; Get-Content .env",
    )
    PASSE = (
        "Get-Content README.md", "$x = Get-Content .env", "$x = (Get-Content .env)",
        "Get-Content .env | Out-Null", "Get-Content .env > $null", "Get-Content .env *> $null",
        "Get-Content .env | Measure-Object", "Test-Path .env", "Get-ChildItem -Force",
        "Get-Content .env.example", "Copy-Item .env.example .env", "gh auth status",
        "Select-String -Path .env -Pattern '^[A-Z_][A-Z0-9_]*=' -Quiet",
        "Get-Content .env | Set-Content copie.env", "git status --short",
        "Write-Output 'pas de .env ici'",
    )

    def test_ce_que_bash_refuse_powershell_le_refuse(self):
        for cmd in self.REFUS:
            with self.subTest(cmd=cmd):
                self.assertIsNotNone(coffre_ps(cmd), powershell.en_bash(cmd))

    def test_ce_qui_ne_montre_rien_passe(self):
        for cmd in self.PASSE:
            with self.subTest(cmd=cmd):
                self.assertIsNone(coffre_ps(cmd), powershell.en_bash(cmd))


class Consignes(unittest.TestCase):
    REFUS = (
        "Set-Content CLAUDE.md 'x'", "Add-Content -Path .\\CLAUDE.md -Value x",
        "'x' | Out-File CLAUDE.md", "'x' > CLAUDE.md", "echo x >> CLAUDE.md",
        "Copy-Item autre.md CLAUDE.md", "Move-Item a.md -Destination CLAUDE.md",
        "Remove-Item CLAUDE.md", "Rename-Item CLAUDE.md ancien.md", "del CLAUDE.md",
        "New-Item CLAUDE.md -Force -Value x", "[IO.File]::WriteAllText('CLAUDE.md', 'x')",
        "Clear-Content CLAUDE.md", "$F = 'CLAUDE'; Set-Content \"$F.md\" x",
        "Set-Content -Path C:\\p\\agents\\PO\\CLAUDE.md -Value x", "sc CLAUDE.md x",
        "'x' | Tee-Object -FilePath AGENTS.md", "Out-File -FilePath CLAUDE.local.md -InputObject x",
        "cmd /c \"echo x > CLAUDE.md\"", "powershell -Command \"Set-Content CLAUDE.md x\"",
    )
    PASSE = (
        "Get-Content CLAUDE.md", "Select-String -Path CLAUDE.md -Pattern x",
        "Copy-Item CLAUDE.md sauvegarde.md", "git diff CLAUDE.md",
        "Set-Content notes.md 'voir CLAUDE.md'",
    )

    def test_toute_ecriture_est_refusee(self):
        for cmd in self.REFUS:
            with self.subTest(cmd=cmd):
                self.assertIsNotNone(consignes_ps(cmd), powershell.en_bash(cmd))

    def test_lire_passe(self):
        for cmd in self.PASSE:
            with self.subTest(cmd=cmd):
                self.assertIsNone(consignes_ps(cmd), powershell.en_bash(cmd))


class Traduction(unittest.TestCase):
    def test_une_commande_ordinaire_reste_elle_meme(self):
        self.assertEqual(powershell.en_bash("git push origin main"), "git push origin main")

    def test_l_appel_par_variable_est_resolu(self):
        self.assertIn("git push origin main",
                      powershell.en_bash("$g = 'git'; & $g push origin main"))

    def test_start_process_devient_la_commande(self):
        for cmd in ("Start-Process git -ArgumentList 'push','origin','main'",
                    "Start-Process -FilePath git.exe -ArgumentList \"push origin main\" -Wait"):
            with self.subTest(cmd=cmd):
                self.assertIn("git push origin main", powershell.en_bash(cmd))

    def test_le_code_encode_est_lu(self):
        import base64
        b64 = base64.b64encode("git push origin main".encode("utf-16-le")).decode()
        self.assertIn("git push origin main", powershell.en_bash("powershell -EncodedCommand " + b64))

    def test_une_ligne_illisible_ne_plante_pas(self):
        for cmd in ("Get-Content 'non fermé", "\"", "(((", "}", "", "`"):
            with self.subTest(cmd=cmd):
                self.assertIsInstance(powershell.en_bash(cmd), str)

    def test_powershell_lance_depuis_bash(self):
        self.assertEqual(powershell.dans_bash("ls; powershell -c \"gc .env\" && echo"), ["gc .env"])
        self.assertEqual(powershell.dans_bash("pwsh.exe -NoProfile -Command Get-Content .env"),
                         ["Get-Content .env"])
        self.assertEqual(powershell.dans_bash("git status"), [])


if __name__ == "__main__":
    unittest.main()
