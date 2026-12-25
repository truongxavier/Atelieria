"""Tests locaux, sans sudo ni VPS. Ne lancent jamais maison."""
import os
import pathlib
import subprocess
import unittest

HERE = pathlib.Path(__file__).parent
WRAPPER = HERE / "atelier-codex-ops"
INSTALLER = HERE / "installer.sh"


class GuardTests(unittest.TestCase):
    def run_script(self, script, *args):
        return subprocess.run(
            ["/bin/sh", str(script), *args], capture_output=True, text=True, timeout=5
        )

    def test_syntax(self):
        for script in (WRAPPER, INSTALLER):
            self.assertEqual(subprocess.run(["/bin/sh", "-n", str(script)]).returncode, 0)

    def test_rejects_all_unlisted_and_extra_arguments(self):
        for args in ((), ("armer",), ("ouvrir", "10"), ("mettre-a-jour",),
                     ("etat", "; id"), ("fermer", "now"), ("sh",), ("etat; id",)):
            with self.subTest(args=args):
                self.assertEqual(self.run_script(WRAPPER, *args).returncode, 2)

    @unittest.skipIf(os.getuid() == 0, "Ne jamais lancer une vraie commande maison en root")
    def test_without_sudo(self):
        for action in ("etat", "fermer"):
            self.assertEqual(self.run_script(WRAPPER, action).returncode, 1)
        self.assertEqual(self.run_script(INSTALLER, "--installer").returncode, 1)

    def test_installer_requires_explicit_flag(self):
        self.assertNotEqual(self.run_script(INSTALLER).returncode, 0)


if __name__ == "__main__":
    unittest.main()
