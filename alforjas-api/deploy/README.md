# Desplegar: API en un servidor, frontend en Vercel

```
navegador ── https://rutas.tudominio.com      (Vercel: alforjas-web)
    └─────── https://api.tudominio.com        (tu servidor: Caddy → API → Postgres)
```

**Los dos nombres tienen que compartir dominio principal.** La cookie de sesión es `SameSite=Strict`:
desde una dirección `*.vercel.app` el navegador no la envía y no se puede entrar (las vistas previas
de Vercel tienen esa limitación).

## 1. DNS

| Nombre | Tipo | Valor |
|---|---|---|
| `api` | A | IP del servidor |
| `rutas` | CNAME | el que indique Vercel al añadir el dominio |

Si el DNS está en Cloudflare, deja los dos en **DNS only** (nube gris). Caddy necesita que las
peticiones le lleguen directas para pedir el certificado. Abre los puertos **80 y 443** en el
cortafuegos.

## 2. Servidor (una vez)

Necesita Docker. Antepón `sudo` si tu usuario no está en el grupo `docker`.

```bash
git clone https://github.com/guillermoalonso/alforjas.git
cd alforjas/alforjas-api/deploy
cp .env.example .env
docker run --rm ghcr.io/guillermoalonso/alforjas-api:main alforjas secret-key        # → SECRET_KEY
docker run --rm -it ghcr.io/guillermoalonso/alforjas-api:main alforjas hash-password # → ADMIN_PASSWORD_HASH
openssl rand -hex 24                                                                  # → POSTGRES_PASSWORD
nano .env
docker compose pull      # si no, se reutilizaría una imagen `main` antigua ya descargada
docker compose up -d
docker compose ps                                  # db, api y caddy en marcha; migrate, terminado
curl https://api.tudominio.com/api/health
```

## 3. Vercel (una vez)

1. *Add New → Project* e importa el repositorio.
2. **Root Directory:** `alforjas-web`.
3. Variable de entorno `NEXT_PUBLIC_API_URL=https://api.tudominio.com`.
4. Despliega y, en *Settings → Domains*, añade `rutas.tudominio.com`.

Desde entonces Vercel publica solo cada cambio de `main`. Si cambias la variable, vuelve a desplegar.

## Actualizar la API

Cuando el CI de `main` termine en verde:

```bash
git pull
docker compose pull
docker compose up -d      # aplica las migraciones antes de arrancar la API
```

Para volver atrás, pon en `ALFORJAS_TAG` la etiqueta `sha-…` anterior y repite los dos últimos
comandos (las migraciones ya aplicadas no se deshacen solas).

Tras la primera actualización que trae la búsqueda, si ya tenías viajes:

```bash
docker compose run --rm api alforjas reindex
```

Carga una segunda copia del modelo (~300 MB): en un servidor de 1 GB hace falta swap.

## Copia de seguridad

Base de datos y fotos viven en volúmenes de Docker. **`docker compose down -v` los borra.**

```bash
docker compose exec -T db pg_dump -U alforjas alforjas | gzip > alforjas-$(date +%F).sql.gz
docker compose cp api:/data ./copia-data-$(date +%F)
```

Guarda las copias fuera del servidor.
