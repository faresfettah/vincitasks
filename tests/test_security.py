"""Tests de non-régression sécurité (Jour 3).

Chaque test a été écrit AVANT la correction et échouait sur l'ancien code.
S'il échoue de nouveau un jour, c'est que la faille est revenue.
"""
import importlib
import runpy
from pathlib import Path

import flask

WSGI = Path(__file__).resolve().parent.parent / "wsgi.py"
YAML = "application/x-yaml"


def _creer_taches(client):
    for titre in ("Préparer la démo", "Relire le rapport"):
        assert client.post("/tasks", json={"title": titre}).status_code == 201


# --- Injection SQL dans /tasks/search (Bandit B608, Semgrep tainted-sql-string) ---

def test_recherche_injection_sql_ne_renvoie_aucune_tache(client):
    _creer_taches(client)
    resp = client.get("/tasks/search", query_string={"q": "' OR '1'='1"})
    assert resp.status_code == 200
    assert resp.get_json() == []


def test_recherche_injection_sql_ne_casse_pas_la_requete(client):
    _creer_taches(client)
    # Une apostrophe seule rendait la requête SQL invalide (erreur 500).
    resp = client.get("/tasks/search", query_string={"q": "l'équipe"})
    assert resp.status_code == 200


# --- Désérialisation YAML dangereuse dans /tasks/import (Bandit B506, CWE-502) ---

def test_import_yaml_refuse_un_objet_python(client):
    # Avec yaml.Loader, ce document exécutait la commande système « true ».
    document = '!!python/object/apply:os.system ["true"]'
    resp = client.post("/tasks/import", data=document, content_type=YAML)
    assert resp.status_code == 400


def test_import_yaml_refuse_un_document_qui_n_est_pas_une_liste(client):
    resp = client.post("/tasks/import", data="titre: pas une liste", content_type=YAML)
    assert resp.status_code == 400


def test_import_yaml_normal_fonctionne_toujours(client):
    resp = client.post("/tasks/import", data="- Tâche A\n- Tâche B\n", content_type=YAML)
    assert resp.status_code == 201
    assert resp.get_json() == {"imported": 2}
    assert [t["title"] for t in client.get("/tasks").get_json()] == ["Tâche A", "Tâche B"]


# --- Serveur de développement (Bandit B104, debug=True) ---

def test_serveur_de_dev_sans_debug_ni_ecoute_sur_toutes_les_interfaces(monkeypatch, tmp_path):
    parametres = {}
    # On remplace app.run pour lire ses paramètres sans démarrer de serveur.
    monkeypatch.setattr(flask.Flask, "run", lambda self, *args, **kwargs: parametres.update(kwargs))
    # La base SQLite créée au démarrage reste dans un dossier temporaire.
    monkeypatch.chdir(tmp_path)
    runpy.run_path(str(WSGI), run_name="__main__")
    assert parametres.get("debug") is not True
    assert parametres.get("host", "127.0.0.1") not in ("0.0.0.0", "::")


# --- Secrets en dur dans app/config.py (gitleaks, Bandit B105, Trivy) ---

def test_aucun_secret_en_dur_dans_la_configuration(monkeypatch):
    for nom in ("SECRET_KEY", "STORAGE_ACCESS_KEY_ID", "STORAGE_SECRET_ACCESS_KEY"):
        monkeypatch.delenv(nom, raising=False)
    import app.config

    config = importlib.reload(app.config).Config
    assert config.SECRET_KEY == ""
    assert config.STORAGE_ACCESS_KEY_ID == ""
    assert config.STORAGE_SECRET_ACCESS_KEY == ""


def test_les_secrets_viennent_de_l_environnement(monkeypatch):
    monkeypatch.setenv("SECRET_KEY", "valeur-de-test")
    import app.config

    assert importlib.reload(app.config).Config.SECRET_KEY == "valeur-de-test"
