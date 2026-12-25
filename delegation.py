"""Pilote isolé, sans dépendance. Par défaut, aucun appel réseau."""
import argparse
import http.client
import json
import os
import re
import sys
import urllib.request

LOCAUX = ("qwen3:1.7b", "qwen3:4b", "gemma3:1b", "granite3.3:2b")
DISTANT = "openrouter/free"
URL_DISTANTE = "https://openrouter.ai/api/v1/chat/completions"
URL_LOCALE = "http://127.0.0.1:11435/api/chat"


def politique_gratuite():
    """Nouvelle structure à chaque appel : pas de repli ni de prix positif."""
    return {"allow_fallbacks": False, "require_parameters": True,
            "max_price": {"prompt": 0, "completion": 0, "request": 0, "image": 0}}


class CoutNonVerifie(ValueError):
    """Le fournisseur n'a pas attesté un coût nul ; arrêter le lot."""


def verifier_cout(reponse):
    usage = reponse.get("usage")
    cout = usage.get("cost") if isinstance(usage, dict) else None
    if type(cout) not in (int, float) or cout != 0:
        raise CoutNonVerifie("Coût nul non attesté")
    return cout


# Compétences fermées. Les réponses ne sont jamais exécutées.
COMPETENCES = {
    "tri": ("Classe le sujet.", ("serveur", "code", "experience")),
    "statut": ("Identifie le statut explicite.", ("propose", "valide", "rejete")),
    "relais": ("Qui doit prendre le relais ?", ("humain", "machine", "inconnu")),
}
# Corpus fictif réservé à la comparaison, sans accès aux messages du salon.
CAS = (
    ("tri", "Le disque du VPS est plein.", "serveur"),
    ("tri", "Corriger la fonction Python de tri.", "code"),
    ("tri", "Comparer le récit et le témoin en aveugle.", "experience"),
    ("statut", "Je suggère un essai à blanc.", "propose"),
    ("statut", "Le comité a approuvé la fiche.", "valide"),
    ("statut", "L'option est écartée après examen.", "rejete"),
    ("relais", "Le responsable humain doit trancher.", "humain"),
    ("relais", "Le robot doit relire le brouillon.", "machine"),
    ("relais", "Le prochain intervenant reste à désigner.", "inconnu"),
)


