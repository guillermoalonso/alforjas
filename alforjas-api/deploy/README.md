# Desplegar: API en un servidor, frontend en Vercel

> **Producción va ahora en Kubernetes (k3s)**, con despliegue automático desde el CI:
> [k8s/README.md](k8s/README.md). Esta guía con Docker Compose sigue valiendo para un servidor pequeño
> sin Kubernetes, y es el punto de partida de la migración.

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

Necesita Docker. Antepón `sudo` a `docker` si tu usuario no está en el grupo `docker` (el script ya lo hace).

```bash
git clone https://github.com/guillermoalonso/alforjas.git
cd alforjas/alforjas-api/deploy
./configure.sh            # pregunta dominios y contraseña y crea .env sin mostrar ninguna clave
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

Y tras la que trae los datos del GPX (tiempos, velocidad, altitud):

```bash
docker compose run --rm api alforjas recompute
```

`reindex` carga una segunda copia del modelo (~300 MB): en un servidor de 1 GB hace falta swap.

## Conectar un asistente (MCP, opcional)

En el servidor, crea el token sin mostrarlo y reinicia la API:

```bash
echo "MCP_TOKEN=$(openssl rand -hex 32)" >> .env
docker compose up -d
```

Para copiarlo a tu ordenador, míralo con `grep MCP_TOKEN .env`. **Da acceso a leer todos tus viajes: no
lo pegues en un chat.** Los comandos para Claude Code están en el [README](../README.md#asistentes-mcp);
la dirección es `https://api.tudominio.com/mcp`. Para revocarlo, cambia el valor y repite `up -d`.

## Métricas (opcional)

Grafana y compañía no caben en un servidor de 1 GB: se ejecutan en tu ordenador y consultan al servidor.
En el servidor, crea el token sin mostrarlo y reinicia la API:

```bash
echo "METRICS_TOKEN=$(openssl rand -hex 32)" >> .env
docker compose up -d
```

En tu ordenador, dentro de `alforjas-api/`, copia el ejemplo y pon en él tu dominio y el token (en el
servidor, `grep METRICS_TOKEN .env`). Git ignora ese fichero:

```bash
cp observability/scrape.d/produccion.yml.example observability/scrape.d/produccion.yml
chmod 644 observability/scrape.d/produccion.yml   # Prometheus lo lee con otro usuario
```

Arranca los paneles como dice el [README](../README.md#observabilidad) y elige «produccion» arriba.

## Copia de seguridad

Base de datos y fotos viven en volúmenes de Docker. **`docker compose down -v` los borra.**

```bash
docker compose exec -T db pg_dump -U alforjas alforjas | gzip > alforjas-$(date +%F).sql.gz
docker compose cp api:/data ./copia-data-$(date +%F)
```

Guarda las copias fuera del servidor.
