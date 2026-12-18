"""VinciTasks : API de gestion de tâches (fil rouge du module CI/CD M1)."""
from flask import Flask

from app.config import Config
from app.db import init_db
from app.routes import bp

# En-têtes de sécurité ajoutés à TOUTES les réponses, erreurs comprises (alertes du DAST ZAP).
EN_TETES_SECURITE = {
    # Le navigateur ne « devine » pas le type de contenu : un JSON n'est jamais interprété comme du
    # HTML ou du JavaScript, même si un titre de tâche contient du code (ZAP 10021).
    "X-Content-Type-Options": "nosniff",
    # API JSON : aucune ressource (script, image, style...) ne doit être chargée, la réponse ne peut
    # pas être affichée dans un cadre (clickjacking) ni servir de cible à un formulaire (ZAP 10038).
    # base-uri, frame-ancestors et form-action ne retombent pas sur default-src (ZAP 10055).
    "Content-Security-Policy": (
        "default-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'"
    ),
    # Les tâches sont des données : ni navigateur ni proxy ne les gardent en cache (ZAP 10049).
    "Cache-Control": "no-store",
    # Un autre site ne peut pas inclure nos réponses comme ressource (<img>, <script>) : protection
    # contre les attaques par canal auxiliaire de type Spectre (ZAP 90004).
    "Cross-Origin-Resource-Policy": "same-origin",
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
        for nom, valeur in EN_TETES_SECURITE.items():
            response.headers[nom] = valeur
        return response

    return app
