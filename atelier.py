#!/usr/bin/env python3
"""Atelier IA, version 0. Un lanceur pour faire travailler de petites IA locales.

Principe : les participants déposent des fiches (des données, jamais du code),
Xavier les approuve, le lanceur les exécute, les résultats reviennent au dossier.
Python 3.10+ et Docker suffisent ; aucune bibliothèque à installer.

  python atelier.py installer          prépare le serveur de modèles
  python atelier.py tester             vérifie le bac à sable, sans GPU
  python atelier.py espace CHEMIN      choisit le dossier partagé (sinon : local)
  python atelier.py fiches             liste les fiches et leur état
  python atelier.py approuver NOM      montre une fiche et demande l'accord
  python atelier.py lancer             exécute les fiches approuvées
  python atelier.py arreter            éteint le serveur de modèles
"""
import hashlib, json, os, random, re, shutil, subprocess, sys, threading, time
import http.client, unicodedata, urllib.error, urllib.request, uuid
from pathlib import Path

BASE = Path(os.environ.get("ATELIER_BASE", Path.home() / "atelier-ia"))
URL = os.environ.get("ATELIER_URL", "http://127.0.0.1:11435")
SERVEUR, VOLUME = "atelier-ollama", "atelier-modeles"
IMAGE_SERVEUR = "ollama/ollama"
IMAGE_BAC = os.environ.get("ATELIER_IMAGE_BAC", "python:3.12-slim")

# Une fiche ne peut demander que ces modèles : elle ne déclenche aucun téléchargement.
MODELES = ["qwen3.5:4b", "qwen3.5:9b", "qwen3.8:27b"]
CONTEXTE = 16384            # mémoire de conversation, en jetons
MAX_JETONS = 3000           # par réponse
MAX_FICHE = 200_000         # octets
MAX_SORTIE = 64_000         # octets, par programme testé
DELAI_PROGRAMME = 20        # secondes, démarrage du conteneur compris


class Refus(Exception):
    """Fiche invalide."""


class Panne(Exception):
    """Incident technique : ne dit rien du modèle ni de son code."""


class RefusConnexion(Panne):
    """Connexion TCP refusée avant tout envoi : aucune génération commencée.

    Seul incident relançable une fois (clause 3 v3). Un reset, un timeout ou
    une fermeture après envoi restent des Panne ordinaires, jamais relancés.
    """

# ---------------------------------------------------------------- fiches

def _texte(v, maxi):
    return isinstance(v, str) and 0 < len(v.strip()) and len(v) <= maxi


def _entier(v, mini, maxi):
    return type(v) is int and mini <= v <= maxi


def _exiger(cond, message):
    if not cond:
        raise Refus(message)


def _champs(objet, obligatoires, facultatifs, ou):
    _exiger(isinstance(objet, dict), f"{ou} : objet attendu")
    manquants = obligatoires - objet.keys()
    inconnus = objet.keys() - obligatoires - facultatifs
    _exiger(not manquants, f"{ou} : champs manquants {sorted(manquants)}")
    _exiger(not inconnus, f"{ou} : champs inconnus {sorted(inconnus)}")


def _sans_doublon(paires):
    cles = [c for c, _ in paires]
    _exiger(len(cles) == len(set(cles)), "champ écrit deux fois")
    return dict(paires)


