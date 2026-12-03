"""VinciTasks : API de gestion de tâches (fil rouge du module CI/CD M1)."""
from flask import Flask

from app.config import Config
from app.db import init_db
from app.routes import bp

# En-têtes de sécurité ajoutés à TOUTES les réponses (Jour 4, étape 2).
# Ils corrigent les alertes du scan DAST OWASP ZAP (PSSI R9) :
#   X-Content-Type-Options : le navigateur ne "devine" pas le type d'un contenu
#                            (ZAP 10021, règle FAIL)
#   Content-Security-Policy: l'API ne renvoie que du JSON : aucune ressource
#                            (script, image, cadre...) ne doit être chargée
#                            (ZAP 10038, règle FAIL)
#                            form-action 'none' : directive SANS repli sur default-src,
#                            à donner explicitement (ZAP 10055, règle FAIL)
#   Cache-Control          : les tâches ne sont jamais stockées dans un cache
#                            (navigateur, proxy) où un autre utilisateur les lirait
EN_TETES_SECURITE = {
    "X-Content-Type-Options": "nosniff",
    "Content-Security-Policy": "default-src 'none'; frame-ancestors 'none'; form-action 'none'",
    "Cache-Control": "no-store",
}


def create_app(test_config=None):
    app = Flask(__name__)
    app.config.from_object(Config)
    if test_config:
        app.config.update(test_config)
    init_db(app)
    app.register_blueprint(bp)

    @app.after_request
    def ajouter_en_tetes_securite(response):
        """Exécutée après chaque requête, y compris les erreurs 404 et 400."""
        response.headers.update(EN_TETES_SECURITE)
        return response

    return app
