from app import create_app

app = create_app()

if __name__ == "__main__":
    # Serveur de développement, pour un usage local uniquement :
    # pas de débogueur (debug=True permet d'exécuter du code à distance)
    # et écoute sur 127.0.0.1 seulement, donc invisible depuis le réseau.
    # En production, c'est gunicorn qui sert l'application (voir Dockerfile).
    app.run(host="127.0.0.1", port=8000)
