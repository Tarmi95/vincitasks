"""Non-régression du DAST (Jour 4, étape 2).

Le scan OWASP ZAP a signalé des en-têtes de sécurité manquants (alerte 10021
en FAIL). Ces tests vérifient leur présence sur plusieurs routes, y compris
les erreurs : si quelqu'un retire l'en-tête, la CI échoue AVANT le scan DAST,
qui ne tourne qu'après le déploiement (détection plus tôt, shift left).
"""
import pytest

EN_TETES_ATTENDUS = {
    "X-Content-Type-Options": "nosniff",
    "Content-Security-Policy": "default-src 'none'; frame-ancestors 'none'; form-action 'none'",
    "Cache-Control": "no-store",
}


@pytest.fixture
def client_avec_tache(client):
    client.post("/tasks", json={"title": "Tâche pour les en-têtes"})
    return client


@pytest.mark.parametrize(
    "methode, url, corps",
    [
        ("get", "/health", None),                         # 200
        ("get", "/tasks", None),                          # 200 (route scannée par ZAP)
        ("get", "/tasks/1", None),                        # 200
        ("get", "/tasks/search?q=en-têtes", None),        # 200
        ("post", "/tasks", {"title": "Nouvelle tâche"}),  # 201
        ("post", "/tasks", {"title": " "}),               # 400 (erreur de validation)
        ("get", "/tasks/999", None),                      # 404 (tâche inconnue)
        ("get", "/", None),                               # 404 (route inexistante, vue par ZAP)
        ("get", "/robots.txt", None),                     # 404 (vue par ZAP)
    ],
)
def test_en_tetes_de_securite_presents(client_avec_tache, methode, url, corps):
    appel = getattr(client_avec_tache, methode)
    reponse = appel(url, json=corps) if corps is not None else appel(url)
    for nom, valeur in EN_TETES_ATTENDUS.items():
        assert reponse.headers.get(nom) == valeur, (
            f"{url} (HTTP {reponse.status_code}) : en-tête {nom} absent ou incorrect"
        )
