import unittest

from serveur.openrouter.gratuits import gratuits, preparer, verifier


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
        self.assertEqual(r["provider"]["max_price"], dict(prompt=0, completion=0, request=0, image=0))
        self.assertNotIn("tools", r)
        self.assertEqual(r["max_tokens"], 4096)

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
            return {"model": self.nom, "choices": [{"finish_reason": "stop", "message": {"content": "Réponse"}}]}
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
                json.dumps({"model": self.nom, "choices": [{"finish_reason": "stop", "message": {"content": "ok"}}]}).encode(),
                json.dumps({"data": [self.modele]}).encode()]
            self.assertEqual(demander(self.nom, "Bonjour", base, **args)["texte"], "ok")
            get, post = connexion.request.call_args_list
            self.assertEqual(get.args, ("GET", "/api/v1/models"))
            self.assertEqual(post.args[:2], ("POST", "/api/v1/chat/completions"))
            self.assertNotIn("x"*30, post.args[2])
            with self.assertRaises(ValueError):
                demander("autre/modele", "Bonjour", base, **args)
            self.assertEqual(connexion.request.call_count, 3)

    def test_fiches_incompletes(self):
        self.assertEqual(gratuits([None, {}, {"id": "a/b:free"},
                                   dict(self.modele, id="a/c:free", pricing=None),
                                   self.modele]), [self.nom])

    def test_reponse_coupee(self):
        for contenu in ("phrase cou", "", None):
            choix = {"finish_reason": "length", "message": {"content": contenu}}
            with self.assertRaisesRegex(ValueError, "coupée"):
                verifier(self.nom, None, {"model": self.nom, "choices": [choix]})

    def test_nom_et_cout(self):
        canonique = "exemple/modele-20261225"
        choix = {"finish_reason": "stop", "message": {"content": "ok"}}
        r = {"model": canonique, "choices": [choix], "usage": {"cost": 0}}
        self.assertEqual(verifier(self.nom, canonique, r)["modele"], self.nom)
        for invalide in ([], dict(r, choices=[]), dict(r, model="autre"),
                         dict(r, model=None), dict(r, usage={"cost": "0.01"}),
                         dict(r, usage={"cost": "?"}), dict(r, choices=[{}])):
            with self.assertRaises(ValueError):
                verifier(self.nom, canonique, invalide)

    def test_pas_de_troncature_locale(self):
        choix = {"finish_reason": "stop", "message": {"content": "a"*8001}}
        with self.assertRaisesRegex(ValueError, "trop longue"):
            verifier(self.nom, None, {"model": self.nom, "choices": [choix]})


