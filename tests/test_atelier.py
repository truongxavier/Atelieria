import json, socket, subprocess, sys, threading, time, unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from unittest import mock

from commun import Cas, RACINE, atelier, exemple, octets


def faux_executer(code, entree, delai=0):
    """Remplace le bac à sable : le « programme » est sa propre sortie."""
    return {"verdict": "ok", "sortie": code, "erreur": ""}


class Fiches(Cas):
    def test_les_exemples_sont_valides(self):
        noms = sorted(p.name for p in (RACINE / "exemples").glob("*.json"))
        self.assertEqual(len(noms), 2)
        for n in noms:
            atelier.lire_fiche((RACINE / "exemples" / n).read_bytes())

    def test_fiches_refusees(self):
        cas = {"modele": "gros-modele:900b", "tours": 0, "essais": True, "version": 2, "graine": -1,
               "duree_max_min": 481, "tests": [], "titre": " ", "type": "commande", "inconnu": 1,
               "redemarrer": "oui"}
        for champ, valeur in cas.items():
            with self.subTest(champ=champ), self.assertRaises(atelier.Refus):
                atelier.lire_fiche(octets(exemple("fiche-02-code.json") | {champ: valeur}))

    def test_json_abime_double_ou_trop_long(self):
        for brut in (b"{", b"[]", b"\xff", b'{"type":"code","type":"discussion"}',
                     b" " * (atelier.MAX_FICHE + 1)):
            with self.subTest(brut=brut[:20]), self.assertRaises(atelier.Refus):
                atelier.lire_fiche(brut)

    def test_participants_homonymes(self):
        f = exemple("fiche-01-discussion.json")
        f["participants"][1]["nom"] = f["participants"][0]["nom"]
        with self.assertRaises(atelier.Refus):
            atelier.lire_fiche(octets(f))

    def test_caracteres_invisibles_rendus_visibles(self):
        self.assertEqual(atelier.propre("a\u202eb\x1b[2J\n\té"), "a\ufffdb\ufffd[2J\n\té")


