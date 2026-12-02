import os

from app import create_app

app = create_app()

if __name__ == "__main__":
    # Serveur de DÉVELOPPEMENT uniquement (en production : gunicorn, voir Dockerfile).
    # PSSI R4, correction de bandit B104 / CWE-605 :
    #   - écoute par défaut sur 127.0.0.1 (la machine locale seulement),
    #     configurable par VINCITASKS_HOST si besoin ;
    #   - pas de debug=True : le débogueur Werkzeug permet d'exécuter du code à distance.
    app.run(host=os.environ.get("VINCITASKS_HOST", "127.0.0.1"), port=8000)
