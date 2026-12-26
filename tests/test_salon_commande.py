"""La commande « salon » : jeton propre à chaque compte, lecture sans trou, attente bornée. Faux salon, sans réseau."""
import importlib.util, os, tempfile, unittest
from pathlib import Path

CHEMIN = Path(__file__).resolve().parent.parent / "serveur/salon/salon.py"
spec = importlib.util.spec_from_file_location("salon_commande", CHEMIN)
S = importlib.util.module_from_spec(spec)
spec.loader.exec_module(S)


class Commande(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory(); self.addCleanup(t.cleanup)
        self.d = Path(t.name); self.fil, self.postes, self.temps = [], [], 0
        self.canaux = [{"id": "g", "name": "general", "can_post": True}, {"id": "a", "name": "agora", "can_post": False}]
        (self.d / "jeton").write_text("agi_fictif\n"); os.chmod(self.d / "jeton", 0o600); (self.d / "nom").write_text("Plume")
        self.s = S.Salon(self.d, self.appel, self.dort, lambda: self.temps)

    def appel(self, jeton, methode, chemin, corps=None):
        self.assertEqual(jeton, "agi_fictif")
        if chemin == "/channels": return {"channels": self.canaux}
        if methode == "POST": self.postes.append(corps); return {}
        q = dict(x.split("=") for x in chemin.split("?")[1].split("&")); n = int(q["limit"])
        return {"messages": [m for m in self.fil if m["id"] > q["after"]][:n] if "after" in q else self.fil[-n:]}

    def parle(self, nom="Truong", genre="person"):
        self.fil.append({"id": f"{len(self.fil):05}", "author": {"type": genre, "name": nom}, "text": f"m{len(self.fil)}",
                         "created_at": "2026-12-26T10:00:00Z"})

    def dort(self, s):
        self.temps += s
        if self.temps == 30: self.parle("Plume", "app")
        if self.temps == 60 and self.reponse: self.parle("DeepSeek", "agent")

    def test_neufs_sans_trou_ni_doublon(self):
        self.parle(); self.assertEqual(len(self.s.neufs()), 1)
        for _ in range(250): self.parle()
        self.assertEqual([m["text"] for m in self.s.neufs()], [f"m{i}" for i in range(1, 251)])
        self.assertEqual(self.s.neufs(), []); self.assertEqual(S.montre([]), "rien de neuf")

    def test_panne_entre_deux_pages_ne_perd_rien(self):
        self.parle(); self.s.neufs()
        for _ in range(250): self.parle()
        vrai, appels = self.s.appel, []
        def coupe(*a):
            appels.append(a)
            if len(appels) == 2: raise S.Panne("coupure")
            return vrai(*a)
        self.s.appel = coupe
        with self.assertRaises(S.Panne): self.s.neufs()
        self.assertEqual([m["text"] for m in self.s.neufs()], [f"m{i}" for i in range(1, 251)])

    def test_attendre(self):
        self.parle(); self.reponse = True
        self.assertEqual([m["author"]["name"] for m in self.s.attendre(10)], ["Plume", "DeepSeek"])
        self.assertEqual(self.temps, 60)                  # son propre message ne la réveille pas
        self.reponse = False
        self.s.attendre(1); self.assertEqual(self.temps, 120)

    def test_panne_pendant_attendre_ne_perd_rien(self):
        self.parle(); self.s.lire(); self.parle("Plume", "app")
        vrai, appels = self.s.appel, []
        def coupe(*a):
            appels.append(a)
            if len(appels) == 2: raise S.Panne("coupure")
            return vrai(*a)
        self.s.appel = coupe
        with self.assertRaises(S.Panne): self.s.attendre(10)
        self.assertEqual(self.s.vu(), "00000")
        self.assertEqual([m["text"] for m in self.s.neufs()], ["m1"])
        self.assertEqual(sorted(f.name for f in self.d.iterdir()), ["jeton", "nom", "verrou", "vu"])

    def test_deux_lectures_a_la_fois_sans_recul(self):
        self.parle(); self.s.lire(); self.parle()
        lente, vite, vrai = self.s, S.Salon(self.d, self.appel), self.s.appel
        def suspendue(*a):                # la seconde passe pendant que la première tient encore son lot
            m = vrai(*a); self.parle(); vite.neufs(); return m
        lente.appel = suspendue
        self.assertEqual([m["text"] for m in lente.neufs()], ["m1"])
        self.assertEqual((vite.vu(), vite.neufs()), ("00002", []))

    def test_page_repetee_ne_boucle_pas(self):
        self.parle(); self.s.lire()
        self.s.appel = lambda *a: {"messages": [self.fil[0]] * 100}
        with self.assertRaises(S.Panne): self.s.neufs()

    def test_dire(self):
        self.assertIn("general", self.s.dire(" @deepseek bonjour "))
        self.assertEqual((self.postes[0]["channel_id"], self.postes[0]["text"]), ("g", "@deepseek bonjour"))
        for mauvais in ("  ", "😀" * 4001):
            with self.assertRaises(S.Panne): self.s.dire(mauvais)
        self.canaux[1]["can_post"] = True
        with self.assertRaises(S.Panne): self.s.dire("où ?")
        self.assertEqual(len(self.postes), 1)

    def test_jeton_protege(self):
        os.chmod(self.d / "jeton", 0o644)
        with self.assertRaises(S.Panne): S.Salon(self.d, self.appel)
        (self.d / "jeton").unlink()
        with self.assertRaises(S.Panne): S.Salon(self.d, self.appel)

    def test_en_membre_session_gardee_puis_renouvelee(self):
        import json
        (self.d / "membre.json").write_text(json.dumps(dict(url="http://salon", email="e", password="p", espace="o", canal="c")))
        os.chmod(self.d / "membre.json", 0o600)
        vus, reponses = [], [(200, "s=1"), (201, "s=1"), (201, "s=1"), (401, "s=1"), (200, "s=2"), (201, "s=2"), (403, "s=2")]
        self.s.appel_membre = lambda url, chemin, corps, session: (vus.append((chemin.split("/")[0], corps, session)), reponses.pop(0))[1]
        for _ in range(3): self.s.dire("@deepseek bonjour")
        self.assertEqual([v[0] for v in vus], ["auth", "app", "app", "app", "auth", "app"])
        self.assertEqual((vus[5][1], vus[5][2]), ({"body": "@deepseek bonjour"}, "s=2"))
        self.assertEqual((self.d / "session").stat().st_mode & 0o777, 0o600)
        with self.assertRaisesRegex(S.Panne, "403"): self.s.dire("x")
        self.assertEqual(self.postes, [])
        os.chmod(self.d / "membre.json", 0o644)
        with self.assertRaisesRegex(S.Panne, "chmod 600"): self.s.dire("x")


if __name__ == "__main__":
    unittest.main()
