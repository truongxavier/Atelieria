import json
import unittest
from unittest.mock import Mock

from confrontation import CAS, LOCAUX, mesurer


def reponse(label):
    return {"done": True, "message": {"content": label}}


class Confrontation(unittest.TestCase):
    def test_sans_modele(self):
        t = Mock()
        r = mesurer("regles", LOCAUX[:2], 0, t)
        t.assert_not_called()
        self.assertEqual(r["non_evalues"], 0)

    def test_volume_et_contexte(self):
        for mode, n in [("simple", 12), ("selectif", 20), ("double", 24)]:
            t = Mock(return_value=reponse("invalide"))
            r = mesurer(mode, LOCAUX[:2], 24, t)
            self.assertEqual(t.call_count, n)
            self.assertEqual(r["bilan"], {"abstention": len(CAS)})
            for appel in t.call_args_list:
                req = appel.args[0]
                self.assertEqual(req.host, "127.0.0.1:11435")
                self.assertEqual(len(json.loads(req.data)["messages"]), 2)

    def test_avis_divergents(self):
        t = Mock(side_effect=[reponse("serveur"), reponse("code")])
        r = mesurer("double", LOCAUX[:2], 3, t)
        self.assertEqual(r["bilan"], {"abstention": 1})
        self.assertEqual(t.call_count, 2)

    def test_deux_erreurs_identiques(self):
        r = mesurer("double", LOCAUX[:2], 2, Mock(return_value=reponse("code")))
        self.assertEqual(r["bilan"], {"erreur": 1})

    def test_panne_sans_relance(self):
        t = Mock(side_effect=[reponse("serveur"), TimeoutError])
        r = mesurer("double", LOCAUX[:2], 24, t)
        self.assertEqual(r["non_evalues"], len(CAS))
        self.assertEqual(t.call_count, 2)
        self.assertTrue(r["appels"][-1]["erreur"])

    def test_interdits(self):
        for paire in [(LOCAUX[0], "openrouter/free"), (LOCAUX[0], LOCAUX[0])]:
            with self.assertRaises(ValueError):
                mesurer("double", paire, 24)
