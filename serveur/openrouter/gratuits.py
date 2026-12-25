"""Modèles texte gratuits. Aucun message envoyé à l'import."""
import http.client
import json
import re
from decimal import Decimal, InvalidOperation

HOTE = "openrouter.ai"


def catalogue():
    connexion = http.client.HTTPSConnection(HOTE, timeout=15)
    try:
        connexion.request("GET", "/api/v1/models")
        reponse = connexion.getresponse()
        corps = reponse.read(4_000_001)
        if reponse.status != 200 or len(corps) > 4_000_000:
            raise ValueError("catalogue indisponible")
        return json.loads(corps)["data"]
    finally:
        connexion.close()


def gratuits(modeles):
    """Une référence stable par modèle. Refuser toute tarification ambiguë."""
    selection, vus = set(), set()
    for m in modeles:
        ident = m["id"]
        if not re.fullmatch(r"[a-z0-9._-]+/[a-z0-9._-]+:free", ident):
            continue
        if ident in vus:
            raise ValueError("modèle en double")
        vus.add(ident)
        if ident == "scaledown/toolcall:free":  # réponses limitées aux appels d'outils
            continue
        architecture = m["architecture"]
        if "text" not in architecture["input_modalities"] or "text" not in architecture["output_modalities"]:
            continue
        prix = m["pricing"]
        if not {"prompt", "completion"} <= prix.keys():
            continue
        try:
            if all(Decimal(str(v)).is_zero() for v in prix.values()):
                selection.add(ident)
        except InvalidOperation:
            continue
    return sorted(selection)


def preparer(modele, question, modeles):
    if modele not in gratuits(modeles):
        raise ValueError("modèle absent ou non gratuit")
    if not isinstance(question, str) or not question.strip() or len(question) > 4000:
        raise ValueError("question invalide")
    return {"model": modele, "messages": [{"role": "user", "content": question}],
            "max_tokens": 512, "stream": False,
            "provider": {"allow_fallbacks": False, "data_collection": "deny",
                         "max_price": {"prompt": 0, "completion": 0, "request": 0}}}


def reserver(base, maintenant):
    """Base SQLite privée commune à tous les modèles, hors transaction."""
    base.execute("BEGIN IMMEDIATE")
    with base:
        base.execute("CREATE TABLE IF NOT EXISTS essais (instant INTEGER NOT NULL)")
        minute, jour = base.execute(
            "SELECT count(*) FILTER (WHERE instant > ?), count(*) FROM essais WHERE instant > ?",
            (maintenant - 60, maintenant - 86400)).fetchone()
        if minute >= 20 or jour >= 50:
            raise ValueError("quota local atteint")
        base.execute("INSERT INTO essais VALUES (?)", (maintenant,))


def consulter(modele, question, base, *, transport, seance_ouverte, lire=catalogue):
    """Adaptateur pour le pont. Le transport appartient au superviseur de séance."""
    import time
    if seance_ouverte() is not True:
        raise ValueError("séance fermée")
    requete = preparer(modele, question, lire())
    reserver(base, int(time.time()))
    if seance_ouverte() is not True:
        raise ValueError("séance fermée")
    reponse = transport(requete)
    if seance_ouverte() is not True:
        raise ValueError("séance fermée")
    if reponse.get("model") != modele or "error" in reponse:
        raise ValueError("réponse inattendue")
    message = reponse["choices"][0]["message"]
    texte = message.get("content")
    if message.get("tool_calls") or not isinstance(texte, str) or not texte.strip():
        raise ValueError("réponse non textuelle")
    return {"modele": modele, "texte": texte[:8000]}


def _envoyer(requete, cle):
    """Appelé uniquement après sélection et réservation par consulter."""
    if not re.fullmatch(r"[A-Za-z0-9._-]{20,256}", cle):
        raise ValueError("identifiant invalide")
    connexion = http.client.HTTPSConnection(HOTE, timeout=25)
    try:
        connexion.request("POST", "/api/v1/chat/completions", json.dumps(requete),
                          {"Content-Type": "application/json", "Authorization": "Bearer " + cle})
        reponse = connexion.getresponse()
        if reponse.status != 200:
            raise ValueError("OpenRouter indisponible")
        brut = reponse.read(262145)
        if len(brut) > 262144:
            raise ValueError("réponse trop longue")
        return json.loads(brut)
    finally:
        connexion.close()


def demander(modele, question, base, *, seance_ouverte, lire_cle):
    """Point d'entrée du superviseur isolé. Aucune clé reçue depuis le salon."""
    return consulter(modele, question, base, seance_ouverte=seance_ouverte,
                     transport=lambda requete: _envoyer(requete, lire_cle()))


if __name__ == "__main__":
    print(*gratuits(catalogue()), sep="\n")
