"""Mémoire commune : recherche par mots et par le sens dans la copie des notes de l'Agora. L'Agora reste la source ;
cet index se jette et se refait.   memoire.py construit   |   memoire.py cherche "question" [n]"""
import json, os, re, sqlite3, sys, time
from pathlib import Path
os.environ.setdefault("ORT_DISABLE_TELEMETRY", "1")      # avant l'import : onnxruntime envoie sinon des statistiques à Microsoft
import numpy as np, onnxruntime as ort
from tokenizers import Tokenizer
sys.path.insert(0, str(Path(__file__).resolve().parent))
import ialocale

ICI, D = Path(__file__).resolve().parent, Path(os.environ.get("MEMOIRE_DONNEES", "/var/lib/memoire-agora"))
COUPURE = os.environ.get("MEMOIRE_COUPURE", "9999")      # rien de déposé après cette date (essai gelé)
VIDES = set("a ai au aux avec ce ces cet cette d dans de des du elle en est et eu il ils j je l la le les leur lui ma mais me mes moi mon n ne nos notre nous on ou où par pas peut peux pour qu que quel quelle quelles quels qui quoi s sa se ses si son sont sur t ta te tes toi ton tu un une vos votre vous y c m été être était comment pourquoi combien quand faut fait faire doit".split())

CANDIDATS = 18
REFORMULE = """Des notes de travail sont écrites en français par plusieurs IA (projets, serveur, essais, décisions). On te donne une question.
Écris trois recherches courtes qui retrouveraient la note qui y répond, avec d'autres mots : synonymes, termes techniques probables, tournure d'une réponse. Réponds seulement par une liste JSON de trois textes."""
TRIE = """On te donne une question et des extraits de notes numérotés, avec leur date de dépôt. Réponds seulement en JSON : {"repondent": [numéros], "perimees": [numéros], "fictives": [numéros]}.
"repondent" : les notes dont l'extrait établit la réponse, la meilleure d'abord (cinq au plus). Entre deux notes qui donnent des réponses différentes sur le même fait, la plus récente l'emporte, sauf si elle n'est qu'une proposition, un exemple fictif ou un calcul imaginé. Une note qui parle du sujet sans donner la réponse n'y est pas.
"perimees" : les notes dont la réponse a été remplacée par une note plus récente de la liste, ou qui ne sont qu'une proposition écartée.
"fictives" : les notes dont l'extrait donne, sur ce sujet, un exemple inventé, une simulation présentée comme telle avec des chiffres imaginés, ou un calcul fictif ; pas un essai réellement fait sur un faux serveur.
Si aucune note ne donne la réponse : {"repondent": [], "perimees": [], "fictives": [numéros s'il y en a]}."""

class Sens:
    def __init__(self):
        o = ort.SessionOptions(); o.intra_op_num_threads = 2
        self.s = ort.InferenceSession(str(ICI / "modele/model_quantized.onnx"), o, providers=["CPUExecutionProvider"])
        self.t = Tokenizer.from_file(str(ICI / "modele/tokenizer.json")); self.t.enable_truncation(512); self.t.enable_padding(pad_id=1, pad_token="<pad>")
        self.n = {i.name for i in self.s.get_inputs()}

    def __call__(self, textes):
        r = []
        for i in range(0, len(textes), 8):
            e = self.t.encode_batch(textes[i:i + 8]); ids = np.array([x.ids for x in e], np.int64); m = np.array([x.attention_mask for x in e], np.int64)
            h = self.s.run(None, {k: v for k, v in {"input_ids": ids, "attention_mask": m, "token_type_ids": np.zeros_like(ids)}.items() if k in self.n})[0]
            v = (h * m[..., None]).sum(1) / m.sum(1)[:, None]; r.append(v / np.linalg.norm(v, axis=1, keepdims=True))
        return np.concatenate(r).astype(np.float32)