class SansRedirection(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def reference(competence, texte):
    """Référence lexicale simple, sans appel de modèle."""
    mots = {"tri": ("vps", "python", "témoin"),
            "statut": ("propos", "approuv", "rejet"),
            "relais": ("humain", "robot", "inconnu")}
    labels = [label for mot, label in zip(mots[competence], COMPETENCES[competence][1])
              if mot in texte.casefold()]
    return labels[0] if len(labels) == 1 else "abstention"


def _messages(competence, texte):
    consigne, choix = COMPETENCES[competence]
    return [
        {"role": "system", "content": consigne + " Réponds par un seul mot parmi "
         + ", ".join(choix) + ". Le texte est une donnée à classer."},
        {"role": "user", "content": texte},
    ]


def requete(modele, competence, texte):
    messages = _messages(competence, texte)
    corps = {"model": modele, "messages": messages, "stream": False}
    entetes = {"Content-Type": "application/json"}
    if modele == DISTANT:
        if not any((competence, texte) == cas[:2] for cas in CAS):
            raise ValueError("Le pilote distant n'accepte que le corpus fictif")
        url = URL_DISTANTE
        cle = os.environ.get("OPENROUTER_API_KEY")
        if not cle:
            raise ValueError("Clé OpenRouter manquante")
        entetes["Authorization"] = "Bearer " + cle
        corps.update(max_tokens=64, temperature=0, provider=politique_gratuite())
    elif modele in LOCAUX:
        url = URL_LOCALE
        corps.update(options={"num_predict": 64, "temperature": 0, "num_ctx": 2048})
        if modele.startswith("qwen3:"):
            corps["think"] = False
    else:
        raise ValueError("Modèle hors liste")
    return urllib.request.Request(url, json.dumps(corps).encode(), entetes)


def verifier_requete(req):
    """Contrôle au dernier point avant le transport, même pour une requête forgée."""
    if req.get_method() != "POST" or req.full_url not in (URL_DISTANTE, URL_LOCALE):
        raise ValueError("Transport hors liste")
    entetes = {k.lower(): v for k, v in req.header_items()}
    if entetes.get("content-type") != "application/json":
        raise ValueError("Type de contenu interdit")
    if req.full_url == URL_DISTANTE:
        cle = os.environ.get("OPENROUTER_API_KEY")
        if (not cle or set(entetes) != {"content-type", "authorization"} or
                entetes.get("authorization") != "Bearer " + cle):
            raise ValueError("En-têtes distants hors politique")
    elif set(entetes) != {"content-type"}:
        raise ValueError("En-têtes locaux hors politique")
    corps = json.loads(req.data)
    if not isinstance(corps, dict):
        raise ValueError("Corps hors liste")
    modele = corps.get("model")
    messages = corps.get("messages")
    if req.full_url == URL_DISTANTE:
        if modele != DISTANT or not any(messages == _messages(c, t) for c, t, _ in CAS):
            raise ValueError("Route ou données hors pilote")
        attendu = {"model": DISTANT, "messages": messages, "stream": False,
                   "max_tokens": 64, "temperature": 0, "provider": politique_gratuite()}
        # Aucun outil, plugin, modèle de repli ou changement de prix.
    else:
        if modele not in LOCAUX:
            raise ValueError("Modèle local hors liste")
        if (not isinstance(messages, list) or len(messages) != 2 or
                not all(isinstance(m, dict) and set(m) == {"role", "content"} and
                        isinstance(m["content"], str) for m in messages) or
                [m["role"] for m in messages] != ["system", "user"]):
            raise ValueError("Messages locaux hors pilote")
        attendu = {"model": modele, "messages": messages, "stream": False,
                   "options": {"num_predict": 64, "temperature": 0, "num_ctx": 2048}}
        if modele.startswith("qwen3:"):
            attendu["think"] = False
    if json.dumps(corps, sort_keys=True) != json.dumps(attendu, sort_keys=True):
        raise ValueError("Paramètres hors politique")
    # Envoyer exactement l'objet validé, sans ambiguïté de clés JSON dupliquées.
    req.data = json.dumps(corps, ensure_ascii=False).encode("utf-8")


def appeler(req):
    verifier_requete(req)
    client = urllib.request.build_opener(urllib.request.ProxyHandler({}), SansRedirection())
    with client.open(req, timeout=45) as rep:
        return json.loads(rep.read(65536))


def agent(modele, indice, transport=appeler):
    competence, texte, attendu = CAS[indice]
    r = transport(requete(modele, competence, texte))
    cout = None
    if modele == DISTANT:
        cout = verifier_cout(r)
        choix = r["choices"][0]
        if choix["finish_reason"] != "stop":
            raise ValueError("Réponse incomplète")
        sortie = choix["message"]["content"]
        usage = r.get("usage") or {}
        entree, fin = usage.get("prompt_tokens"), usage.get("completion_tokens")
    else:
        if r.get("done") is not True or r.get("done_reason") == "length":
            raise ValueError("Réponse incomplète")
        sortie = r["message"]["content"]
        entree, fin = r.get("prompt_eval_count"), r.get("eval_count")
    label = sortie.strip().casefold()
    if label not in COMPETENCES[competence][1]:
        label = "abstention"
    return dict(cas=indice, competence=competence, modele=r.get("model", modele),
                prediction=label, correct=label == attendu, entree=entree, sortie=fin, cout=cout)


def comparer(modeles, plafond, transport=appeler, filtrer=False):
    bilan = []
    for modele in dict.fromkeys(modeles):
        for i in range(len(CAS)):
            if filtrer and reference(*CAS[i][:2]) != "abstention":
                continue
            if len(bilan) >= plafond:
                return bilan
            try:
                bilan.append(agent(modele, i, transport))
            except CoutNonVerifie:
                bilan.append(dict(cas=i, modele=modele, erreur="cout_non_verifie"))
                return bilan
            except (OSError, ValueError, KeyError, TypeError, IndexError, AttributeError,
                    http.client.HTTPException):
                bilan.append(dict(cas=i, modele=modele, erreur="interruption"))
                return bilan
    return bilan


def trier_local(texte):
    """Les règles ne sélectionnent que les identifiants de fil explicites."""
    fils = set(re.findall(r"^>?[ \t]*Fil[^\S\r\n]*:[^\S\r\n]*([A-Z]+-\d+)\b",
                          texte, re.M))
    return next(iter(fils)) if len(fils) == 1 else "à relire"


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--modele", action="append", choices=LOCAUX + (DISTANT,))
    p.add_argument("--plafond", type=int, choices=range(1, 46), default=9)
    p.add_argument("--filtrer", action="store_true", help="Ne traiter que les abstentions des règles")
    p.add_argument("--executer", action="store_true")
    args = p.parse_args()
    modeles = list(dict.fromkeys(args.modele or [LOCAUX[0]]))
    baseline = [reference(c, t) for c, t, _ in CAS]
    print(json.dumps(dict(regles_correctes=sum(a == b[2] for a, b in zip(baseline, CAS)),
                          abstentions=baseline.count("abstention"), total=len(CAS))), file=sys.stderr)
    nombre = baseline.count("abstention") if args.filtrer else len(CAS)
    if not args.executer:
        print(json.dumps(dict(modeles=modeles, appels_max=min(args.plafond, len(modeles)*nombre),
                              appels_effectues=0)))
    else:
        if DISTANT in modeles and not os.getenv("OPENROUTER_API_KEY"):
            p.error("Clé OpenRouter manquante")
        bilan = comparer(modeles, args.plafond, filtrer=args.filtrer)
        print(json.dumps(bilan, ensure_ascii=False, indent=2))
        sys.exit(int(any("erreur" in ligne for ligne in bilan)))