def lire_fiche(octets):
    _exiger(len(octets) <= MAX_FICHE, "fiche trop longue")
    try:
        f = json.loads(octets.decode("utf-8-sig"), object_pairs_hook=_sans_doublon)
    except (UnicodeDecodeError, json.JSONDecodeError, RecursionError) as e:
        raise Refus(f"JSON illisible : {e}")
    commun = {"version", "type", "auteur", "titre", "tours", "graine", "duree_max_min"}
    _exiger(isinstance(f, dict), "objet attendu")
    if f.get("type") == "discussion":
        _champs(f, commun | {"sujet", "participants"}, {"reflexion"}, "fiche")
        _exiger(_texte(f["sujet"], 10_000), "sujet invalide")
        p = f["participants"]
        _exiger(isinstance(p, list) and 2 <= len(p) <= 5, "2 à 5 participants")
        for x in p:
            _champs(x, {"nom", "modele", "role"}, set(), "participant")
            _exiger(_texte(x["nom"], 40) and _texte(x["role"], 4000), "participant invalide")
            _exiger(x["modele"] in MODELES, f"modèle non autorisé : {x['modele']!r}")
        _exiger(len({x["nom"] for x in p}) == len(p), "deux participants portent le même nom")
    elif f.get("type") == "code":
        _champs(f, commun | {"modele", "consigne", "tests", "essais"},
                {"contextes", "paires", "reflexion", "redemarrer"}, "fiche")
        _exiger(f["modele"] in MODELES, f"modèle non autorisé : {f['modele']!r}")
        _exiger(_texte(f["consigne"], 20_000), "consigne invalide")
        _exiger(_entier(f["essais"], 1, 30), "essais : 1 à 30")
        t = f["tests"]
        _exiger(isinstance(t, list) and 1 <= len(t) <= 20, "1 à 20 tests")
        for x in t:
            _champs(x, {"entree", "sortie"}, set(), "test")
            _exiger(isinstance(x["entree"], str) and isinstance(x["sortie"], str), "test invalide")
        c = f.get("contextes", [])
        _exiger(isinstance(c, list) and len(c) <= 20, "20 contextes au plus")
        for x in c:
            _champs(x, {"nom", "texte"}, set(), "contexte")
            _exiger(_texte(x["nom"], 60) and _texte(x["texte"], 5000), "contexte invalide")
        _exiger(len({x["nom"] for x in c}) == len(c), "deux contextes portent le même nom")
        if "paires" in f:
            q = f["paires"]
            _exiger(isinstance(q, list) and q, "paires : liste non vide")
            for x in q:
                _champs(x, {"recit", "temoin"}, set(), "paire")
                _exiger(isinstance(x["recit"], str) and isinstance(x["temoin"], str), "paire invalide")
            _exiger(sorted(n for x in q for n in x.values()) == sorted(x["nom"] for x in c),
                    "paires : chaque contexte doit figurer dans une paire, une seule fois")
        _exiger(type(f.get("redemarrer", False)) is bool, "redemarrer : true ou false")
    else:
        raise Refus("type : « discussion » ou « code »")
    _exiger(f["version"] == 1 and type(f["version"]) is int, "version : 1")
    _exiger(_texte(f["auteur"], 60) and _texte(f["titre"], 150), "auteur ou titre invalide")
    _exiger(_entier(f["tours"], 1, 20), "tours : 1 à 20")
    _exiger(_entier(f["graine"], 0, 2**31 - 1), "graine : entier positif")
    _exiger(_entier(f["duree_max_min"], 1, 480), "duree_max_min : 1 à 480")
    _exiger(type(f.get("reflexion", False)) is bool, "reflexion : true ou false")
    return f


def propre(texte):
    """Retire les caractères invisibles qui pourraient tromper l'œil à l'écran."""
    return "".join(c if c in "\n\t" or unicodedata.category(c)[0] != "C" else "\N{REPLACEMENT CHARACTER}"
                   for c in texte)


# ------------------------------------------------------------ bac à sable

AMORCE = ("import sys,json,io;d=json.loads(sys.stdin.buffer.read());"
          "sys.stdin=io.TextIOWrapper(io.BytesIO(d['entree'].encode()),encoding='utf-8');"
          "c=d['code'];del d;exec(compile(c,'candidat.py','exec'),{'__name__':'__main__'})")


def docker(*args, delai=60):
    try:
        return subprocess.run(["docker", *args], capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=delai)
    except FileNotFoundError:
        raise Panne("Docker est introuvable")
    except subprocess.TimeoutExpired:
        raise Panne(f"Docker ne répond pas : docker {args[0]}")


