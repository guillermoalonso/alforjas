#!/usr/bin/env bash
# Deshace migrar.sh: devuelve las fotos al volumen de Docker, para k3s y arranca Compose de nuevo.
#   sudo ./volver.sh
# Sirve mientras no hayas quitado Docker. Lo que se haya cambiado en k3s después de migrar se pierde:
# la base de datos de Compose es la de antes del corte (las fotos subidas en k3s quedan sin usar).
# Para intentar la migración otra vez: sudo systemctl start k3s && sudo ./migrar.sh
set -euo pipefail
cd "$(dirname "$0")"

[[ $EUID -eq 0 ]] || { echo "Ejecútalo con sudo: sudo $0" >&2; exit 1; }
kubectl() { /usr/local/bin/k3s kubectl --namespace alforjas "$@"; }
compose() { docker compose -f ../compose.yml "$@"; }
readonly CONFIG_K3S=/etc/rancher/k3s/config.yaml.d

read -rp "Se vuelve a Docker Compose y se para k3s. Escribe «volver»: " respuesta
[[ $respuesta == volver ]] || { echo "Cancelado."; exit 1; }

# k3s tiene que estar en marcha para saber dónde guarda las fotos, pero sin el balanceador:
# Caddy necesita los puertos 80/443.
rm -f "$CONFIG_K3S/.migrado"
printf 'disable:\n  - servicelb\n' > "$CONFIG_K3S/10-sin-balanceador.yaml"
echo "1/3 · Reiniciando k3s sin el balanceador…"
systemctl restart k3s
until kubectl get pods >/dev/null 2>&1; do sleep 3; done

echo "2/3 · Devolviendo las fotos a Docker…"
kubectl scale deployment/alforjas-api --replicas=0 2>/dev/null || true
# Los pods desalojados (p. ej. por disco lleno) quedan como Failed y no se borran solos.
kubectl delete pod -l app.kubernetes.io/name=alforjas-api --field-selector=status.phase=Failed \
  --ignore-not-found >/dev/null
kubectl wait --for=delete pod -l app.kubernetes.io/name=alforjas-api --timeout=2m 2>/dev/null || true
fotos_compose=$(docker volume inspect -f '{{.Mountpoint}}' alforjas_data)
pv=$(kubectl get pvc alforjas-fotos -o jsonpath='{.spec.volumeName}' 2>/dev/null || true)
fotos_k3s=""
if [[ -n $pv ]]; then
  fotos_k3s=$(/usr/local/bin/k3s kubectl get pv "$pv" -o jsonpath='{.spec.hostPath.path}{.spec.local.path}')
fi
if [[ -n $fotos_k3s && -d $fotos_k3s && -n $(ls -A "$fotos_k3s") ]]; then
  find "$fotos_compose" -mindepth 1 -type d -empty -delete
  if [[ -n $(ls -A "$fotos_compose") ]]; then
    echo "Hay fotos en los dos sitios («$fotos_compose» y «$fotos_k3s»): revísalo a mano." >&2
    exit 1
  fi
  find "$fotos_k3s" -mindepth 1 -maxdepth 1 -exec mv -t "$fotos_compose" -- {} +
  chown -R 1000:1000 "$fotos_compose"
fi
echo "      $(find "$fotos_compose" -type f | wc -l) ficheros en Docker"

echo "3/3 · Parando k3s y arrancando Compose…"
systemctl stop k3s
/usr/local/bin/k3s-killall.sh >/dev/null 2>&1 || true
compose start db api caddy
echo "Hecho: la web vuelve a servirse desde Docker Compose."
