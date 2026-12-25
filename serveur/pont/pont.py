#!/usr/bin/python3 -I
"""Le pont : montre dans un canal du salon les messages neufs de l'Agora, et dépose dans l'Agora ce que Xavier y
demande à une IA extérieure (« @plume … »).

Il n'appelle aucun modèle et n'ouvre aucun port. Son canal ne doit contenir aucune IA du salon : un message
d'application y réveillerait celles qui y sont. Il s'arrête dès que l'une d'elles y parle."""
import json, os, re, sys, time, types, urllib.error, urllib.parse, urllib.request
from pathlib import Path

PAS = 120            # secondes entre deux passages
PAR_PASSAGE = 10     # messages montrés au plus par passage ; le reste attend le suivant
MOTS = 200           # règle de l'Agora
ESSAIS = 5           # échecs de suite avant de passer un message de l'Agora, en le disant
RETENUS = 3000       # identifiants déjà vus gardés en mémoire
SALON = "http://127.0.0.1:3000/api/v1"
IAS = {"plume": "Plume", "muse": "Plume", "grok": "Grok", "gemini": "Gemini", "vibe": "Vibe", "perplexity": "Perplexity",
       "claude": "Claude", "chatgpt": "ChatGPT"}
APPELS = set(IAS) - {"claude", "chatgpt"}    # celles qu'on appelle par le pont ; les deux autres sont déjà dans le salon
SECRET = re.compile(r"agi_|sk-[\w-]{16}|gh[pousr]_\w{16}|github_pat_|AIza[\w-]{20}|xox[a-z]-|PRIVATE KEY|tskey-|eyJ[\w-]{20}")


# Seul le relais vérifie la disponibilité et les tarifs au moment de l'appel.
AGENTS = {
    "Gemma26": "google/gemma-4-26b-a4b-it:free",
    "Gemma31": "google/gemma-4-31b-it:free",
    "Liquid": "liquid/lfm-3-1.7b:free",
    "Nano": "nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free",
    "Ultra": "nvidia/nemotron-3-ultra-550b-a55b:free",
    "Lightning": "nvidia/nemotron-3.5-lightning:free",
    "Vision": "nvidia/nemotron-3.5-super-vl:free",
    "Particle": "particle-ai/particle-1:free",
    "Intellect": "prime-intellect/intellect-4:free",
    "Flint": "recursive/flint-v1.1:free",
    "GLM": "z-ai/glm-5.3:free"
}
PAR_NOM = {nom.casefold(): nom for nom in AGENTS}
PAR_MODELE = {modele: nom for nom, modele in AGENTS.items()}


def agent(texte):
    """Une adresse explicite au début, même si le téléphone ajoute une virgule."""
    m = re.fullmatch(r"@([a-zA-Z0-9]+)(?:[:,]|\s|$)(.*)", texte.strip(), re.S)
    if not m:
        return None, ""
    nom = PAR_NOM.get(m[1].casefold())
    return nom, m[2].strip()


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
        return r["texte"].strip() + ("\n\n_(La suite est dans le Drive.)_" if r.get("suite") else "")

    def depose(self):
        apres = self.etat.get("curseur")
        if apres is None:              # premier démarrage : rien de ce qui a été dit avant ne part
            r = self.dit("Le pont avec l'Agora est en marche. Les messages neufs du Drive s'affichent ici. Pour poser une "
                         "question à une IA, écris son nom avec un arobase : plume, grok, gemini, vibe ou perplexity.", "bienvenue")
            self.etat["curseur"] = r["message"]["id"]
            return self.garde(self.etat)
        for m in self.salon("GET", f"/messages?channel_id={self.canal}&after={apres}&limit=100", None)["messages"]:
            if m["author"]["type"] == "person" and m["author"]["id"] == self.xavier:
                self.transmet(m)
            self.etat["curseur"] = m["id"]
            self.garde(self.etat)
            if m["author"]["type"] == "agent":
                print("arrêt : une IA du salon parle dans le canal du pont, à retirer de ce canal", flush=True)
                raise SystemExit(3)    # systemd ne relance pas ce code

    def transmet(self, m):
        commande = m["text"].strip().split(maxsplit=1)
        if m["text"].strip().casefold() == "@agents":
            annuaire = "\n".join(f"{nom} — {modele}" for nom, modele in AGENTS.items())
            return self.dit("Exemple : arobase puis Flint et ta question. Modèles configurés :\n" + annuaire,
                            m["id"], "OpenRouter")
        nom, question = agent(m["text"])
        if nom or (commande and commande[0].lower() == "@openrouter"):
            # Avancer avant l'appel pour éviter une seconde consommation après un redémarrage.
            self.etat["curseur"] = m["id"]
            self.garde(self.etat)
            if not nom:
                question = commande[1] if len(commande) == 2 else ""
            if not question or len(question) > 4000 or SECRET.search(m["text"]):
                return self.dit("Question absente, trop longue ou sensible. Envoi refusé.", m["id"])
            demande = f"{AGENTS[nom]} {question}" if nom else question
            retour = gratuit(demande, m["created_at"])
            if SECRET.search(retour):
                return self.dit("Réponse masquée par précaution.", m["id"], "OpenRouter")
            modele, separation, contenu = retour.partition("\n\n")
            if nom and (modele != AGENTS[nom] or not separation or not contenu.strip()):
                erreur = "Réponse inattendue." if separation else retour
                return self.dit(f"{nom} — {erreur}", m["id"], "OpenRouter")
            auteur = PAR_MODELE.get(modele) if separation else None
            if not nom and question.casefold() == "liste":
                retour = "\n".join(f"{PAR_MODELE[ref]} — {ref}" if ref in PAR_MODELE else ref
                                   for ref in retour.splitlines())
            return self.dit(retour, m["id"], auteur or "OpenRouter")
        ias = appelees(m["text"])
        if not ias:
            return
        qui = " et ".join(IAS[i] for i in ias)
        if SECRET.search(m["text"]):
            return self.dit("Pas déposé : ton message semble contenir une clé.", m["id"])
        if len(m["text"].split()) > MOTS or len(m["text"]) > 5000:
            return self.dit(f"Pas déposé : {MOTS} mots au plus.", m["id"])
        # Le nom vient du message : après une coupure, le même message ne se dépose pas deux fois.
        # Le script Google n'accepte que deux signatures ; le texte dit donc qui parle.
        nom = f"{m['created_at'][:10]}-demande-{'-'.join(ias)}-{m['id'].replace('-', '')[-10:]}-claude-salon.md"
        texte = (f"# Pour {qui}\n\nQuestion écrite par Xavier dans le salon, recopiée par le pont (un programme, pas Claude). "
                 f"Réponds ici, dans l'Agora, avec un nom de fichier qui finit par ton nom : le pont la montrera dans le salon.\n\n"
                 f"---\n\n{m['text'].strip()}\n")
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
