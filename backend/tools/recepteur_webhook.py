"""Récepteur de test pour les intégrations (simule un ERP/CRM qui reçoit les documents validés).

Usage (depuis backend/) :
    python tools/recepteur_webhook.py            # écoute sur le port 8765, répond 200
    python tools/recepteur_webhook.py 8765 500   # répond 500 : pour tester l'affichage d'une erreur

Dans DocuMind, l'URL à saisir est celle de la machine sur le réseau (ex. http://10.10.10.112:8765/hook) :
http://127.0.0.1 et http://localhost sont refusés par la protection SSRF (core/outbound.py).
Chaque envoi reçu est affiché et ajouté à webhook_recu.jsonl."""

import json
import sys
from datetime import datetime
from http.server import BaseHTTPRequestHandler, HTTPServer

PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 8765
STATUS = int(sys.argv[2]) if len(sys.argv) > 2 else 200


class Handler(BaseHTTPRequestHandler):
    def do_POST(self):
        body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
        try:
            data = json.loads(body or b"{}")
        except ValueError:
            data = body.decode(errors="replace")
        print(f"\n[{datetime.now():%H:%M:%S}] POST {self.path} → réponse {STATUS}")
        print(json.dumps(data, ensure_ascii=False, indent=2))
        with open("webhook_recu.jsonl", "a", encoding="utf-8") as f:
            f.write(
                json.dumps(
                    {"recu_le": datetime.now().isoformat(), "chemin": self.path, "donnees": data}, ensure_ascii=False
                )
                + "\n"
            )
        self.send_response(STATUS)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(json.dumps({"recu": STATUS < 400}).encode())

    def log_message(self, *args):  # pas de ligne de log HTTP en double
        pass


if __name__ == "__main__":
    print(f"Récepteur de test à l'écoute sur le port {PORT} (réponse HTTP {STATUS}). Ctrl+C pour arrêter.")
    HTTPServer(("0.0.0.0", PORT), Handler).serve_forever()