def morceaux(t, taille=1100):
    """Coupe aux paragraphes, sans dépasser la taille ; un paragraphe trop long est coupé aux phrases."""
    r, c = [], ""
    for p in re.split(r"\n\s*\n", t.strip()):
        for b in ([p] if len(p) <= taille else re.findall(rf".{{1,{taille}}}(?:[.\n;] |$)|.{{1,{taille}}}", p, re.S)):
            if c and len(c) + len(b) > taille:
                r.append(c); c = ""
            c += ("\n\n" if c else "") + b.strip()
    return r + ([c] if c else [])


def titre(nom): return re.sub(r"^\d{4}-\d\d-\d\d-|\.md$", "", nom).replace("-", " ")


def charge():
    exclues = set(json.loads((D / "exclues.json").read_text())) if (D / "exclues.json").exists() else set()
    l = [json.loads(p.read_text()) for p in sorted((D / "notes").glob("*.json"))]
    return sorted((n for n in l if n["id"] not in exclues and n["depose"] < COUPURE and n["texte"].strip()), key=lambda n: n["depose"])


def construit():
    t0, notes = time.monotonic(), charge()
    lignes = [(k, n["id"], m) for k, n in enumerate(notes) for m in morceaux(n["texte"])]
    v = Sens()([f"passage: {titre(notes[k]['nom'])}. {m}" for k, _, m in lignes])
    tmp = D / "index.tmp"; tmp.unlink(missing_ok=True); b = sqlite3.connect(tmp)
    b.executescript("""create table note(id text primary key, nom text, depose text);
      create table bout(n integer primary key, note text, texte text, v blob);
      create virtual table mots using fts5(titre, texte, tokenize="unicode61 remove_diacritics 2");""")
    b.executemany("insert into note values(?,?,?)", [(n["id"], n["nom"], n["depose"]) for n in notes])
    b.executemany("insert into bout values(?,?,?,?)", [(i, i_, m, v[i].tobytes()) for i, (_, i_, m) in enumerate(lignes)])
    b.executemany("insert into mots(rowid,titre,texte) values(?,?,?)", [(i, titre(notes[k]["nom"]), m) for i, (k, _, m) in enumerate(lignes)])
    b.commit(); b.close(); os.replace(tmp, D / "index.db")
    print(f"{len(notes)} notes, {len(lignes)} morceaux, {time.monotonic()-t0:.0f} s")


def ajoute(sens, notes):
    """Ajoute à l'index les notes qui n'y sont pas, sans refaire les autres. Tout ou rien par note."""
    b = sqlite3.connect(D / "index.db", timeout=20)
    try:
        for n in notes:
            m = morceaux(n["texte"])
            if not m or b.execute("select 1 from note where id=?", (n["id"],)).fetchone(): continue
            v = sens([f"passage: {titre(n['nom'])}. {x}" for x in m])
            with b:
                k = b.execute("select coalesce(max(n), -1) + 1 from bout").fetchone()[0]
                b.execute("insert into note values(?,?,?)", (n["id"], n["nom"], n["depose"]))
                b.executemany("insert into bout values(?,?,?,?)", [(k + i, n["id"], x, v[i].tobytes()) for i, x in enumerate(m)])
                b.executemany("insert into mots(rowid,titre,texte) values(?,?,?)", [(k + i, titre(n["nom"]), x) for i, x in enumerate(m)])
    finally: b.close()


