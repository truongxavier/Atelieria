"""La mémoire commune : forme des réponses, notes cachées, mise à jour, clé. Sans modèle ni réseau extérieur."""
import contextlib, http.client, importlib.util, io, json, os, sqlite3, sys, tempfile, threading, types, unittest
from http.server import ThreadingHTTPServer
from pathlib import Path

DOSSIER = Path(__file__).resolve().parent.parent / "serveur" / "memoire"


def charge(nom):
    s = importlib.util.spec_from_file_location("essai_" + nom, DOSSIER / f"{nom}.py"); m = importlib.util.module_from_spec(s); s.loader.exec_module(m); return m


S, IA = charge("service"), charge("ialocale")


def note(i, **c): return {"id": i, "nom": f"2026-12-28-{i}.md", "depose": "2026-12-28T10:00:00Z", "etat": "répond", "extrait": f"texte {i}", **c}


class FausseMemoire:
    def __init__(self): self.vus, self.notes = [], {}
    def cherche(self, q, n, aide, exclues): self.vus.append((q, n, aide)); return [note(x) for x in "abcdefgh" if x not in exclues][:n]


class FausseIA:
    def __init__(self, r): self.r, self.textes, self.ICI = r, [], types.SimpleNamespace()
    def demande(self, s, t, j): self.textes.append(t); return self.r


class Reponse(unittest.TestCase):
    def test_forme(self):
        self.assertEqual(S.forme("Rien retrouvé. Le chiffre vient d'un exemple fictif."), "rien retrouvé")
        self.assertEqual(S.forme("« rien retrouvé »"), "rien retrouvé")
        self.assertEqual(S.forme(" Le 26 décembre, oui. "), "Le 26 décembre, oui.")
        self.assertIsNone(S.forme(None)); self.assertIsNone(S.forme(" "))

    def test_note_cachee_jamais_montree_ni_donnee_a_l_ia(self):
        ia = FausseIA({"reponse": "oui"}); r = S.Service(FausseMemoire(), ia, None, lambda: {"b"}).repond("q")
        self.assertEqual([n["id"] for n in r["notes"]], list("acdef")); self.assertNotIn("texte b", ia.textes[0]); self.assertEqual(r["reponse"], "oui")

    def test_ia_absente_les_notes_restent(self):
        r = S.Service(FausseMemoire(), FausseIA(None), None).repond("q")
        self.assertIn("pas de réponse rédigée", r["reponse"]); self.assertEqual(len(r["notes"]), 5)

    def test_ia_occupee_recherche_seule(self):
        m, ia = FausseMemoire(), FausseIA({"reponse": "oui"}); s = S.Service(m, ia, None); s.tour.acquire()
        avant, S.ATTENTE = S.ATTENTE, 0.01
        try: r = s.repond("q")
        finally: S.ATTENTE = avant
        self.assertFalse(m.vus[0][2]); self.assertEqual(ia.textes, []); self.assertEqual(len(r["notes"]), 5); self.assertTrue(s.tour.locked())

    def test_temps_ecoule_aucun_appel(self):
        IA.ICI.fin = 0
        try: self.assertIsNone(IA.demande("s", "t")); self.assertEqual(IA.demande.erreur, "temps écoulé")
        finally: del IA.ICI.fin


    def test_notes_citees_marquees(self):
        def citees(r): return [n["id"] for n in S.Service(FausseMemoire(), FausseIA(r), None).repond("q")["notes"] if n["citee"]]
        self.assertEqual(citees({"reponse": "oui", "notes": [2, 9, "x"]}), ["b"])
        self.assertEqual(citees({"reponse": "rien retrouvé", "notes": [1]}), []); self.assertEqual(citees({"reponse": "oui", "notes": 3}), [])
        self.assertEqual(citees({"reponse": "", "notes": [1]}), [])


