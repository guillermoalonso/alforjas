# Producción en Kubernetes (k3s)

La API, Postgres y las copias en un k3s de un solo nodo; Traefik y cert-manager para HTTPS; cada
merge en `main` se despliega solo. El frontend sigue en Vercel. El porqué de cada pieza está en el
[ADR 0008](../../docs/adr/0008-kubernetes-con-k3s.md).

```
Internet ─ 80/443 ─ Traefik ─ Service alforjas-api ─ Deployment (1 réplica) ─ PVC alforjas-fotos
             (k3s)     │                                   │ initContainer: alembic upgrade head
                       │                                   └─ Service alforjas-db ─ StatefulSet ─ PVC
             cert-manager (Let's Encrypt)       CronJob alforjas-copia-bd (03:17) ─ PVC alforjas-copias

GitHub Actions ─ SSH (solo puede ejecutar alforjas-desplegar) ─ kubectl con permisos del namespace
```

| Fichero | Qué es | Quién lo aplica |
|---|---|---|
| `base/` | API, BD, Ingress, copias y reglas de red, sin dominio | `desplegar.sh` |
| `produccion/` | `base/` con `rutas-api.loraqua.com` y el CORS de `rutas.loraqua.com` | `desplegar.sh` |
| `cluster/` | namespace con Pod Security, Traefik, Let's Encrypt y la cuenta del CI | `instalar.sh` (root) |
| `k3s-config.yaml` | configuración de k3s (disco, secretos cifrados) | `instalar.sh` (root) |
| `instalar.sh` | instala k3s y cert-manager, crea el usuario de despliegue | tú, una vez |
| `secretos.sh` | crea el Secret con las claves, sin mostrarlas | tú, una vez |
| `migrar.sh` | pasa BD, fotos y puertos de Compose a k3s | tú, una vez |
| `volver.sh` | deshace `migrar.sh` y vuelve a Compose | tú, si algo va mal |
| `desplegar.sh` | despliega un commit y vuelve atrás si falla | el CI (o tú) |

Todos los comandos de abajo se ejecutan en el servidor, dentro de `alforjas-api/deploy/k8s` de tu
clon del repositorio. `kubectl` es `sudo k3s kubectl`.

## Antes de empezar

1. **Esta rama fusionada en `main` y el CI en verde.** `desplegar.sh` toma los manifiestos de GitHub.
2. **Cortafuegos.** Desde Internet solo deben llegar 80, 443 y tu puerto de SSH. k3s abre también
   6443 (API de Kubernetes) y 10250 (kubelet): piden credenciales, pero no hay motivo para exponerlos.
   Si usas el cortafuegos de Hetzner, basta con no abrirlos.
3. **Disco.** `instalar.sh` exige 3 GB libres (2 si k3s ya está instalado) y `migrar.sh`, 2. Las fotos
   no cuentan: se mueven del volumen de Docker al de k3s, que están en el mismo disco, sin copiarlas.
   Si falta sitio, quita las imágenes de Docker que no use ningún contenedor:
   ```bash
   sudo docker system df
   sudo docker image prune -a
   sudo docker builder prune -a
   df -h /
   ```

## Migración desde Compose (una vez, ~15 minutos)

```bash
git pull
sudo ./instalar.sh        # k3s + cert-manager + usuario alforjas-deploy. La API sigue en Compose.
sudo ./secretos.sh        # copia las claves de ../.env al Secret, sin mostrarlas
sudo ./migrar.sh          # pide confirmación; corte de unos minutos
```

`migrar.sh` despliega en k3s, para la API de Compose, copia la base de datos y comprueba que hay los
mismos viajes y fotos, mueve las fotos al volumen de k3s y cuenta los ficheros, pasa los puertos de
Caddy a Traefik y espera al certificado. Si algo no cuadra, se detiene sin tocar los puertos y te dice
que ejecutes `volver.sh`.

Después, entra en <https://rutas.loraqua.com> y comprueba que ves tus viajes y fotos.

### Volver a Compose

Mientras no hayas quitado Docker, y sabiendo que lo que hayas cambiado en k3s se pierde (la base de
datos de Compose es la de antes del corte):

```bash
sudo ./volver.sh    # devuelve las fotos a Docker, para k3s y arranca Compose
```

Para intentarlo de nuevo: `sudo systemctl start k3s && sudo ./migrar.sh`.

### Quitar Docker (pasados unos días)

Las fotos ya solo están en k3s, así que **antes asegúrate de tener copia** de ellas. Después de esto,
`volver.sh` deja de servir. k3s no usa Docker: trae su propio containerd.

```bash
cd .. && sudo docker compose down -v      # contenedores y volúmenes (BD vieja; las fotos ya no están ahí)
sudo apt purge docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
sudo rm -rf /var/lib/docker /var/lib/containerd
```

## Despliegue desde CI (una vez)

`instalar.sh` crea el usuario `alforjas-deploy` y una clave SSH que solo puede ejecutar
`alforjas-desplegar <sha>`, y al final te dice qué poner en GitHub. En el repositorio,
*Settings → Environments → New environment* → `produccion`, y luego:

