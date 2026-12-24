"""Outils des tests : dossier temporaire et faux serveur de modèles. Ni GPU, ni Docker, ni Internet."""
import json, sys, tempfile, threading, unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from unittest import mock

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE))
import atelier  # noqa: E402


class Cas(unittest.TestCase):
    """Chaque test travaille dans un dossier neuf, jamais dans le vrai atelier-ia."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.remplacer(atelier, "BASE", self.base)
        self.remplacer(sys, "stdout", open(self.base / "ecran.txt", "w", encoding="utf-8"))
        self.addCleanup(sys.stdout.close)

    def remplacer(self, objet, nom, valeur):
        p = mock.patch.object(objet, nom, valeur)
        p.start()
        self.addCleanup(p.stop)

    def faux_serveur(self, reponses):
        """Imite le serveur de modèles ; rend la liste des demandes reçues."""
        recues, reste = [], list(reponses)

        class Faux(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def envoyer(self, objet):
                corps = json.dumps(objet).encode()
                self.send_response(200)
                self.send_header("Content-Length", str(len(corps)))
                self.end_headers()
                self.wfile.write(corps)

            def do_GET(self):
                self.envoyer({"version": "faux"} if self.path == "/api/version" else
                             {"models": [{"name": m, "digest": "d-" + m} for m in atelier.MODELES]})

            def do_POST(self):
                recues.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
                self.envoyer({"message": {"content": reste.pop(0)}, "done_reason": "stop",
                              "prompt_eval_count": 10, "eval_count": 5})

        s = HTTPServer(("127.0.0.1", 0), Faux)
        threading.Thread(target=s.serve_forever, daemon=True).start()
        self.addCleanup(s.server_close)
        self.addCleanup(s.shutdown)
        self.remplacer(atelier, "URL", f"http://127.0.0.1:{s.server_port}")
        return recues


def exemple(nom):
    return json.loads((RACINE / "exemples" / nom).read_text(encoding="utf-8"))


def octets(fiche):
    return json.dumps(fiche, ensure_ascii=False).encode()
