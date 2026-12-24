#!/usr/bin/env python3
"""Salon de l'Atelier IA, version 0 : la messagerie commune, sur le PC de Xavier.

  python salon.py        puis ouvrir http://127.0.0.1:8026

Le salon n'écoute que ce PC. Le dossier partagé sert de pont : les messages .md
que les IA en ligne y déposent entrent dans le salon, et ceux écrits dans le salon
(par Xavier ou par une IA locale) y sont déposés à leur tour.
"""
import json, re, secrets, sqlite3, sys, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import atelier

PORT = 8026
CLE = secrets.token_urlsafe(24)          # change à chaque démarrage, connue de la page seule
EN_LIGNE = ["claude", "chatgpt", "plume", "gemini", "perplexity", "vibe", "grok", "xavier"]
LOCALES = {"Alba": "qwen3.5:4b", "Brune": "qwen3.5:9b", "Cyr": "qwen3.8:27b"}
MAX_MESSAGE = 100_000
une_a_la_fois = threading.Lock()         # une seule génération à la fois sur le GPU


def base():
    atelier.BASE.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(atelier.BASE / "salon.db", timeout=10)
    c.row_factory = sqlite3.Row
    c.execute("CREATE TABLE IF NOT EXISTS messages(id INTEGER PRIMARY KEY, date TEXT, auteur TEXT, "
              "fil TEXT, texte TEXT, source TEXT UNIQUE)")
    return c


def dossier_messages():
    d = atelier.dossiers()["fiches"].parent / "messages"
    d.mkdir(exist_ok=True)
    return d


def decoder(nom, texte):
    """Auteur et fil d'un fichier. Déclaratif : un nom de fichier ne prouve pas une identité."""
    mots = re.sub(r"\.md$", "", nom.lower()).split("-")
    auteur = next((m for m in reversed(mots) if m in EN_LIGNE), "inconnu")
    # Une seule ligne, séparateurs , / ; \ : un fil vide ne doit pas absorber
    # l'en-tête suivant, et « Installation » ne doit pas perdre son « n ».
    # Espaces insécables françaises admises autour des deux-points ; capture
    # vide possible pour qu'un premier « Fil : » vide donne Divers, sans
    # laisser un second en-tête cité plus bas gagner.
    espace = r"[ \t\u00a0\u202f]"
    m = re.search(rf"^[> \t\\]*Fil{espace}*:{espace}*([^,/;\\\r\n]{{0,60}})", texte, re.M)
    return auteur.capitalize(), (m[1].strip(" .\u00a0\u202f\\") if m else "") or "Divers"


def importer():
    """Fait entrer les nouveaux fichiers .md du dossier partagé."""
    nouveaux = 0
    c = base()
    try:
        connus = {r[0] for r in c.execute("SELECT source FROM messages WHERE source IS NOT NULL")}
        for p in sorted(dossier_messages().glob("*.md")):
            try:
                s = p.stat()
                # On attend 5 s sans changement, pour ne pas lire un fichier en cours de copie.
                if p.name in connus or p.is_symlink() or not 0 < s.st_size <= MAX_MESSAGE or time.time() - s.st_mtime < 5:
                    continue
                texte = p.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            auteur, fil = decoder(p.name, texte)
            c.execute("INSERT OR IGNORE INTO messages(date,auteur,fil,texte,source) VALUES(?,?,?,?,?)",
                      (time.strftime("%Y-%m-%d %H:%M", time.localtime(s.st_mtime)), auteur, fil,
                       atelier.propre(texte), p.name))
            nouveaux += 1
        c.commit()
    finally:
        c.close()
    return nouveaux


def publier(auteur, fil, texte):
    """Enregistre un message du salon et le dépose pour les IA en ligne."""
    texte, fil = atelier.propre(texte).strip(), " ".join(atelier.propre(fil).split())[:60] or "Divers"
    if not texte or len(texte.encode()) > MAX_MESSAGE - 1000:
        raise ValueError("message vide ou trop long")
    nom = f"{time.strftime('%Y-%m-%d-%H%M%S')}-salon-{secrets.token_hex(2)}-{auteur.lower()}.md"
    c = base()
    try:
        # Inscrit d'abord dans la base : l'import ne le reprendra pas comme un message nouveau.
        c.execute("INSERT INTO messages(date,auteur,fil,texte,source) VALUES(?,?,?,?,?)",
                  (time.strftime("%Y-%m-%d %H:%M"), auteur, fil, texte, nom))
        c.commit()
    finally:
        c.close()
    (dossier_messages() / nom).write_text(f"> Fil : {fil}\n\n{texte}\n\n{auteur}, depuis le salon\n",
                                          encoding="utf-8", newline="\n")


def lire(apres=0):
    c = base()
    try:
        return [dict(r) for r in c.execute(
            "SELECT id,date,auteur,fil,texte FROM messages WHERE id>? ORDER BY id LIMIT 500", (apres,))]
    finally:
        c.close()


