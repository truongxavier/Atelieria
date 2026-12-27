"""Relais des membres économiques, devant un faux fournisseur. Aucun appel à Internet."""
import contextlib, http.client, importlib.util, io, json, sys, tempfile, threading, time, unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

DOSSIER = Path(__file__).resolve().parents[1] / "serveur" / "openrouter"
sys.path.insert(0, str(DOSSIER))
spec = importlib.util.spec_from_file_location("membres", DOSSIER / "membres.py")
membres = importlib.util.module_from_spec(spec)
spec.loader.exec_module(membres)

DEEPSEEK, CLE, LOCALE = "deepseek/deepseek-v4.1-flash", "cle-openrouter-factice-0123456789", "l" * 43
FLUX = (b': OPENROUTER PROCESSING\n\n', b'data: {"choices":[{"delta":{"content":"Bonjour"}}]}\n\n',
        b'data: {"choices":[{"delta":{},"finish_reason":"stop"}],"usage":{"prompt_tokens":3,"cost":%s}}\n\n', b'data: [DONE]\n\n')


OUTILS = [{"type": "function", "function": {"name": n}} for n in ("ask_agent", "find_tools", "use_tool")]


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
        self.heure, self.siestes = 10_000_000, []
        self.relais = membres.Relais(CLE, Path(d.name) / "depenses.db",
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
        corps = {"model": DEEPSEEK, "messages": [{"role": "user", "content": "motsecret"}], "tools": OUTILS} | (corps or {})
        c.request(methode, chemin, json.dumps(corps), {"Authorization": "Bearer " + cle})
        r = c.getresponse()
        rendu = r.status, r.read(), r.headers
        c.close()
        return rendu

    def test_flux_transmis_et_demande_refaite(self):
        s, texte, _ = self.appelle({"provider": {"data_collection": "allow"}, "models": ["payant"], "plugins": [1],
                                    "max_tokens": 99999})
        self.assertEqual((s, texte), (200, b"".join(FLUX).replace(b"%s", b"0")))
        cle, recu = self.faux.recus[0]
        self.assertEqual(cle, "Bearer " + CLE)
        self.assertEqual(set(recu), {"model", "messages", "tools", "max_tokens", "reasoning", "stream", "stream_options", "provider"})
        self.assertEqual(recu["provider"], {"allow_fallbacks": True, "data_collection": "deny",
                                            "max_price": dict(prompt=0.15, completion=0.7, request=0, image=0)})
        self.assertEqual(recu["max_tokens"], membres.SORTIE_MAX)
        self.assertEqual([t["type"] for t in recu["tools"]], ["openrouter:web_search", "openrouter:web_fetch", "function", "function"])
        self.assertEqual([t["function"]["name"] for t in recu["tools"][2:]], ["use_tool", "find_tools"])
        self.assertIn("mémoire partagée", recu["messages"][0]["content"])
        self.assertNotIn("motsecret", self.journal.getvalue())
        self.assertNotIn(CLE, self.journal.getvalue())

    def test_conversation_seule_et_rien_de_prive(self):
        self.appelle({"messages": [{"role": "system", "content": "outils du salon"},
                                   {"role": "user", "content": [{"type": "text", "text": "voir [ici](https://a.b1.ts.net/org/x?m=1) et sk-" + "a" * 30},
                                                                {"type": "image_url", "image_url": {"url": "data:image"}}]},
                                   {"role": "assistant", "content": None}]})
        m = self.faux.recus[0][1]["messages"]
        self.assertEqual([x["role"] for x in m], ["system", "user"])
        self.assertIn("Tu es DeepSeek", m[0]["content"])
        self.assertEqual(m[1]["content"], "voir [ici]([masqué]) et [masqué]")

    def test_aller_retour_avec_l_agora(self):
        appel = [{"id": "a", "type": "function", "function": {"name": "use_tool", "arguments": "{}"}}]
        tour = [{"role": "assistant", "content": None, "tool_calls": appel}, {"role": "tool", "tool_call_id": "a", "content": "lu"}]
        self.appelle({"messages": [{"role": "user", "content": "q"}] + tour})
        recu = self.faux.recus[0][1]
        self.assertEqual([m["role"] for m in recu["messages"]], ["system", "user", "assistant", "tool"])
        self.assertEqual(recu["messages"][2]["tool_calls"], appel)
        self.appelle({"messages": [{"role": "user", "content": "q"}] + tour * membres.TOURS})
        self.assertEqual(len(self.faux.recus[1][1]["tools"]), 2)      # plus d'Agora : il faut conclure

    def test_appel_d_outil_n_est_pas_un_silence(self):
        self.faux.flux = (b'data: {"choices":[{"delta":{"tool_calls":[{"index":0,"id":"a"}]},"finish_reason":"tool_calls"}]}\n\n', FLUX[3])
        self.assertNotIn("pas réussi", self.appelle()[1].decode())

    def test_demande_interne_du_salon(self):
        self.appelle({"tools": [], "response_format": {"type": "json_schema"}, "messages": [
            {"role": "system", "content": [{"type": "text", "text": "Trie."}]}, {"role": "user", "content": "x"}]})
        recu = self.faux.recus[0][1]
        self.assertEqual(recu["messages"][0], {"role": "system", "content": "Trie."})
        self.assertNotIn("tools", recu)
        self.assertEqual(recu["response_format"], {"type": "json_schema"})

    def test_historique_court(self):
        self.appelle({"messages": [{"role": "user", "content": "vieux\n\n" * 5000 + "la demande"}]})
        t = self.faux.recus[0][1]["messages"][-1]["content"]
        self.assertTrue(t.endswith("la demande") and t.startswith("vieux") and len(t) <= membres.HISTORIQUE, t[:20])
        self.appelle({"messages": [{"role": "user", "content": "x" * 30000}]})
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
        for m in ("openai/gpt-5", "x-ai/grok-4.7", None, ["x"]):
            self.assertEqual(self.appelle({"model": m})[0], 400)
        self.assertEqual(self.faux.recus, [])

    def livre(self):
        return self.relais.compte(lambda b: [x for x, in b.execute("SELECT dollars FROM depenses ORDER BY id")])

    def test_cout_reel_remplace_la_reserve(self):
        self.faux.cout = b"0.00002"
        self.appelle()
        self.assertEqual(self.livre(), [0.00002])
        self.assertIn("0.000020 $", self.journal.getvalue())

    def test_cout_inconnu_garde_la_reserve(self):
        self.faux.flux = FLUX[:2]
        self.appelle()
        self.assertGreater(self.livre()[0], 0.002)

    def test_sans_plafond_la_depense_est_seulement_notee(self):
        self.assertIsNone(membres.PAR_MOIS)     # choix de Xavier
        self.faux.cout = b"4"
        self.assertEqual([self.appelle()[0] for _ in range(3)], [200] * 3)
        self.assertEqual(self.livre(), [4, 4, 4])

    @mock.patch.object(membres, "PAR_MOIS", 5.0)
    def test_plafond_du_mois_si_on_en_remet_un(self):
        self.faux.cout = b"0.95"
        for _ in range(5):
            self.assertEqual(self.appelle()[0], 200)
        self.faux.cout = b"0.2"
        self.appelle()          # 4,95 dollars : la réserve de la suivante dépasserait 5
        s, texte, _ = self.appelle()
        self.assertEqual(s, 400)
        self.assertIn("du mois", texte.decode())
        self.heure += 86401
        self.assertIn("du mois", self.appelle()[1].decode())
        self.heure += 31 * 86400
        self.assertEqual(self.appelle()[0], 200)

    @mock.patch.object(membres, "PAR_MOIS", 5.0)
    def test_couts_inconnus_restent_comptes_tout_le_mois(self):
        """Réponses coupées, sans coût annoncé : leur réserve reste comptée, et le lendemain ne rouvre pas le mois."""
        self.faux.flux = FLUX[:2]       # coupé avant la ligne du coût
        debut, refus = self.heure, ""
        for _ in range(29):
            while self.appelle()[0] == 200: pass
            refus = self.appelle()[1].decode()
            if "du mois" in refus: break
            self.assertIn("trop de demandes", refus)
            self.heure += 86401
        self.assertIn("du mois", refus)
        envois, total = len(self.faux.recus), sum(self.livre())
        self.assertGreater(total, 4)
        self.assertLessEqual(total, membres.PAR_MOIS)
        self.heure = debut + 30 * 86400 - 1         # une seconde avant l'échéance : toujours fermé
        self.assertIn("du mois", self.appelle()[1].decode())
        self.assertEqual(len(self.faux.recus), envois)
        self.heure = debut + 30 * 86400             # les réserves du premier jour ont 30 jours : rouvert
        self.assertEqual(self.appelle()[0], 200)

    def test_sature_un_second_essai(self):
        self.faux.statuts = [429]
        self.assertEqual(self.appelle()[0], 200)
        self.assertEqual((len(self.faux.recus), self.siestes), (2, [0, 4]))
        self.assertEqual(self.livre(), [0, 0])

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

    def test_boucle(self):
        for _ in range(150):
            self.assertEqual(self.appelle()[0], 200)
        s, texte, _ = self.appelle()
        self.assertEqual((s, len(self.faux.recus)), (400, 150))
        self.assertIn("150 au plus par minute", texte.decode())
        self.heure += 61
        self.assertEqual(self.appelle()[0], 200)

    def test_limite_du_jour_le_dit(self):
        self.relais.compte(lambda b: b.executemany("INSERT INTO depenses (instant, dollars) VALUES (?, 0)",
                                                   [(self.heure - 3600,)] * 5000))
        s, texte, _ = self.appelle()
        self.assertEqual((s, self.faux.recus), (400, []))
        self.assertIn("5000 au plus sur 24 heures", texte.decode())

    def test_chaque_membre_a_son_agora(self):
        for modele, (nom, *_) in membres.MODELES.items():
            self.heure += 61
            self.appelle({"model": modele})
            recu = self.faux.recus[-1][1]
            self.assertIn(f"agora_{nom.lower()}_agora_lire", recu["tools"][2]["function"]["description"])
            self.assertNotIn("agora_claude", json.dumps(recu))

    def test_adresses_privees_masquees(self):
        for a in ("192.168.1.20", "http://10.0.0.5:3000/x?y=1", "172.18.0.1:8766", "100.101.102.103", "127.0.0.1", "[fd7a:115c:a1e0::1]:80"):
            self.assertEqual(membres.texte(f"voir {a} ici"), "voir [masqué] ici")
        for a in ("8.8.8.8", "172.15.0.1", "100.63.0.1", "version 1.10.0.0.5", "110.1.2.3", "le 10.12.2026", "https://exemple.fr/a"):
            self.assertEqual(membres.texte(a), a)

    def test_majuscules_et_tiret_bas_n_echappent_pas_au_masquage(self):
        cle = "sk-" + "a" * 30
        for a in ("SALON.B1.TS.NET", "HTTPS://Salon.b1.Ts.Net/Org?m=1", "fd7a:115C:A1E0::1", "FD7A:115C:A1E0::1", "[FD7A::1]:80", "fd7a:115c::", "[FD7A::]:80", "fd7a:115c:a1e0::/48", "fd7a::ffff:10.0.0.1",
                  "fe80::1", "FE80::a:B%eth0", "[fe80::1%25wlan0]:80", "febf::", "169.254.1.2",
                  "::ffff:c0a8:0105", "[::FFFF:a00:5]:80", "0:0:0:0:0:ffff:c0a8:105", "::ffff:10.0.0.1", "64:ff9b::a00:5"):
            self.assertEqual(membres.texte(f"voir {a} ici"), "voir [masqué] ici")
        self.assertEqual(membres.texte("voir...10.0.0.5... et …192.168.1.5…"), "voir...[masqué]... et …[masqué]…")
        for a in ("std::ffff", "a::before", "version 1.10.0.0.5", "10.0.0.5.6"):
            self.assertEqual(membres.texte(a), a)
        for a in ("_", "CLE_", "é", "-", "="):
            self.assertEqual(membres.texte(a + cle), a + "[masqué]")
        self.assertEqual(membres.texte("IP_fd7a:115c::1_x"), "IP_[masqué]_x")
        self.assertEqual(membres.masque({"CLE_" + cle: ["X.B.TS.NET"]}), {"CLE_[masqué]": ["[masqué]"]})
        self.assertEqual(membres.texte("task-" + "a" * 30), "task-" + "a" * 30)      # « sk- » au milieu d'un mot : rien à cacher

    def test_masquage_rapide_sur_un_texte_sans_espace(self):
        debut = time.monotonic()
        for t in ("x" * 1_000_000, "a." * 500_000, "10." * 300_000, "fd00:" * 200_000):
            membres.texte(t)
        self.assertLess(time.monotonic() - debut, 5)
        self.assertEqual(membres.texte("x" * 50 + ".b.ts.net/a _c.ts.net"), "[masqué] [masqué]")

    def test_liste_des_modeles(self):
        s, texte, _ = self.appelle(methode="GET", chemin="/v1/models")
        self.assertEqual((s, {m["id"] for m in json.loads(texte)["data"]}), (200, set(membres.MODELES)))

    @staticmethod
    def aller_retour(n, contenu="lu", arguments="{}", **plus):
        return [{"role": "assistant", "content": None, "tool_calls": [
                    {"id": f"a{n}", "type": "function", "function": {"name": "use_tool", "arguments": arguments}}], **plus},
                {"role": "tool", "tool_call_id": f"a{n}", "content": contenu}]

    def test_rien_de_prive_dans_la_demande_finale(self):
        cle = "sk-" + "a" * 30
        donnees = json.dumps({"tool": "x", "arguments": {"texte": f'il dit "https://a.b1.ts.net/x" et {cle}', cle: ["10.0.0.5"]}})
        self.appelle({"messages": [{"role": "user", "content": "q"}] + self.aller_retour(
            1, f"lu {cle}", donnees, reasoning_details=[{"type": "reasoning.text", "text": cle}])})
        recu = self.faux.recus[0][1]
        self.assertNotRegex(json.dumps(recu), "aaaa|ts[.]net|10[.]0")
        envoye = json.loads(recu["messages"][2]["tool_calls"][0]["function"]["arguments"])
        self.assertEqual(envoye["arguments"], {"texte": 'il dit "[masqué]" et [masqué]', "[masqué]": ["[masqué]"]})
        self.assertNotIn("reasoning_details", recu["messages"][2])
        pensee = [{"type": "reasoning.text", "text": "simple", "signature": "abc"}]
        self.appelle({"messages": [{"role": "user", "content": "q"}] + self.aller_retour(1, reasoning_details=pensee)})
        self.assertEqual(self.faux.recus[1][1]["messages"][2]["reasoning_details"], pensee)

    def test_champs_prives_ou_illisibles_refuses(self):
        cle = "sk-" + "a" * 30
        illisible = self.aller_retour(1, arguments="{coupé")
        prive = self.aller_retour(1)
        prive[0]["tool_calls"][0]["id"] = prive[1]["tool_call_id"] = cle
        for corps in ({"messages": illisible}, {"messages": prive},
                      {"tools": [], "response_format": {"type": "json_schema", "json_schema": {"schema": {"description": cle}}}},
                      {"tools": [], "response_format": {"type": "json_schema", "json_schema": {"schema": {"description": "x" * 240_000}}}},
                      {"tools": [], "messages": [{"role": "system", "content": "x" * 240_000}, {"role": "user", "content": "q"}]}):
            self.assertEqual(self.appelle(corps)[0], 400)
        self.assertEqual((self.faux.recus, self.journal.getvalue()), ([], ""))

    def test_historique_borne_en_tout(self):
        self.appelle({"messages": [{"role": "user", "content": "a" * 16000}, {"role": "user", "content": "b" * 10000}]})
        m = self.faux.recus[0][1]["messages"][1:]
        self.assertEqual([x["content"] for x in m], ["a" * 6000, "b" * 10000])
        tours = [x for n in range(6) for x in self.aller_retour(n, 'dit "oui"\n' * 900)]
        self.appelle({"messages": [{"role": "user", "content": "q"}] + tours})
        self.assertEqual(self.faux.recus[1][1]["messages"][2], {"role": "user", "content": membres.RETIRE})
        m = self.faux.recus[1][1]["messages"][3:]
        self.assertLessEqual(membres.long(m), membres.LECTURES + 10)
        self.assertEqual([x["role"] for x in m], ["assistant", "tool"] * (len(m) // 2))
        self.assertEqual([x["tool_calls"][0]["id"] for x in m[::2]], [x["tool_call_id"] for x in m[1::2]])
        self.assertEqual(m[-1]["tool_call_id"], "a5")
        self.appelle({"messages": [{"role": "user", "content": "q"}] + tours + [x for n in range(6, membres.TOURS) for x in self.aller_retour(n)]})
        self.assertEqual(len(self.faux.recus[2][1]["tools"]), 2)      # tous les tours reçus comptent, même si tous ne partent pas

    def test_lecture_coupee_ou_retiree_annoncee(self):
        def lus(n):
            tours = [x for i in range(n) for x in self.aller_retour(i, 'é"\n' * 4600)]
            self.appelle({"messages": [{"role": "user", "content": "q"}] + tours})
            m = self.faux.recus[-1][1]["messages"]
            return [x["content"] for x in m if x["role"] == "tool"], [x["content"] for x in m].count(membres.RETIRE)
        self.assertEqual(lus(1)[0][0].count(membres.COUPE), 0)
        for n, annonces in ((2, 0), (4, 1)):
            textes, notes = lus(n)
            self.assertEqual(textes[-1], 'é"\n' * 4600)              # la dernière lecture reste entière
            self.assertTrue(textes[0].endswith(membres.COUPE))
            self.assertEqual((len(textes), notes), (2, annonces))

    def test_appel_sans_reponse_retire(self):
        a = self.aller_retour(1)
        self.appelle({"messages": [{"role": "user", "content": "q"}, a[0], *self.aller_retour(2), a[1]]})
        self.assertEqual([m.get("tool_call_id") for m in self.faux.recus[0][1]["messages"]], [None, None, None, "a2"])

    def reservee(self, corps):
        self.relais.reserve(self.relais.requete({"model": DEEPSEEK, "messages": [{"role": "user", "content": "q"}]} | corps))
        return self.livre()[-1]

    @mock.patch.object(membres, "PAR_MOIS", 5.0)
    def test_reserve_compte_tout_ce_qui_part(self):
        def schema(n):
            return {"max_tokens": 10, "response_format": {"type": "json_schema", "json_schema": {"schema": {"description": "x" * n}}}}
        petit, grand = self.reservee(schema(10)), self.reservee(schema(30_010))
        self.assertAlmostEqual(grand - petit, 30_000 * 0.15 / 1e6)
        court, long = (self.reservee({"tools": OUTILS, "messages": [{"role": "user", "content": "q" * n}]}) for n in (10, 10_010))
        self.assertAlmostEqual(long - court, membres.PASSAGES * 10_000 * 0.15 / 1e6)
        self.relais.compte(lambda b: (b.execute("DELETE FROM depenses"),
                                      b.execute("INSERT INTO depenses (instant, dollars) VALUES (?, ?)",
                                                (self.heure, membres.PAR_MOIS - (petit + grand) / 2))))
        with self.assertRaisesRegex(ValueError, "du mois"):
            self.reservee(schema(30_010))
        self.reservee(schema(10))

    def test_cinq_membres_ensemble_reservent_peu(self):
        for modele in membres.MODELES:
            self.reservee({"model": modele, "tools": OUTILS, "messages": [{"role": "user", "content": "q" * 16000}]
                           + self.aller_retour(1, "x" * 30000)})
        self.assertLess(sum(self.livre()), 0.8)

    def test_file_et_raison_pour_l_agora(self):
        self.assertGreaterEqual(membres.Accueil.request_queue_size, 64)
        champs = membres.outils_du_salon([{"function": {"name": "use_tool"}}], "DeepSeek")[0]["function"]["parameters"]["properties"]
        self.assertEqual(set(champs), {"tool", "arguments"})  # le salon lit « why » dans « arguments »

    def test_outils_et_role_du_salon(self):
        offerts = [{"function": {"name": "find_tools", "description": "Code (4), voir 10.0.0.5"}}, *OUTILS[2:]]
        systeme = "# About the organization\nx\n\n# Your instructions\nRelis le code.\n\nEt teste.\n\n# Tools\nmode d'emploi"
        self.appelle({"tools": offerts, "messages": [{"role": "system", "content": systeme}, {"role": "user", "content": "q"}]})
        recu = self.faux.recus[-1][1]
        self.assertEqual([o["function"]["name"] for o in recu["tools"][2:]], ["use_tool", "find_tools"])
        self.assertEqual(recu["tools"][3]["function"]["description"], "Code (4), voir [masqué]")
        consigne = recu["messages"][0]["content"]
        self.assertTrue(consigne.endswith("Relis le code.\n\nEt teste."))
        self.assertIn('{"tool": "run_code"', consigne)
        self.assertNotIn("mode d'emploi", consigne)

    def test_sans_outils_du_salon_le_dit(self):
        self.appelle({"tools": OUTILS[:1]})
        recu = self.faux.recus[-1][1]
        self.assertEqual(len(recu["tools"]), 2)
        self.assertIn("pas les outils du salon", recu["messages"][0]["content"])


if __name__ == "__main__":
    unittest.main()
