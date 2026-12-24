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
        t = Mock(return_value={"model": "fictif", "choices": [
            {"message": {"content": "serveur"}, "finish_reason": "stop"}]})
        resultat = d.agent(d.DISTANT, 0, t)
        self.assertTrue(resultat["correct"])
        self.assertEqual(resultat["modele"], "fictif")
        self.assertEqual(json.loads(t.call_args.args[0].data)["model"], "openrouter/free")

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
