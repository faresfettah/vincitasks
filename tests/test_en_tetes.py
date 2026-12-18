"""Test de non-régression du DAST (Jour 4) : en-têtes de sécurité sur toutes les réponses.

Le scan OWASP ZAP signalait leur absence. Ce test tourne dans la CI à chaque PR, donc bien avant
le DAST : si quelqu'un retire un en-tête, la PR devient rouge sans attendre le scan après le CD.
Les valeurs attendues sont écrites ici en dur, et non importées du code, pour ne pas tester le code
avec lui-même.
"""
import pytest

# Plusieurs routes, erreurs comprises : un 400, un 404 ou un 405 doivent aussi être protégés.
REQUETES = [
    ("GET", "/health", None, 200),
    ("GET", "/tasks", None, 200),
    ("POST", "/tasks", {"title": "Nouvelle tâche"}, 201),
    ("GET", "/tasks/1", None, 200),
    ("GET", "/tasks/search?q=soutenance", None, 200),
    ("POST", "/tasks", {}, 400),
    ("GET", "/tasks/999", None, 404),
    ("GET", "/page-inexistante", None, 404),
    ("DELETE", "/tasks", None, 405),
]


@pytest.fixture
def client_avec_tache(client):
    assert client.post("/tasks", json={"title": "Préparer la soutenance"}).status_code == 201
    return client


@pytest.mark.parametrize("methode, url, corps, statut", REQUETES)
def test_en_tetes_de_securite_presents(client_avec_tache, methode, url, corps, statut):
    resp = client_avec_tache.open(url, method=methode, json=corps)
    assert resp.status_code == statut

    # Le navigateur ne doit pas deviner le type de contenu (ZAP 10021).
    assert resp.headers.get("X-Content-Type-Options") == "nosniff"

    # Aucune ressource chargeable, et aucune intégration dans un cadre (ZAP 10038, 10020).
    directives = [d.strip() for d in resp.headers.get("Content-Security-Policy", "").split(";")]
    assert "default-src 'none'" in directives
    assert "frame-ancestors 'none'" in directives
    # base-uri ne retombe pas sur default-src : il doit être défini à part (ZAP 10055, scan n° 2).
    assert "base-uri 'none'" in directives

    # Les données ne sont gardées en cache ni par le navigateur ni par un proxy (ZAP 10049).
    assert resp.headers.get("Cache-Control") == "no-store"

    # Un autre site ne peut pas inclure la réponse comme ressource (ZAP 90004).
    assert resp.headers.get("Cross-Origin-Resource-Policy") == "same-origin"
