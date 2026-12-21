#!/usr/bin/env bash
# Instala k3s y cert-manager, aplica cluster/ y crea el usuario con el que despliega el CI.
# Se ejecuta una vez, como root:   sudo ./instalar.sh
# Se puede repetir: lo que ya está hecho se deja como está (para cambiar de versión, cambia las de abajo).
# No muestra ninguna clave: la privada para GitHub queda en un fichero que solo lee root.
set -euo pipefail
cd "$(dirname "$0")"
umask 022

readonly K3S_VERSION="v1.37.4+k3s1"     # canal «stable» a 2026-12-19
readonly CERT_MANAGER_VERSION="v1.22.0"
readonly USUARIO=alforjas-deploy
readonly CASA=/var/lib/alforjas-deploy
readonly REPO_URL=https://github.com/guillermoalonso/alforjas.git
readonly CLAVE_CI=/root/alforjas-clave-ci

[[ $EUID -eq 0 ]] || { echo "Ejecútalo con sudo: sudo $0" >&2; exit 1; }
kubectl() { /usr/local/bin/k3s kubectl "$@"; }

# ── 1. Disco ────────────────────────────────────────────────────────────────
# k3s, cert-manager y las imágenes ocupan ~2 GB, y Docker sigue ahí hasta terminar la migración.
# Las fotos no cuentan: migrar.sh las mueve de un volumen a otro, no las copia.
# Si k3s ya está instalado (se está repitiendo el script), lo suyo ya está en el disco.
minimo_gb=3
[[ -x /usr/local/bin/k3s ]] && minimo_gb=2
libres_gb=$(df --output=avail -BG / | tail -1 | tr -dc 0-9)
if ((libres_gb < minimo_gb)); then
  cat >&2 <<AVISO
Solo quedan ${libres_gb} GB libres y hacen falta al menos ${minimo_gb}.
Libera espacio de Docker (no toca los contenedores en marcha ni sus volúmenes):
  sudo docker system df
  sudo docker image prune -a
  sudo docker builder prune -a
y vuelve a ejecutar este script.
AVISO
  exit 1
fi

# ── 2. k3s ──────────────────────────────────────────────────────────────────
install -d -m 755 /etc/rancher/k3s/config.yaml.d
install -m 600 k3s-config.yaml /etc/rancher/k3s/config.yaml
# Si Caddy (Compose) ocupa todavía 80/443, el balanceador de k3s se queda apagado: sus reglas de
# iptables competirían con las de Docker por los mismos puertos. migrar.sh lo enciende al final.
if [[ ! -e /etc/rancher/k3s/config.yaml.d/.migrado ]] && [[ -n $(ss -ltnH '( sport = :80 or sport = :443 )') ]]; then
  echo "Los puertos 80/443 están ocupados (Caddy): k3s se instala sin balanceador hasta la migración."
  printf 'disable:\n  - servicelb\n' > /etc/rancher/k3s/config.yaml.d/10-sin-balanceador.yaml
fi

if [[ $(/usr/local/bin/k3s --version 2>/dev/null | awk 'NR==1{print $3}') != "$K3S_VERSION" ]]; then
  echo "Instalando k3s $K3S_VERSION…"
  # El instalador de esa misma versión (no el de «latest») comprueba el SHA-256 de lo que descarga.
  curl -fsSL "https://raw.githubusercontent.com/k3s-io/k3s/${K3S_VERSION}/install.sh" -o /tmp/k3s-install.sh
  INSTALL_K3S_VERSION="$K3S_VERSION" sh /tmp/k3s-install.sh
  rm -f /tmp/k3s-install.sh
fi

echo "Esperando a que el nodo esté listo…"
# «get nodes» responde bien con la lista vacía: hay que esperar a que k3s registre el nodo.
until [[ -n $(kubectl get nodes -o name 2>/dev/null) ]]; do sleep 3; done
kubectl wait --for=condition=Ready node --all --timeout=5m
# La definición de Middleware la crea el Traefik de k3s al instalarse.
until kubectl get crd middlewares.traefik.io >/dev/null 2>&1; do sleep 5; done

# ── 3. cert-manager ─────────────────────────────────────────────────────────
echo "Instalando cert-manager $CERT_MANAGER_VERSION…"
kubectl apply --server-side --force-conflicts -f \
  "https://github.com/cert-manager/cert-manager/releases/download/${CERT_MANAGER_VERSION}/cert-manager.yaml" >/dev/null
