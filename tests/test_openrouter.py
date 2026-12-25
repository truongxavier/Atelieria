import unittest

from serveur.openrouter.gratuits import gratuits, preparer


class Catalogue(unittest.TestCase):
    def setUp(self):
        self.nom = "exemple/modele:free"
        self.modele = {"id": self.nom, "pricing": {"prompt": "0", "completion": "0.0"},
                       "architecture": {"input_modalities": ["text"], "output_modalities": ["text"]}}

    def test_references(self):
        for nom in ("exemple/modele", "~exemple/alias:free", "openrouter/free",
                    "scaledown/toolcall:free", "exemple/modele:free:online"):
            self.assertEqual(gratuits([dict(self.modele, id=nom)]), [])

    def test_prix(self):
        for prix in ({"prompt": "0"}, {"completion": "0"}, {"prompt": "-1", "completion": "0"},
                     {"prompt": "0", "completion": "?", "request": "0"},
                     {"prompt": "0", "completion": "0", "request": "0.000000001"}):
            with self.assertRaises(ValueError):
                preparer(self.nom, "Bonjour", [dict(self.modele, pricing=prix)])

    def test_doublon(self):
        with self.assertRaises(ValueError):
            gratuits([self.modele, self.modele])

    def test_texte(self):
        self.modele["architecture"]["output_modalities"] = ["audio"]
        self.assertEqual(gratuits([self.modele]), [])

    def test_requete(self):
        r = preparer(self.nom, "Bonjour", [self.modele])
        self.assertEqual(r["messages"], [{"role": "user", "content": "Bonjour"}])
        self.assertFalse(r["provider"]["allow_fallbacks"])
        self.assertEqual(r["provider"]["max_price"], dict(prompt=0, completion=0, request=0))
        self.assertNotIn("tools", r)

    def test_refus(self):
        for texte in (" ", "a" * 4001, None):
            with self.assertRaises(ValueError):
                preparer(self.nom, texte, [self.modele])
        with self.assertRaises(ValueError):
            preparer(self.nom, "Bonjour", [])

    def test_quota(self):
        import sqlite3
        from serveur.openrouter.gratuits import reserver
        base = sqlite3.connect(":memory:")
        self.addCleanup(base.close)
        for n in range(50):
            reserver(base, n // 20 * 60)
            if n == 19:
                with self.assertRaises(ValueError):
                    reserver(base, 59)
        with self.assertRaises(ValueError):
            reserver(base, 80000)
        reserver(base, 86400)

    def test_pont(self):
        import sqlite3
        from serveur.openrouter.gratuits import consulter
        base = sqlite3.connect(":memory:")
        self.addCleanup(base.close)
        appels = []
        def simuler(requete):
            appels.append(requete)
            return {"model": self.nom, "choices": [{"message": {"content": "Réponse"}}]}
        def essai(etats):
            return consulter(self.nom, "Bonjour", base, transport=simuler,
                             seance_ouverte=iter(etats).__next__, lire=lambda: [self.modele])
        for etats in ([False], [True, False], [True, True, False]):
            with self.assertRaises(ValueError):
                essai(etats)
        self.assertEqual(len(appels), 1)
        self.assertEqual(essai([True]*3), {"modele": self.nom, "texte": "Réponse"})

    def test_transport(self):
        import json
        import sqlite3
        from unittest.mock import patch
        from serveur.openrouter.gratuits import demander
        base = sqlite3.connect(":memory:")
        self.addCleanup(base.close)
        args = dict(seance_ouverte=lambda: True, lire_cle=lambda: "x"*30)
        with patch("http.client.HTTPSConnection") as https:
            connexion = https.return_value
            reponse = connexion.getresponse.return_value
            reponse.status = 200
            reponse.read.side_effect = [
                json.dumps({"data": [self.modele]}).encode(),
                json.dumps({"model": self.nom, "choices": [{"message": {"content": "ok"}}]}).encode(),
                json.dumps({"data": [self.modele]}).encode()]
            self.assertEqual(demander(self.nom, "Bonjour", base, **args)["texte"], "ok")
            get, post = connexion.request.call_args_list
            self.assertEqual(get.args, ("GET", "/api/v1/models"))
            self.assertEqual(post.args[:2], ("POST", "/api/v1/chat/completions"))
            self.assertNotIn("x"*30, post.args[2])
            with self.assertRaises(ValueError):
                demander("autre/modele", "Bonjour", base, **args)
            self.assertEqual(connexion.request.call_count, 3)