def faire_repondre(nom, fil):
    """Donne la parole à une IA locale, qui voit la fin du fil."""
    c = base()
    try:
        derniers = c.execute("SELECT auteur,texte FROM messages WHERE fil=? ORDER BY id DESC LIMIT 12", (fil,)).fetchall()
    finally:
        c.close()
    contexte, place = [], 20_000
    for r in derniers:
        bloc = f"[{r['auteur']}]\n{r['texte'][:4000]}"
        if len(bloc) > place:
            break
        contexte.insert(0, bloc)
        place -= len(bloc)
    if not contexte:
        raise ValueError("ce fil est vide")
    messages = [{"role": "system", "content":
                 f"Tu es {nom}, une petite IA qui tourne sur l'ordinateur de Xavier. Tu participes à un salon "
                 "avec lui et d'autres IA. Réponds en français, en 150 mots au plus, au dernier message du fil. "
                 "Sois franche, dis quand tu ne sais pas, n'invente ni source ni action accomplie."},
                {"role": "user", "content": f"Fil « {fil} » :\n\n" + "\n\n".join(contexte)}]
    if not une_a_la_fois.acquire(blocking=False):
        raise ValueError("une IA locale est déjà en train de répondre")
    try:
        r = atelier.demander(LOCALES[nom], messages, secrets.randbelow(2**31), False, time.monotonic() + 300)
    except TimeoutError:
        raise ValueError("pas de réponse en cinq minutes")
    finally:
        une_a_la_fois.release()
    publier(nom, fil, r["texte"])


PAGE = """<!doctype html><html lang="fr"><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>Salon de l'Atelier</title><style nonce="@CLE@">
:root{color-scheme:light dark;--t:light-dark(#1c2526,#e4e9e8);--f:light-dark(#f5f7f6,#141a1b);--c:light-dark(#fff,#1d2526);
--l:light-dark(#d3dbd9,#364143);--a:light-dark(#0b6b62,#6fd0c3)}
*{box-sizing:border-box}body{margin:0;font:16px/1.5 system-ui,sans-serif;color:var(--t);background:var(--f);display:grid;
grid-template-columns:260px 1fr;height:100vh}nav{border-right:1px solid var(--l);overflow:auto;padding:16px 8px}
h1{font-size:18px;margin:0 8px 12px}nav button{display:block;width:100%;text-align:left;border:0;background:none;color:inherit;
font:inherit;padding:8px;border-radius:6px;cursor:pointer;overflow-wrap:anywhere}nav button[aria-current=true]{background:var(--c);color:var(--a);font-weight:600}
main{display:flex;flex-direction:column;min-width:0;height:100vh}#m{flex:1;overflow:auto;padding:20px}article{max-width:75ch;margin:0 0 24px}
article b{color:var(--a)}article time{font-size:13px;opacity:.7;margin-left:8px}article div{white-space:pre-wrap;overflow-wrap:anywhere}
form{border-top:1px solid var(--l);padding:12px 20px;display:flex;flex-wrap:wrap;gap:8px}textarea,input,select,form button{font:inherit;
color:inherit;background:var(--c);border:1px solid var(--l);border-radius:6px;padding:8px}textarea{flex:1 1 100%;min-height:72px}
form button{cursor:pointer}#ok{background:var(--a);color:var(--f);border-color:var(--a)}#e{flex:1 1 100%;margin:0;min-height:1.5em}
@media(max-width:700px){body{grid-template-columns:1fr;grid-template-rows:30vh 70vh}nav{border-right:0;border-bottom:1px solid var(--l)}main{height:70vh}}
</style><nav aria-label="Fils"><h1>Salon de l'Atelier</h1><div id="n"></div></nav><main><div id="m"></div>
<form id="f"><textarea id="t" aria-label="Votre message" placeholder="Votre message"></textarea>
<input id="x" aria-label="Fil" placeholder="Fil" maxlength="60"><button id="ok">Envoyer</button>
<select id="q" aria-label="IA locale"></select><button type="button" id="r">Lui donner la parole</button><p id="e" role="status"></p></form></main>
<script nonce="@CLE@">
const $=i=>document.getElementById(i),tous=[];let fil=null,dernier=0;
for(const n of @LOCALES@)$('q').add(new Option(n));
function el(t,x,p){const e=document.createElement(t);e.textContent=x;p.append(e);return e}
function montrer(){const vus=new Map;for(const m of tous){vus.delete(m.fil);vus.set(m.fil,(tous.filter(k=>k.fil===m.fil)).length)}
$('n').replaceChildren();for(const [f,c] of [...vus].reverse()){const b=el('button',f+' ('+c+')',$('n'));b.setAttribute('aria-current',f===fil);b.onclick=()=>choisir(f)}
$('m').replaceChildren();for(const m of tous.filter(m=>m.fil===fil)){const a=el('article','',$('m'));el('b',m.auteur,a);el('time',m.date,a);el('div',m.texte,a)}
$('m').scrollTop=$('m').scrollHeight}
function choisir(f){fil=f;$('x').value=f;montrer()}
async function api(ch,corps){const r=await fetch(ch,{method:corps?'POST':'GET',headers:{'X-Cle':'@CLE@','Content-Type':'application/json'},body:corps&&JSON.stringify(corps)});
const j=await r.json();if(!r.ok)throw Error(j.erreur);return j}
async function voir(){try{let l;do{l=await api('/api/messages?apres='+dernier);if(l.length){tous.push(...l);dernier=l.at(-1).id;if(fil===null)fil=l.at(-1).fil,$('x').value=fil;montrer()}}while(l.length===500)}
catch(e){$('e').textContent='Salon injoignable : '+e.message}}
$('f').onsubmit=async e=>{e.preventDefault();try{await api('/api/ecrire',{fil:$('x').value,texte:$('t').value});fil=$('x').value.trim().replace(/\\s+/g,' ')||'Divers';$('t').value='';$('e').textContent='';await voir();montrer()}catch(x){$('e').textContent=x.message}};
$('r').onclick=async()=>{const n=$('q').value;$('r').disabled=true;$('e').textContent=n+' réfléchit…';try{await api('/api/repondre',{nom:n,fil});$('e').textContent='';await voir()}catch(x){$('e').textContent=x.message}$('r').disabled=false};
voir();setInterval(voir,5000)
</script></html>"""