kubectl -n cert-manager rollout status deploy/cert-manager deploy/cert-manager-webhook \
  deploy/cert-manager-cainjector --timeout=5m

# ── 4. Namespace, Traefik, Let's Encrypt y permisos del CI ─────────────────
# El webhook de cert-manager tarda unos segundos en aceptar recursos aunque ya esté «listo».
for intento in {1..20}; do
  if kubectl apply -k cluster/ >/dev/null 2>&1; then break; fi
  ((intento == 20)) && kubectl apply -k cluster/  # que se vea el error
  sleep 6
done
echo "Recursos del clúster aplicados."

# ── 5. Usuario de despliegue ────────────────────────────────────────────────
# Sin contraseña ni sudo. Por SSH solo puede ejecutar alforjas-desplegar (ver authorized_keys).
if ! id "$USUARIO" >/dev/null 2>&1; then
  useradd --system --create-home --home-dir "$CASA" --shell /bin/bash "$USUARIO"
fi
install -m 755 desplegar.sh /usr/local/bin/alforjas-desplegar

# kubeconfig con el token de la cuenta «desplegador»: solo puede tocar el namespace alforjas.
until token=$(kubectl -n alforjas get secret desplegador-token -o jsonpath='{.data.token}' 2>/dev/null) \
  && [[ -n $token ]]; do sleep 2; done
install -d -m 700 -o "$USUARIO" -g "$USUARIO" "$CASA/.kube"
(
  umask 077
  cat > "$CASA/.kube/config" <<KUBECONFIG
apiVersion: v1
kind: Config
clusters:
  - name: k3s
    cluster:
      server: https://127.0.0.1:6443
      certificate-authority-data: $(base64 -w0 /var/lib/rancher/k3s/server/tls/server-ca.crt)
users:
  - name: desplegador
    user:
      token: $(printf '%s' "$token" | base64 -d)
contexts:
  - name: alforjas
    context: {cluster: k3s, user: desplegador, namespace: alforjas}
current-context: alforjas
KUBECONFIG
)
unset token
chown "$USUARIO:$USUARIO" "$CASA/.kube/config"

if [[ ! -d $CASA/repo/.git ]]; then
  sudo -u "$USUARIO" git clone --quiet --filter=blob:none --no-checkout "$REPO_URL" "$CASA/repo"
fi

# Clave SSH para GitHub Actions. `restrict` quita terminal, reenvíos y agente; `command=` hace que,
# pida lo que pida, solo se ejecute alforjas-desplegar (que solo acepta un SHA de commit).
if [[ ! -e $CLAVE_CI ]]; then
  ssh-keygen -q -t ed25519 -N "" -C "github-actions-alforjas" -f "$CLAVE_CI"
fi
install -d -m 700 -o "$USUARIO" -g "$USUARIO" "$CASA/.ssh"
printf 'restrict,command="/usr/local/bin/alforjas-desplegar" %s\n' "$(cat "$CLAVE_CI.pub")" \
  > "$CASA/.ssh/authorized_keys"
chown "$USUARIO:$USUARIO" "$CASA/.ssh/authorized_keys"
chmod 600 "$CASA/.ssh/authorized_keys"

# ── 6. Lo que falta ─────────────────────────────────────────────────────────
puerto=$(sshd -T 2>/dev/null | awk '$1=="port"{print $2; exit}')
cat <<FIN

k3s $K3S_VERSION y cert-manager $CERT_MANAGER_VERSION instalados.

Siguiente paso: sudo ./secretos.sh   (y después sudo ./migrar.sh)

Para el despliegue desde GitHub (README.md, «Despliegue desde CI»):
  - Secreto DEPLOY_SSH_KEY: el contenido de $CLAVE_CI
    Cópialo con «sudo cat $CLAVE_CI» directamente a GitHub. No lo pegues en ningún chat.
    Cuando esté guardado allí:  sudo shred -u $CLAVE_CI
  - Variable DEPLOY_PORT: ${puerto:-22}
  - Variable DEPLOY_KNOWN_HOSTS (es pública, no es un secreto):
FIN
anfitrion=rutas-api.loraqua.com  # el mismo nombre que pongas en la variable DEPLOY_HOST
[[ ${puerto:-22} == 22 ]] || anfitrion="[$anfitrion]:$puerto"
printf '      %s %s\n' "$anfitrion" "$(cut -d' ' -f1,2 /etc/ssh/ssh_host_ed25519_key.pub)"