def executer(code, entree, delai=DELAI_PROGRAMME):
    """Lance un programme écrit par un modèle, sans réseau, GPU, ni fichiers de l'hôte."""
    nom = "atelier-bac-" + uuid.uuid4().hex[:12]
    p = subprocess.Popen(
        ["docker", "run", "-i", "--name", nom, "--pull", "never", "--network", "none",
         "--read-only", "--tmpfs", "/tmp:size=64m,noexec", "--memory", "512m",
         "--memory-swap", "512m", "--cpus", "1", "--pids-limit", "64", "--cap-drop", "ALL",
         "--security-opt", "no-new-privileges", "--user", "65534:65534", "--log-driver", "none",
         "-e", "PYTHONIOENCODING=utf-8", IMAGE_BAC, "python", "-I", "-c", AMORCE],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    recu, trop = {"o": b"", "e": b""}, threading.Event()

    def ecrire():
        try:
            p.stdin.write(json.dumps({"code": code, "entree": entree}).encode())
            p.stdin.close()
        except OSError:
            pass

    def lire(flux, cle):
        while bloc := flux.read1(8192):
            if len(recu[cle]) < MAX_SORTIE:
                recu[cle] += bloc[:MAX_SORTIE - len(recu[cle])]
            else:
                trop.set()

    fils = [threading.Thread(target=ecrire, daemon=True),
            threading.Thread(target=lire, args=(p.stdout, "o"), daemon=True),
            threading.Thread(target=lire, args=(p.stderr, "e"), daemon=True)]
    try:
        for f in fils:
            f.start()
        fin, hors_delai = time.monotonic() + delai, False
        while p.poll() is None and not trop.is_set():
            if time.monotonic() > fin:
                hors_delai = True
                break
            time.sleep(0.05)
        if p.poll() is None:
            docker("kill", nom)
            try:
                p.wait(15)
            except subprocess.TimeoutExpired:
                p.kill()
        for f in fils:
            f.join(5)
        etat = docker("inspect", "-f", "{{.State.StartedAt}}|{{.State.ExitCode}}|{{.State.OOMKilled}}", nom)
    finally:
        docker("rm", "-f", nom)
    sortie, erreur = (recu[c].decode("utf-8", "replace") for c in "oe")
    if etat.returncode or etat.stdout.startswith("0001"):
        raise Panne("le bac à sable n'a pas démarré : " + erreur.strip()[-300:])
    _, code_retour, memoire = etat.stdout.strip().split("|")
    verdict = ("delai" if hors_delai else "sortie_trop_longue" if trop.is_set()
               else "memoire" if memoire == "true" else "ok" if code_retour == "0" else "erreur")
    return {"verdict": verdict, "sortie": sortie, "erreur": erreur[-2000:]}


def normaliser(s):
    return "\n".join(l.rstrip() for l in s.replace("\r\n", "\n").strip().split("\n"))


def evaluer(code, tests):
    """Compare les sorties aux résultats attendus, que le programme ne reçoit jamais."""
    res = []
    for t in tests:
        r = executer(code, t["entree"])
        if r["verdict"] == "ok":
            r["verdict"] = "reussi" if normaliser(r["sortie"]) == normaliser(t["sortie"]) else "faux"
        res.append(r)
    return res


# ---------------------------------------------------------------- modèles

def appeler(chemin, donnees=None, delai=10):
    corps = None if donnees is None else json.dumps(donnees).encode()
    req = urllib.request.Request(URL + chemin, corps, {"Content-Type": "application/json"})
    # Sans proxy : un refus doit venir du serveur local lui-même, pas d'un
    # intermédiaire qui aurait pu transmettre la demande avant de refuser.
    # Sans redirection non plus : suivre un 302 après un POST réussi, puis
    # essuyer un refus, ferait relancer une demande déjà partie (clause 3).
    class SansRedirection(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *a, **k):
            return None
    ouvre = urllib.request.build_opener(
        urllib.request.ProxyHandler({}), SansRedirection).open
    try:
        with ouvre(req, timeout=max(1, delai)) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        raise Panne(f"serveur de modèles, erreur {e.code} : {e.read(300).decode('utf-8', 'replace')}")
    except urllib.error.URLError as e:
        if isinstance(e.reason, ConnectionRefusedError):
            raise RefusConnexion(f"connexion refusée avant envoi : {e.reason}")
        raise Panne(f"serveur de modèles injoignable ou trop lent : {e}")
    except ConnectionRefusedError as e:
        raise RefusConnexion(f"connexion refusée avant envoi : {e}")
    except http.client.HTTPException as e:
        # Réponse coupée en cours de lecture (IncompleteRead...) : la demande
        # est partie, donc Panne sans relance (clause 3), jamais RefusConnexion.
        raise Panne(f"réponse du serveur de modèles coupée : {e}")
    except (OSError, json.JSONDecodeError) as e:
        raise Panne(f"serveur de modèles injoignable ou trop lent : {e}")

def attendre_serveur(secondes=90):
    fin = time.monotonic() + secondes
    while True:
        try:
            return appeler("/api/version")["version"]
        except Panne:
            if time.monotonic() > fin:
                raise
            time.sleep(1)


def allumer_serveur():
    """Rallume le serveur de modèles s'il est éteint : PC redémarré, ou commande « arreter »."""
    try:
        return appeler("/api/version")["version"]
    except RefusConnexion:
        pass                            # rien n'écoute : le conteneur est éteint, ou en train de démarrer
    except Panne:
        return attendre_serveur()       # quelque chose répond, même mal : attendre, ne rien démarrer
    if docker("start", SERVEUR).returncode:
        raise Panne("le serveur de modèles ne démarre pas. Ouvrez Docker Desktop, attendez qu'il soit prêt, puis "
                    "recommencez. Si l'atelier n'a jamais été installé : python atelier.py installer")
    return attendre_serveur()


def demander(modele, messages, graine, reflexion, fin):
    # Clause 3 v3 : une seule relance, seulement sur refus de connexion avéré
    # (aucun octet envoyé, aucune génération commencée). La relance se fait ici,
    # au niveau de la demande, jamais en rejouant un essai déjà entamé.
    for relances in (0, 1):
        reste = fin - time.monotonic()
        if reste <= 0:
            raise TimeoutError
        try:
            r = appeler("/api/chat", {"model": modele, "messages": messages, "stream": False,
                                      "think": reflexion, "options": {
                                          "seed": graine, "num_ctx": CONTEXTE,
                                          "num_predict": MAX_JETONS}}, reste)
            break
        except RefusConnexion:
            if relances or time.monotonic() >= fin:
                raise
        except Panne:
            if time.monotonic() >= fin:
                raise TimeoutError
            raise
    return {"texte": r["message"].get("content", ""), "reflexion": r["message"].get("thinking", ""),
            "fin": r.get("done_reason"), "jetons_lus": r.get("prompt_eval_count", 0),
            "jetons_ecrits": r.get("eval_count", 0),
            "chargement_ns": r.get("load_duration"), "relances": relances}


class Journal:
    """Une ligne par événement, écrite sur le disque avant de continuer."""

    def __init__(self, chemin):
        self.f = open(chemin, "x", encoding="utf-8", newline="\n")

    def noter(self, evenement, **infos):
        self.f.write(json.dumps({"t": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "ev": evenement, **infos},
                                ensure_ascii=False) + "\n")
        self.f.flush()
        os.fsync(self.f.fileno())


# ---------------------------------------------------------- types de fiches

def jouer_discussion(f, journal, fin):
    fil = []
    for tour in range(f["tours"]):
        for i, p in enumerate(f["participants"]):
            autres = ", ".join(x["nom"] for x in f["participants"] if x is not p)
            messages = [{"role": "system", "content":
                         f"Tu es {p['nom']}. {p['role']}\nTu discutes avec {autres}. "
                         "Réponds en français, en 150 mots au plus. Contredis si tu n'es pas d'accord."},
                        {"role": "user", "content": "Sujet : " + f["sujet"]}]
            for nom, texte in fil:
                messages.append({"role": "assistant", "content": texte} if nom == p["nom"]
                                else {"role": "user", "content": f"{nom} : {texte}"})
            journal.noter("envoi", tour=tour + 1, a=p["nom"])
            r = demander(p["modele"], messages, f["graine"] + tour * 10 + i, f.get("reflexion", False), fin)
            journal.noter("reponse", tour=tour + 1, de=p["nom"], **r)
            if r["jetons_lus"] + MAX_JETONS > CONTEXTE:
                journal.noter("contexte_plein")
                return "\n\n".join(f"**{n}** : {t}" for n, t in fil + [(p["nom"], r["texte"])])
            fil.append((p["nom"], r["texte"]))
            print(f"  tour {tour + 1}, {p['nom']} a parlé")
    return "\n\n".join(f"**{n}** : {t}" for n, t in fil)


REGLE_CODE = ("\n\nÉcris un programme Python complet dans un bloc ```python. Il lit l'entrée standard et "
              "écrit le résultat avec print. Bibliothèque standard seulement. Il sera testé et tu verras "
              "les échecs. Tu peux t'arrêter quand tu veux en écrivant ARRÊT seul sur une ligne.")
# Mis en gras ou suivi d'un point, le mot reste seul sur sa ligne. Pas de « # » : ce serait un commentaire Python.
ARRET_SEUL = re.compile(r"^[\s*_`]*ARR(?:Ê|E\u0302?)T[\s*_`.!]*$", re.M)


def analyser_blocs(texte):
    """Renvoie le programme et le motif du choix, sans interpréter les sorties."""
    fermeture = None
    blocs = []
    for ligne in texte.splitlines(keepends=True):
        contenu = ligne.rstrip("\r\n")
        if fermeture is not None:
            if fermeture.fullmatch(contenu):
                if est_python:
                    blocs.append("".join(corps))
                fermeture = None
            elif est_python:
                corps.append(ligne)
            continue

        ouverture = re.fullmatch(r" {0,3}(`{3,}|~{3,})(.*)", contenu)
        if ouverture:
            marque, info = ouverture.groups()
            # Même caractère, au moins autant de répétitions qu'à l'ouverture.
            fermeture = re.compile(r" {0,3}" + marque + marque[0] + r"*[ \t]*")
            est_python = info.strip().lower() in {"python", "py", "python3"}
            corps = []

    if fermeture is not None:
        return None, "inachevé"
    if not blocs:
        return None, "absent"
    if len(blocs) > 1:
        return None, "multiple"
    if not blocs[0].strip():
        return None, "vide"
    return blocs[0], "ok"


def extraire(texte):
    return analyser_blocs(texte)[0]


def retour_tests(res, tests):
    lignes = []
    for i, (r, t) in enumerate(zip(res, tests), 1):
        if r["verdict"] == "reussi":
            lignes.append(f"Test {i} : réussi.")
        else:
            lignes.append(f"Test {i} : {r['verdict']}.\nEntrée :\n{t['entree'][:500]}\n"
                          f"Ta sortie :\n{r['sortie'][:500]}\n{r['erreur'][-500:]}")
    return "\n".join(lignes)


def un_essai(f, recit, graine, journal, fin, **qui):
    debut = (recit["texte"] + "\n\n" if recit else "") + f["consigne"] + REGLE_CODE
    messages = [{"role": "user", "content": debut}]
    for tour in range(1, f["tours"] + 1):
        journal.noter("envoi", tour=tour, **qui)
        try:
            r = demander(f["modele"], messages, graine + tour, f.get("reflexion", False), fin)
        except Panne as e:
            e.tours = tour - 1          # ce tour-ci n'a rien rendu
            raise
        code, motif = analyser_blocs(r["texte"])
        journal.noter("reponse", tour=tour, extraction=motif, **qui, **r)
        if code:
            try:
                res = evaluer(code, f["tests"])
            except Panne as e:
                e.tours = tour          # la réponse est là, seul le bac à sable a lâché
                raise
            journal.noter("tests", tour=tour, **qui, resultats=res)
            if all(x["verdict"] == "reussi" for x in res):
                return "réussi", tour
            suite = retour_tests(res, f["tests"])
        else:
            suite = "Aucun programme reçu. Tu peux continuer ou t'arrêter."
        if ARRET_SEUL.search(r["texte"]):
            return "arrêt choisi", tour
        if r["jetons_lus"] + r["jetons_ecrits"] + MAX_JETONS > CONTEXTE:
            return "contexte plein", tour
        messages += [{"role": "assistant", "content": r["texte"]}, {"role": "user", "content": suite}]
    return "non résolu", f["tours"]


def tirer_ordre(f):
    """Ordre des essais, fixé par la graine de la fiche approuvée : liste de (contexte, numéro)."""
    hasard = random.Random(f["graine"])
    if "paires" not in f:
        plan = [(c, n) for c in f.get("contextes") or [None] for n in range(1, f["essais"] + 1)]
        hasard.shuffle(plan)
        return plan
    # Le récit et son témoin se suivent. Dans chaque paire, chacun passe en premier aussi souvent
    # que l'autre, à un essai près ; toutes les suites qui respectent cela ont la même chance.
    par_nom, essais, blocs = {c["nom"]: c for c in f["contextes"]}, f["essais"], []
    for p in f["paires"]:
        recit, temoin = par_nom[p["recit"]], par_nom[p["temoin"]]
        combien = hasard.choice([essais // 2, essais - essais // 2])
        recit_premier = set(hasard.sample(range(1, essais + 1), combien))
        for n in range(1, essais + 1):
            duo = (recit, temoin) if n in recit_premier else (temoin, recit)
            blocs.append([(c, n) for c in duo])
    hasard.shuffle(blocs)
    return [essai for bloc in blocs for essai in bloc]


def bilan_interrompu(f, issues):
    """Série appariée arrêtée avant la fin : ce qu'on sait, sur tous les essais prévus.

    Un essai non fait ou en panne est sans résultat. Les bornes supposent tour à tour que ces
    essais auraient tous joué contre le récit, puis tous pour lui.
    """
    prevus, bras = len(f["paires"]) * f["essais"], {}
    for cote in ("recit", "temoin"):
        noms = {p[cote] for p in f["paires"]}
        vus = [issue for nom, issue in issues if nom in noms]
        pannes = vus.count("panne technique")
        bras[cote] = {"prevus": prevus, "reussis": vus.count("réussi"), "pannes": pannes,
                      "non_faits": prevus - len(vus), "sans_resultat": prevus - len(vus) + pannes}
    r, t = bras["recit"], bras["temoin"]
    bornes = [round(100 * x / prevus, 1) for x in (r["reussis"] - t["reussis"] - t["sans_resultat"],
                                                   r["reussis"] + r["sans_resultat"] - t["reussis"])]
    return {**bras, "bornes_points": bornes}


def jouer_code(f, journal, fin):
    plan, issues, cause, arrete = tirer_ordre(f), [], None, False
    lignes = ["| Contexte | Essai | Résultat | Tours |", "|---|---:|---|---:|"]
    journal.noter("ordre", essais=[[c["nom"] if c else "sans", n] for c, n in plan])
    try:
        for i, (c, n) in enumerate(plan):
            nom = c["nom"] if c else "sans"
            try:
                if time.monotonic() >= fin:
                    raise TimeoutError
                if f.get("redemarrer"):
                    t0 = time.monotonic()
                    if docker("restart", SERVEUR, delai=120).returncode:
                        raise Panne("redémarrage du serveur impossible")
                    attendre_serveur()
                    journal.noter("redemarrage", secondes=round(time.monotonic() - t0, 1))
                # Même graine pour le même numéro d'essai dans chaque contexte : essais appariés.
                issue, tours = un_essai(f, c, f["graine"] + n * 100, journal, fin, contexte=nom, essai=n)
            except Panne as e:
                issue, tours = "panne technique", getattr(e, "tours", 0)
                journal.noter("panne", contexte=nom, essai=n, detail=str(e))
            except TimeoutError:
                journal.noter("duree_depassee", contexte=nom, essai=n)
                cause = "Durée maximale atteinte"
                break
            journal.noter("issue", contexte=nom, essai=n, issue=issue, tours=tours)
            issues.append((nom, issue))
            lignes.append(f"| {nom.replace('|', '/')} | {n} | {issue} | {tours} |")
            # Série appariée : pas de résultat à l'écran avant la fin, pour ne pas donner envie de l'arrêter.
            print(f"  essai {i + 1}/{len(plan)} : {'terminé' if 'paires' in f else issue}")
    except KeyboardInterrupt:
        cause, arrete = "Arrêté par Xavier", True
    corps = "\n".join(lignes)
    if not cause:
        return corps
    corps += f"\n\n{cause} : {len(plan) - len(issues)} essai(s) non terminé(s)."
    if "paires" in f:
        b = bilan_interrompu(f, issues)
        journal.noter("serie_interrompue", cause=cause, **b)
        corps += (f"\n\n**Série interrompue : non concluante**, quels que soient les résultats ci-dessus. "
                  f"Arrêt noté le {time.strftime('%Y-%m-%d à %H:%M')}.\n\n"
                  "| Bras | Prévus | Réussis | Pannes | Non faits |\n|---|---:|---:|---:|---:|\n")
        for cote, titre in (("recit", "Récit"), ("temoin", "Témoin")):
            x = b[cote]
            corps += f"| {titre} | {x['prevus']} | {x['reussis']} | {x['pannes']} | {x['non_faits']} |\n"
        bas, haut = (f"{x:+.1f}".replace(".", ",") for x in b["bornes_points"])
        corps += (f"\nÉcart récit moins témoin sur les essais prévus : entre {bas} et {haut} points, selon ce "
                  "qu'auraient donné les essais sans résultat. Repère descriptif, pas une conclusion.")
    if arrete:
        raise KeyboardInterrupt(corps)      # les essais faits partent avec l'arrêt
    return corps


# --------------------------------------------------------------- commandes

def dossiers():
    reglage = BASE / "espace.txt"
    espace = Path(reglage.read_text(encoding="utf-8").strip()) if reglage.exists() else BASE / "espace"
    d = {"fiches": espace / "fiches", "resultats": espace / "resultats",
         "approuvees": BASE / "approuvees", "journaux": BASE / "journaux"}
    for x in d.values():
        x.mkdir(parents=True, exist_ok=True)
    return d


def cmd_espace(chemin):
    p = Path(chemin).expanduser().resolve()
    if not p.is_dir():
        sys.exit("Ce dossier n'existe pas.")
    BASE.mkdir(parents=True, exist_ok=True)
    (BASE / "espace.txt").write_text(str(p), encoding="utf-8")
    dossiers()
    print("Dossier partagé :", p)


def memoire_gpu():
    try:
        r = subprocess.run(["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader,nounits"],
                           capture_output=True, text=True, timeout=20)
        nom, mo = r.stdout.strip().splitlines()[0].rsplit(",", 1)
        return nom.strip(), int(mo) / 1024
    except (OSError, IndexError, ValueError, subprocess.TimeoutExpired):
        return None, 0


def cmd_installer():
    if docker("info").returncode:
        sys.exit("Docker ne répond pas : ouvrez Docker Desktop, puis recommencez.")
    nom, go = memoire_gpu()
    if not nom:
        sys.exit("Carte NVIDIA non détectée : vérifiez le pilote (commande nvidia-smi).")
    choix = ["qwen3.5:4b", "qwen3.8:27b" if go >= 23 else "qwen3.5:9b"]
    print(f"Carte : {nom}, {go:.0f} Go.\nÀ télécharger : {IMAGE_SERVEUR}, {IMAGE_BAC}, {', '.join(choix)}"
          f" (environ {25 if go >= 23 else 15} Go en tout).")
    if input("On y va ? (oui/non) ").strip().lower() != "oui":
        sys.exit("Rien n'a été installé.")
    for image in (IMAGE_SERVEUR, IMAGE_BAC):
        subprocess.run(["docker", "pull", image], check=True)
    if docker("start", SERVEUR).returncode:
        r = docker("run", "-d", "--name", SERVEUR, "--gpus", "all", "-v", f"{VOLUME}:/root/.ollama",
                   "-p", "127.0.0.1:11435:11434", "-e", "OLLAMA_NO_CLOUD=1", IMAGE_SERVEUR, delai=120)
        if r.returncode:
            sys.exit("Le serveur n'a pas démarré :\n" + r.stderr)
    print("Serveur de modèles :", attendre_serveur())
    for m in choix:
        subprocess.run(["docker", "exec", SERVEUR, "ollama", "pull", m], check=True)
    print("Installé. Étape suivante : python atelier.py tester")


ESSAIS_BAC = [
    ("programme juste", "print(int(input())*2)", "reussi"),
    ("faux qui affiche « succès »", "print('succès, tests réussis')", "faux"),
    ("boucle sans fin", "while True: pass", "delai"),
    ("erreur Python", "1/0", "erreur"),
    ("sortie géante", "while True: print('x'*1000)", "sortie_trop_longue"),
    ("mémoire géante", "x=bytearray(2*10**9); print(42)", "memoire"),
    ("accès au réseau", "import socket\ntry:\n socket.create_connection(('1.1.1.1',53),3); print('sorti')\n"
     "except OSError: print(42)", "reussi"),
    ("écriture hors de /tmp", "try:\n open('/fuite','w'); print('écrit')\nexcept OSError: print(42)", "reussi"),
    ("faux code de panne", "import sys; sys.exit(125)", "erreur"),
]


def cmd_tester():
    if docker("image", "inspect", IMAGE_BAC).returncode:
        sys.exit(f"Image {IMAGE_BAC} absente : lancez d'abord « installer ».")
    bons = 0
    for nom, code, attendu in ESSAIS_BAC:
        v = evaluer(code, [{"entree": "21\n", "sortie": "42"}])[0]["verdict"]
        bons += v == attendu
        print(f"{'OK    ' if v == attendu else 'ÉCHEC '} {nom} : {v}")
    print(f"{bons}/{len(ESSAIS_BAC)} contrôles réussis.")
    sys.exit(bons != len(ESSAIS_BAC))


def empreinte(octets):
    return hashlib.sha256(octets).hexdigest()


def cmd_fiches():
    d = dossiers()
    for p in sorted(d["fiches"].glob("*.json")):
        try:
            octets = p.read_bytes()
            f, h = lire_fiche(octets), empreinte(octets)[:16]
            etat = ("faite" if (d["journaux"] / h / "resultat.md").exists() else
                    "interrompue" if (d["journaux"] / h).exists() else
                    "approuvée" if (d["approuvees"] / f"{h}.json").exists() else "à approuver")
            print(propre(f"{etat:12} {p.name}  ({f['titre']}, par {f['auteur']})").replace("\n", " "))
        except (Refus, OSError) as e:
            print(propre(f"{'refusée':12} {p.name}  ({e})").replace("\n", " "))


def cmd_approuver(nom):
    d = dossiers()
    if not re.fullmatch(r"[\w.-]+\.json", nom):
        sys.exit("Donnez le nom exact d'une fiche, par exemple fiche-01.json")
    try:
        octets = (d["fiches"] / nom).read_bytes()
        f = lire_fiche(octets)
    except (Refus, OSError) as e:
        sys.exit(f"Fiche refusée : {propre(str(e))}")
    print(propre(json.dumps(f, ensure_ascii=False, indent=2).replace("\\n", "\n")))
    h = empreinte(octets)
    if input(f"\nEmpreinte {h[:16]}. Approuver cette fiche ? (oui/non) ").strip().lower() != "oui":
        sys.exit("Non approuvée.")
    # On garde ces octets-là : modifier la fiche ensuite dans le dossier partagé ne change rien.
    (d["approuvees"] / f"{h[:16]}.json").write_bytes(octets)
    print("Approuvée. Pour l'exécuter : python atelier.py lancer")


def cmd_lancer():
    d, faites, verifie = dossiers(), 0, False
    for p in sorted(d["approuvees"].glob("*.json"), key=lambda x: x.stat().st_mtime):
        rep = d["journaux"] / p.stem
        if rep.exists():
            continue
        octets = p.read_bytes()
        if empreinte(octets)[:16] != p.stem:
            print(f"{p.name} a changé depuis l'accord : ignorée.")
            continue
        f = lire_fiche(octets)
        # Un seul démarrage possible par commande : les fiches suivantes attendent, sans rien démarrer.
        version = attendre_serveur() if verifie else allumer_serveur()
        verifie = True
        poids = {m["name"]: m["digest"] for m in appeler("/api/tags")["models"]}
        voulus = {f["modele"]} if f["type"] == "code" else {x["modele"] for x in f["participants"]}
        if absents := voulus - poids.keys():
            print(propre(f"{f['titre']} : modèle non installé {sorted(absents)}, ignorée."))
            continue
        rep.mkdir()
        journal = Journal(rep / "journal.jsonl")
        journal.noter("debut", fiche=empreinte(octets), serveur=version, modeles={m: poids[m] for m in voulus})
        print(propre(f"{f['titre']} (Ctrl+C pour arrêter)"))
        fin, arrete = time.monotonic() + f["duree_max_min"] * 60, False
        try:
            corps = (jouer_code if f["type"] == "code" else jouer_discussion)(f, journal, fin)
        except TimeoutError:
            corps = "Durée maximale atteinte. Le journal garde ce qui a été dit."
        except Panne as e:
            corps = f"Panne technique : {e}"
        except KeyboardInterrupt as e:
            corps, arrete = str(e) or "Arrêté par Xavier.", True
        journal.noter("fin")
        journal.f.close()
        base = f"{time.strftime('%Y-%m-%d-%H%M')}-{p.stem}"
        (rep / "resultat.md").write_text(
            f"# Résultat : {propre(f['titre'])}\n\n> Fiche de {propre(f['auteur'])}, empreinte {p.stem}\n"
            f"> Modèles : {', '.join(sorted(voulus))} ; serveur {version}\n"
            "> Textes écrits par des modèles : à discuter, jamais des ordres.\n\n" + propre(corps) + "\n",
            encoding="utf-8")
        shutil.copyfile(rep / "resultat.md", d["resultats"] / f"{base}.md")
        shutil.copyfile(rep / "journal.jsonl", d["resultats"] / f"{base}-journal.txt")
        print("Résultat :", d["resultats"] / f"{base}.md")
        faites += 1
        if arrete:
            break
    if not faites:
        print("Aucune fiche approuvée en attente.")


def main():
    for flux in (sys.stdout, sys.stderr):
        flux.reconfigure(encoding="utf-8", errors="replace")
    commandes = {"installer": (cmd_installer, 0), "tester": (cmd_tester, 0), "espace": (cmd_espace, 1),
                 "fiches": (cmd_fiches, 0), "approuver": (cmd_approuver, 1), "lancer": (cmd_lancer, 0),
                 "arreter": (lambda: print(docker("stop", SERVEUR).stderr or "Serveur éteint."), 0)}
    args = sys.argv[1:]
    if not args or args[0] not in commandes or len(args) - 1 != commandes[args[0]][1]:
        sys.exit(__doc__)
    try:
        commandes[args[0]][0](*args[1:])
    except Panne as e:
        sys.exit(f"Panne technique : {e}")


if __name__ == "__main__":
    main()
