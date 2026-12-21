#!/usr/bin/env bash
# Pasa la API de Docker Compose a k3s: base de datos, fotos, puertos 80/443 y certificado.
#   sudo ./migrar.sh
# Antes: instalar.sh y secretos.sh, y esta rama fusionada en main con el CI en verde.
# Corte de servicio: unos minutos (desde que se para la API de Compose hasta que hay certificado).
# Compose se para, no se borra; las fotos se mueven a k3s. sudo ./volver.sh deshace la migración.
set -euo pipefail
cd "$(dirname "$0")"

[[ $EUID -eq 0 ]] || { echo "Ejecútalo con sudo: sudo $0" >&2; exit 1; }
kubectl() { /usr/local/bin/k3s kubectl --namespace alforjas "$@"; }
compose() { docker compose -f ../compose.yml "$@"; }
psql_k8s() { kubectl exec -i alforjas-db-0 -c postgres -- psql -U alforjas -v ON_ERROR_STOP=1 -qAt "$@"; }
psql_compose() { compose exec -T db psql -U alforjas -d alforjas -v ON_ERROR_STOP=1 -qAt "$@"; }
# Carpeta del disco donde k3s (local-path) guarda el volumen de fotos.
carpeta_fotos_k3s() {
  local pv
  pv=$(kubectl get pvc alforjas-fotos -o jsonpath='{.spec.volumeName}')
  /usr/local/bin/k3s kubectl get pv "$pv" -o jsonpath='{.spec.hostPath.path}{.spec.local.path}'
}
recuento="SELECT (SELECT count(*) FROM trip) || ' viajes, ' || (SELECT count(*) FROM photo) || ' fotos'"

dominio=$(sed -n 's/^ *value: \(.*\)$/\1/p' produccion/kustomization.yaml | head -1)
balanceador_apagado=/etc/rancher/k3s/config.yaml.d/10-sin-balanceador.yaml

# ── Comprobaciones ──────────────────────────────────────────────────────────
kubectl get secret alforjas-secretos >/dev/null || { echo "Falta el Secret: sudo ./secretos.sh" >&2; exit 1; }
[[ -n $(compose ps --status running -q db) ]] || { echo "La BD de Compose no está en marcha." >&2; exit 1; }
# Las fotos se mueven, no se copian; lo que ocupa sitio son las imágenes de la API y de Postgres.
libres_gb=$(df --output=avail -BG / | tail -1 | tr -dc 0-9)
((libres_gb >= 2)) || { echo "Solo quedan ${libres_gb} GB libres y hacen falta al menos 2." >&2; exit 1; }
antes=$(psql_compose -c "$recuento")
cat <<AVISO
Se va a migrar $dominio de Docker Compose a k3s.
En Compose hay: $antes.
La API dejará de responder unos minutos. Las fotos se mueven al volumen de k3s y Compose queda
parado (no borrado): sudo ./volver.sh lo deja todo como estaba.
AVISO
read -rp "¿Seguir? Escribe «migrar»: " respuesta
[[ $respuesta == migrar ]] || { echo "Cancelado."; exit 1; }

# ── 1. Desplegar en k3s (con la BD vacía, todavía sin tráfico) ─────────────
echo "1/6 · Desplegando en k3s el último commit de main con imagen…"
sudo -u alforjas-deploy /usr/local/bin/alforjas-desplegar

# ── 2. Congelar Compose: a partir de aquí no se escribe nada ───────────────
echo "2/6 · Parando la API de Compose (empieza el corte)…"
compose stop api
kubectl scale deployment/alforjas-api --replicas=0
# Los pods desalojados (p. ej. por disco lleno) quedan como Failed y no se borran solos.
kubectl delete pod -l app.kubernetes.io/name=alforjas-api --field-selector=status.phase=Failed \
  --ignore-not-found >/dev/null
kubectl wait --for=delete pod -l app.kubernetes.io/name=alforjas-api --timeout=2m

# ── 3. Base de datos ────────────────────────────────────────────────────────
echo "3/6 · Copiando la base de datos…"
psql_k8s -d postgres -c 'DROP DATABASE alforjas WITH (FORCE)' -c 'CREATE DATABASE alforjas OWNER alforjas'
compose exec -T db pg_dump -U alforjas --format=custom alforjas \
  | kubectl exec -i alforjas-db-0 -c postgres -- pg_restore -U alforjas -d alforjas --no-owner --exit-on-error
