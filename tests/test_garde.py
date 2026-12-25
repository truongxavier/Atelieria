"""La garde d'une séance : ferme quand la consommation s'emballe ou ne se lit plus. Sans base ni réseau."""
import re, types, unittest
from pathlib import Path

SCRIPT = (Path(__file__).resolve().parent.parent / "serveur" / "demarrer.sh").read_text(encoding="utf-8")
G = types.ModuleType("garde")
exec(compile(re.search(r"maison-garde <<'P'\n(.*?)\nP\n", SCRIPT, re.S)[1], "maison-garde", "exec"), G.__dict__)


def releve(cinq=40, semaine=93, taches=1, payant=False):
    fenetres = [{"kind": "five_hour", "usedPercent": cinq}, {"kind": "seven_day", "usedPercent": semaine}]
    return {"taches": taches, "comptes": [{"id": "x", "genre": "codex", "payant": payant, "usage": {"windows": fenetres}}]}


class Garde(unittest.TestCase):
    def joue(self, *releves):
        """Raison dite et nombre de relevés lus avant de fermer ; None si la séance a tenu."""
        suite, dits, lus = iter(releves), [], []

        class Fin(BaseException): pass

        def lis():
            r = next(suite, Fin)
            if r is Fin: raise Fin
            lus.append(r)
            if isinstance(r, Exception): raise r
            return r
        try:
            self.assertEqual(G.garde(lis, lambda s: None, dits.append), 1)
        except Fin:
            return None
        return dits[0], len(lus)

    def test_compte_deja_presque_plein(self):
        self.assertIsNone(self.joue(releve(), releve(cinq=70, semaine=100)))

    def test_hausses(self):
        self.assertIn("five_hour", self.joue(releve(), releve(cinq=71))[0])
        self.assertIn("seven_day", self.joue(releve(semaine=20), releve(semaine=31))[0])

    def test_remise_a_zero(self):
        self.assertIsNone(self.joue(releve(cinq=90), releve(cinq=0), releve(cinq=30)))
        self.assertIsNotNone(self.joue(releve(cinq=90), releve(cinq=0), releve(cinq=31)))

    def test_usage_payant_et_boucle(self):
        self.assertIn("payant", self.joue(releve(payant=True))[0])
        self.assertIsNone(self.joue(releve(taches=120)))
        self.assertIn("120", self.joue(releve(taches=121))[0])

    def test_illisible(self):
        rate = OSError("base")
        self.assertIsNone(self.joue(rate, rate, releve(), rate, rate, releve()))
        self.assertEqual(self.joue(rate, rate, rate)[1], 3)
        self.assertEqual(self.joue(*[releve(cinq="?")] * 3)[1], 3)

    def test_compte_jamais_utilise(self):
        r = releve(); r["comptes"][0]["usage"] = None
        self.assertIsNone(self.joue(r, r))


if __name__ == "__main__":
    unittest.main()
