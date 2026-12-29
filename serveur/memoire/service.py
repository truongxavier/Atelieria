"""La mémoire commune en service : répond à une question à partir des notes de l'Agora, et ajoute les nouvelles notes toute seule.
Écoute sur 127.0.0.1 seulement ; seul l'outil Agora du salon a la clé. L'Agora reste la source : rien n'y est écrit d'ici."""
import hmac, json, os, re, sys, threading, time
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))

REDIGE = """Tu réponds à une question à partir des seuls extraits de notes donnés, avec leur date. Réponds en JSON seulement : {"reponse": "...", "notes": [numéros utilisés]}.
Réponds en français simple, en trois phrases au plus, avec la date de l'information. Si deux notes se contredisent, retiens la plus récente et dis ce qui a changé. Une proposition n'est pas un fait accompli : dis-le. Lis tous les extraits jusqu'au dernier avant de conclure : si un seul donne la réponse, donne-la. Si aucun ne la donne, ou si elle ne vient que d'un exemple fictif ou d'un calcul imaginé, ta réponse entière est exactement « rien retrouvé », sans un mot de plus."""
ATTENTE, TOTAL, PAS = 25, 52, 600     # secondes : tour d'attente pour l'IA locale, réponse entière, entre deux mises à jour


def forme(reponse):
    """« rien retrouvé » seul, même quand l'IA locale ajoute une explication derrière."""
    if not isinstance(reponse, str) or not reponse.strip(): return None
    return "rien retrouvé" if re.match(r"\W*rien retrouvé\b", reponse, re.I) else reponse.strip()


class Service:
    def __init__(self, memoire, ialocale, neuve, exclues=set):
        """neuve() rend une Memoire relue ; exclues() les identifiants à ne jamais montrer."""
        self.m, self.ia, self.neuve, self.exclues, self.tour = memoire, ialocale, neuve, exclues, threading.Lock()

    def repond(self, question):
        fin, m = time.monotonic() + TOTAL, self.m
        aide = self.tour.acquire(timeout=ATTENTE)      # une question à la fois pour l'IA locale ; au-delà, recherche seule
        try:
            self.ia.ICI.fin = fin
            notes = m.cherche(question, 5, aide, self.exclues())
            texte = f"QUESTION : {question}\n\n" + "\n\n".join(
                f"### {k} — {n['nom']} — déposée le {n['depose'][:10]} — {n['etat']}\n{n['extrait']}" for k, n in enumerate(notes, 1))
            x = self.ia.demande(REDIGE, texte, 500) if aide and notes else None
        finally:
            if aide: self.tour.release()
        r = forme(x.get("reponse")) if isinstance(x, dict) else None
        citees = x.get("notes") if isinstance(x, dict) and isinstance(x.get("notes"), list) and r not in (None, "rien retrouvé") else []
        return {"reponse": r or "pas de réponse rédigée (IA locale absente ou occupée) : lis les notes ci-dessous",
                "notes": [{"id": n["id"], "nom": n["nom"], "depose": n["depose"][:10], "etat": n["etat"], "citee": k in citees, "extrait": n["extrait"][:700]}
                          for k, n in enumerate(notes, 1)]}


def recul(derniere, maintenant=None):
    """Jours à redemander : depuis la dernière note connue, deux de marge ; le script Google en accepte 60."""
    d = datetime.fromisoformat(derniere.replace("Z", "+00:00"))
    return min(60, max(3, ((maintenant or datetime.now(timezone.utc)) - d).days + 3))


def nouvelles(appelle, connues, jours=3):
    """Les notes lisibles de l'Agora absentes de l'index. appelle(action, **champs) parle au script Google."""
    l = appelle("lister", jours=jours)
    # La liste va du plus neuf au plus vieux : si le plus vieux est déjà connu, rien n'a été sauté.
    # Sauf si le script Google s'est arrêté avant d'avoir tout parcouru (« incomplet ») : il a pu ne pas voir les plus neufs.
    trou = l.get("incomplet") or l["autres"] and l["messages"] and l["messages"][-1]["id"] not in connues
    for m in l["messages"]:
        if not m["lisible"] or m["id"] in connues or not re.fullmatch(r"[\w-]+", m["id"]): continue
        texte, debut = "", 0
        while debut is not None:
            r = appelle("lire", id=m["id"], debut=debut)
            texte += r["texte"]; debut = r["suite"]
        yield {"id": m["id"], "nom": r["nom"], "depose": r["depose"], "texte": texte}
    if trou: print(f"notes peut-être manquantes ({l['autres']} hors de la liste{', parcours incomplet' if l.get('incomplet') else ''}) : refaire la copie", flush=True)


def poste(service, cle):
    class Poste(BaseHTTPRequestHandler):
        timeout = 30
        def envoie(self, code, corps=None):
            b = json.dumps(corps, ensure_ascii=False).encode() if corps is not None else b""
            self.send_response(code); self.send_header("Content-Type", "application/json"); self.send_header("Content-Length", str(len(b)))
            self.end_headers(); self.wfile.write(b)
        def do_POST(self):
            if not hmac.compare_digest(self.headers.get("Authorization", "").encode(), f"Bearer {cle}".encode()): return self.envoie(401)
            try:
                n = int(self.headers.get("Content-Length", ""))
                if not 0 < n <= 10_000: raise ValueError
                q = json.loads(self.rfile.read(n))["question"]
                if not isinstance(q, str) or not q.strip() or len(q) > 500: raise ValueError
            except (ValueError, KeyError, TypeError): return self.envoie(400)
            try: r = service.repond(q.strip())
            except Exception as e:
                print("panne :", type(e).__name__, flush=True); return self.envoie(500)
            self.envoie(200, r)
        def log_message(self, *a): pass      # aucune question au journal
    return Poste


def main():
    from importlib.machinery import SourceFileLoader
    import ialocale, memoire
    sys.dont_write_bytecode = True
    agora = SourceFileLoader("agora", "/usr/local/lib/agora/agora.py").load_module()
    reglages = json.loads((Path(os.environ["CREDENTIALS_DIRECTORY"]) / "reglages.json").read_text())
    if len(reglages["cle_memoire"]) < 43: sys.exit("clé de mémoire trop courte")
    def exclues():
        f = memoire.D / "exclues.json"
        return set(json.loads(f.read_text())) if f.exists() else set()
    sens = memoire.Sens()
    service = Service(memoire.Memoire(sens), ialocale, lambda: memoire.Memoire(sens), exclues)

    def tient_a_jour():
        while True:
            try:
                connues, n = set(service.m.notes) | exclues(), 0
                for note in nouvelles(lambda a, **c: agora.google(reglages, a, **c), connues, recul(max(d for _, d in service.m.notes.values()))):
                    memoire.ajoute(sens, [note]); n += 1
                if n: service.m = service.neuve(); print(f"{n} notes ajoutées, {len(service.m.notes)} en tout", flush=True)
            except Exception as e: print("mise à jour ratée :", type(e).__name__, flush=True)     # sans détail : il peut contenir l'adresse du script
            time.sleep(PAS)
    threading.Thread(target=tient_a_jour, daemon=True).start()
    ThreadingHTTPServer(("127.0.0.1", 3477), poste(service, reglages["cle_memoire"])).serve_forever()


if __name__ == "__main__":
    main()
