#!/usr/bin/env bash
# PSSI R7 : le secret est transmis au conteneur par variable d'environnement, jamais écrit dans l'image ni dans le code
set -euo pipefail
ENV_NAME="$1"; IMAGE="$2"
echo "Déploiement de ${IMAGE} sur ${ENV_NAME}"
docker rm -f "vincitasks-${ENV_NAME}" >/dev/null 2>&1 || true
# -e SECRET_KEY : transmet la variable SECRET_KEY du job au conteneur (sans écrire sa valeur)
docker run -d --name "vincitasks-${ENV_NAME}" -e SECRET_KEY -p 8000:8000 "${IMAGE}"
