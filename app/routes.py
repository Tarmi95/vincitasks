import yaml
from flask import Blueprint, current_app, jsonify, request

from app.db import get_db

bp = Blueprint("api", __name__)

PRIORITES = ("basse", "normale", "haute")


def _to_dict(row):
    return {
        "id": row["id"],
        "title": row["title"],
        "done": bool(row["done"]),
        "priority": row["priority"],
    }


@bp.get("/health")
def health():
    return jsonify(status="ok", version=current_app.config["APP_VERSION"])


@bp.get("/tasks")
def list_tasks():
    rows = get_db().execute("SELECT * FROM tasks ORDER BY id").fetchall()
    return jsonify([_to_dict(r) for r in rows])


@bp.post("/tasks")
def create_task():
    data = request.get_json(silent=True) or {}
    title = str(data.get("title", "")).strip()
    if not title:
        return jsonify(error="Le champ 'title' est obligatoire"), 400
    priority = data.get("priority", "normale")
    if priority not in PRIORITES:
        return jsonify(error="Le champ 'priority' doit valoir basse, normale ou haute"), 400
    db = get_db()
    cur = db.execute(
        "INSERT INTO tasks (title, priority) VALUES (?, ?)", (title, priority)
    )
    db.commit()
    row = db.execute("SELECT * FROM tasks WHERE id = ?", (cur.lastrowid,)).fetchone()
    return jsonify(_to_dict(row)), 201


@bp.get("/tasks/<int:task_id>")
def get_task(task_id):
    row = get_db().execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
    if row is None:
        return jsonify(error="Tâche introuvable"), 404
    return jsonify(_to_dict(row))


@bp.post("/tasks/<int:task_id>/done")
def complete_task(task_id):
    db = get_db()
    cur = db.execute("UPDATE tasks SET done = 1 WHERE id = ?", (task_id,))
    db.commit()
    if cur.rowcount == 0:
        return jsonify(error="Tâche introuvable"), 404
    return get_task(task_id)


@bp.get("/tasks/search")
def search_tasks():
    q = request.args.get("q", "")
    # Requête paramétrée (PSSI R4, correction de bandit B608 / CWE-89) :
    # la saisie est transmise à SQLite comme une VALEUR, jamais comme du SQL.
    # Une apostrophe ou "' OR '1'='1" est donc cherchée comme du simple texte.
    rows = get_db().execute(
        "SELECT * FROM tasks WHERE title LIKE ? ORDER BY id", (f"%{q}%",)
    ).fetchall()
    return jsonify([_to_dict(r) for r in rows])


@bp.post("/tasks/import")
def import_tasks():
    """Importe une liste de tâches au format YAML."""
    # yaml.safe_load (PSSI R4, correction de bandit B506 / CWE-20) : ne construit
    # que des types simples (texte, nombres, listes...). Une balise comme
    # !!python/object/apply:os.system lève une erreur au lieu d'exécuter du code.
    try:
        data = yaml.safe_load(request.get_data(as_text=True))
    except yaml.YAMLError:
        return jsonify(error="Document YAML invalide ou non autorisé"), 400
    if data is None:
        data = []
    if not isinstance(data, list):
        return jsonify(error="Le document doit être une liste de titres"), 400
    db = get_db()
    for item in data:
        db.execute("INSERT INTO tasks (title) VALUES (?)", (str(item),))
    db.commit()
    return jsonify(imported=len(data)), 201
