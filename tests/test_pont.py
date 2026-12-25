"""Le pont entre l'Agora et le salon : ce qu'il montre, dépose, refuse, et ce qu'il reprend après une panne. Sans réseau."""
import json, types, unittest
from pathlib import Path

CHEMIN = Path(__file__).resolve().parent.parent / "serveur" / "pont" / "pont.py"
P = types.ModuleType("pont")
exec(compile(CHEMIN.read_text(encoding="utf-8"), "pont.py", "exec"), P.__dict__)


class Pont(unittest.TestCase):
    def setUp(self):
        self.fichiers, self.fil, self.deposes, self.cles, self.disque = [], [], [], set(), {}
        self.panne_google = self.panne_salon = None
        self.pont = self.neuf()

    def neuf(self):
        """Un pont relancé : il ne sait que ce qui est sur le disque."""
        return P.Pont("canal", "xavier", self.agora, self.salon, json.loads(json.dumps(self.disque)), self.garde)

    def garde(self, etat):
        self.disque = json.loads(json.dumps(etat))

    def agora(self, action, **c):
        if self.panne_google: raise P.Panne(self.panne_google)
        if action == "lister": return {"messages": self.fichiers[::-1][:50], "autres": max(0, len(self.fichiers) - 50)}
        if action == "lire": return {"texte": f"texte de {c['id']} pour @agenta", "suite": None}
        if c["nom"] in [n for n, _ in self.deposes]: raise P.Panne("ce nom existe déjà")
        self.deposes.append((c["nom"], c["texte"]))

    def salon(self, methode, chemin, corps=None):
        if self.panne_salon: raise P.Panne(self.panne_salon)
        if methode == "POST":
            if corps["idempotency_key"] not in self.cles:
                self.cles.add(corps["idempotency_key"])
                self.parle(corps["text"], "app", "pont", corps.get("sender"))
            return {"message": self.fil[-1]}
        apres = chemin.split("after=")[1].split("&")[0]
        return {"messages": [m for m in self.fil if m["id"] > apres]}

    def parle(self, texte, genre="person", qui="xavier", de=None):
        self.fil.append({"id": f"0000-{len(self.fil):012}", "author": {"type": genre, "id": qui}, "text": texte, "sender": de,
                         "created_at": "2026-12-25T15:00:00.000Z"})

    def fichier(self, nom, lisible=True):
        self.fichiers.append({"id": f"f{len(self.fichiers)}", "nom": f"2026-12-25-{nom}.md", "lisible": lisible})

    def passe(self):
        notes = []; self.pont.passe(notes.append); return notes

    def vus(self): return [(m["sender"], m["text"]) for m in self.fil if m["sender"]]

    def test_long_message_coupe_en_le_disant(self):
        pont = self.neuf()
        pont.agora = lambda action, **c: {"texte": "x" * 14000, "suite": None}
        t = pont.contenu({"id": "a", "lisible": True})
        self.assertTrue(t.endswith("dans le Drive.)_") and len(t) < 7700)
        pont.agora = lambda action, **c: {"texte": "court", "suite": None}
        self.assertEqual(pont.contenu({"id": "a", "lisible": True}), "court")

    def test_agora_vers_salon(self):
        self.fichier("ancien-plume"); self.assertEqual(self.passe(), [])
        self.assertEqual(self.vus(), [])            # l'historique n'est pas recopié
        for n in ("avis-grok", "avis-agenta-claude-salon", "relecture-plume-suite", "bilan-chatgpt"): self.fichier(n)
        self.fichier("feuille-gemini", lisible=False)
        self.passe(); self.passe()
        self.assertEqual([d for d, _ in self.vus()], ["Grok", "auteur non indiqué", "ChatGPT", "Gemini"])
        self.assertIn("texte de f1 pour agenta", self.vus()[0][1])   # personne n'est appelé
        self.assertIn("ne se lit pas ici", self.vus()[3][1])

    def test_par_petits_lots(self):
        self.passe()
        for i in range(P.PAR_PASSAGE + 3): self.fichier(f"n{i}-plume")
        self.passe(); self.assertEqual(len(self.vus()), P.PAR_PASSAGE)
        self.passe(); self.assertEqual(len(self.vus()), P.PAR_PASSAGE + 3)

    def test_retard_annonce(self):
        def annonces(): return [m["text"] for m in self.fil if "a pris du retard" in m["text"]]
        for i in range(60): self.fichier(f"ancien{i}-plume")
        self.passe(); self.fichier("neuf-grok"); self.passe()
        self.assertEqual(annonces(), [])            # plus de 50 messages en deux jours, mais aucun manqué
        for i in range(55): self.fichier(f"panne{i}-plume")
        self.panne_salon = "le salon ne répond pas"; self.passe(); self.panne_salon = None
        for _ in range(8): self.passe()
        self.assertEqual(len(annonces()), 1); self.assertIn("jusqu'à 66", annonces()[0])
        self.assertEqual(len(self.vus()), 1 + 50)

    def test_salon_vers_agora(self):
        self.parle("@plume ancienne question"); self.passe()
        self.parle("@Plume et @grok, que pensez-vous du plan ?"); self.parle("sans destinataire")
        self.parle("@plume", "agent-exterieur", "autre"); self.parle("@agenta @claude bonjour, moi@grok.com")
        self.assertEqual(self.passe(), []); self.passe()
        self.assertEqual(len(self.deposes), 1)
        nom, texte = self.deposes[0]
        self.assertRegex(nom, r"^\d{4}-\d{2}-\d{2}-[a-z0-9]+(-[a-z0-9]+)*-(claude|chatgpt)-salon\.md$")   # règle du script Google
        self.assertIn("demande-plume-grok", nom); self.assertIn("que pensez-vous du plan", texte); self.assertIn("pas Claude", texte)
        self.assertIsNone(P.auteur(nom))            # la demande ne revient pas dans le salon

    def test_dictee(self):
        for dit, compris in (("Plume tu me reçois ?", "@plume tu me reçois ?"), ("Grok, ton avis", "@grok ton avis"),
                             ("Perplexité : cherche", "@perplexity cherche"), ("Open Router bonjour", "@openrouter bonjour"),
                             ("@plume bonjour", "@plume bonjour"), ("Plumes et encre", "Plumes et encre"), ("", "")):
            self.assertEqual(P.adresse(dit), compris)
        self.passe(); self.parle("Plume tu me reçois ?"); self.parle("Bonjour à tous"); self.passe(); self.passe()
        self.assertEqual(len(self.deposes), 1); self.assertIn("tu me reçois ?", self.deposes[0][1])
        self.assertEqual(sum("je ne sais pas à qui" in m["text"] for m in self.fil), 1)

    def test_seul_xavier_depose(self):
        self.passe(); self.parle("@plume bonjour", "person", "inconnu"); self.passe()
        self.assertEqual(self.deposes, [])

    def test_refus(self):
        self.passe()
        self.parle("@plume " + "mot " * 2000); self.parle("@plume voici agi_abcdef")
        self.passe()
        self.assertEqual(self.deposes, [])
        self.assertEqual(sum("Pas déposé" in m["text"] for m in self.fil), 2)

    def test_emojis_comptes_comme_google(self):
        self.passe()
        self.parle("@plume " + "😀" * 7500); self.parle("@plume " + "😀" * 7000)      # le premier serait refusé par Google
        for _ in range(2): self.assertEqual(self.passe(), [])
        self.assertEqual((sum("Pas déposé" in m["text"] for m in self.fil), len(self.deposes)), (1, 1))
        self.assertLessEqual(len(self.deposes[0][1].encode("utf-16-le")) // 2, P.SIGNES)

    def test_reprise(self):
        self.passe(); self.parle("@plume une question"); self.fichier("avis-grok")
        self.panne_google = "Google ne répond pas"; self.assertEqual(len(self.passe()), 2)
        self.panne_google = None; self.pont = self.neuf(); self.passe()
        self.assertEqual((len(self.deposes), len(self.vus())), (1, 1))
        # Déposé, puis coupé avant de l'avoir noté : ni second dépôt, ni second message.
        self.parle("@grok une autre"); avant = json.loads(json.dumps(self.disque))
        self.passe(); fil = len(self.fil)
        self.disque = avant; self.pont = self.neuf(); self.assertEqual(self.passe(), [])
        self.assertEqual((len(self.deposes), len(self.fil)), (2, fil))

    def test_message_illisible_ne_bloque_pas(self):
        self.passe(); self.fichier("casse-plume"); self.fichier("bon-grok")
        vrai = self.pont.agora
        def agora(action, **c):
            if action == "lire" and c["id"] == "f0": raise P.Panne("échec chez Google")
            return vrai(action, **c)
        self.pont.agora = agora
        for _ in range(P.ESSAIS - 1): self.passe()
        self.assertEqual(self.vus(), [])
        self.passe(); self.assertEqual([d for d, _ in self.vus()], ["Plume", "Grok"])

    def test_arret_si_une_ia_est_dans_le_canal(self):
        self.passe(); self.parle("Bonjour", "agent", "a")
        with self.assertRaises(SystemExit) as e: self.passe()
        self.assertEqual(e.exception.code, 3)

    def test_dix_demandes_lentes(self):
        from unittest.mock import patch
        self.passe()
        for i in range(10):
            self.parle(f"@openrouter question {i}")
        self.fichier("temoin-plume")
        with patch.object(P, "gratuit", return_value="Délai dépassé.") as appel:
            for i in range(10):
                self.assertEqual(self.passe(), [])
                self.assertEqual(appel.call_count, i+1)
                self.assertIn("Plume", [nom for nom, _ in self.vus()])
                self.pont = self.neuf()
            self.assertEqual([a.args[0] for a in appel.call_args_list], [f"question {i}" for i in range(10)])

    def test_une_question_par_passage(self):
        from unittest.mock import patch
        self.passe()
        self.parle("Open Router, bonjour")
        self.parle("@openrouter suite")
        with patch.object(P, "gratuit", return_value="ok") as appel:
            self.passe()
            self.assertEqual(appel.call_count, 1)
            self.passe()
            self.assertEqual(appel.call_count, 2)

    def test_commande(self):
        from unittest.mock import patch
        self.passe()
        with patch.object(P, "gratuit", return_value="avis") as envoi:
            self.parle("@openrouter auto autre", qui="autre")
            self.parle("@openrouter auto sk-" + "z"*24)
            self.parle("@openrouter auto avis de @plume")
            self.passe()
            self.pont = self.neuf()
            self.passe()
            envoi.assert_called_once_with("auto avis de @plume", "2026-12-25T15:00:00.000Z")
            self.assertFalse(self.deposes)
            self.assertIn(("OpenRouter", "avis"), self.vus())


if __name__ == "__main__":
    unittest.main()
