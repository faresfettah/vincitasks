#!/usr/bin/env bash
set -euo pipefail
ENV_NAME="$1"; IMAGE="$2"
echo "Déploiement de ${IMAGE} sur ${ENV_NAME}"
docker rm -f "vincitasks-${ENV_NAME}" >/dev/null 2>&1 || true
# -e SECRET_KEY sans valeur : Docker reprend la variable de l'environnement du job,
# la valeur n'apparaît donc ni dans la commande ni dans les journaux.
docker run -d --name "vincitasks-${ENV_NAME}" -p 8000:8000 -e SECRET_KEY "${IMAGE}"
