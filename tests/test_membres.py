"""Relais des membres gratuits, devant un faux fournisseur. Aucun appel à Internet."""
import contextlib, http.client, importlib.util, io, json, sys, tempfile, threading, unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

DOSSIER = Path(__file__).resolve().parents[1] / "serveur" / "openrouter"
sys.path.insert(0, str(DOSSIER))
spec = importlib.util.spec_from_file_location("membres", DOSSIER / "membres.py")
membres = importlib.util.module_from_spec(spec)
spec.loader.exec_module(membres)

GEMMA, CLE, LOCALE = "google/gemma-4-26b-a4b-it:free", "cle-openrouter-factice-0123456789", "l" * 43
FLUX = (b': OPENROUTER PROCESSING\n\n', b'data: {"choices":[{"delta":{"content":"Bonjour"}}]}\n\n',
        b'data: {"choices":[{"delta":{},"finish_reason":"stop"}],"usage":{"prompt_tokens":3,"cost":%s}}\n\n', b'data: [DONE]\n\n')


def fiche(prix="0"):
    return {"id": GEMMA, "pricing": {"prompt": prix, "completion": "0"},
            "architecture": {"input_modalities": ["text"], "output_modalities": ["text"]}}


class Faux(BaseHTTPRequestHandler):
    def log_message(self, *a): pass

    def do_POST(self):
        recu = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.server.recus.append((self.headers["Authorization"], recu))
        statut = self.server.statuts.pop(0) if self.server.statuts else 200
        self.send_response(statut)
        self.end_headers()
        if statut != 200:
            return self.wfile.write(b'{"error":{"message":"detail prive"}}')
        for m in self.server.flux:
            self.wfile.write(m.replace(b"%s", self.server.cout))


