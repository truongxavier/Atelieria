"""La séance continue : prolongée sans coupure, soumise à la garde, et vraiment arrêtée quand quelqu'un ferme."""
import importlib.machinery, importlib.util, unittest
from pathlib import Path

CHEMIN = str(Path(__file__).resolve().parent.parent / "serveur/continu/maison-continu")
lecteur = importlib.machinery.SourceFileLoader("continu", CHEMIN)
K = importlib.util.module_from_spec(importlib.util.spec_from_loader("continu", lecteur))
import sys; sys.dont_write_bytecode, avant = True, sys.dont_write_bytecode
lecteur.exec_module(K); sys.dont_write_bytecode = avant


class Faux:
    def __init__(self): self.ouvert, self.boot, self.maj, self.garde, self.accepte, self.faits, self.redemarre = False, "a", False, False, True, [], True
    def actif(self): return self.ouvert
    def demarrage(self): return self.boot
    def en_maj(self): return self.maj
    def garde_a_ferme(self, depuis): return self.garde
    def ouvre(self): self.faits.append("ouvre"); self.ouvert = self.accepte; return self.accepte, "ouverte" if self.accepte else "refusée : 95 %"
    def prolonge(self): self.faits.append("prolonge"); return self.redemarre
    def ferme(self): self.faits.append("ferme"); self.ouvert = False
    def journal(self, t): pass
    def salon(self, t): self.faits.append("salon")


class Continu(unittest.TestCase):
    def setUp(self): self.s, self.t = Faux(), 1_000_000; self.e = K.passe({}, self.s, self.t)
    def apres(self, secondes): self.t += secondes; self.e = K.passe(self.e, self.s, self.t); return self.e

    def test_ouvre_puis_prolonge_sans_fermer(self):
        for _ in range(180): self.apres(60)
        self.assertEqual(self.s.faits, ["ouvre", "prolonge", "prolonge", "prolonge"])

    def test_fermee_par_quelqu_un(self):
        self.s.ouvert = False
        self.assertIsNone(self.apres(60)); self.assertEqual(self.s.faits, ["ouvre", "salon"])

    def test_fermee_par_la_garde(self):
        self.s.ouvert, self.s.garde = False, True
        self.apres(60); self.apres(3500); self.assertEqual(self.s.faits, ["ouvre", "salon"])
        self.s.accepte = False; self.apres(200); self.apres(60); self.assertEqual(self.s.faits.count("ouvre"), 2)
        self.s.accepte = True; self.apres(300); self.assertTrue(self.s.ouvert)

    def test_redemarrage_et_mise_a_jour_rouvrent(self):
        self.s.ouvert, self.s.boot = False, "b"; self.apres(60); self.assertTrue(self.s.ouvert)
        self.s.ouvert, self.s.maj = False, True; self.apres(60); self.assertFalse(self.s.ouvert)
        self.s.maj = False; self.apres(60); self.assertTrue(self.s.ouvert); self.assertNotIn("salon", self.s.faits)

    def test_controle_en_panne_puis_repris(self):
        self.s.ouvert = False; self.apres(4000); self.assertTrue(self.s.ouvert)

    def test_jamais_ouverte_sans_garde(self):
        self.s.redemarre = False; self.apres(K.PROLONGE); self.assertFalse(self.s.ouvert); self.assertIsNotNone(self.e)


if __name__ == "__main__":
    unittest.main()
