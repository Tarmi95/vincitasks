# PSSI VinciTasks (annexe A du TP Jour 3)
#   R5 : image de base minimale maintenue (python:3.12-slim), exécution sans root (USER 10001)
#   R7 : moindre privilège dans le conteneur ; aucun secret dans l'image (fourni à l'exécution)

# ---------- Étape 1 : build (installe les dépendances dans /install) ----------
FROM python:3.12-slim AS build

WORKDIR /src
# On copie d'abord requirements.txt seul : tant qu'il ne change pas,
# Docker réutilise la couche "pip install" depuis son cache.
COPY requirements.txt .
RUN pip install --no-cache-dir --prefix=/install -r requirements.txt

# ---------- Étape 2 : image finale (ne garde que le résultat) ----------
FROM python:3.12-slim

ARG APP_VERSION=0.0.0-dev
ENV APP_VERSION=${APP_VERSION} \
    VINCITASKS_DB=/tmp/vincitasks.db \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

# Dépendances installées à l'étape build, sans les outils de compilation
COPY --from=build /install /usr/local

WORKDIR /app
COPY app ./app
COPY wsgi.py .

# Utilisateur non root
RUN useradd --uid 10001 --no-create-home --shell /usr/sbin/nologin vincitasks
USER 10001

EXPOSE 8000

# python:3.12-slim n'a pas curl : on interroge /health avec Python
HEALTHCHECK --interval=30s --timeout=3s --start-period=10s --retries=3 \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://localhost:8000/health', timeout=2).status == 200 else 1)"

CMD ["gunicorn", "-b", "0.0.0.0:8000", "wsgi:app"]
