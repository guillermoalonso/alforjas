#!/usr/bin/env bash
# Despliega un commit de GitHub: los manifiestos de ese commit con la imagen que el CI publicó para él.
#
# instalar.sh lo copia a /usr/local/bin/alforjas-desplegar. Lo usan:
#   - GitHub Actions, por SSH:  ssh alforjas-deploy@servidor <sha de 40 caracteres>
#     (authorized_keys obliga a ejecutar este script; lo pedido llega en SSH_ORIGINAL_COMMAND).
#   - Tú, a mano:  sudo -u alforjas-deploy alforjas-desplegar [sha]
#     Sin sha, despliega el último commit de main que cambió la API (el último con imagen).
#
# Si la versión nueva no llega a estar lista, vuelve a la anterior y termina con error.
set -euo pipefail

readonly IMAGEN=ghcr.io/guillermoalonso/alforjas-api
readonly K8S=alforjas-api/deploy/k8s
readonly CASA=/var/lib/alforjas-deploy
readonly CLON=$CASA/repo
export KUBECONFIG=$CASA/.kube/config

kubectl() { command kubectl --namespace alforjas "$@"; }

pedido=${1:-${SSH_ORIGINAL_COMMAND:-}}
if [[ -n $pedido && ! $pedido =~ ^[0-9a-f]{40}$ ]]; then
  echo "Uso: alforjas-desplegar [sha de commit de 40 caracteres hexadecimales]" >&2
  exit 2
fi

# Un despliegue cada vez, aunque el CI lance dos seguidos.
exec 9> "$CASA/desplegar.lock"
flock --timeout 900 9 || { echo "Hay otro despliegue en marcha desde hace 15 minutos." >&2; exit 1; }

if [[ -n $pedido ]]; then
  commit=$pedido
  git -C "$CLON" fetch --quiet origin "$commit"
else
  git -C "$CLON" fetch --quiet origin main
  # Solo tienen imagen los commits que lanzaron api.yml (filtro `paths` del workflow). --first-parent:
  # en main, lo que se empuja (y se etiqueta) es el merge del PR, no los commits de dentro.
  commit=$(git -C "$CLON" log -1 --first-parent --format=%H FETCH_HEAD -- \
    alforjas-api .github/workflows/api.yml .github/workflows/_docker.yml)
fi
git -C "$CLON" -c advice.detachedHead=false checkout --quiet --force "$commit"
etiqueta=sha-${commit:0:7}  # la que publica docker/metadata-action (type=sha,format=short)
echo "Desplegando $commit ($IMAGEN:$etiqueta)"

# Capa temporal encima de produccion/: solo fija la imagen y anota qué commit es. Va dentro del clon
# porque Kustomize no admite rutas absolutas ni salir de su carpeta con «..» hacia fuera del árbol.
capa=$CLON/$K8S/.despliegue
rm -rf "$capa" && mkdir "$capa"
trap 'rm -rf "$capa"' EXIT
cat > "$capa/kustomization.yaml" <<KUSTOMIZATION
apiVersion: kustomize.config.k8s.io/v1beta1
kind: Kustomization
resources:
  - ../produccion
images:
  - name: $IMAGEN
    newTag: $etiqueta
patches:
  - target:
      kind: Deployment
      name: alforjas-api
    patch: |
      - op: add
        path: /metadata/annotations
        value:
          kubernetes.io/change-cause: "commit $commit"
KUSTOMIZATION

kubectl apply -k "$capa"

kubectl rollout status statefulset/alforjas-db --timeout=5m
if ! kubectl rollout status deployment/alforjas-api --timeout=8m; then
  echo >&2
  echo "La versión nueva no está lista. Últimos eventos y logs:" >&2
  kubectl get events --sort-by=.lastTimestamp | tail -15 >&2 || true
  kubectl logs deployment/alforjas-api --all-containers --tail=40 >&2 || true
  echo >&2
  echo "Volviendo a la versión anterior…" >&2
  if kubectl rollout undo deployment/alforjas-api; then
    kubectl rollout status deployment/alforjas-api --timeout=8m || true
  fi
  exit 1
fi
echo "Desplegado: $etiqueta"