despues=$(psql_k8s -d alforjas -c "$recuento")
if [[ $antes != "$despues" ]]; then
  echo "No coincide: Compose tenía «$antes» y k3s tiene «$despues». Vuelve atrás: sudo ./volver.sh" >&2
  exit 1
fi
echo "      $despues"

# ── 4. Fotos ────────────────────────────────────────────────────────────────
# Se mueven, no se copian: los dos volúmenes están en el mismo disco, así que mover es renombrar
# (instantáneo y sin ocupar más). volver.sh las devuelve a Docker si hay que volver atrás.
echo "4/6 · Moviendo las fotos de Docker a k3s…"
fotos_compose=$(docker volume inspect -f '{{.Mountpoint}}' alforjas_data)
fotos_k3s=$(carpeta_fotos_k3s)
[[ -d $fotos_compose && -d $fotos_k3s ]] \
  || { echo "No encuentro las carpetas de fotos («$fotos_compose», «$fotos_k3s»)." >&2; exit 1; }
[[ $(stat -c %d "$fotos_compose") == $(stat -c %d "$fotos_k3s") ]] \
  || { echo "Las fotos de Docker y de k3s están en discos distintos: no se pueden mover." >&2; exit 1; }
find "$fotos_k3s" -mindepth 1 -type d -empty -delete  # carpetas vacías que crea la API al arrancar
[[ -z $(ls -A "$fotos_k3s") ]] \
  || { echo "El volumen de fotos de k3s ya tiene ficheros ($fotos_k3s). Vuelve atrás: sudo ./volver.sh" >&2; exit 1; }
ficheros_antes=$(find "$fotos_compose" -type f | wc -l)
find "$fotos_compose" -mindepth 1 -maxdepth 1 -exec mv -t "$fotos_k3s" -- {} +
chown -R 1000:1000 "$fotos_k3s"  # el usuario `app` del Dockerfile

echo "      Arrancando la API en k3s…"
kubectl scale deployment/alforjas-api --replicas=1
kubectl rollout status deployment/alforjas-api --timeout=8m
ficheros_despues=$(kubectl exec deployment/alforjas-api -c api -- find /data -type f | wc -l)
echo "      $ficheros_despues ficheros (en Docker había $ficheros_antes)"
((ficheros_antes == ficheros_despues)) || { echo "Faltan ficheros. Vuelve atrás: sudo ./volver.sh" >&2; exit 1; }

# ── 5. Puertos 80/443: de Caddy a Traefik ───────────────────────────────────
echo "5/6 · Pasando los puertos 80 y 443 a Traefik…"
compose stop caddy
touch /etc/rancher/k3s/config.yaml.d/.migrado  # instalar.sh ya no volverá a apagar el balanceador
if [[ -e $balanceador_apagado ]]; then
  rm "$balanceador_apagado"
  systemctl restart k3s  # los pods siguen en marcha durante el reinicio
  until kubectl get pods >/dev/null 2>&1; do sleep 3; done
fi
# El balanceador rellena la IP del servicio cuando ya escucha en 80/443.
until [[ -n $(/usr/local/bin/k3s kubectl -n kube-system get service traefik \
  -o jsonpath='{.status.loadBalancer.ingress[0].ip}' 2>/dev/null) ]]; do sleep 3; done

# ── 6. Certificado ──────────────────────────────────────────────────────────
echo "6/6 · Pidiendo el certificado a Let's Encrypt…"
# Si ya lo intentó mientras el puerto 80 era de Caddy, habrá fallado y esperaría horas para reintentar:
# se borra para que el Ingress lo cree de nuevo y lo pida ya.
kubectl delete certificate alforjas-api-tls --ignore-not-found >/dev/null
until kubectl get certificate alforjas-api-tls >/dev/null 2>&1; do sleep 2; done
kubectl wait certificate/alforjas-api-tls --for=condition=Ready --timeout=5m

curl -fsS --retry 10 --retry-all-errors --retry-delay 3 "https://$dominio/api/health/ready" >/dev/null
cat <<FIN

Hecho: https://$dominio responde desde k3s con certificado válido ($despues).
Fin del corte. Comprueba la web y entra con tu contraseña de siempre.

Compose está parado, no borrado (sudo ./volver.sh vuelve a él). Cuando lleves unos días sin
problemas, quita Docker del todo: README.md, «Quitar Docker».
FIN