| Dónde | Nombre | Valor |
|---|---|---|
| Entorno `produccion` → *Secrets* | `DEPLOY_SSH_KEY` | `sudo cat /root/alforjas-clave-ci` (cópialo directo, **nunca a un chat**) |
| Repositorio → *Variables* | `DEPLOY_HOST` | `rutas-api.loraqua.com` |
| Repositorio → *Variables* | `DEPLOY_PORT` | tu puerto de SSH (lo indica `instalar.sh`) |
| Repositorio → *Variables* | `DEPLOY_KNOWN_HOSTS` | la línea que imprime `instalar.sh` |
| Repositorio → *Variables* | `API_URL` | `https://rutas-api.loraqua.com` |

Después borra la clave del servidor: `sudo shred -u /root/alforjas-clave-ci`. Si tu `sshd` limita
usuarios con `AllowUsers`, añade `alforjas-deploy`.

Desde entonces, cada push a `main` que toca la API: tests → imagen → **Desplegar en producción**.
Sin `DEPLOY_HOST`, ese job se salta y nada falla. En el entorno puedes exigir tu aprobación antes de
cada despliegue (*Required reviewers*).

## Día a día

```bash
kubectl -n alforjas get pods                         # ¿todo Running y 1/1?
kubectl -n alforjas logs deploy/alforjas-api -f      # logs de la API
kubectl -n alforjas rollout history deploy/alforjas-api
kubectl -n alforjas get certificate                  # READY True; se renueva solo
kubectl top pods -n alforjas                         # memoria y CPU
```

**Desplegar a mano** (un commit concreto, o el último de `main` con imagen si no das ninguno):

```bash
sudo -u alforjas-deploy alforjas-desplegar [sha-completo]
```

**Volver a la versión anterior:** `kubectl -n alforjas rollout undo deploy/alforjas-api`. Las
migraciones ya aplicadas no se deshacen: por eso deben ser compatibles con el código anterior.

**Cambiar un ajuste** (`MIN_KM`, CORS…): edítalo en `base/ajustes.env` o `produccion/`, PR y merge.
El ConfigMap cambia de nombre y la API se reinicia sola con el despliegue.

**Cambiar o añadir una clave** (p. ej. activar MCP), sin que se vea:

```bash
kubectl -n alforjas patch secret alforjas-secretos --type merge \
  -p "{\"stringData\":{\"MCP_TOKEN\":\"$(openssl rand -hex 32)\"}}"
kubectl -n alforjas rollout restart deploy/alforjas-api
# Para copiarlo a tu ordenador (no a un chat):
kubectl -n alforjas get secret alforjas-secretos -o jsonpath='{.data.MCP_TOKEN}' | base64 -d
```

**Tareas de la API** (`reindex`, `recompute`) en el pod en marcha:

```bash
kubectl -n alforjas exec deploy/alforjas-api -- alforjas recompute
```

## Copias de seguridad

Cada noche a las 03:17 (hora de Madrid) se guarda un `pg_dump` y se borran los de más de 14 días.
Para lanzar una ahora: `kubectl -n alforjas create job --from=cronjob/alforjas-copia-bd copia-manual`.

Los volúmenes son carpetas del servidor, en `/var/lib/rancher/k3s/storage/`. **Siguen en la misma
máquina**: llévate copias fuera de vez en cuando. Desde tu ordenador:

```bash
ssh -p PUERTO tu-usuario@servidor 'sudo tar -C /var/lib/rancher/k3s/storage -cz \
  $(sudo ls /var/lib/rancher/k3s/storage | grep -E "alforjas-(copias|fotos)$")' > alforjas-$(date +%F).tar.gz
```

Restaurar una copia (borra la BD actual):

```bash
kubectl -n alforjas scale deploy/alforjas-api --replicas=0
kubectl -n alforjas exec -i alforjas-db-0 -- psql -U alforjas -d postgres \
  -c 'DROP DATABASE alforjas WITH (FORCE)' -c 'CREATE DATABASE alforjas OWNER alforjas'
sudo cat /var/lib/rancher/k3s/storage/*_alforjas_alforjas-copias/alforjas-FECHA.dump \
  | kubectl -n alforjas exec -i alforjas-db-0 -- pg_restore -U alforjas -d alforjas --no-owner
kubectl -n alforjas scale deploy/alforjas-api --replicas=1
```

## Actualizar k3s o cert-manager

Cambia la versión al principio de `instalar.sh`, PR, merge, `git pull` y `sudo ./instalar.sh`. Sube
k3s de una versión menor en una menor (1.37 → 1.38), leyendo antes sus notas.

## Si algo va mal

| Síntoma | Mira |
|---|---|
| Pod `Pending` | `kubectl -n alforjas describe pod …`: casi siempre disco (`DiskPressure`) |
| Pod `CrashLoopBackOff` | `kubectl -n alforjas logs … --previous` (y `-c migraciones` si falla al migrar) |
| `ImagePullBackOff` | Esa etiqueta `sha-…` no existe: ¿terminó el CI de ese commit? |
| Certificado sin `READY` | `kubectl -n alforjas describe certificate,challenge`: DNS y puerto 80 |
| El login bloquea a todo el mundo a la vez | La API no ve la IP real: `kubectl -n kube-system get svc traefik -o yaml`, debe decir `externalTrafficPolicy: Local` |
| El CI no conecta por SSH | `DEPLOY_KNOWN_HOSTS` y `DEPLOY_PORT`; en el servidor, `sudo journalctl -u ssh -n 50` |
