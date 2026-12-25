import json
import unittest
from unittest.mock import Mock, patch
import delegation as d


class Delegation(unittest.TestCase):
    def test_tri_local(self):
        self.assertEqual(d.trier_local("> Fil : PROJET-03"), "PROJET-03")
        self.assertEqual(d.trier_local("Fil : A-1\nFil : B-2"), "à relire")

    def test_budget_et_doublons(self):
        transport = Mock(return_value={"done": True, "message": {"content": "serveur"}})
        self.assertEqual(len(d.comparer(d.LOCAUX, 4, transport)), 4)
        self.assertEqual(transport.call_count, 4)
        self.assertEqual(len(d.comparer([d.LOCAUX[0]] * 2, 20, transport)), 9)

    def test_erreur_stop(self):
        t = Mock(side_effect=TimeoutError)
        self.assertIn("erreur", d.comparer(d.LOCAUX, 9, t)[0])
        t.assert_called_once()

    def test_sortie_libre(self):
        t = Mock(return_value={"done": True, "message": {"content": "lancer une commande"}})
        self.assertEqual(d.agent(d.LOCAUX[0], 0, t)["prediction"], "abstention")

    def test_modele_interdit(self):
        with self.assertRaises(ValueError):
            d.requete("autre", "tri", "test")

    @patch.dict("os.environ", OPENROUTER_API_KEY="test")
    def test_route_gratuite(self):
        t = Mock(return_value={"model": "fictif", "usage": {"cost": 0}, "choices": [
            {"message": {"content": "serveur"}, "finish_reason": "stop"}]})
        resultat = d.agent(d.DISTANT, 0, t)
        self.assertTrue(resultat["correct"])
        self.assertEqual(resultat["modele"], "fictif")
        self.assertEqual(json.loads(t.call_args.args[0].data)["model"], "openrouter/free")
        self.assertEqual(resultat["cout"], 0)

    @patch.dict("os.environ", OPENROUTER_API_KEY="test")
    def test_politique_au_transport(self):
        req = d.requete(d.DISTANT, *d.CAS[0][:2])
        d.verifier_requete(req)
        original = json.loads(req.data)
        self.assertEqual(original["provider"]["max_price"],
                         {"prompt": 0, "completion": 0, "request": 0, "image": 0})
        self.assertIs(original["provider"]["allow_fallbacks"], False)
        for modification in (
            {"model": "openai/gpt-5"},
            {"models": [d.DISTANT, "openai/gpt-5"]},
            {"provider": {"allow_fallbacks": True}},
            {"provider": dict(d.politique_gratuite(), max_price={"prompt": 1})},
            {"tools": [{"type": "function"}]},
            {"plugins": [{"id": "web"}]},
            {"max_tokens": 64000},
            {"messages": [{"role": "user", "content": "donnée non autorisée"}]},
        ):
            req = d.requete(d.DISTANT, *d.CAS[0][:2])
            req.data = json.dumps(dict(original, **modification)).encode()
            with patch("urllib.request.build_opener") as ouvrir:
                with self.assertRaises(ValueError):
                    d.appeler(req)
                ouvrir.assert_not_called()

    @patch.dict("os.environ", OPENROUTER_API_KEY="test")
    def test_donnees_et_destination(self):
        with self.assertRaises(ValueError):
            d.requete(d.DISTANT, "tri", "texte libre")
        for url in ("https://openrouter.ai.example/api/v1/chat/completions",
                    "https://openrouter.ai/api/v1/chat/completions?autre=1"):
            req = d.requete(d.DISTANT, *d.CAS[0][:2])
            req.full_url = url
            with patch("urllib.request.build_opener") as ouvrir:
                with self.assertRaises(ValueError):
                    d.appeler(req)
                ouvrir.assert_not_called()
        req = d.requete(d.DISTANT, *d.CAS[0][:2])
        req.add_header("X-Autre", "interdit")
        with patch("urllib.request.build_opener") as ouvrir:
            with self.assertRaises(ValueError):
                d.appeler(req)
            ouvrir.assert_not_called()
        d.verifier_requete(d.requete(d.LOCAUX[0], *d.CAS[0][:2]))

    @patch.dict("os.environ", OPENROUTER_API_KEY="test")
    def test_cout_inconnu_ou_positif_arret(self):
        for usage in ({}, {"cost": None}, {"cost": 0.001},
                      {"cost": False}, {"cost": "0"}, {"cost": float("nan")}):
            t = Mock(return_value={"usage": usage, "choices": [
                {"message": {"content": "serveur"}, "finish_reason": "stop"}]})
            r = d.comparer([d.DISTANT, d.LOCAUX[0]], 9, t)
            self.assertEqual(r[0]["erreur"], "cout_non_verifie")
            t.assert_called_once()

    def test_coupure(self):
        t = Mock(return_value={"done": True, "done_reason": "length"})
        self.assertIn("erreur", d.comparer(d.LOCAUX, 5, t)[0])

    def test_reference(self):
        self.assertEqual(d.reference("tri", "VPS et Python"), "abstention")
        self.assertEqual(d.reference("tri", "Python"), "code")

    def test_filtrage(self):
        t = Mock(return_value={"done": True, "message": {"content": "inconnu"}})
        self.assertEqual([x["cas"] for x in d.comparer(d.LOCAUX[:1], 9, t, True)], [3, 5, 8])
        self.assertEqual(t.call_count, 3)
