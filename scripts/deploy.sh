#!/usr/bin/env bash
# ============================================================================
# deploy.sh : lance l'application dans un conteneur Docker
# Utilisation : bash scripts/deploy.sh <recette|production> <image@digest>
#
# PSSI R7 : le secret est transmis au conteneur par variable d'environnement,
# jamais écrit dans l'image ni dans le code
# ============================================================================

# -e : arrêter au premier échec ; -u : erreur si variable non définie ;
# -o pipefail : une commande qui échoue dans un "|" fait échouer le tout
set -euo pipefail

ENV_NAME="$1"; IMAGE="$2"   # 1er argument : environnement ; 2e : image à déployer
echo "Déploiement de ${IMAGE} sur ${ENV_NAME}"

# Supprime l'ancien conteneur de cet environnement s'il existe
# (|| true : ne pas échouer s'il n'y en a pas)
docker rm -f "vincitasks-${ENV_NAME}" >/dev/null 2>&1 || true

# Lance le nouveau conteneur :
#   -d             : en arrière-plan
#   -e SECRET_KEY  : transmet la variable SECRET_KEY du job au conteneur (sans écrire sa valeur)
#   -p 8000:8000   : port de la machine -> port de l'application
docker run -d --name "vincitasks-${ENV_NAME}" -e SECRET_KEY -p 8000:8000 "${IMAGE}"
