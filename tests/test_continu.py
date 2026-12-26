"""La séance continue : prolongée sans coupure, soumise à la garde, et vraiment arrêtée quand quelqu'un ferme."""
import importlib.machinery, importlib.util, unittest
from pathlib import Path

CHEMIN = str(Path(__file__).resolve().parent.parent / "serveur/continu/maison-continu")
lecteur = importlib.machinery.SourceFileLoader("continu", CHEMIN)
K = importlib.util.module_from_spec(importlib.util.spec_from_loader("continu", lecteur))
import sys; sys.dont_write_bytecode, avant = True, sys.dont_write_bytecode
lecteur.exec_module(K); sys.dont_write_bytecode = avant


class Faux:
    def __init__(self): self.ouvert, self.voulu, self.maj, self.garde, self.accepte, self.redemarre, self.pendant, self.faits = False, True, False, False, True, True, None, []
    def actif(self): return self.ouvert
    def demande(self): return self.voulu
    def en_maj(self): return self.maj
    def garde_a_ferme(self, depuis): return self.garde
    def ferme(self): self.voulu = self.ouvert = False      # « maison fermer »
    def _pendant(self):
        if self.pendant: self.pendant()
    def ouvre(self): self._pendant(); self.faits.append("ouvre"); self.ouvert = self.accepte; return self.accepte, "ouverte" if self.accepte else "refusée : 95 %"
    def prolonge(self): self._pendant(); self.faits.append("prolonge"); return self.redemarre
    def coupe(self): self.faits.append("coupe"); self.ouvert = False
    def journal(self, t): pass
    def salon(self, t): self.faits.append("salon")


class Continu(unittest.TestCase):
    def setUp(self): self.s, self.t = Faux(), 1_000_000; self.e = K.passe({}, self.s, self.t)
    def apres(self, secondes): self.t += secondes; self.e = K.passe(self.e, self.s, self.t)

    def test_ouvre_puis_prolonge_sans_fermer(self):
        for _ in range(180): self.apres(60)
        self.assertEqual(self.s.faits, ["ouvre", "prolonge", "prolonge", "prolonge"])

    def test_fermeture_demandee_ne_rouvre_jamais(self):
        # Le redémarrage du serveur n'est pas visible d'un contrôle : seule la demande, sur disque, compte.
        self.s.ferme()
        for _ in range(180): self.apres(60)
        self.assertEqual(self.s.faits, ["ouvre"])

    def test_fermeture_demandee_pendant_le_repos(self):
        self.s.ouvert, self.s.garde = False, True; self.apres(60); self.s.ferme(); self.apres(7200)
        self.assertEqual(self.s.faits, ["ouvre", "salon"])

    def test_fermeture_demandee_pendant_un_controle(self):
        self.s.pendant = self.s.ferme
        self.s.ouvert = False; self.apres(60); self.assertFalse(self.s.ouvert); self.assertEqual(self.s.faits[-1], "coupe")
        self.s.ouvert = self.s.voulu = True; self.apres(K.PROLONGE); self.assertFalse(self.s.ouvert)

    def test_fermee_par_la_garde(self):
        self.s.ouvert, self.s.garde = False, True
        self.apres(60); self.apres(3500); self.assertEqual(self.s.faits, ["ouvre", "salon"])
        self.s.accepte = False; self.apres(200); self.apres(60); self.assertEqual(self.s.faits.count("ouvre"), 2)
        self.s.accepte = True; self.apres(300); self.assertTrue(self.s.ouvert)

    def test_redemarrage_panne_et_mise_a_jour_rouvrent(self):
        self.s.ouvert = False; self.apres(60); self.assertTrue(self.s.ouvert)
        self.s.ouvert, self.s.maj = False, True; self.apres(60); self.assertFalse(self.s.ouvert)
        self.s.maj = False; self.apres(60); self.assertTrue(self.s.ouvert)

    def test_jamais_ouverte_sans_garde(self):
        self.s.redemarre = False; self.apres(K.PROLONGE); self.assertFalse(self.s.ouvert)

    def test_seule_une_demande_d_arret_retire_la_demande(self):
        texte = (Path(__file__).resolve().parent.parent / "serveur/demarrer.sh").read_text()
        self.assertIn(f"CONTINU={K.DEMANDE}\n", texte)
        self.assertIn('  fermer) rm -f "$CONTINU"; ferme ;;', texte)
        self.assertIn('    rm -f "$CONTINU"; ferme || true', texte)
        self.assertIn("  echeance) ferme ;;", texte)
        self.assertIn("ExecStart=/usr/local/sbin/maison echeance", texte)


if __name__ == "__main__":
    unittest.main()
