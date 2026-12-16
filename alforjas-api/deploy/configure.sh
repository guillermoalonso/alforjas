#!/usr/bin/env bash
# Crea .env preguntando lo justo. Las claves se generan aquí y no se muestran en pantalla.
set -euo pipefail
cd "$(dirname "$0")"
umask 077

if [[ -e .env ]]; then
  echo "Ya existe .env. Para rehacerlo, bórralo antes (rm .env)." >&2
  echo "Si la base de datos ya está creada, conserva su POSTGRES_PASSWORD." >&2
  exit 1
fi

image=ghcr.io/guillermoalonso/alforjas-api:${ALFORJAS_TAG:-main}
if docker info >/dev/null 2>&1; then docker=(docker); else docker=(sudo docker); fi

read -rp "Dominio de la API (p. ej. api.tudominio.com): " api
read -rp "Dominio del frontend (p. ej. rutas.tudominio.com): " web
api=${api#https://}; api=${api%/}
web=${web#https://}; web=${web%/}
[[ -n $api && -n $web ]] || { echo "Faltan los dominios." >&2; exit 1; }

"${docker[@]}" pull -q "$image" >/dev/null

while true; do
  read -rsp "Contraseña para entrar en Alforjas (12 caracteres o más): " password; echo
  if ((${#password} < 12)); then echo "Es demasiado corta."; continue; fi
  read -rsp "Repítela: " again; echo
  [[ $password == "$again" ]] && break
  echo "No coinciden."
done

# La contraseña entra por la entrada estándar: no queda en la lista de procesos ni en el historial.
hash=$(printf '%s' "$password" | "${docker[@]}" run --rm -i "$image" python -c \
  'import sys; from alforjas.core.security import hash_password; print(hash_password(sys.stdin.read()))')
unset password again

postgres_password=$(openssl rand -hex 24)
secret_key=$(openssl rand -hex 32)
cat > .env <<ENV
API_DOMAIN=$api
CORS_ORIGINS=https://$web
POSTGRES_PASSWORD=$postgres_password
SECRET_KEY=$secret_key
ADMIN_PASSWORD_HASH=$hash
COOKIE_SECURE=true
ALFORJAS_TAG=${ALFORJAS_TAG:-main}
ENV

echo ".env creado; solo tu usuario puede leerlo."
ip=$(getent ahostsv4 "$api" | awk 'NR==1{print $1}' || true)
if [[ -z $ip || " $(hostname -I) " != *" $ip "* ]]; then
  echo "Aviso: $api no apunta todavía a este servidor (${ip:-sin registro DNS}). Sin eso no habrá HTTPS."
fi
echo "Ahora: sudo docker compose pull && sudo docker compose up -d"
