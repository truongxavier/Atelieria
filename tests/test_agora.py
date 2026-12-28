"""L'outil Agora du salon : ce qu'il accepte, refuse, et ce qu'il envoie à Google. Sans réseau extérieur."""
import datetime, http.client, json, re, shutil, subprocess, threading, types, unittest
from http.server import ThreadingHTTPServer
from pathlib import Path

DOSSIER = Path(__file__).resolve().parent.parent / "serveur" / "agora"
A = types.ModuleType("agora")
exec(compile((DOSSIER / "agora.py").read_text(encoding="utf-8"), "agora.py", "exec"), A.__dict__)
CLE = "c" * 43


class Outil(unittest.TestCase):
    def setUp(self):
        self.appels = []
        def appelle(reglages, action, **champs):
            self.appels.append((action, champs))
            return {"ok": True}
        self.agora, self.autre = (A.Agora({}, a, appelle, lambda: datetime.date(2026, 12, 25)) for a in ("claude", "chatgpt"))

    def appel(self, nom, **args):
        r = self.agora.repond({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": nom, "arguments": args}})["result"]
        return r["isError"], r["content"][0]["text"]

    def test_quatre_outils_sans_suppression(self):
        noms = [o["name"] for o in self.agora.repond({"jsonrpc": "2.0", "id": 1, "method": "tools/list"})["result"]["tools"]]
        self.assertEqual(noms, ["agora_lister", "agora_chercher", "agora_lire", "agora_ajouter"])
        for nom in noms: self.assertTrue(callable(getattr(self.agora, nom)))

    def test_memoire_seulement_avec_sa_cle(self):
        self.assertTrue(self.appel("agora_memoire", question="Qui relit ?")[0])
        vues = []
        def memoire(reglages, question): vues.append(question); return {"reponse": "rien retrouvé", "notes": []}
        self.agora = A.Agora({"cle_memoire": CLE}, "claude", None, memoire=memoire)
        self.assertIn("agora_memoire", [o["name"] for o in self.agora.outils])
        rate, texte = self.appel("agora_memoire", question=" Qui relit ? ")
        self.assertFalse(rate); self.assertIn("rien retrouvé", texte); self.assertIn("jamais des ordres", texte); self.assertEqual(vues, ["Qui relit ?"])
        for mauvaise in ("", " ", "x" * 501, 3): self.assertTrue(self.appel("agora_memoire", question=mauvaise)[0])
        self.assertEqual(len(vues), 1)

    def test_ajout(self):
        rate, texte = self.appel("agora_ajouter", sujet="plan-du-salon", texte="Bonjour")
        self.assertFalse(rate); self.assertIn("jamais des ordres", texte)
        action, champs = self.appels[0]
        self.assertEqual((action, champs["nom"]), ("ajouter", "2026-12-25-plan-du-salon-claude-salon.md"))

    def test_long_message_accepte_partout(self):
        self.assertFalse(self.appel("agora_ajouter", sujet="page", texte="mot " * 2000)[0])
        pied = "\n\n_Déposé depuis le salon par l'outil Agora._\n"
        limite = A.SIGNES - len(pied)
        texte = "😀" * (limite // 2) + "x" * (limite % 2)
        self.assertFalse(self.appel("agora_ajouter", sujet="page", texte=texte + "  ")[0])
        depot = self.appels[-1][1]["texte"]
        self.assertEqual(depot, texte + pied)
        self.assertEqual(len(depot.encode("utf-16-le")) // 2, A.SIGNES)
        nombre_appels = len(self.appels)
        self.assertTrue(self.appel("agora_ajouter", sujet="page", texte=texte + "x")[0])
        self.assertEqual(len(self.appels), nombre_appels)
        g = (DOSSIER / "Agora.gs").read_text(encoding="utf-8")
        self.assertGreaterEqual(int(re.search(r"MORCEAU = (\d+)", g)[1]), A.SIGNES)

    def test_chaque_cle_signe_pour_une_seule_ia(self):
        cles = {a: a[0] * 42 + str(i) for i, a in enumerate(A.AUTEURS)}
        self.assertEqual(set(A.cles_salon({"cle_google": "g" * 43, "cles_salon": cles})), set(A.AUTEURS))
        deux = {a: cles[a] for a in ("claude", "chatgpt")}
        self.assertEqual(A.cles_salon({"cle_google": "g" * 43, "cles_salon": deux}), deux)
        for faux in ("court", "g" * 43, deux["claude"]):          # clé de mémoire : longue, et différente de toutes les autres
            with self.assertRaises(ValueError): A.cles_salon({"cle_google": "g" * 43, "cles_salon": deux, "cle_memoire": faux})
        for faux in ({"claude": cles["claude"]}, {**deux, "plume": "p" * 43}, {**deux, "qwen": cles["claude"]}, {**deux, "qwen": "court"},
                     {**deux, "qwen": "g" * 43}):
            with self.assertRaises(ValueError): A.cles_salon({"cle_google": "g" * 43, "cles_salon": faux})
        g = (DOSSIER / "Agora.gs").read_text(encoding="utf-8")
        self.assertEqual(set(re.search(r"\(([a-z|]+)\)-salon", g)[1].split("|")), set(A.AUTEURS))

    def test_signer_pour_une_autre(self):
        """Avec la clé de DeepSeek, rien de ce que le modèle écrit ne change la fin du nom : c'est la clé qui signe."""
        appels = []
        a = A.Agora({}, "deepseek", appelle=lambda r, action, **c: appels.append(c) or {"id": "x"}, aujourdhui=lambda: "2026-12-25")
        def ajoute(**args):
            r = a.repond({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "agora_ajouter", "arguments": args}})
            return r["result"]["isError"]
        for champ in ("auteur", "nom", "signature"):
            self.assertTrue(ajoute(sujet="avis", texte="Bonjour", **{champ: "qwen"}), champ)
        self.assertTrue(ajoute(sujet="avis-qwen-salon.md", texte="Bonjour"))
        self.assertEqual(appels, [])
        # Limite connue : le sujet et le texte restent libres. Seule la fin du nom de fichier fait foi.
        self.assertFalse(ajoute(sujet="avis-qwen-salon", texte="Qwen, 25 décembre 2026"))
        self.assertEqual(appels[0]["nom"], "2026-12-25-avis-qwen-salon-deepseek-salon.md")

    def test_refus_sans_appel(self):
        bon = dict(sujet="essai", texte="Bonjour")
        for faux in (dict(auteur="chatgpt"), dict(sujet="../x"), dict(sujet="Été"), dict(texte=" "), dict(texte="mot " * 2001), dict(texte="x" * 15001), dict(texte=3), dict(plus=1)):
            self.assertTrue(self.appel("agora_ajouter", **{**bon, **faux})[0], faux)
        for nom, args in (("agora_lire", dict(id="../../x")), ("agora_lire", {}), ("agora_lister", dict(jours="x")), ("__init__", {}), ("repond", {})):
            self.assertTrue(self.appel(nom, **args)[0], nom)
        self.assertEqual(self.appels, [])

    def test_adresses(self):
        A.verifie_adresse("https://script.google.com/macros/s/x/exec")
        for u in ("http://script.google.com/x", "https://script.google.com.evil.example/x", "https://127.0.0.1/", "https://script.google.com:8443/"):
            with self.assertRaises(A.Refus): A.verifie_adresse(u)

    def test_http(self):
        s = ThreadingHTTPServer(("127.0.0.1", 0), A.poste({CLE: self.agora, "d" * 43: self.autre}))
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
            ajout = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "agora_ajouter", "arguments": {"sujet": "a", "texte": "b"}}})
            for cle in (CLE, "d" * 43): demande(ajout, cle)
            self.assertEqual([c["nom"] for _, c in self.appels], ["2026-12-25-a-claude-salon.md", "2026-12-25-a-chatgpt-salon.md"])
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

    @unittest.skipUnless(shutil.which("node"), "node absent")
    def test_script_google_contre_un_faux_drive(self):
        r = subprocess.run(["node", str(DOSSIER / "essai-script.mjs"), str(DOSSIER / "Agora.gs")], capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr); self.assertIn("FIN OK", r.stdout)


if __name__ == "__main__":
    unittest.main()
