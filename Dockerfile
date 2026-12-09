# ============================================================================
# DOCKERFILE : la "recette" de l'image de VinciTasks (Jour 2)
# Construction en 2 étapes (multi-stage) : on installe dans une étape,
# et l'image finale ne garde que le résultat (plus légère, plus sûre).
#
# PSSI VinciTasks (annexe A du TP Jour 3)
#   R5 : image de base minimale maintenue (python:3.12-slim), exécution sans root (USER 10001)
#   R7 : moindre privilège dans le conteneur ; aucun secret dans l'image (fourni à l'exécution)
# ============================================================================

# ---------- Étape 1 : build (installe les dépendances dans /install) ----------
FROM python:3.13-slim AS build

WORKDIR /src
# On copie d'abord requirements.txt seul : tant qu'il ne change pas,
# Docker réutilise la couche "pip install" depuis son cache.
COPY requirements.txt .
RUN pip install --no-cache-dir --prefix=/install -r requirements.txt

# ---------- Étape 2 : image finale (ne garde que le résultat) ----------
FROM python:3.13-slim

# Correctifs de sécurité Debian publiés APRÈS la construction de l'image de base
# (Jour 3, étape 10 : corrige CVE-2026-124851 dans libzstd1, signalée par Trivy).
# PSSI R3 / R5 : pas de vulnérabilité haute corrigeable dans l'image livrée.
# On vide le cache apt ensuite pour garder une image minimale.
RUN apt-get update \
 && apt-get upgrade -y --no-install-recommends \
 && rm -rf /var/lib/apt/lists/*

# ARG : existe seulement pendant le build (--build-arg APP_VERSION=...)
# ENV : existe quand le conteneur tourne (l'app lit APP_VERSION pour /health)
ARG APP_VERSION=0.0.0-dev
ENV APP_VERSION=${APP_VERSION} \
    VINCITASKS_DB=/tmp/vincitasks.db \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

# Dépendances installées à l'étape build, sans les outils de compilation
COPY --from=build /install /usr/local

# Seulement le code utile (les tests, le rapport, .git... sont exclus par .dockerignore)
WORKDIR /app
COPY app ./app
COPY wsgi.py .

# Utilisateur non root : si l'application est piratée, l'attaquant n'est pas administrateur
RUN useradd --uid 10001 --no-create-home --shell /usr/sbin/nologin vincitasks
USER 10001

# Documentation : l'application écoute sur le port 8000 (c'est -p qui ouvre réellement le port)
EXPOSE 8000

# Docker vérifie toutes les 30 s que /health répond (état healthy / unhealthy)
# python:3.12-slim n'a pas curl : on interroge /health avec Python
HEALTHCHECK --interval=30s --timeout=3s --start-period=10s --retries=3 \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://localhost:8000/health', timeout=2).status == 200 else 1)"

# Serveur de production gunicorn, joignable depuis l'extérieur du conteneur (0.0.0.0)
CMD ["gunicorn", "-b", "0.0.0.0:8000", "wsgi:app"]