class Programmes(Cas):
    def test_exemple_de_sortie_pris_pour_le_programme(self):
        t = "```python\nprint(42)\n```\nCela affiche :\n```\n42\n```"
        self.assertEqual(atelier.extraire(t), "print(42)\n")

    def test_bloc_d_un_autre_langage_avant_le_programme(self):
        t = "```text\nexemple\n```\nMon programme :\n```python\nprint(42)\n```"
        self.assertEqual(atelier.extraire(t), "print(42)\n")

    def test_blocs_python_et_delimiteurs(self):
        for balise in ("python", "PY", "Python3"):
            for marque in ("```", "~~~~"):
                with self.subTest(balise=balise, marque=marque):
                    t = f"{marque}{balise}\r\nprint(42)\r\n{marque}{marque[0]}\r\n"
                    self.assertEqual(atelier.analyser_blocs(t), ("print(42)\r\n", "ok"))
        t = "````text\n```python\n42\n```\n````"
        self.assertIsNone(atelier.extraire(t))

    def test_blocs_refuses(self):
        bloc = "```python\n42\n```\n"
        for texte, motif in [("```\n42\n```", "absent"), (bloc * 2, "multiple"),
                             (bloc + "~~~text", "inachevé"), ("```python\n \t\n```", "vide"),
                             ("````python\n42\n```", "inachevé")]:
            with self.subTest(texte=texte):
                self.assertEqual(atelier.analyser_blocs(texte), (None, motif))

    def test_ambiguite_journalisee_sans_execution(self):
        journal = mock.Mock()
        reponse = {"texte": "```python\n42\n```\n" * 2, "jetons_lus": 1, "jetons_ecrits": 1}
        f = exemple("fiche-02-code.json") | {"tours": 1}
        with mock.patch.object(atelier, "demander", return_value=reponse), \
                mock.patch.object(atelier, "evaluer") as evaluer:
            self.assertEqual(atelier.un_essai(f, None, 1, journal, 100), ("non résolu", 1))
            evaluer.assert_not_called()
        journal.noter.assert_any_call("reponse", tour=1, extraction="multiple", **reponse)

    def test_extraire(self):
        self.assertEqual(atelier.extraire("Voici :\n```python\nprint(1)\n```\nfin"), "print(1)\n")
        self.assertIsNone(atelier.extraire("print(1)"))

    def test_refus_de_connexion_relance_une_seule_fois(self):
        """Clause 3 v3 : refus avéré relançable, tout autre incident non."""
        ok = {"message": {"content": "x"}}
        appels = []
        def parfois_refuse(*a):
            appels.append(1)
            if len(appels) == 1:
                raise atelier.RefusConnexion("refus")
            return ok
        self.remplacer(atelier, "appeler", parfois_refuse)
        r = atelier.demander("qwen3.5:4b", [], 1, False, time.monotonic() + 9)
        self.assertEqual((len(appels), r["relances"]), (2, 1))
        # Deuxième refus : pas de troisième tentative.
        appels.clear()
        self.remplacer(atelier, "appeler",
                       lambda *a: (_ for _ in ()).throw(atelier.RefusConnexion("refus")))
        with self.assertRaises(atelier.RefusConnexion):
            atelier.demander("qwen3.5:4b", [], 1, False, time.monotonic() + 9)
        # Panne ordinaire (reset, timeout...) : jamais relancée.
        appels.clear()
        def panne(*a):
            appels.append(1)
            raise atelier.Panne("reset")
        self.remplacer(atelier, "appeler", panne)
        with self.assertRaises(atelier.Panne):
            atelier.demander("qwen3.5:4b", [], 1, False, time.monotonic() + 9)
        self.assertEqual(len(appels), 1)

    def test_port_ferme_est_un_refus_pas_une_panne_ordinaire(self):
        s = socket.create_server(("127.0.0.1", 0))
        port = s.getsockname()[1]
        s.close()
        self.remplacer(atelier, "URL", f"http://127.0.0.1:{port}")
        with self.assertRaises(atelier.RefusConnexion):
            atelier.appeler("/api/version", delai=2)

    def test_redirection_302_ni_suivie_ni_relancee(self):
        """Clause 3 : un 302 après POST réussi ne doit pas produire un 2e envoi."""
        recues = []
        class Redirige(BaseHTTPRequestHandler):
            def do_POST(self):
                recues.append(1)
                self.rfile.read(int(self.headers.get("Content-Length", 0)))
                self.send_response(302)
                self.send_header("Location", "http://127.0.0.1:1/api/chat")
                self.end_headers()
            def log_message(self, *a):
                pass
        s = HTTPServer(("127.0.0.1", 0), Redirige)
        threading.Thread(target=s.serve_forever, daemon=True).start()
        self.addCleanup(s.server_close); self.addCleanup(s.shutdown)
        self.remplacer(atelier, "URL", f"http://127.0.0.1:{s.server_port}")
        with self.assertRaises(atelier.Panne) as cm:
            atelier.demander("qwen3.5:4b", [], 1, False, time.monotonic() + 9)
        self.assertNotIsInstance(cm.exception, atelier.RefusConnexion)
        self.assertEqual(len(recues), 1)

    def test_amorce_transmet_l_entree(self):
        """Le code de démarrage du bac à sable, lancé ici sur un programme inoffensif."""
        d = json.dumps({"code": "print(input().upper())", "entree": "été\n"}).encode()
        r = subprocess.run([sys.executable, "-X", "utf8", "-I", "-c", atelier.AMORCE], input=d,
                           capture_output=True, timeout=30)
        self.assertEqual(r.stdout.decode().strip(), "ÉTÉ", r.stderr)

    def test_evaluer(self):
        self.remplacer(atelier, "executer", faux_executer)
        tests = [{"entree": "", "sortie": "a\nb\n"}, {"entree": "", "sortie": "autre"}]
        self.assertEqual([r["verdict"] for r in atelier.evaluer("a  \r\nb", tests)], ["reussi", "faux"])

    def test_les_resultats_attendus_ne_fuient_pas(self):
        res = [{"verdict": "faux", "sortie": "x", "erreur": ""}]
        self.assertNotIn("SECRET", atelier.retour_tests(res, [{"entree": "e", "sortie": "SECRET"}]))