class MiseAJour(unittest.TestCase):
    def test_alerte_seulement_s_il_peut_manquer_des_notes(self):
        def dit(connues, incomplet=False):
            t = io.StringIO()
            with contextlib.redirect_stdout(t):
                list(S.nouvelles(lambda a, **c: {"autres": 9, "incomplet": incomplet, "messages": [{"id": "neuve", "lisible": False}, {"id": "vieille", "lisible": True}]}
                                 if a == "lister" else {"nom": "n", "depose": "d", "texte": "t", "suite": None}, connues))
            return t.getvalue()
        self.assertEqual(dit({"vieille"}), ""); self.assertIn("peut-être manquantes", dit(set()))
        self.assertIn("parcours incomplet", dit({"neuve", "vieille"}, True))       # tout ce qui est rendu est connu, mais Google n'a pas tout vu

    def test_recul_jusqu_a_la_derniere_note(self):
        le = S.datetime(2026, 12, 28, tzinfo=S.timezone.utc)
        self.assertEqual([S.recul(d, le) for d in ("2026-12-27T10:00:00.000Z", "2026-12-08T00:00:00.000Z", "2026-01-01T00:00:00Z")], [3, 23, 60])

    def test_seulement_les_neuves_lues_en_entier(self):
        appels = []
        def appelle(action, **c):
            appels.append((action, c))
            if action == "lister": return {"autres": 0, "messages": [{"id": "vieille", "lisible": True}, {"id": "image", "lisible": False}, {"id": "neuve", "lisible": True}]}
            return {"nom": "n.md", "depose": "d", "texte": "ab" if c["debut"] == 0 else "cd", "suite": 2 if c["debut"] == 0 else None}
        self.assertEqual(list(S.nouvelles(appelle, {"vieille"})), [{"id": "neuve", "nom": "n.md", "depose": "d", "texte": "abcd"}])
        self.assertEqual([a for a, _ in appels], ["lister", "lire", "lire"])

    @unittest.skipUnless(all(importlib.util.find_spec(m) for m in ("numpy", "onnxruntime", "tokenizers")), "numpy et le moteur du modèle absents")
    def test_ajout_a_l_index(self):
        import numpy as np
        with tempfile.TemporaryDirectory() as d:
            os.environ["MEMOIRE_DONNEES"] = d
            try: M = charge("memoire")
            finally: del os.environ["MEMOIRE_DONNEES"]
            b = sqlite3.connect(Path(d) / "index.db")
            b.executescript('create table note(id text primary key, nom text, depose text); create table bout(n integer primary key, note text, texte text, v blob); create virtual table mots using fts5(titre, texte, tokenize="unicode61 remove_diacritics 2");'); b.close()
            sens = lambda t: np.array([[1, len(x)] / np.linalg.norm([1, len(x)]) for x in t], np.float32)
            un, deux = ({"id": i, "nom": f"2026-12-28-{i}.md", "depose": "2026", "texte": t} for i, t in (("un", "le chaudron vert"), ("deux", "la lampe " * 300)))
            M.ajoute(sens, [un]); M.ajoute(sens, [un, deux])
            m = M.Memoire(sens)
            self.assertEqual(set(m.notes), {"un", "deux"}); self.assertEqual(sum(x == "un" for x, _ in m.bouts), 1); self.assertGreater(len(m.bouts), 2)
            self.assertEqual(m.cherche("chaudron", 1, False)[0]["id"], "un")
            vus = []
            M.ialocale.demande = lambda s, t, *a, **k: vus.append(t)       # l'IA locale ne voit jamais la note cachée
            self.assertEqual([x["id"] for x in m.cherche("chaudron lampe", 5, True, {"un"})], ["deux"])
            self.assertTrue(any("lampe" in t for t in vus[1:])); self.assertFalse(any("le chaudron vert" in t for t in vus))
            m.b.close()


class Porte(unittest.TestCase):
    def test_cle_et_question(self):
        h = ThreadingHTTPServer(("127.0.0.1", 0), S.poste(S.Service(FausseMemoire(), FausseIA({"reponse": "oui"}), None), "k" * 43))
        threading.Thread(target=h.serve_forever, daemon=True).start()
        def envoie(corps, cle="k" * 43):
            c = http.client.HTTPConnection("127.0.0.1", h.server_port, timeout=5)
            c.request("POST", "/", corps, {"Authorization": "Bearer " + cle}); r = c.getresponse(); t = r.read(); c.close(); return r.status, t
        try:
            self.assertEqual(envoie('{"question":"q"}', "x")[0], 401)
            for mauvais in ("", "[]", "{}", '{"question":" "}', '{"question":3}', json.dumps({"question": "x" * 501})): self.assertEqual(envoie(mauvais)[0], 400, mauvais)
            code, t = envoie('{"question":"q"}'); self.assertEqual((code, json.loads(t)["reponse"]), (200, "oui"))
        finally: h.shutdown(); h.server_close()


if __name__ == "__main__": unittest.main()
