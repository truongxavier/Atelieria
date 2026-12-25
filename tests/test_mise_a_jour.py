"""La mise à jour du serveur : n'installe que le code fusionné et essayé. Sans réseau."""
import re, types, unittest
from pathlib import Path

SCRIPT = (Path(__file__).resolve().parent.parent / "serveur" / "demarrer.sh").read_text(encoding="utf-8")
SOURCE = re.search(r"maison-mise-a-jour <<'P'\n(.*?)\nP\n", SCRIPT, re.S)[1]
M = types.ModuleType("maj")
exec(compile(SOURCE, "maison-mise-a-jour", "exec"), M.__dict__)
MAIN, DERNIER, TETE, VIEUX = "a" * 40, "b" * 40, "c" * 40, "d" * 40
CODE = b"#!/bin/sh\necho ok\n"


class MiseAJour(unittest.TestCase):
    def setUp(self):
        depot = {"full_name": "truongxavier/Atelieria"}
        self.demande = {"number": 1, "merged_at": "2026-12-25", "base": {"ref": "main"},
                        "head": {"sha": TETE, "repo": depot}}
        self.essais = [{"name": n, "conclusion": "success", "app": {"slug": "github-actions"}} for n in ("tests", "essai")]
        self.rep = {
            "/commits/main": {"sha": MAIN},
            f"/commits?sha={MAIN}&path=serveur/demarrer.sh&per_page=1": [{"sha": DERNIER}],
            f"/compare/{VIEUX}...{DERNIER}": {"status": "ahead"},
            f"/commits/{DERNIER}/pulls": [self.demande],
            f"/commits/{TETE}/check-runs?per_page=100": {"check_runs": self.essais},
            f"/contents/serveur/demarrer.sh?ref={MAIN}": CODE,
            f"/contents/serveur/demarrer.sh?ref={TETE}": CODE,
        }

    def choisis(self, installe=VIEUX):
        return M.choisis(lambda chemin, brut=False: self.rep[chemin], installe)

    def refuse(self, texte):
        with self.assertRaisesRegex(M.Refus, texte):
            self.choisis()

    def test_code_fusionne_et_essaye(self):
        self.assertEqual(self.choisis(), (DERNIER, CODE))
        self.assertEqual(self.choisis(""), (DERNIER, CODE))

    def test_deja_a_jour(self):
        self.assertIsNone(self.choisis(DERNIER))

    def test_retour_en_arriere(self):
        self.rep[f"/compare/{VIEUX}...{DERNIER}"] = {"status": "behind"}
        self.refuse("suite")

    def test_envoi_direct_sur_main(self):
        self.rep[f"/commits/{DERNIER}/pulls"] = []
        self.refuse("demande fusionnée")

    def test_demande_non_fusionnee_ou_exterieure(self):
        self.demande["merged_at"] = None
        self.refuse("demande fusionnée")
        self.demande.update(merged_at="2026-12-25", head={"sha": TETE, "repo": {"full_name": "inconnu/Atelieria"}})
        self.refuse("demande fusionnée")
        self.demande["head"]["repo"] = None
        self.refuse("demande fusionnée")

    def test_essai_rate_absent_ou_en_cours(self):
        for etat in ("failure", None, "skipped"):
            self.essais[1]["conclusion"] = etat
            self.refuse("essai")
        del self.essais[1]
        self.refuse("essai")

    def test_essai_d_une_autre_application(self):
        self.essais[1]["app"]["slug"] = "autre"
        self.refuse("essai")

    def test_code_different_de_celui_essaye(self):
        self.rep[f"/contents/serveur/demarrer.sh?ref={MAIN}"] = CODE + b"rm -rf /\n"
        self.refuse("exactement")

    def test_identifiant_bizarre(self):
        self.rep["/commits/main"] = {"sha": "main; id"}
        self.refuse("identifiant")


if __name__ == "__main__":
    unittest.main()
