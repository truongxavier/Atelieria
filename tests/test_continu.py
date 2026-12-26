"""La séance continue : prolongée sans coupure, soumise à la garde, et vraiment arrêtée quand quelqu'un ferme."""
import importlib.machinery, importlib.util, unittest
from pathlib import Path

CHEMIN = str(Path(__file__).resolve().parent.parent / "serveur/continu/maison-continu")
lecteur = importlib.machinery.SourceFileLoader("continu", CHEMIN)
K = importlib.util.module_from_spec(importlib.util.spec_from_loader("continu", lecteur))
import sys; sys.dont_write_bytecode, avant = True, sys.dont_write_bytecode
lecteur.exec_module(K); sys.dont_write_bytecode = avant


class Faux:
    def __init__(self): self.ouvert, self.voulu, self.maj, self.garde, self.refuse, self.accepte, self.redemarre, self.pendant, self.faits = False, True, False, None, "Séance refusée : consommation illisible.", True, True, None, []
    def actif(self): return self.ouvert
    def demande(self): return self.voulu
    def en_maj(self): return self.maj
    def garde_a_ferme(self, depuis): return self.garde
    def refus(self): return self.refuse
    def ferme(self): self.voulu = self.ouvert = False      # « maison fermer »
    def _pendant(self):
        if self.pendant: self.pendant()
    def ouvre(self):
        self._pendant()
        if not self.voulu: return False, "Séance continue arrêtée"      # « maison armer continu » refuse
        self.faits.append("ouvre"); self.ouvert = self.accepte
        return self.accepte, "ouverte" if self.accepte else "refusée : 95 %"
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
        self.s.ouvert, self.s.garde = False, "95 % atteints"; self.apres(60); self.s.ferme(); self.apres(7200)
        self.assertEqual(self.s.faits, ["ouvre", "salon"])

    def test_fermeture_demandee_pendant_un_controle(self):
        self.s.pendant = self.s.ferme
        self.s.ouvert = False; self.apres(60); self.assertFalse(self.s.ouvert); self.assertEqual(self.s.faits.count("ouvre"), 1)
        self.s.ouvert = self.s.voulu = True; self.apres(K.PROLONGE); self.assertFalse(self.s.ouvert)

    def test_salon_muet_rouvre_des_la_relecture(self):
        self.s.ouvert, self.s.garde = False, "salon sans réponse depuis 10 minutes"
        for _ in range(5): self.apres(60)
        self.assertEqual(self.s.faits, ["ouvre"])           # toujours muet : aucune ouverture tentée
        self.s.refuse = None; self.apres(60); self.assertTrue(self.s.ouvert)
        self.assertNotIn("relire", self.e)

    def test_salon_revenu_mais_forfait_plein(self):
        """Le salon répond, un forfait bloque : la vraie raison est dite une fois, puis une heure de repos."""
        self.s.ouvert, self.s.garde = False, "salon sans réponse depuis 10 minutes"; self.apres(60)
        self.s.refuse = "Séance refusée : 95 % atteints."
        for _ in range(5): self.apres(60)
        self.assertEqual(self.s.faits, ["ouvre", "salon"]); self.assertEqual(self.e["raison"], self.s.refuse)
        self.apres(K.REPOS); self.assertTrue(self.s.ouvert)

    def test_refus_lu_de_la_garde(self):
        import types
        avant = K.commande
        def rend(code, texte):
            K.commande = lambda *c: types.SimpleNamespace(returncode=code, stdout=texte)
            return K.Systeme().refus()
        try:
            self.assertIsNone(rend(0, "")); self.assertIn(K.ILLISIBLE, rend(1, ""))
            self.assertEqual(rend(1, "Séance refusée : 95 % atteints.\n"), "Séance refusée : 95 % atteints.")
        finally: K.commande = avant
        texte = (Path(__file__).resolve().parent.parent / "serveur/demarrer.sh").read_text()
        self.assertIn(f'return "{K.ILLISIBLE}"', texte)

    def test_salon_muet_puis_fermeture_demandee(self):
        self.s.ouvert, self.s.garde = False, "salon sans réponse depuis 10 minutes"; self.apres(60)
        self.s.ferme(); self.s.refuse = None; self.apres(60); self.assertEqual(self.s.faits, ["ouvre"])

    def test_raison_lue_au_journal(self):
        import types
        avant = K.commande
        def journal(texte):
            K.commande = lambda *c: types.SimpleNamespace(returncode=0, stdout=texte)
            return K.Systeme().garde_a_ferme(0)
        try:
            self.assertIsNone(journal("démarrage réalisé\n"))
            self.assertEqual(journal("séance fermée par la garde : salon sans réponse depuis 10 minutes\nSéance fermée.\n"), "salon sans réponse depuis 10 minutes")
            self.assertEqual(journal("séance fermée par la garde : salon sans réponse depuis 10 minutes\nséance fermée par la garde : 95 % atteints\n"), "95 % atteints")
        finally: K.commande = avant
        texte = (Path(__file__).resolve().parent.parent / "serveur/demarrer.sh").read_text()
        self.assertIn(f'MUETTE = "{K.MUETTE}"', texte)       # les deux programmes disent la même chose
        self.assertIn(f'dis(f"{K.FERMETURE}{{raison}}")', texte)

    def test_fermee_par_la_garde(self):
        self.s.ouvert, self.s.garde = False, "consommation illisible"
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

    def test_armement_refuse_n_ouvre_pas(self):
        import types
        faits, avant = [], K.commande
        def fausse(*c): faits.append(c[1:]); return types.SimpleNamespace(returncode=4, stdout="Une séance est déjà autorisée.\n")
        K.commande = fausse
        try: self.assertEqual(K.Systeme().ouvre(), (False, "Une séance est déjà autorisée."))
        finally: K.commande = avant
        self.assertEqual(faits, [("armer", "continu")])

    def test_armer_continu_refuse_sans_demande(self):
        # Le vrai bloc « armer » de demarrer.sh, verrou et systemd remplacés, avec et sans demande sur le disque.
        import subprocess, tempfile
        texte = (Path(__file__).resolve().parent.parent / "serveur/demarrer.sh").read_text()
        bloc = texte[texte.index("  armer)\n"):texte.index("  ouvrir)\n")]
        with tempfile.TemporaryDirectory() as d:
            debut = f"CONTINU={d}/demande; ARMEE={d}/armee; VALIDITE=900; verrouille() {{ :; }}; hors_maj() {{ :; }}; lis() {{ boot=; fin=; }}; valide() {{ return 1; }}; maintenant() {{ echo 1; }}; systemctl() {{ echo inactive; }}\n"
            def armer(*a): return subprocess.run(["sh", "-c", debut + 'case "$1" in\n' + bloc + "esac", "maison", "armer", *a], capture_output=True).returncode
            armee = Path(d, "armee")
            self.assertEqual((armer("continu"), armee.exists()), (4, False))
            self.assertEqual((armer(), armee.exists()), (0, True)); armee.unlink()
            Path(d, "demande").touch(); self.assertEqual((armer("continu"), armee.exists()), (0, True))


if __name__ == "__main__":
    unittest.main()
