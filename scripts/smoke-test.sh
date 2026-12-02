#!/usr/bin/env bash
# ============================================================================
# smoke-test.sh : "test de fumée" après un déploiement
# Vérifie que l'application répond ET que c'est la BONNE version qui répond.
# Utilisation : bash scripts/smoke-test.sh <version attendue>
# ============================================================================

set -euo pipefail
EXPECTED="$1"   # version attendue, ex. 1.2.0 ou sha-abc1234

# Jusqu'à 20 essais, toutes les 2 s (40 s max) : le conteneur met quelques
# secondes à démarrer, un seul essai échouerait presque toujours
for i in $(seq 1 20); do
  # curl -f : échoue si erreur HTTP ; -sS : silencieux sauf erreur ;
  # 2>/dev/null : masque l'erreur attendue pendant le démarrage
  if BODY=$(curl -fsS http://localhost:8000/health 2>/dev/null); then
    # L'application répond : est-ce la bonne version ?
    if echo "$BODY" | grep -q "\"version\":\"${EXPECTED}\""; then
      echo "Test de fumée OK (essai $i) : $BODY"; exit 0       # succès
    fi
    echo "Version inattendue : $BODY"; exit 1                  # mauvaise version
  fi
  echo "Essai $i/20 : l'application ne répond pas encore, nouvel essai dans 2 s"
  sleep 2
done
echo "L'application ne répond pas"; exit 1                     # 20 échecs
