"""L'outil Agora du salon : ce qu'il accepte, refuse, et ce qu'il envoie à Google. Sans réseau extérieur."""
import datetime, http.client, json, re, threading, types, unittest
from http.server import ThreadingHTTPServer
from pathlib import Path

DOSSIER = Path(__file__).resolve().parent.parent / "serveur" / "agora"
A = types.ModuleType("agora")
exec(compile((DOSSIER / "agora.py").read_text(encoding="utf-8"), "agora.py", "exec"), A.__dict__)
CLE = "c" * 40


class Outil(unittest.TestCase):
    def setUp(self):
        self.appels = []
        def appelle(reglages, action, **champs):
            self.appels.append((action, champs))
            return {"ok": True}
        self.jour = datetime.date(2026, 12, 25)
        self.agora = A.Agora({}, appelle, lambda: self.jour)

    def appel(self, nom, **args):
        r = self.agora.repond({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": nom, "arguments": args}})["result"]
        return r["isError"], r["content"][0]["text"]

    def test_quatre_outils_sans_suppression(self):
        noms = [o["name"] for o in self.agora.repond({"jsonrpc": "2.0", "id": 1, "method": "tools/list"})["result"]["tools"]]
        self.assertEqual(noms, ["agora_lister", "agora_chercher", "agora_lire", "agora_ajouter"])
        for nom in noms: self.assertTrue(callable(getattr(self.agora, nom)))

    def test_ajout(self):
        self.assertFalse(self.appel("agora_ajouter", auteur="chatgpt", sujet="plan-du-salon", texte="Bonjour")[0])
        action, champs = self.appels[0]
        self.assertEqual((action, champs["nom"]), ("ajouter", "2026-12-25-plan-du-salon-chatgpt-salon.md"))
        self.assertIn("auteur déclaré : chatgpt", champs["texte"])

    def test_refus_sans_appel(self):
        bon = dict(auteur="claude", sujet="essai", texte="Bonjour")
        for faux in (dict(auteur="plume"), dict(sujet="../x"), dict(sujet="Été"), dict(texte=" "), dict(texte="mot " * 201), dict(texte=3), dict(plus=1)):
            self.assertTrue(self.appel("agora_ajouter", **{**bon, **faux})[0], faux)
        for nom, args in (("agora_lire", dict(id="../../x")), ("agora_lire", {}), ("agora_lister", dict(jours="x")), ("__init__", {}), ("repond", {})):
            self.assertTrue(self.appel(nom, **args)[0], nom)
        self.assertEqual(self.appels, [])

    def test_plafond_par_jour(self):
        for _ in range(A.PAR_JOUR): self.assertFalse(self.appel("agora_ajouter", auteur="claude", sujet="a", texte="b")[0])
        self.assertTrue(self.appel("agora_ajouter", auteur="claude", sujet="a", texte="b")[0])
        self.jour += datetime.timedelta(days=1)
        self.assertFalse(self.appel("agora_ajouter", auteur="claude", sujet="a", texte="b")[0])

    def test_adresses(self):
        A.verifie_adresse("https://script.google.com/macros/s/x/exec")
        for u in ("http://script.google.com/x", "https://script.google.com.evil.example/x", "https://127.0.0.1/", "https://script.google.com:8443/"):
            with self.assertRaises(A.Refus): A.verifie_adresse(u)

    def test_http(self):
        s = ThreadingHTTPServer(("127.0.0.1", 0), A.poste(self.agora, CLE))
        threading.Thread(target=s.serve_forever, daemon=True).start()
        def demande(corps, cle=CLE, methode="POST"):
            c = http.client.HTTPConnection(*s.server_address, timeout=5)
            c.request(methode, "/", corps, {"Authorization": f"Bearer {cle}"})
            r = c.getresponse(); b = r.read(); c.close()
            return r.status, b
        ini = json.dumps({"jsonrpc": "2.0", "id": 0, "method": "initialize", "params": {"protocolVersion": "2025-03-26"}})
        try:
            self.assertEqual(json.loads(demande(ini)[1])["result"]["protocolVersion"], "2025-03-26")
            self.assertEqual(demande(ini, "faux")[0], 401)
            self.assertEqual(demande("pas du json")[0], 400)
            self.assertEqual(demande("x" * 100_001)[0], 400)
            self.assertEqual(demande(None, methode="GET")[0], 405)
            self.assertEqual(demande('{"jsonrpc":"2.0","method":"notifications/initialized"}'), (202, b""))
        finally:
            s.shutdown(); s.server_close()

    def test_script_google_sans_secret_ni_effacement(self):
        g = (DOSSIER / "Agora.gs").read_text(encoding="utf-8")
        self.assertIn("'IDENTIFIANT_DU_DOSSIER'", g); self.assertIn("'EMPREINTE_DE_LA_CLE'", g)
        self.assertIsNone(re.search(r"setTrashed|removeFile|setContent|setSharing|addEditor|addViewer|moveTo|setName|UrlFetchApp", g))


if __name__ == "__main__":
    unittest.main()