class Membres(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.faux = self.lance(ThreadingHTTPServer(("127.0.0.1", 0), Faux))
        self.faux.recus, self.faux.statuts, self.faux.cout, self.faux.flux = [], [], b"0", FLUX
        self.heure, self.fiches, self.siestes = 1_000_000, [fiche()], []
        self.relais = membres.Relais(CLE, Path(d.name) / "quota.db", catalogue=lambda: self.fiches,
                                     connexion=lambda: http.client.HTTPConnection(*self.faux.server_address, timeout=5),
                                     dort=self.siestes.append, horloge=lambda: self.heure)
        guichet = type("G", (membres.Guichet,), {"relais": self.relais, "cle_locale": LOCALE})
        self.port = self.lance(ThreadingHTTPServer(("127.0.0.1", 0), guichet)).server_address
        self.journal = io.StringIO()
        c = contextlib.redirect_stdout(self.journal)
        c.__enter__()
        self.addCleanup(c.__exit__, None, None, None)

    def lance(self, s):
        threading.Thread(target=s.serve_forever, daemon=True).start()
        self.addCleanup(s.server_close)
        self.addCleanup(s.shutdown)
        return s

    def appelle(self, corps=None, cle=LOCALE, chemin="/v1/chat/completions", methode="POST"):
        c = http.client.HTTPConnection(*self.port, timeout=10)
        corps = {"model": GEMMA, "messages": [{"role": "user", "content": "motsecret"}]} | (corps or {})
        c.request(methode, chemin, json.dumps(corps), {"Authorization": "Bearer " + cle})
        r = c.getresponse()
        rendu = r.status, r.read(), r.headers
        c.close()
        return rendu

    def test_flux_transmis_et_demande_refaite(self):
        s, texte, _ = self.appelle({"provider": {"data_collection": "allow"}, "models": ["payant"], "plugins": [1],
                                    "max_tokens": 99999, "tools": [{"type": "function"}]})
        self.assertEqual((s, texte), (200, b"".join(FLUX).replace(b"%s", b"0")))
        cle, recu = self.faux.recus[0]
        self.assertEqual(cle, "Bearer " + CLE)
        self.assertEqual(set(recu), {"model", "messages", "max_tokens", "stream", "stream_options", "provider"})
        self.assertEqual(recu["provider"], {"allow_fallbacks": False, "data_collection": "deny",
                                            "max_price": dict(prompt=0, completion=0, request=0, image=0)})
        self.assertEqual(recu["max_tokens"], membres.SORTIE_MAX)
        self.assertNotIn("motsecret", self.journal.getvalue())
        self.assertNotIn(CLE, self.journal.getvalue())

    def test_conversation_seule_et_rien_de_prive(self):
        self.appelle({"messages": [{"role": "system", "content": "outils du salon"},
                                   {"role": "user", "content": [{"type": "text", "text": "voir [ici](https://a.b1.ts.net/org/x?m=1) et sk-" + "a" * 30},
                                                                {"type": "image_url", "image_url": {"url": "data:image"}}]},
                                   {"role": "tool", "content": "résultat"}, {"role": "assistant", "content": None}]})
        m = self.faux.recus[0][1]["messages"]
        self.assertEqual([x["role"] for x in m], ["system", "user"])
        self.assertIn("Tu es Gemma", m[0]["content"])
        self.assertEqual(m[1]["content"], "voir [ici]([masqué]) et [masqué]")

    def test_historique_court(self):
        self.appelle({"messages": [{"role": "user", "content": "vieux\n\n" * 2000 + "la demande"}]})
        t = self.faux.recus[0][1]["messages"][-1]["content"]
        self.assertTrue(t.endswith("la demande") and t.startswith("vieux") and len(t) <= membres.HISTORIQUE, t[:20])
        self.appelle({"messages": [{"role": "user", "content": "x" * 9000}]})
        self.assertEqual(self.faux.recus[1][1]["messages"][-1]["content"], "x" * membres.HISTORIQUE)

    def test_flux_coupe_ou_muet_finit_proprement(self):
        for flux, attendu in ((FLUX[:2], "Réponse coupée"), (FLUX[:1], "pas réussi"), (FLUX[:1] + FLUX[3:], "pas réussi")):
            self.faux.flux = flux
            s, texte, _ = self.appelle()
            self.assertEqual(s, 200)
            self.assertIn(attendu, texte.decode())
            self.assertIn('"finish_reason": "stop"', texte.decode())
            self.assertEqual(texte.count(b"[DONE]"), 1)

    def test_trop_long(self):
        avant, membres.DUREE = membres.DUREE, 0
        self.addCleanup(setattr, membres, "DUREE", avant)
        self.assertIn("pas réussi", self.appelle()[1].decode())

    def test_cle_locale(self):
        self.assertEqual(self.appelle(cle="autre")[0], 401)
        self.assertEqual(self.appelle(cle="é")[0], 401)
        self.assertEqual(self.appelle(cle=CLE, methode="GET", chemin="/v1/models")[0], 401)
        self.assertEqual(self.faux.recus, [])

    def test_modele_hors_liste(self):
        for m in ("openai/gpt-5", "google/gemma-4-26b-a4b-it", None, ["x"]):
            self.assertEqual(self.appelle({"model": m})[0], 400)
        self.assertEqual(self.faux.recus, [])

    def test_modele_devenu_payant(self):
        self.fiches = [fiche("0.0000001")]
        s, texte, _ = self.appelle()
        self.assertEqual(s, 400)
        self.assertIn("plus gratuit", texte.decode())
        self.assertEqual(self.faux.recus, [])

    def test_prix_reverifie(self):
        self.assertEqual(self.appelle()[0], 200)
        self.fiches = []
        self.heure += membres.FRAICHEUR + 1
        self.assertEqual(self.appelle()[0], 400)

    def test_cout_annonce_arrete_tout(self):
        self.faux.cout = b"0.00001"
        self.appelle()
        s, texte, _ = self.appelle()
        self.assertEqual((s, len(self.faux.recus)), (400, 1))
        self.assertIn("coût non nul", texte.decode())

    def test_sature_un_second_essai(self):
        self.faux.statuts = [429]
        self.assertEqual(self.appelle()[0], 200)
        self.assertEqual((len(self.faux.recus), self.siestes), (2, [0, 4]))

    def test_sature_deux_fois_le_dit_sans_reprise_du_salon(self):
        self.faux.statuts = [429, 429]
        s, texte, entetes = self.appelle()
        self.assertEqual((s, entetes["x-should-retry"]), (400, "false"))
        self.assertIn("saturé", texte.decode())
        self.assertNotIn("detail prive", texte.decode())

    def test_autre_refus_sans_second_essai(self):
        self.faux.statuts = [404]
        self.assertEqual(self.appelle()[0], 400)
        self.assertEqual(len(self.faux.recus), 1)

    def test_limite_du_jour(self):
        for _ in range(50):
            self.assertEqual(self.appelle()[0], 200)
            self.heure += 61
        s, texte, _ = self.appelle()
        self.assertEqual((s, len(self.faux.recus)), (400, 50))
        self.assertIn("limite gratuite", texte.decode())

    def test_liste_des_modeles(self):
        s, texte, _ = self.appelle(methode="GET", chemin="/v1/models")
        self.assertEqual((s, {m["id"] for m in json.loads(texte)["data"]}), (200, set(membres.MODELES)))


if __name__ == "__main__":
    unittest.main()