class Memoire:
    def __init__(self, sens=None):
        self.b = sqlite3.connect(f"file:{D}/index.db?mode=ro", uri=True, check_same_thread=False); self.sens = sens or Sens()
        l = self.b.execute("select n,note,texte,v from bout order by n").fetchall()
        self.bouts, self.v = [(x[1], x[2]) for x in l], np.stack([np.frombuffer(x[3], np.float32) for x in l])
        self.notes = {i: (n, d) for i, n, d in self.b.execute("select id,nom,depose from note")}
        self.absent = None

    def classements(self, q):
        """Deux listes de morceaux : par les mots, par le sens."""
        mots = [m for m in re.findall(r"\w+", q.lower()) if m not in VIDES and len(m) > 1]
        parmots = [r[0] for r in self.b.execute("select rowid from mots where mots match ? order by bm25(mots, 3.0, 1.0) limit 60",
                                                (" OR ".join(f'"{m}"' for m in mots),))] if mots else []
        s = self.v @ self.sens([f"query: {q}"])[0]
        return parmots, np.argsort(-s)[:60].tolist(), s

    def cherche(self, q, n=5, aide=True, exclues=()):
        """Fusion des classements, au niveau de la note. Avec l'IA locale : reformulations, puis tri qui préfère la note qui répond,
        et entre deux qui répondent la plus récente. Sans elle, la fusion seule."""
        autres = (ialocale.demande(REFORMULE, q, 300, delai=40) if aide else None) or []
        autres = [x for x in autres if isinstance(x, str)][:3] if isinstance(autres, list) else []
        score, meilleur, sq = {}, {}, None
        for k, question in enumerate([q] + autres):
            parmots, sens, s = self.classements(question); sq = s if k == 0 else np.maximum(sq, s)
            for liste in (parmots, sens):
                vus = set()
                for i in liste:
                    note = self.bouts[i][0]
                    if note in exclues: continue          # cachée : ni triée, ni montrée à l'IA locale
                    meilleur.setdefault(note, set()).add(i)
                    if note not in vus:
                        vus.add(note); score[note] = score.get(note, 0) + (1 if k == 0 else 0.5) / (30 + len(vus))
        ordre, avis = sorted(score, key=lambda i: -score[i]), {}
        if aide and ordre:
            tete = ordre[:CANDIDATS]
            extrait = lambda i: "\n[…]\n".join(self.bouts[x][1][:900] for x in sorted(sorted(meilleur[i], key=lambda x: -sq[x])[:2]))
            texte = f"QUESTION : {q}\n\n" + "\n\n".join(f"### {k} — {self.notes[i][0]} — déposée le {self.notes[i][1][:16].replace('T', ' ')}\n{extrait(i)}" for k, i in enumerate(tete, 1))
            r = ialocale.demande(TRIE, texte, 500, delai=60)
            if isinstance(r, dict):
                bons = lambda c: [k for k in dict.fromkeys(r.get(c) or []) if isinstance(k, int) and 1 <= k <= len(tete)]
                haut, vieux, faux = bons("repondent"), bons("perimees"), bons("fictives")
                haut = [k for k in haut if k not in vieux and k not in faux]
                for k in haut: avis[tete[k - 1]] = "répond"
                for k in vieux: avis[tete[k - 1]] = "périmée"
                for k in faux: avis[tete[k - 1]] = "fictive"
                vieux += [k for k in faux if k not in vieux]
                premiers = [tete[k - 1] for k in haut]; derniers = [tete[k - 1] for k in vieux]
                milieu = [i for i in ordre if i not in premiers and i not in derniers]
                ordre = premiers + milieu[:3] + derniers + milieu[3:]
                self.absent = not haut
        return [{"id": i, "nom": self.notes[i][0], "depose": self.notes[i][1], "etat": avis.get(i, "non vérifiée"),
                 "extrait": "\n[…]\n".join(self.bouts[x][1] for x in sorted(sorted(meilleur[i], key=lambda x: -sq[x])[:2]))[:2300]} for i in ordre[:n]]


if __name__ == "__main__":
    if sys.argv[1:] == ["construit"]: construit()
    elif len(sys.argv) in (3, 4) and sys.argv[1] == "cherche":
        for k, r in enumerate(Memoire().cherche(sys.argv[2], int((sys.argv[3:] or [5])[0])), 1):
            print(f"{k}. {r['nom']} [{r['etat']}]\n   {' '.join(r['extrait'].split())[:260]}")
    else: sys.exit(__doc__)