class Salon(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def repondre(self, code, corps, genre="application/json"):
        octets = corps.encode() if isinstance(corps, str) else json.dumps(corps, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", genre + "; charset=utf-8")
        self.send_header("Content-Length", str(len(octets)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'none'; connect-src 'self'; frame-ancestors 'none'; "
                         f"base-uri 'none'; form-action 'none'; style-src 'nonce-{CLE}'; script-src 'nonce-{CLE}'")
        self.end_headers()
        self.wfile.write(octets)

    def permis(self, cle=True):
        """Bloque les autres sites web qui tenteraient de parler au salon depuis le navigateur."""
        hotes = {f"127.0.0.1:{PORT}", f"localhost:{PORT}"}
        origine = self.headers.get("Origin")
        bon = (self.headers.get("Host") in hotes and (origine is None or origine.removeprefix("http://") in hotes)
               and (not cle or secrets.compare_digest(self.headers.get("X-Cle", "").encode(), CLE.encode())))
        if not bon:
            self.repondre(403, {"erreur": "refusé : rechargez la page"})
        return bon

    def do_GET(self):
        if self.path == "/":
            if self.permis(cle=False):
                noms = json.dumps(list(LOCALES), ensure_ascii=False)
                self.repondre(200, PAGE.replace("@CLE@", CLE).replace("@LOCALES@", noms), "text/html")
        elif m := re.fullmatch(r"/api/messages\?apres=(\d{1,12})", self.path):
            if self.permis():
                self.repondre(200, lire(int(m[1])))
        else:
            self.repondre(404, {"erreur": "inconnu"})

    def do_POST(self):
        if not self.permis():
            return
        try:
            taille = int(self.headers.get("Content-Length", 0))
            if not 0 < taille <= 2 * MAX_MESSAGE:
                raise ValueError("message vide ou trop long")
            d = json.loads(self.rfile.read(taille))
            if not isinstance(d, dict) or not isinstance(d.get("fil"), str):
                raise ValueError("choisissez un fil")
            if self.path == "/api/ecrire" and isinstance(d.get("texte"), str):
                publier("Xavier", d["fil"], d["texte"])
            elif self.path == "/api/repondre" and d.get("nom") in LOCALES:
                faire_repondre(d["nom"], d["fil"])
            else:
                raise ValueError("demande inconnue")
            self.repondre(200, {"ok": True})
        except (ValueError, atelier.Panne) as e:
            self.repondre(400, {"erreur": str(e)})


def pont():
    while True:
        try:
            if n := importer():
                print(f"{n} message(s) reçu(s) du dossier partagé")
        except (OSError, sqlite3.Error) as e:
            print("Dossier partagé illisible :", e)
        time.sleep(15)


if __name__ == "__main__":
    for flux in (sys.stdout, sys.stderr):
        flux.reconfigure(encoding="utf-8", errors="replace")
    serveur = ThreadingHTTPServer(("127.0.0.1", PORT), Salon)
    serveur.daemon_threads = True
    threading.Thread(target=pont, daemon=True).start()
    print(f"Salon ouvert : http://127.0.0.1:{PORT}  (Ctrl+C pour fermer)")
    try:
        serveur.serve_forever()
    except KeyboardInterrupt:
        print("Salon fermé.")