class Relais(unittest.TestCase):
    def test_seance(self):
        from unittest.mock import patch
        from serveur.openrouter import relais
        demande = dict(date="2026-01-01T00:00:00Z", texte="auto Bonjour")
        with patch.object(relais, "MODELES", {"test": "a/b:free"}), patch.object(relais, "ouverte", return_value=True), patch.object(relais.gratuits, "catalogue", return_value=[]) as lire, \
             patch.object(relais.gratuits, "gratuits", return_value=["a/b:free"]), \
             patch.object(relais.gratuits, "demander", return_value={"texte": "ok"}) as appel, \
             patch.object(relais.time, "time", return_value=1767225601):
            self.assertIn("hors séance", relais.traiter(demande, 1767225601, None, None))
            lire.assert_not_called()
            self.assertEqual(relais.traiter(dict(demande, texte="liste"), 1767225600, None, None), "a/b:free")
            appel.assert_not_called()
            self.assertIn("ok", relais.traiter(demande, 1767225600, None, None))
            self.assertEqual(appel.call_args.args[:2], ("a/b:free", "Bonjour"))
            for texte in ("Bonjour", "bonjour, ça va ?", "Auto Salut", "a/b:free Salut"):
                relais.traiter(dict(demande, texte=texte), 1767225600, None, None)
                attendu = "Salut" if texte.endswith("Salut") else texte
                self.assertEqual(appel.call_args.args[:2], ("a/b:free", attendu))
            appel.reset_mock()
            for texte in ("auto", "a/b:free", "  "):
                self.assertEqual(relais.traiter(dict(demande, texte=texte), 1767225600, None, None),
                                 "Question absente.")
            self.assertEqual(relais.traiter(dict(demande, texte="Liste"), 1767225600, None, None), "a/b:free")
            appel.assert_not_called()

    def test_groupes_de_seance(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from unittest.mock import patch
        from serveur.openrouter import relais
        with TemporaryDirectory() as dossier, patch.object(relais, "GROUPES", Path(dossier)), \
                patch.object(relais, "DEBUT", Path(dossier) / "debut"):
            relais.DEBUT.write_text("123\n")
            for unite in ("agentes-runner.service", "maison-garde.service"):
                self.assertFalse(relais.ouverte(123))
                fichier = relais.GROUPES / unite / "cgroup.events"
                fichier.parent.mkdir()
                fichier.write_text("populated 1\nfrozen 0\n")
            self.assertTrue(relais.ouverte(123))
            self.assertFalse(relais.ouverte(124))
            fichier.write_text("populated 0\nfrozen 0\n")
            self.assertFalse(relais.ouverte(123))

    def test_delai_et_reprise(self):
        import os
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from unittest.mock import patch
        from serveur.openrouter import relais
        with TemporaryDirectory() as dossier, patch.object(relais, "ouverte", return_value=True), \
                patch.object(relais, "DELAI", 1.5):
            faux = Path(dossier) / "faux.py"
            pid = Path(dossier) / "pid"
            faux.write_text("""import sys, os, time
from pathlib import Path
if sys.stdin.read() == 'lent':
    Path(__file__).with_name('pid').write_text(str(os.getpid()))
    time.sleep(30)
print('ok')
""")
            with patch.object(relais, "__file__", str(faux)):
                self.assertIn("Délai", relais.appel(b"lent", 123).decode())
                with self.assertRaises(ProcessLookupError):
                    os.kill(int(pid.read_text()), 0)
                self.assertEqual(relais.appel(b"vite", 123).strip(), b"ok")

    def test_refus_et_selection(self):
        from unittest.mock import patch
        from serveur.openrouter import relais
        g = relais.gratuits
        def pose(texte):
            return relais.traiter(dict(date="2026-01-01T00:00:00Z", texte=texte), 1, None, None)
        with patch.object(relais, "ouverte", return_value=True), patch.object(g, "catalogue", return_value=[]), \
                patch.object(g, "gratuits", return_value=list(relais.MODELES.values()) + ["autre/x:free"]), \
                patch.object(g, "demander") as appel:
            self.assertNotIn("autre", pose("liste"))
            self.assertIn("hors sélection", pose("autre/x:free test"))
            appel.assert_not_called()
            appel.side_effect = g.Refus(404, b"private data policy abc")
            self.assertIn("confidentialité", pose("Gemma bonjour"))
            self.assertEqual(appel.call_count, 1)
            self.assertEqual(appel.call_args.args[0], relais.MODELES["gemma26"])
            for texte in ("auto bonjour", "Auto, bonjour", "bonjour"):
                appel.reset_mock()
                appel.side_effect = [g.Refus(429), {"texte": "ok"}]
                self.assertIn("ok", pose(texte))
                a, b = appel.call_args_list
                self.assertNotEqual(a.args[0], b.args[0])
                self.assertEqual((a.args[1], b.args[1]), ("bonjour", "bonjour"))
            appel.reset_mock()
            appel.side_effect = g.Refus(429)
            self.assertIn("saturé", pose("bonjour"))
            self.assertEqual(appel.call_count, 2)
            appel.reset_mock()
            self.assertIn("saturé", pose("Flint, bonjour"))
            self.assertEqual([a.args[:2] for a in appel.call_args_list], [(relais.MODELES["flint"], "bonjour")])
            for erreur in (TimeoutError(), ValueError("texte privé"), g.Refus(401)):
                appel.reset_mock()
                appel.side_effect = erreur
                self.assertNotIn("privé", pose("auto bonjour"))
                self.assertEqual(appel.call_count, 1)

    def test_corps_refus_jamais_recopie(self):
        from unittest.mock import patch
        from serveur.openrouter import gratuits as g
        with patch("http.client.HTTPSConnection") as https:
            reponse = https.return_value.getresponse.return_value
            reponse.status = 404
            reponse.read.return_value = b"No endpoints matching your data policy - prive"
            with self.assertRaises(g.Refus) as e:
                g._envoyer({}, "x"*30)
            self.assertIn("confidentialité", str(e.exception))
            self.assertNotIn("prive", str(e.exception))
