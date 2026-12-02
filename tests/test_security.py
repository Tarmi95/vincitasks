"""Tests de non-régression de sécurité (Jour 3, partie C, étape 9).

Chaque test reproduit une faille détectée par bandit et Semgrep (partie B).
Méthode : le test est écrit AVANT la correction. Il doit échouer sur l'ancien
code (la faille est présente), puis passer une fois le code corrigé.
Si quelqu'un réintroduit la faille plus tard, le test redevient rouge et la CI
bloque la PR (règle PSSI R4).
"""
import ast
from pathlib import Path

# ---------------------------------------------------------------------------
# Faille 1 : injection SQL dans la recherche
# bandit B608 / Semgrep tainted-sql-string, app/routes.py (CWE-89)
# ---------------------------------------------------------------------------


def test_recherche_injection_sql_ne_renvoie_rien(client):
    """?q=' OR '1'='1 ne doit renvoyer aucune tâche.

    Ancien code : la saisie est collée dans la requête SQL, qui devient
    ... WHERE title LIKE '%' OR '1'='1%' -> toutes les tâches sont renvoyées.
    """
    client.post("/tasks", json={"title": "Tâche confidentielle A"})
    client.post("/tasks", json={"title": "Tâche confidentielle B"})
    resp = client.get("/tasks/search", query_string={"q": "' OR '1'='1"})
    assert resp.status_code == 200
    assert resp.get_json() == []


def test_recherche_avec_apostrophe_fonctionne(client):
    """Une apostrophe dans la recherche est du texte, pas du SQL.

    Ancien code : l'apostrophe casse la requête -> erreur 500.
    """
    client.post("/tasks", json={"title": "Préparer l'API"})
    resp = client.get("/tasks/search", query_string={"q": "l'API"})
    assert resp.status_code == 200
    assert [t["title"] for t in resp.get_json()] == ["Préparer l'API"]


# ---------------------------------------------------------------------------
# Faille 2 : désérialisation YAML dangereuse
# bandit B506 / Semgrep avoid-pyyaml-load, app/routes.py (CWE-20)
# ---------------------------------------------------------------------------

# Charge utile inoffensive (affiche un texte), mais du même type qu'une attaque :
# avec yaml.Loader, elle fait exécuter une commande système par le serveur.
YAML_MALVEILLANT = '!!python/object/apply:os.system ["echo vincitasks-test-securite"]'


def test_import_yaml_refuse_objet_python(client):
    """Un document YAML qui demande d'exécuter du code doit être refusé (400)."""
    resp = client.post(
        "/tasks/import", data=YAML_MALVEILLANT, content_type="application/x-yaml"
    )
    assert resp.status_code == 400


def test_import_yaml_refuse_document_qui_n_est_pas_une_liste(client):
    """Le format attendu est une liste de titres : le reste est refusé (400)."""
    resp = client.post(
        "/tasks/import", data="titre: pas une liste", content_type="application/x-yaml"
    )
    assert resp.status_code == 400


def test_import_yaml_valide_fonctionne_toujours(client):
    """La correction ne doit pas casser l'usage normal (non-régression fonctionnelle)."""
    resp = client.post(
        "/tasks/import",
        data="- Écrire les tests\n- Corriger les failles\n",
        content_type="application/x-yaml",
    )
    assert resp.status_code == 201
    assert resp.get_json()["imported"] == 2
    titres = [t["title"] for t in client.get("/tasks").get_json()]
    assert titres == ["Écrire les tests", "Corriger les failles"]


# ---------------------------------------------------------------------------
# Faille 3 : serveur de développement exposé en mode debug
# bandit B104 / Semgrep avoid_app_run_with_bad_host, wsgi.py (CWE-605)
# On analyse wsgi.py sans le lancer : on cherche l'appel app.run(...).
# ---------------------------------------------------------------------------

WSGI = Path(__file__).resolve().parent.parent / "wsgi.py"


def _arguments_de_app_run():
    arbre = ast.parse(WSGI.read_text(encoding="utf-8"))
    for noeud in ast.walk(arbre):
        if (
            isinstance(noeud, ast.Call)
            and isinstance(noeud.func, ast.Attribute)
            and noeud.func.attr == "run"
        ):
            return {k.arg: k.value for k in noeud.keywords}
    return {}


def test_serveur_dev_sans_debug():
    """Pas de debug=True : le débogueur Werkzeug permet d'exécuter du code à distance."""
    debug = _arguments_de_app_run().get("debug")
    assert not (isinstance(debug, ast.Constant) and debug.value is True)


def test_serveur_dev_pas_sur_toutes_les_interfaces():
    """Pas d'écoute codée en dur sur 0.0.0.0 (toutes les interfaces réseau)."""
    host = _arguments_de_app_run().get("host")
    assert not (isinstance(host, ast.Constant) and host.value == "0.0.0.0")
    assert "0.0.0.0" not in WSGI.read_text(encoding="utf-8")