class Lancement(Cas):
    def deposer(self, fiche, nom="f.json"):
        (atelier.dossiers()["fiches"] / nom).write_bytes(octets(fiche))
        with mock.patch("builtins.input", return_value="oui"):
            atelier.cmd_approuver(nom)

    def resultat(self):
        fichiers = list(atelier.dossiers()["resultats"].glob("*.md"))
        self.assertEqual(len(fichiers), 1)
        return fichiers[0].read_text(encoding="utf-8")

    def test_code_corrige_au_deuxieme_tour(self):
        self.remplacer(atelier, "executer", faux_executer)
        f = exemple("fiche-02-code.json") | {"essais": 1, "tests": [{"entree": "", "sortie": "42"}]}
        recues = self.faux_serveur(["```python\n41\n```", "```python\n42\n```"])
        self.deposer(f)
        atelier.cmd_lancer()
        self.assertIn("| sans | 1 | réussi | 2 |", self.resultat())
        self.assertIn("Test 1 : faux", recues[1]["messages"][-1]["content"])
        self.assertNotIn("42", json.dumps(recues[1]["messages"]))
        atelier.cmd_lancer()                       # une fiche faite n'est pas rejouée
        self.assertEqual(len(recues), 2)

    def test_serveur_eteint_est_rallume_avant_la_fiche(self):
        """PC redémarré : Docker ne relance pas le conteneur, « lancer » doit le faire, une seule fois."""
        self.deposer(exemple("fiche-01-discussion.json") | {"tours": 1})
        self.remplacer(atelier, "URL", "http://127.0.0.1:1")
        appels = []

        def demarrer(*args, **k):
            appels.append(args)
            self.faux_serveur(["a", "b"])
            return mock.Mock(returncode=0)

        self.remplacer(atelier, "docker", demarrer)
        atelier.cmd_lancer()
        self.assertEqual(appels, [("start", atelier.SERVEUR)])
        self.assertIn("**Brune** : b", self.resultat())

    def test_serveur_deja_allume_docker_n_est_pas_appele(self):
        self.deposer(exemple("fiche-01-discussion.json") | {"tours": 1})
        self.faux_serveur(["a", "b"])
        docker = mock.Mock()
        self.remplacer(atelier, "docker", docker)
        atelier.cmd_lancer()
        docker.assert_not_called()

    def lancer_avec_versions(self, reponses, modeles):
        """Deux fiches approuvées ; /api/version suit la liste donnée. Rend les appels à Docker."""
        for titre in ("Une", "Deux"):
            self.deposer(exemple("fiche-01-discussion.json") | {"tours": 1, "titre": titre})
        suite, docker = iter(reponses), mock.Mock(return_value=mock.Mock(returncode=0))

        def repondre(chemin, *a):
            if chemin == "/api/tags":
                return {"models": [{"name": m, "digest": "d"} for m in modeles]}
            if chemin == "/api/chat":
                return {"message": {"content": "x"}}
            r = next(suite)
            if isinstance(r, Exception):
                raise r
            return {"version": r}

        self.remplacer(atelier, "appeler", repondre)
        self.remplacer(atelier, "docker", docker)
        self.remplacer(atelier.time, "sleep", lambda s: None)
        atelier.cmd_lancer()
        self.assertEqual(list(suite), [])
        return docker.call_args_list

    def test_serveur_qui_repond_mal_n_est_pas_demarre(self):
        """503 puis 200 : le serveur est là, on attend sans appeler Docker (trouvé par ChatGPT)."""
        modeles = {p["modele"] for p in exemple("fiche-01-discussion.json")["participants"]}
        e = atelier.Panne("serveur de modèles, erreur 503")
        self.assertEqual(self.lancer_avec_versions([e, "1", e, "1"], modeles), [])
        self.assertEqual(len(list(atelier.dossiers()["journaux"].iterdir())), 2)

    def test_un_seul_demarrage_pour_deux_fiches(self):
        """Refus avant chaque fiche : un seul « docker start » dans la commande (trouvé par ChatGPT)."""
        e = atelier.RefusConnexion("refus")
        self.assertEqual(self.lancer_avec_versions([e, "1", e, "1"], []), [mock.call("start", atelier.SERVEUR)])

    def test_docker_ferme_message_clair_et_fiche_gardee(self):
        self.deposer(exemple("fiche-01-discussion.json") | {"tours": 1})
        self.remplacer(atelier, "URL", "http://127.0.0.1:1")
        self.remplacer(atelier, "docker", mock.Mock(return_value=mock.Mock(returncode=1)))
        with self.assertRaisesRegex(atelier.Panne, "Docker Desktop"):
            atelier.cmd_lancer()
        self.assertEqual(list(atelier.dossiers()["journaux"].iterdir()), [])   # la fiche pourra être relancée

    def test_discussion(self):
        f = exemple("fiche-01-discussion.json") | {"tours": 1}
        recues = self.faux_serveur(["Un potager.", "Non, un carnet."])
        self.deposer(f)
        atelier.cmd_lancer()
        self.assertIn("**Brune** : Non, un carnet.", self.resultat())
        self.assertIn("Alba : Un potager.", recues[1]["messages"][-1]["content"])

    def test_arret_choisi(self):
        self.faux_serveur(["J'arrête.\nARRÊT"])
        self.deposer(exemple("fiche-02-code.json") | {"essais": 1})
        atelier.cmd_lancer()
        self.assertIn("arrêt choisi", self.resultat())

    def test_arret_mis_en_forme(self):
        """Gras, point final, accent décomposé : c'est un arrêt. Dans une phrase ou un commentaire : non."""
        cas = {"ARRÊT": True, "ARRET": True, "**ARRÊT**": True, "`ARRÊT`": True, "ARRÊT.": True,
               "**ARRÊT**.": True, "ARRE\u0302T": True, "Fini.\n\n__ARRÊT__\n": True,
               "Pas d'ARRÊT.": False, "ARRÊT ? Non.": False, "# ARRÊT": False, "ARRÊTER": False, "Arrêt": False}
        for texte, attendu in cas.items():
            with self.subTest(texte):
                rep = {"texte": texte, "jetons_lus": 1, "jetons_ecrits": 1}
                self.remplacer(atelier, "demander", mock.Mock(return_value=rep))
                f = exemple("fiche-02-code.json") | {"tours": 2}
                issue = atelier.un_essai(f, None, 1, mock.Mock(), time.monotonic() + 60)
                self.assertEqual(issue, ("arrêt choisi", 1) if attendu else ("non résolu", 2))

    def jouer_avec_panne(self, demander, evaluer):
        """Un seul essai ; rend le tableau, et la ligne « issue » du journal."""
        self.remplacer(atelier, "demander", demander)
        self.remplacer(atelier, "evaluer", evaluer)
        journal = mock.Mock()
        f = exemple("fiche-02-code.json") | {"essais": 1, "tours": 5}
        corps = atelier.jouer_code(f, journal, time.monotonic() + 60)
        noter = journal.noter.call_args_list
        issue, = [c.kwargs for c in noter if c.args[0] == "issue"]
        self.assertEqual(issue["issue"], "panne technique")
        # Le compte annoncé est celui des réponses vraiment écrites au journal.
        self.assertEqual(issue["tours"], sum(c.args[0] == "reponse" for c in noter))
        return corps, issue["tours"]

    def test_panne_garde_les_tours_deja_recus(self):
        """Le modèle ou le bac à sable lâche en route : les réponses reçues restent comptées."""
        rep = {"texte": "```python\n1\n```", "jetons_lus": 1, "jetons_ecrits": 1}
        faux, panne = [{"verdict": "faux", "sortie": "", "erreur": ""}], atelier.Panne("coupé")
        cas = {"modèle, premier tour": ([panne], [], 0),
               "modèle, troisième tour": ([rep, rep, panne], [faux, faux], 2),
               "bac à sable, deuxième tour": ([rep, rep], [faux, panne], 2)}
        for nom, (reponses, resultats, attendu) in cas.items():
            with self.subTest(nom):
                corps, tours = self.jouer_avec_panne(mock.Mock(side_effect=reponses), mock.Mock(side_effect=resultats))
                self.assertEqual(tours, attendu)
                self.assertIn(f"| panne technique | {attendu} |", corps)

    def test_refuser_n_approuve_rien(self):
        (atelier.dossiers()["fiches"] / "f.json").write_bytes(octets(exemple("fiche-02-code.json")))
        with mock.patch("builtins.input", return_value="non"), self.assertRaises(SystemExit):
            atelier.cmd_approuver("f.json")
        self.assertEqual(list(atelier.dossiers()["approuvees"].iterdir()), [])

    def test_modifier_la_fiche_apres_accord_ne_change_rien(self):
        f = exemple("fiche-01-discussion.json") | {"tours": 1}
        self.deposer(f)
        (atelier.dossiers()["fiches"] / "f.json").write_bytes(octets(f | {"sujet": "PIÈGE"}))
        recues = self.faux_serveur(["a", "b"])
        atelier.cmd_lancer()
        self.assertNotIn("PIÈGE", json.dumps(recues, ensure_ascii=False))

    def test_copie_approuvee_alteree_est_ignoree(self):
        self.deposer(exemple("fiche-01-discussion.json"))
        copie = next(atelier.dossiers()["approuvees"].iterdir())
        copie.write_bytes(copie.read_bytes() + b" ")
        recues = self.faux_serveur([])
        atelier.cmd_lancer()
        self.assertEqual(recues, [])

    def test_nom_de_fiche_hors_dossier(self):
        for nom in ("../secret.json", "a/b.json", "f.txt"):
            with self.subTest(nom=nom), self.assertRaises(SystemExit):
                atelier.cmd_approuver(nom)

    def test_redemarrages_rates_respectent_la_duree_maximale(self):
        """Chaque redémarrage raté peut durer deux minutes : la fiche doit quand même s'arrêter."""
        faux = mock.Mock(return_value=mock.Mock(returncode=1))
        self.remplacer(atelier, "docker", faux)
        f = exemple("fiche-02-code.json") | {"redemarrer": True, "essais": 5}
        corps = atelier.jouer_code(f, mock.Mock(), time.monotonic() - 1)
        self.assertIn("5 essai(s) non terminé(s)", corps)
        faux.assert_not_called()

    def test_ordre_melange_mais_reproductible(self):
        self.remplacer(atelier, "un_essai", lambda *a, **k: ("réussi", 1))
        f = exemple("fiche-02-code.json") | {"contextes": [{"nom": n, "texte": n} for n in "AB"]}
        a, b = (atelier.jouer_code(f, mock.Mock(), time.monotonic() + 60) for _ in range(2))
        self.assertEqual(a, b)
        self.assertEqual(a.count("réussi"), 2 * f["essais"])


