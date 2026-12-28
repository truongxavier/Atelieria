"""Appel court à l'IA locale du PC, réponse JSON ; None si elle est absente ou répond mal."""
import json, os, re, threading, time, urllib.request
CLE, ICI = None, threading.local()   # ICI.fin : heure limite de la question en cours, pour ne jamais dépasser l'attente du salon
def cle():
    global CLE
    if CLE is None:
        CLE = open(os.environ.get("IA_LOCALE_CLE", "/home/maison/.config/ia-locale/cle")).read().strip()
    return CLE
def demande(systeme, texte, jetons=1500, reflechit=False, delai=90):
    delai = min(delai, getattr(ICI, "fin", float("inf")) - time.monotonic())
    if delai < 3:
        demande.ko += 1; demande.erreur = "temps écoulé"; return None
    d = {"model": "qwen-local", "max_tokens": jetons, "temperature": 0, "chat_template_kwargs": {"enable_thinking": reflechit},
         "messages": [{"role": "system", "content": systeme}, {"role": "user", "content": texte}]}
    r = urllib.request.Request("http://172.18.0.1:3474/v1/chat/completions", json.dumps(d).encode(),
                               {"Authorization": "Bearer " + cle(), "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(r, timeout=delai) as f: t = json.load(f)["choices"][0]["message"]["content"]
        r = json.loads(re.search(r"[\[{].*[\]}]", re.sub(r"<think>.*?</think>", "", t, flags=re.S), re.S).group(0)); demande.ok += 1; return r
    except Exception as e:
        demande.ko += 1; demande.erreur = f"{type(e).__name__}: {e}"[:200]; return None
demande.ok = demande.ko = 0
