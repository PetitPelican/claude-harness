# -*- coding: utf-8 -*-
"""La garde des rafales (0.21.1) : ce qui refuse, et le voisin légitime qui passe."""
import io
import json
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "py"))
import garde_commande  # noqa: E402
import rafale  # noqa: E402

REFUSE = (
    "git clone --filter=blob:none https://h/x.git c",
    "git clone --filter blob:none https://h/x.git",
    "git clone --depth 1 --filt=tree:0 u d",
    "git -C /tmp/a fetch --filter=blob:none origin",
    "git -c core.x=1 pull --filter=blob:limit=1m",
    "git submodule update --init --filter=blob:none",
    "cd /tmp && git clone --filter=blob:none u",
    "git status\ngit clone --filter=blob:none u",
    "bash -c 'git clone --filter=blob:none u'",
    "x=$(git fetch --filter=blob:none)",
    "env A=1 /usr/bin/git clone --filter=blob:none u",
    "gh repo clone o/r -- --filter=blob:none",
    "bash <<EOF\ngit clone --filter=blob:none u\nEOF",
    "git config remote.origin.partialclonefilter blob:none",
    "git config remote.origin.promisor true",
    "git config --global maintenance.auto true",
    "git config --global Maintenance.Auto 1",
    "git config --global gc.auto 6700",
    "git config --system gc.auto 1",
    "git config set --global gc.auto 100",
    "git config --global --unset gc.auto",
    "git config --global --unset-all maintenance.auto",
    "git config unset --global maintenance.auto",
    "git config --global --remove-section maintenance",
    "git config --global --rename-section gc vieux",
    "git config --global --edit",
    "git config --file ~/.gitconfig gc.auto 6700",
    "git config --file=$HOME/.config/git/config maintenance.auto true",
    "git maintenance start",
    "echo '[gc]' >> ~/.gitconfig",
    "sed -i '' 's/auto = 0/auto = 1/' $HOME/.gitconfig",
    "rm ~/.gitconfig",
    "cp /tmp/c ~/.gitconfig",
)

PASSE = (
    "git clone --single-branch --branch main u d",
    "git clone --depth 1 u",
    "git clone --no-filter u",
    "git fetch --force --prune",
    "git rev-list --objects --filter=blob:none HEAD",
    "git log --grep=--filter",
    "git commit -m 'refuser git clone --filter=blob:none'",
    "grep -rn 'git clone --filter' docs",
    "cat > note.md <<EOF\ngit clone --filter=blob:none u\nEOF",
    "git config --global maintenance.auto false",
    "git config --global gc.auto 0",
    "git config --global gc.auto",
    "git config --global --get maintenance.auto",
    "git config get --global gc.auto",
    "git config --global --list",
    "git config --global user.name x",
    "git config gc.auto 6700",
    "git config --file /tmp/essai/.gitconfig gc.auto 1",
    "git maintenance run --task=gc",
    "git gc",
    "cat ~/.gitconfig",
    "python3 - <<EOF\nprint(1)\nEOF\nGIT_CONFIG_GLOBAL=~/.gitconfig python3 x.py > p.txt",
    "cat > banc.sh <<EOF\n# sans ~/.gitconfig\nrm ~/.gitconfig\nEOF",
    "python3 - <<EOF\nopen('n.md', 'w').write('voir ~/.gitconfig')\nEOF",
    "echo x > /tmp/essai/.gitconfig",
    "npm run build --filter=web",
    "pnpm --filter web build",
)


class Rafale(unittest.TestCase):

    def test_refuse(self):
        for c in REFUSE:
            with self.subTest(commande=c):
                m = rafale.motif(c)
                self.assertIsNotNone(m)
                self.assertIn("À faire", m)

    def test_laisse_passer(self):
        for c in PASSE:
            with self.subTest(commande=c):
                self.assertIsNone(rafale.motif(c))

    def test_servie_par_la_garde_des_commandes(self):
        for outil in ("Bash", "PowerShell"):
            entree = json.dumps({"tool_name": outil, "cwd": os.getcwd(), "tool_input": {
                "command": "git clone --filter=blob:none u"}})
            self.assertIn("rafale", [g for g, _ in garde_commande.gardes_pour(entree)])
            tampon = io.StringIO()
            with mock.patch.object(sys, "stdout", tampon):
                rafale.main(entree)
            self.assertEqual(json.loads(tampon.getvalue())["hookSpecificOutput"]["permissionDecision"], "deny")


if __name__ == "__main__":
    unittest.main()
