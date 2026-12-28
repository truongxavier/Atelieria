"""La garde d'une séance : ferme quand la consommation s'emballe ou ne se lit plus. Sans base ni réseau."""
import re, types, unittest, unittest.mock
from pathlib import Path

SCRIPT = (Path(__file__).resolve().parent.parent / "serveur" / "demarrer.sh").read_text(encoding="utf-8")
G = types.ModuleType("garde")
exec(compile(re.search(r"maison-garde <<'P'\n(.*?)\nP\n", SCRIPT, re.S)[1], "maison-garde", "exec"), G.__dict__)


T = 1_800_000_000
def date(s): return G.datetime.datetime.fromtimestamp(s, G.datetime.timezone.utc).isoformat().replace("+00:00", "Z")


def releve(cinq=40, semaine=50, taches=1, payant=False, faite=T - 5, remise=T + 3600):
    fenetres = [{"kind": "five_hour", "usedPercent": cinq, "resetsAt": date(remise)},
                {"kind": "seven_day", "usedPercent": semaine, "resetsAt": date(T + 90000)}]
    return {"debut": T - 600, "maintenant": T, "taches": taches,
            "comptes": [{"id": "x", "genre": "codex", "payant": payant, "faite": faite, "usage": {"windows": fenetres}}]}


class Garde(unittest.TestCase):
    def joue(self, *releves, pause=lambda compte, oui, pleines=None: False):
        """Raison dite et nombre de relevés lus avant de fermer ; None si la séance a tenu."""
        suite, dits, lus, horloge = iter(releves), [], [], [0]

        class Fin(BaseException): pass

        def lis():
            r = next(suite, Fin)
            if r is Fin: raise Fin
            lus.append(r)
            if isinstance(r, Exception): raise r
            return r
        def dors(s): horloge[0] += s
        try:
            self.assertEqual(G.garde(lis, dors, dits.append, lambda: horloge[0], pause), 1)
        except Fin:
            return None
        return dits[0], len(lus)

    def test_plafond(self):
        self.assertIsNone(self.joue(releve(semaine=94), releve(semaine=94.9)))
        self.assertEqual(self.joue(releve(semaine=94), releve(semaine=95)), ("séance fermée par la garde : 95 % atteints (codex, seven_day)", 2))
        self.assertIsNone(G.avant(lambda: releve(semaine=94.9)))
        self.assertIn("95 %", G.avant(lambda: releve(cinq=95)))
        self.assertIn("illisible", G.avant(lambda: 1 / 0))

    def test_un_forfait_en_pause(self):
        """Constaté le 28 décembre : Gemini à 96 % fermait aussi Claude et ChatGPT, à 27 et 5 %."""
        demandes = []
        def pause(compte, oui, pleines=None): demandes.append((compte, oui)); return True
        def deux(semaine, **k):
            r = releve(); r["comptes"].append(releve(semaine=semaine)["comptes"][0] | {"id": "y"} | k); return r
        tenu = {"suspendu": True, "pause": True, "pleines": {"seven_day": date(T + 90000)}}
        self.assertIsNone(self.joue(deux(96), deux(96, **tenu), deux(99, **tenu), pause=pause))
        self.assertEqual(demandes, [("y", True)])
        self.assertIsNone(G.avant(lambda: deux(96), pause))
        self.assertIn("95 %", self.joue(deux(96))[0])                       # pause refusée : on ferme, comme avant
        # Les autres forfaits restent jugés, et l'usage payant ferme même pour un forfait en pause.
        emballe = deux(96, **tenu); emballe["comptes"][0]["usage"]["windows"][0]["usedPercent"] = 91
        self.assertIn("five_hour", self.joue(deux(96, **tenu), emballe, pause=pause)[0])
        self.assertIn("payant", self.joue(deux(96, payant=True, **tenu), pause=pause)[0])

    def test_forfait_rendu(self):
        demandes = []
        def pause(compte, oui, pleines=None): demandes.append((compte, oui)); return True
        def seul(remise, **k):
            r = releve(cinq=96, remise=remise); r["comptes"][0] |= {"suspendu": True, "pause": True, "pleines": {"five_hour": date(remise)}} | k; return r
        self.assertIsNone(self.joue(seul(T + 60), pause=pause)); self.assertEqual(demandes, [])
        self.assertIsNone(self.joue(seul(T - 60), pause=pause)); self.assertEqual(demandes, [("x", False)])
        self.assertIsNone(self.joue(seul(T - 60, pause=False), pause=pause)); self.assertEqual(len(demandes), 1)   # celle du fournisseur

    def test_pause_gardee_dans_le_doute(self):
        """Trouvé par ChatGPT : sans chiffres, ou avant l'échéance retenue, rien ne prouve la remise à zéro."""
        demandes = []
        def pause(compte, oui, pleines=None): demandes.append(oui); return True
        def seul(usage, pleines={"five_hour": date(T - 60)}):
            r = releve(); r["comptes"][0] |= {"suspendu": True, "pause": True, "usage": usage, "pleines": pleines, "depuis": date(T - 300)}; return r
        bon = releve()["comptes"][0]["usage"] | {"at": date(T - 30)}
        for usage in (None, {}, {"windows": []}, {"windows": None}, {"windows": [{"kind": "seven_day", "usedPercent": "?"}]}, {"windows": [{"kind": "seven_day", "usedPercent": -1}]},
                      {"windows": [{"kind": "seven_day", "usedPercent": 5, "resetsAt": "?"}]}):
            self.assertIsNone(self.joue(*[seul(usage)] * 5, pause=pause))
        self.assertIsNone(self.joue(seul(bon, {"five_hour": date(T + 60)}), pause=pause))        # la fenêtre pleine a disparu du relevé
        # Deux fenêtres pleines, une seule avec échéance ; ou une fenêtre sans échéance absente du relevé ; ou pause mal notée.
        partiel = bon | {"windows": [bon["windows"][0]]}
        self.assertIsNone(self.joue(seul(bon, {"five_hour": None, "seven_day": date(T + 60)}), pause=pause))
        self.assertIsNone(self.joue(seul(partiel, {"five_hour": date(T - 60), "seven_day": None}), pause=pause))
        self.assertIsNone(self.joue(seul(bon, None), pause=pause))
        # Sans échéance connue, ni fenêtre expirée (96 ou 94 %), ni relevé d'avant la pause ou sans date.
        for cinq in (96, 94):
            self.assertIsNone(self.joue(seul(bon | releve(cinq=cinq, remise=T - 60)["comptes"][0]["usage"], {"five_hour": None}), pause=pause))
        for quand in (date(T - 400), date(T + 86400), None, "?"):
            self.assertIsNone(self.joue(seul(bon | {"at": quand}, {"five_hour": None}), pause=pause))
        self.assertEqual(demandes, [])
        self.assertIsNone(self.joue(seul(bon), pause=pause)); self.assertEqual(demandes, [False])
        self.assertIsNone(self.joue(seul(bon, {"five_hour": None, "seven_day": date(T - 60)}), pause=pause)); self.assertEqual(demandes, [False, False])

    def test_autre_limite_pendant_la_pause(self):
        """Trouvé par ChatGPT : la semaine atteint 96 % pendant une pause de cinq heures, puis disparaît du relevé."""
        vus = []
        def pause(compte, oui, pleines=None): vus.append(pleines if oui else False); return True
        def tenu(pleines, **k):
            r = releve(**k); r["comptes"][0] |= {"suspendu": True, "pause": True, "pleines": pleines, "depuis": date(T - 300)}; return r
        cinq, semaine = {"five_hour": date(T + 3600)}, {"seven_day": date(T + 90000)}
        self.assertIsNone(self.joue(tenu(cinq, cinq=96, semaine=96), pause=pause)); self.assertEqual(vus, [cinq | semaine])
        self.assertIsNone(self.joue(tenu(cinq | semaine, cinq=96, semaine=96), pause=pause)); self.assertEqual(len(vus), 1)
        apres = tenu({"five_hour": date(T - 60)} | semaine, cinq=2); del apres["comptes"][0]["usage"]["windows"][1]
        self.assertIsNone(self.joue(apres, pause=pause)); self.assertEqual(len(vus), 1)

    def test_autre_limite_refusee_par_la_base(self):
        """Trouvé par Plume : la base refuse de retenir la seconde limite ; l'oublier rendrait le forfait trop tôt."""
        vus = []
        def pause(compte, oui, pleines=None): vus.append((oui, pleines)); return not oui
        r = releve(cinq=2, semaine=96); w = r["comptes"][0]["usage"]["windows"]; w[1]["resetsAt"] = None
        r["comptes"][0] |= {"suspendu": True, "pause": True, "pleines": {"five_hour": date(T - 60)}, "depuis": date(T - 300)}
        self.assertIn("95 % atteints (codex, seven_day)", self.joue(r, pause=pause)[0])
        self.assertEqual(vus, [(True, {"five_hour": date(T - 60), "seven_day": None})])

    def test_ordre_des_fenetres(self):
        """Trouvé par ChatGPT : plafond sur une fenêtre et hausse sur l'autre, même décision dans les deux ordres."""
        for sens in (1, -1):
            vus = []
            def pause(compte, oui, pleines=None): vus.append(pleines); return True
            un, deux = releve(cinq=60, semaine=50), releve(cinq=96, semaine=62)
            for r in (un, deux): r["comptes"][0]["usage"]["windows"] = r["comptes"][0]["usage"]["windows"][::sens]
            self.assertIn("trop rapide (codex, seven_day)", self.joue(un, deux, pause=pause)[0])
            self.assertEqual(vus, [{"five_hour": date(T + 3600)}])

    def test_pause_en_base(self):
        vus = []
        def faux(sortie):
            def run(c, **k): vus.append(c); return types.SimpleNamespace(returncode=0, stdout=sortie, stderr=b"")
            return run
        ident = "01a2bc13-b67d-7134-a02c-6d95ac8c49be"
        with unittest.mock.patch.object(G.subprocess, "run", faux(b"fait\nUPDATE 1\n")):
            self.assertTrue(G.pause(ident, True)); self.assertIn("provider_hold is null or provider_hold->>'par' = 'garde'", vus[0][-1])
            self.assertTrue(G.pause(ident, False)); self.assertIn("'par' = 'garde'", vus[2][-1])
            self.assertFalse(G.pause("x'; drop", True)); self.assertFalse(G.pause(ident, True, {"seven_day": "2026'; drop"})); self.assertFalse(G.pause(ident, True, {"x'": None}))
            self.assertTrue(G.pause(ident, True, {"seven_day": "2027-01-02T14:43:24.000Z", "autre": None}))
            self.assertIn('{"seven_day": "2027-01-02T14:43:24.000Z", "autre": null}', vus[-2][-1])
        with unittest.mock.patch.object(G.subprocess, "run", faux(b"UPDATE 0\n")):
            self.assertFalse(G.pause(ident, True))

    def test_chiffre_perime(self):
        """Arrêté à 96 %, puis remis à zéro : la première tâche peut tourner, mais doit rapporter un chiffre neuf."""
        self.assertIsNone(G.avant(lambda: releve(cinq=96, remise=T - 60, faite=None)))
        self.assertIsNone(self.joue(*[releve(cinq=96, remise=T - 60, faite=T - 90)] * 5))
        self.assertEqual(self.joue(*[releve(cinq=96, remise=T - 60, faite=T - 30)] * 5)[1], 3)

    def test_tache_reprise(self):
        """« faite » suit la fin de la tâche : reprise avec un début ancien, elle compte ; jamais démarrée, non."""
        self.assertIn("max(greatest(r.started_at, r.finished_at))", G.SQL)
        self.assertIn("r.started_at is not null and greatest(r.started_at, r.finished_at) >= to_timestamp({debut})", G.SQL)

    def test_hausses(self):
        self.assertIn("five_hour", self.joue(releve(), releve(cinq=91))[0])
        self.assertIsNone(self.joue(releve(), releve(cinq=90)))
        self.assertIn("seven_day", self.joue(releve(semaine=20), releve(semaine=31))[0])

    def test_remise_a_zero(self):
        self.assertIsNone(self.joue(releve(cinq=90), releve(cinq=0), releve(cinq=50)))
        self.assertIsNotNone(self.joue(releve(cinq=90), releve(cinq=0), releve(cinq=51)))

    def test_remise_pendant_la_seance(self):
        perime = releve(cinq=90, remise=T - 60, faite=T - 90)
        self.assertEqual(self.joue(releve(cinq=90), perime, releve(cinq=60))[1], 3)
        self.assertIsNone(self.joue(releve(cinq=90), perime, releve(cinq=50)))
        # Remise avant l'ouverture : ce qui a été consommé ailleurs entre-temps n'est pas une hausse de la séance.
        self.assertIsNone(self.joue(releve(cinq=90, remise=T - 700, faite=None), releve(cinq=60)))

    def test_remise_entre_deux_releves(self):
        """Cas de ChatGPT : l'échéance passe entre deux relevés et le chiffre est déjà neuf ; on compte depuis zéro."""
        def suite(neuf, encore):
            vieux = releve(semaine=70); vieux["comptes"][0]["usage"]["windows"][1]["resetsAt"] = date(T + 10)
            apres = releve(semaine=neuf); apres["maintenant"] = T + 20
            return vieux, apres, releve(semaine=encore) | {"maintenant": T + 40}
        self.assertEqual(self.joue(*suite(14, 14))[1], 2)
        self.assertEqual(self.joue(*suite(5, 11))[1], 3)
        self.assertIsNone(self.joue(*suite(5, 10)))

    def test_chiffre_d_avant_la_seance(self):
        """Constaté le 25 décembre : 15 % relevés trois heures avant, 58 % au premier chiffre de la séance."""
        def pris(quand, **k):
            r = releve(**k); r["comptes"][0]["usage"]["at"] = date(quand); return r
        avant, neuf = pris(T - 10800, cinq=5), pris(T - 5, cinq=58)
        self.assertIsNone(self.joue(avant, pris(T - 5, cinq=44), pris(T, cinq=94)))
        self.assertEqual(self.joue(avant, pris(T - 5, cinq=43), pris(T, cinq=94))[1], 3)
        self.assertIn("95 %", self.joue(pris(T - 10800, cinq=95))[0])
        # Relevé juste avant l'ouverture (la séance commence à T - 600) : la première tâche compte dans la hausse.
        self.assertEqual(self.joue(pris(T - 1200, cinq=5), neuf)[1], 2)
        self.assertIsNone(self.joue(pris(T - 1201, cinq=5), neuf))

    def test_date_de_releve_illisible(self):
        for faux in ("?", 5):
            def mal(**k):
                r = releve(**k); r["comptes"][0]["usage"]["at"] = faux; return r
            self.assertEqual(self.joue(mal(semaine=95)), ("séance fermée par la garde : 95 % atteints (codex, seven_day)", 1))
            self.assertEqual(self.joue(*[mal()] * 5)[1], 3)
            deux = mal(); deux["comptes"].append(releve(cinq=95)["comptes"][0] | {"id": "y"})
            self.assertEqual(self.joue(deux)[1], 1)   # le plafond d'un autre compte se voit aussi

    def test_usage_payant_et_boucle(self):
        self.assertIn("payant", self.joue(releve(payant=True))[0])
        self.assertIsNone(self.joue(releve(taches=120)))
        self.assertIn("120", self.joue(releve(taches=121))[0])

    def test_illisible(self):
        """Des chiffres reçus mais inutilisables : la garde reste stricte, même entrecoupés de silences."""
        faux, muet = releve(cinq="?"), OSError("base")
        self.assertIsNone(self.joue(faux, faux, releve(), faux, faux, releve()))
        self.assertEqual(self.joue(faux, faux, faux), ("séance fermée par la garde : consommation illisible", 3))
        self.assertEqual(self.joue(faux, muet, faux, muet, faux)[1], 5)

    def test_requete_refusee(self):
        """Une erreur de la base est une réponse : trois lectures. Une base injoignable est un silence : dix minutes."""
        def psql(code, erreur, sortie=b""):
            return lambda *a, **k: types.SimpleNamespace(returncode=code, stderr=erreur, stdout=sortie)
        cas = [(psql(1, b'ERROR:  column "usage" does not exist\nLINE 1: select\n'), ValueError),
               (psql(0, b""), ValueError),                                            # réponse vide
               (psql(2, b"psql: error: connection to server failed: FATAL:  the database system is starting up\n"), OSError),
               (psql(1, b"Error response from daemon: container is not running\n"), OSError)]
        for faux, attendu in cas:
            with self.subTest(attendu=attendu), unittest.mock.patch.object(G.subprocess, "run", faux):
                with self.assertRaises(Exception) as vu: G.lis(T)
                self.assertIsInstance(vu.exception, attendu)
                raison, lus = self.joue(*[vu.exception] * 40)
                self.assertEqual(("illisible" in raison, lus), (True, 3) if attendu is ValueError else (False, 31))

    def test_salon_muet(self):
        """Constaté le 26 décembre : serveur saturé, séance fermée après trois lectures ratées, sans aucune limite atteinte."""
        muet = G.subprocess.TimeoutExpired("docker", 15)
        self.assertIsNone(self.joue(*[muet] * 30, releve(), *[muet] * 29, releve()))
        self.assertEqual(self.joue(*[muet] * 40), ("séance fermée par la garde : salon sans réponse depuis 10 minutes", 31))
        self.assertIn("95 %", self.joue(*[muet] * 20, releve(cinq=95))[0])   # au retour, les limites valent aussitôt
        self.assertIn("payant", self.joue(*[muet] * 20, releve(payant=True))[0])

    def test_serveur_fige(self):
        """Onze minutes entre deux lectures : un seul échec ne ferme pas."""
        temps = iter([0, 660, 661, 662])
        dits, suite = [], iter([OSError(), OSError(), OSError()])
        def lis(): raise next(suite)
        self.assertEqual(G.garde(lis, lambda s: None, dits.append, lambda: next(temps, 662)), 1)
        self.assertRaises(StopIteration, next, suite)

    def test_genre_sans_jauge(self):
        """Grok ou OpenCode : l'outil ne lit pas leur consommation. La séance tient, avec un plafond de tâches."""
        def grok(n, payant=False):
            r = releve(payant=payant); r["comptes"][0] |= {"genre": "grok", "usage": None, "taches": n}; return r
        self.assertIsNone(self.joue(*[grok(30)] * 5))
        self.assertIn("30 tâches (grok)", self.joue(grok(31))[0])
        self.assertIn("payant", self.joue(grok(1, payant=None))[0])

    def test_consommation_absente(self):
        for usage in (None, {}, {"windows": []}):
            r = releve(faite=None); r["comptes"][0]["usage"] = usage
            self.assertIsNone(self.joue(*[r] * 5))   # compte jamais utilisé
            r = releve(); r["comptes"][0]["usage"] = usage
            self.assertEqual(self.joue(*[r] * 5)[1], 3)   # une tâche a tourné


if __name__ == "__main__":
    unittest.main()
