"""Défauts constatés, pas encore corrigés : ces tests DOIVENT échouer aujourd'hui.

Quand une correction est acceptée, retirer « expectedFailure » du test concerné.
"""
import socket, threading, time, unittest
from unittest import mock

from commun import Cas, atelier, exemple
import salon


class DefautsConnus(Cas):
    @unittest.expectedFailure
    def test_redemarrage_rate_perd_le_tableau(self):
        """Le deuxième redémarrage échoue : l'essai déjà fait doit rester dans le résultat."""
        self.remplacer(atelier, "attendre_serveur", lambda *a: "faux")
        self.remplacer(atelier, "un_essai", lambda *a, **k: ("réussi", 1))
        self.remplacer(atelier, "docker", mock.Mock(side_effect=[mock.Mock(returncode=0)] +
                                                    [mock.Mock(returncode=1)] * 9))
        f = exemple("fiche-02-code.json") | {"redemarrer": True}
        try:
            corps = atelier.jouer_code(f, mock.Mock(), time.monotonic() + 60)
        except atelier.Panne:
            corps = ""
        self.assertIn("réussi", corps)

    @unittest.expectedFailure
    def test_reponse_coupee_est_une_panne(self):
        """Le serveur meurt au milieu de sa réponse : ce doit être une Panne, pas un plantage."""
        s = socket.create_server(("127.0.0.1", 0))
        self.addCleanup(s.close)

        def couper():
            c, _ = s.accept()
            c.recv(4096)
            c.sendall(b"HTTP/1.1 200 OK\r\nContent-Length: 500\r\n\r\n{")
            c.close()

        threading.Thread(target=couper, daemon=True).start()
        self.remplacer(atelier, "URL", f"http://127.0.0.1:{s.getsockname()[1]}")
        try:
            atelier.appeler("/api/version")
        except atelier.Panne:
            return
        except Exception as e:
            self.fail(f"{type(e).__name__} non prévue")

    def test_duree_de_chargement_du_modele_enregistree(self):
        self.remplacer(atelier, "appeler", lambda *a: {"message": {"content": "x"}, "load_duration": 7})
        r = atelier.demander("qwen3.5:4b", [], 1, False, time.monotonic() + 9)
        self.assertEqual(r["chargement_ns"], 7)
        # Absent ne vaut pas zéro : « déjà chargé » et « non mesuré » diffèrent.
        self.remplacer(atelier, "appeler", lambda *a: {"message": {"content": "x"}})
        r = atelier.demander("qwen3.5:4b", [], 1, False, time.monotonic() + 9)
        self.assertIsNone(r["chargement_ns"])

    @unittest.expectedFailure
    def test_deux_fils_separes_par_une_virgule(self):
        self.assertEqual(salon.decoder("a-claude.md", "> Fil : PROJET-01, PROJET-02\n")[1], "PROJET-01")


if __name__ == "__main__":
    unittest.main()