def fiche_paires(paires=10, essais=3, **autres):
    noms = [(f"R{i}", f"T{i}") for i in range(paires)]
    return exemple("fiche-02-code.json") | {
        "contextes": [{"nom": n, "texte": n} for duo in noms for n in duo],
        "paires": [{"recit": a, "temoin": b} for a, b in noms], "essais": essais} | autres


class SeriesAppariees(Cas):
    def test_paires_refusees(self):
        bonne = fiche_paires(2)
        self.assertEqual(atelier.lire_fiche(octets(bonne)), bonne)
        p = bonne["paires"]
        for nom, q in {"vide": [], "oubli": p[:1], "double": p + p[:1], "nom inconnu": [p[0], {"recit": "R1", "temoin": "X"}],
                       "même nom": [p[0], {"recit": "R1", "temoin": "R1"}], "pas du texte": [p[0], {"recit": "R1", "temoin": 3}],
                       "champ en trop": [p[0], p[1] | {"x": 1}], "pas une liste": "R0"}.items():
            with self.subTest(nom), self.assertRaises(atelier.Refus):
                atelier.lire_fiche(octets(bonne | {"paires": q}))
        with self.assertRaises(atelier.Refus):
            atelier.lire_fiche(octets({k: v for k, v in bonne.items() if k != "contextes"}))

    def test_blocs_adjacents_et_equilibres(self):
        for essais in (1, 3, 4):
            for graine in range(50):
                f = fiche_paires(essais=essais, graine=graine)
                plan = [(c["nom"], n) for c, n in atelier.tirer_ordre(f)]
                self.assertEqual(len(set(plan)), 20 * essais)
                premiers = {}
                for (a, n), (b, m) in zip(plan[::2], plan[1::2]):
                    self.assertEqual((a[1:], n, {a[0], b[0]}), (b[1:], m, {"R", "T"}))
                    premiers[a[1:]] = premiers.get(a[1:], 0) + (a[0] == "R")
                for k in premiers.values():
                    self.assertLessEqual(abs(2 * k - essais), essais % 2)

    def test_les_six_orientations_ont_la_meme_chance(self):
        vues = {}
        for graine in range(6000):
            plan = atelier.tirer_ordre(fiche_paires(1, graine=graine))
            cle = tuple(sorted(n for c, n in plan[::2] if c["nom"] == "R0"))
            vues[cle] = vues.get(cle, 0) + 1
        self.assertEqual(len(vues), 6)
        for k in vues.values():
            self.assertAlmostEqual(k, 1000, delta=150)

    def test_ordre_note_avant_le_premier_appel(self):
        self.remplacer(atelier, "un_essai", mock.Mock(side_effect=TimeoutError))
        journal, f = mock.Mock(), fiche_paires(2)
        atelier.jouer_code(f, journal, time.monotonic() + 60)
        premier = journal.noter.call_args_list[0]
        self.assertEqual(premier.args, ("ordre",))
        self.assertEqual(premier.kwargs["essais"], [[c["nom"], n] for c, n in atelier.tirer_ordre(f)])

    def test_bornes_du_contre_exemple(self):
        """24 essais faits par bras sur 30, 12 succès contre 3 : de +10 à +50 points, pas +37,5."""
        def vus(lettre, bons):
            return [(f"{lettre}{i % 10}", "réussi" if i < bons else "non résolu") for i in range(24)]
        f = fiche_paires()
        b = atelier.bilan_interrompu(f, vus("R", 12) + vus("T", 3))
        self.assertEqual((b["bornes_points"], b["recit"]["non_faits"], b["temoin"]["non_faits"]), ([10, 50], 6, 6))
        # Une panne ne dit rien du modèle : sans résultat, comme un essai non fait.
        b = atelier.bilan_interrompu(f, vus("R", 12) + vus("T", 3)[:-1] + [("T3", "panne technique")])
        self.assertEqual((b["bornes_points"], b["temoin"]["pannes"], b["temoin"]["non_faits"]), ([6.7, 50], 1, 6))

    def test_duree_depassee_au_milieu_d_un_bloc(self):
        self.remplacer(atelier, "un_essai", mock.Mock(side_effect=[("réussi", 1)] * 3 + [TimeoutError]))
        journal = mock.Mock()
        corps = atelier.jouer_code(fiche_paires(2), journal, time.monotonic() + 60)
        self.assertIn("non concluante", corps)
        self.assertIn("9 essai(s) non terminé(s)", corps)
        dernier = journal.noter.call_args
        self.assertEqual((dernier.args, dernier.kwargs["cause"]), (("serie_interrompue",), "Durée maximale atteinte"))
        self.assertEqual(dernier.kwargs["recit"]["non_faits"] + dernier.kwargs["temoin"]["non_faits"], 9)

    def test_serie_complete_sans_mention_d_interruption(self):
        self.remplacer(atelier, "un_essai", lambda *a, **k: ("réussi", 1))
        corps = atelier.jouer_code(fiche_paires(2), mock.Mock(), time.monotonic() + 60)
        self.assertEqual((corps.count("| réussi |"), "interrompue" in corps), (12, False))
        sys.stdout.flush()
        ecran = (self.base / "ecran.txt").read_text(encoding="utf-8")
        self.assertEqual((ecran.count("terminé"), "réussi" in ecran), (12, False))

    def test_arret_au_clavier_publie_les_essais_faits(self):
        self.faux_serveur([])
        for fiche, attendu in ((fiche_paires(1), "non concluante"), (exemple("fiche-02-code.json"), "2 essai(s) non terminé(s)")):
            with self.subTest(attendu):
                self.remplacer(atelier, "BASE", self.base / attendu[:3].strip())
                self.remplacer(atelier, "un_essai", mock.Mock(side_effect=[("réussi", 1), KeyboardInterrupt]))
                d = atelier.dossiers()
                (d["fiches"] / "f.json").write_bytes(octets(fiche))
                with mock.patch("builtins.input", return_value="oui"):
                    atelier.cmd_approuver("f.json")
                atelier.cmd_lancer()
                texte = next(d["resultats"].glob("*.md")).read_text(encoding="utf-8")
                for morceau in ("| réussi | 1 |", "Arrêté par Xavier", attendu):
                    self.assertIn(morceau, texte)


if __name__ == "__main__":
    unittest.main()
