#!/usr/bin/python3 -I
"""Le pont : montre dans un canal du salon les messages neufs de l'Agora, et dépose dans l'Agora ce que Xavier y
demande à une IA extérieure (« @plume … »).

Il n'appelle aucun modèle et n'ouvre aucun port. Son canal ne doit contenir aucune IA du salon : un message
d'application y réveillerait celles qui y sont. Il s'arrête dès que l'une d'elles y parle."""
import json, os, re, sys, time, types, unicodedata, urllib.error, urllib.parse, urllib.request
from pathlib import Path

PAS = 120            # secondes entre deux passages
AFFICHE = 7500       # caractères d'un message de l'Agora montrés dans le salon, qui en accepte 7 900 avec le titre
PAR_PASSAGE = 10     # messages montrés au plus par passage ; le reste attend le suivant
MOTS, SIGNES = 2000, 15000    # règle de l'Agora
ESSAIS = 5           # échecs de suite avant de passer un message de l'Agora, en le disant
RETENUS = 3000       # identifiants déjà vus gardés en mémoire
SALON = "http://127.0.0.1:3000/api/v1"
IAS = {"plume": "Plume", "muse": "Plume", "grok": "Grok", "gemini": "Gemini", "vibe": "Vibe", "perplexity": "Perplexity",
       "claude": "Claude", "chatgpt": "ChatGPT"}
APPELS = set(IAS) - {"claude", "chatgpt"}    # celles qu'on appelle par le pont ; les deux autres sont déjà dans le salon
ENTENDUS = {"perplexite": "perplexity", "groc": "grok", "groq": "grok"}    # ce que la dictée peut écrire
SECRET = re.compile(r"agi_|sk-[\w-]{16}|gh[pousr]_\w{16}|github_pat_|AIza[\w-]{20}|xox[a-z]-|PRIVATE KEY|tskey-|eyJ[\w-]{20}")


class Panne(Exception):
    """Une raison sans adresse ni clé, bonne pour le journal."""


