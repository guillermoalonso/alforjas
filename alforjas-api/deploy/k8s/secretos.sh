#!/usr/bin/env bash
# Crea el Secret alforjas-secretos sin mostrar ninguna clave.
#   sudo ./secretos.sh            → copia las claves del .env de Compose (../.env): misma contraseña de
#                                   Postgres, misma sesión, mismos tokens. Es lo que toca al migrar.
#   sudo ./secretos.sh --nuevo    → instalación desde cero: genera las claves y pregunta la contraseña.
# Para cambiar una clave más adelante: borra el Secret, repite y reinicia la API (README.md).
set -euo pipefail
cd "$(dirname "$0")"
umask 077

[[ $EUID -eq 0 ]] || { echo "Ejecútalo con sudo: sudo $0" >&2; exit 1; }
kubectl() { /usr/local/bin/k3s kubectl "$@"; }

if kubectl -n alforjas get secret alforjas-secretos >/dev/null 2>&1; then
  echo "El Secret alforjas-secretos ya existe. Para rehacerlo:" >&2
  echo "  sudo k3s kubectl -n alforjas delete secret alforjas-secretos" >&2
  echo "Ojo: si la base de datos ya está creada, conserva su POSTGRES_PASSWORD." >&2
  exit 1
fi

# Las claves van a un fichero temporal que solo lee root y se borra al salir, nunca a la pantalla.
tmp=$(mktemp)
trap 'shred -u "$tmp" 2>/dev/null || rm -f "$tmp"' EXIT

claves=(POSTGRES_PASSWORD SECRET_KEY ADMIN_PASSWORD_HASH MCP_TOKEN METRICS_TOKEN)

if [[ ${1:-} == --nuevo ]]; then
  while true; do
    read -rsp "Contraseña para entrar en Alforjas (12 caracteres o más): " password; echo
    if ((${#password} < 12)); then echo "Es demasiado corta."; continue; fi
    read -rsp "Repítela: " again; echo
    [[ $password == "$again" ]] && break
    echo "No coinciden."
  done
  # El mismo formato que alforjas.core.security.hash_password, con la biblioteca estándar de Python.
  hash=$(printf '%s' "$password" | python3 -c '
import hashlib, secrets, sys
salt = secrets.token_bytes(16)
dk = hashlib.pbkdf2_hmac("sha256", sys.stdin.read().encode(), salt, 600_000)
print(f"pbkdf2_sha256:600000:{salt.hex()}:{dk.hex()}")')
  unset password again
  {
    echo "POSTGRES_PASSWORD=$(openssl rand -hex 24)"
    echo "SECRET_KEY=$(openssl rand -hex 32)"
    echo "ADMIN_PASSWORD_HASH=$hash"
  } > "$tmp"
  unset hash
else
  origen=${1:-../.env}
  [[ -r $origen ]] || { echo "No encuentro $origen. ¿Instalación nueva? Usa: sudo $0 --nuevo" >&2; exit 1; }
  for clave in "${claves[@]}"; do
    # Solo las claves de la lista y solo si tienen valor: un MCP_TOKEN vacío significa «apagado».
    grep -E "^${clave}=." "$origen" | tail -1 >> "$tmp" || true
  done
  for obligatoria in POSTGRES_PASSWORD SECRET_KEY ADMIN_PASSWORD_HASH; do
    grep -q "^${obligatoria}=" "$tmp" || { echo "Falta $obligatoria en $origen." >&2; exit 1; }
  done
  # Lo que no es secreto vive en base/ajustes.env y produccion/: avisar si el .env decía otra cosa.
  for ajuste in CORS_ORIGINS COOKIE_DOMAIN MIN_KM MIN_DAYS DEFAULT_TZ MAX_UPLOAD_MB OTLP_TRACES_ENDPOINT; do
    if grep -qE "^${ajuste}=." "$origen"; then
      echo "Aviso: $origen define $ajuste. En Kubernetes se toma de base/ajustes.env o produccion/: comprueba que coincide."
    fi
  done
fi

kubectl -n alforjas create secret generic alforjas-secretos --from-env-file="$tmp" >/dev/null
echo "Secret alforjas-secretos creado con: $(cut -d= -f1 "$tmp" | paste -sd' ')."
echo "Siguiente paso: sudo ./migrar.sh"
