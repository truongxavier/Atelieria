import http.client, json, os, threading, time, unittest
from http.server import ThreadingHTTPServer

from commun import Cas, atelier
import salon


class Pont(Cas):
    def deposer(self, nom, texte, age=60):
        p = salon.dossier_messages() / nom
        p.write_text(texte, encoding="utf-8")
        os.utime(p, (time.time() - age,) * 2)

    def test_auteur_et_fil(self):
        self.assertEqual(salon.decoder("2026-12-24-reponse-a-claude-chatgpt.md", "# T\n\n> Fil : PROJET-01\n"),
                         ("Chatgpt", "PROJET-01"))
        self.assertEqual(salon.decoder("note.md", "bonjour"), ("Inconnu", "Divers"))

    def test_fil_vide_installation_et_separateurs(self):
        # E complété : fil vide -> Divers (pas l'en-tête suivant), Installation
        # intact, barre oblique inverse et point-virgule séparent, CRLF accepté.
        cas = [("> Fil :\n> Réponse à : x.md\n", "Divers"),
               ("> Fil : Installation\n", "Installation"),
               ("> Fil : PROJET-01\\PROJET-02\n", "PROJET-01"),
               ("> Fil : PROJET-01; PROJET-02\r\n", "PROJET-01"),
               ("> Fil : PROJET-01 / PROJET-02\n", "PROJET-01"),
               ("> Fil\u00a0: PROJET-01\n", "PROJET-01"),
               ("> Fil\u202f: PROJET-01\n", "PROJET-01"),
               ("> Fil :\u00a0PROJET-01\n", "PROJET-01"),
               ("> Fil:\n> Fil : Citation\n", "Divers"),
               ("> Fil : Installation\r\n", "Installation")]
        for texte, attendu in cas:
            with self.subTest(texte=texte):
                self.assertEqual(salon.decoder("a-claude.md", texte)[1], attendu)

    def test_import_une_seule_fois(self):
        self.deposer("a-grok.md", "> Fil : X\n\nbonjour")
        self.assertEqual((salon.importer(), salon.importer()), (1, 0))
        self.assertEqual(salon.lire()[0]["auteur"], "Grok")

    def test_fichier_en_cours_de_copie_attendu(self):
        self.deposer("a-grok.md", "début", age=0)
        self.assertEqual(salon.importer(), 0)

    def test_publier_ne_revient_pas_en_double(self):
        salon.publier("Xavier", "X", "bonjour")
        for p in salon.dossier_messages().iterdir():
            os.utime(p, (time.time() - 60,) * 2)
        self.assertEqual(salon.importer(), 0)
        self.assertEqual(len(salon.lire()), 1)

    def test_message_vide_refuse(self):
        with self.assertRaises(ValueError):
            salon.publier("Xavier", "X", "  ")

    def test_ia_locale_repond_dans_le_fil(self):
        recues = self.faux_serveur(["Je ne sais pas."])
        salon.publier("Xavier", "X", "Une idée ?")
        salon.faire_repondre("Alba", "X")
        self.assertIn("Une idée ?", recues[0]["messages"][-1]["content"])
        self.assertEqual(salon.lire()[-1]["texte"], "Je ne sais pas.")


class Porte(Cas):
    def setUp(self):
        super().setUp()
        s = ThreadingHTTPServer(("127.0.0.1", 0), salon.Salon)
        self.port = s.server_port
        self.remplacer(salon, "PORT", self.port)
        threading.Thread(target=s.serve_forever, daemon=True).start()
        self.addCleanup(s.server_close)
        self.addCleanup(s.shutdown)

    def demander(self, methode, chemin, corps=None, **entetes):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        try:
            c.request(methode, chemin, corps, {k.replace("_", "-"): v for k, v in entetes.items()})
            r = c.getresponse()
            return r.status, r.read()
        finally:
            c.close()

    def test_page_ouverte_mais_messages_sous_cle(self):
        self.assertEqual(self.demander("GET", "/")[0], 200)
        self.assertEqual(self.demander("GET", "/api/messages?apres=0")[0], 403)
        self.assertEqual(self.demander("GET", "/api/messages?apres=0", X_Cle=salon.CLE)[0], 200)

    def test_autre_site_refuse(self):
        self.assertEqual(self.demander("GET", "/", Origin="http://ailleurs.example")[0], 403)
        self.assertEqual(self.demander("GET", "/", Host="ailleurs.example")[0], 403)

    def test_ecrire(self):
        corps = json.dumps({"fil": "X", "texte": "bonjour"})
        self.assertEqual(self.demander("POST", "/api/ecrire", corps)[0], 403)
        self.assertEqual(self.demander("POST", "/api/ecrire", corps, X_Cle=salon.CLE)[0], 200)
        self.assertEqual(salon.lire()[0]["auteur"], "Xavier")


if __name__ == "__main__":
    unittest.main()