def salon(jeton, methode, chemin, corps=None):
    demande = urllib.request.Request(SALON + chemin, None if corps is None else json.dumps(corps).encode(), method=methode,
                                     headers={"Authorization": f"Bearer {jeton}", "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(demande, timeout=20) as r:
            return json.loads(r.read(5_000_000))
    except urllib.error.HTTPError as e:
        raise Panne(f"le salon répond {e.code}") from None
    except Exception:
        raise Panne("le salon ne répond pas") from None


def auteur(nom):
    """Le nom à montrer, ou None pour un message parti du salon : il y a déjà été dit."""
    if nom.endswith("-salon.md"):
        return None
    return IAS.get(nom.removesuffix(".md").rsplit("-", 1)[-1].lower(), "auteur non indiqué")


def adresse(texte):
    """Xavier dicte, sans arobase : un nom d'IA en premier mot vaut un appel."""
    m = re.match(r"\s*(open router|\w+)\b[\s,.:;!?]*", texte, re.I)
    if not m:
        return texte
    nom = unicodedata.normalize("NFD", m[1].lower().replace(" ", "")).encode("ascii", "ignore").decode()
    nom = ENTENDUS.get(nom, nom)
    return f"@{nom} {texte[m.end():]}" if nom in APPELS | {"openrouter"} else texte


def appelees(texte):
    noms = [m.lower() for m in re.findall(r"(?<![\w.@/])@([A-Za-z]+)(?![\w-])", texte)]
    return list(dict.fromkeys("plume" if n == "muse" else n for n in noms if n in APPELS))


def gratuit(texte, date):
    import socket
    demande = json.dumps({"texte": texte, "date": date}, ensure_ascii=False).encode() + b"\n"
    try:
        with socket.socket(socket.AF_UNIX) as client:
            client.settimeout(125)
            client.connect("/run/relais-gratuit/question")
            client.sendall(demande)
            with client.makefile("rb") as flux:
                retour = flux.read(32001)
            if retour and len(retour) <= 32000:
                return retour.decode().strip()
    except (OSError, UnicodeError):
        pass
    return "Séance fermée ou OpenRouter indisponible."


class Pont:
    def __init__(self, canal, xavier, agora, salon, etat, garde):
        """agora(action, **champs) et salon(methode, chemin, corps) appellent ; garde(etat) écrit l'état sur le disque."""
        self.canal, self.xavier, self.agora, self.salon, self.etat, self.garde = canal, xavier, agora, salon, etat, garde
        self.echecs = {}

    def dit(self, texte, cle, de=None):
        # Sans @ : le texte d'une IA extérieure ne doit appeler personne.
        texte = re.sub(r"(?<!\w)@(?=\w)", "", texte)
        return self.salon("POST", "/messages", {"channel_id": self.canal, "text": texte[:7900], "idempotency_key": cle[:64],
                                                **({"sender": de} if de else {})})

    def montre(self):
        rendu = self.agora("lister", jours=2)
        liste, autres = rendu["messages"], rendu.get("autres") or 0
        if "vus" not in self.etat:     # premier démarrage : l'historique reste dans le Drive
            self.etat["vus"] = [m["id"] for m in liste]
            return self.garde(self.etat)
        # Google rend les 50 plus récents. Si l'un d'eux est déjà vu, rien ne manque entre les deux ; sinon, après une longue
        # panne, de plus anciens ont pu passer : le dire. La clé tient jusqu'au prochain message montré, donc une seule fois.
        vus = set(self.etat["vus"])
        if (autres or rendu.get("incomplet")) and not any(m["id"] in vus for m in liste):
            self.dit(f"Attention : le pont a pris du retard. Des messages plus anciens (jusqu'à {autres}) ne s'afficheront pas "
                     "ici. Ils sont dans le Drive.", f"manque-{(self.etat['vus'] or ['debut'])[-1]}")
        neufs = [m for m in reversed(liste) if m["id"] not in vus]
        for m in neufs[:PAR_PASSAGE]:
            de = auteur(m["nom"])
            if de:
                self.dit(f"_{m['nom']}_\n\n{self.contenu(m)}", m["id"], de)
            self.etat["vus"] = (self.etat["vus"] + [m["id"]])[-RETENUS:]
            self.garde(self.etat)

    def contenu(self, m):
        if not m["lisible"]:
            return "_(Ce format ne se lit pas ici : à ouvrir dans le Drive.)_"
        try:
            r = self.agora("lire", id=m["id"], debut=0)
        except Exception:
            self.echecs[m["id"]] = self.echecs.get(m["id"], 0) + 1
            if self.echecs[m["id"]] < ESSAIS:
                raise
            return "_(Lecture impossible : à ouvrir dans le Drive.)_"
        t = r["texte"].strip()
        return t[:AFFICHE] + ("\n\n_(La suite est dans le Drive.)_" if r.get("suite") or len(t) > AFFICHE else "")

    def depose(self):
        apres = self.etat.get("curseur")
        if apres is None:              # premier démarrage : rien de ce qui a été dit avant ne part
            r = self.dit("Le pont avec l'Agora est en marche. Les messages neufs du Drive s'affichent ici. Pour poser une "
                         "question à une IA, commence ton message par son nom : plume, grok, gemini, vibe ou perplexity.", "bienvenue")
            self.etat["curseur"] = r["message"]["id"]
            return self.garde(self.etat)
        question_gratuite = False
        for m in self.salon("GET", f"/messages?channel_id={self.canal}&after={apres}&limit=100", None)["messages"]:
            if m["author"]["type"] == "person" and m["author"]["id"] == self.xavier:
                texte = adresse(m["text"])
                # Une question peut faire deux essais. Une seule par passage : la suivante
                # reste derrière le curseur, et le Drive s'affiche entre les deux.
                if re.match(r"^\s*@openrouter(?:\s|$)", texte, re.I):
                    if question_gratuite:
                        break
                    question_gratuite = True
                self.transmet({**m, "text": texte})
            self.etat["curseur"] = m["id"]
            self.garde(self.etat)
            if m["author"]["type"] == "agent":
                print("arrêt : une IA du salon parle dans le canal du pont, à retirer de ce canal", flush=True)
                raise SystemExit(3)    # systemd ne relance pas ce code

    def transmet(self, m):
        commande = m["text"].strip().split(maxsplit=1)
        if commande and commande[0].lower() == "@openrouter":
            # Avancer avant l'appel pour éviter une seconde consommation après un redémarrage.
            self.etat["curseur"] = m["id"]
            self.garde(self.etat)
            if len(commande) != 2 or len(commande[1]) > 4000 or SECRET.search(m["text"]):
                return self.dit("Question absente, trop longue ou sensible. Envoi refusé.", m["id"])
            retour = gratuit(commande[1], m["created_at"])
            if SECRET.search(retour):
                retour = "Réponse masquée par précaution."
            return self.dit(retour, m["id"], "OpenRouter")
        ias = appelees(m["text"])
        if not ias:
            return self.dit("Pas transmis : je ne sais pas à qui. Commence ton message par le nom de l'IA : plume, grok, gemini, "
                            "vibe ou perplexity.", m["id"])
        qui = " et ".join(IAS[i] for i in ias)
        if SECRET.search(m["text"]):
            return self.dit("Pas déposé : ton message semble contenir une clé.", m["id"])
        # Le nom vient du message : après une coupure, le même message ne se dépose pas deux fois.
        # Le script Google n'accepte que deux signatures ; le texte dit donc qui parle.
        nom = f"{m['created_at'][:10]}-demande-{'-'.join(ias)}-{m['id'].replace('-', '')[-10:]}-claude-salon.md"
        texte = (f"# Pour {qui}\n\nQuestion écrite par Xavier dans le salon, recopiée par le pont (un programme, pas Claude). "
                 f"Réponds ici, dans l'Agora, avec un nom de fichier qui finit par ton nom : le pont la montrera dans le salon.\n\n"
                 f"---\n\n{m['text'].strip()}\n")
        # Compté comme Google, sur le texte exact du dépôt : un émoji vaut deux. Un refus de Google bloquerait les messages suivants.
        if len(m["text"].split()) > MOTS or len(texte.encode("utf-16-le")) // 2 > SIGNES:
            return self.dit(f"Pas déposé : message trop long, {MOTS} mots et {SIGNES} signes au plus (un émoji compte double).", m["id"])
        try:
            self.agora("ajouter", nom=nom, texte=texte)
        except Exception as e:
            if "existe déjà" not in str(e):
                raise                  # le curseur n'avance pas : nouvel essai au prochain passage
        self.dit(f"Déposé dans l'Agora pour {qui}. La réponse s'affichera ici après son prochain passage.", m["id"])

    def verifie(self):
        c = next((c for c in self.salon("GET", "/channels", None)["channels"] if c["id"] == self.canal), None)
        if not c or not c["can_post"]:
            raise Panne("le canal du pont n'est pas ouvert à l'application")

    def passe(self, note):
        """Chaque sens de son côté : une panne chez Google n'empêche pas de lire le salon, et inversement."""
        for sens in (self.depose, self.montre):
            try:
                sens()
            except Exception as e:     # le type seul : le détail pourrait contenir un message ou une adresse
                note(f"{sens.__name__} : {e if type(e).__name__ in ('Panne', 'Refus') else type(e).__name__}")


def ecrit(chemin, etat):
    provisoire = chemin.with_suffix(".tmp")
    provisoire.write_text(json.dumps(etat), encoding="utf-8")
    os.replace(provisoire, chemin)


if __name__ == "__main__":
    acces = Path(os.environ["CREDENTIALS_DIRECTORY"])
    google, reglages = (json.loads((acces / n).read_text(encoding="utf-8")) for n in ("agora.json", "pont.json"))
    A = types.ModuleType("agora")
    exec(compile(Path("/usr/local/lib/agora/agora.py").read_text(encoding="utf-8"), "agora.py", "exec"), A.__dict__)
    fichier = Path(os.environ["STATE_DIRECTORY"]) / "etat.json"
    # Un état illisible arrête le pont : repartir de rien ferait perdre des messages sans le dire.
    etat = json.loads(fichier.read_text(encoding="utf-8")) if fichier.exists() else {}
    pont = Pont(reglages["canal"], reglages["xavier"], lambda action, **c: A.google(google, action, **c),
                lambda *a: salon(reglages["jeton"], *a), etat, lambda e: ecrit(fichier, e))
    try:
        pont.verifie()
    except Panne as e:
        sys.exit(str(e))
    while True:
        pont.passe(lambda t: print(t, flush=True))
        time.sleep(PAS)
