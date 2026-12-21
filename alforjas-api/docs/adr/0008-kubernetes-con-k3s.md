# 0008 · Producción en k3s, desplegada por SSH con permisos de namespace

- Estado: aceptada
- Fecha: 2026-12-19

## Contexto

La API corría con Docker Compose en una VPS de 1 CPU y 1 GB, y se actualizaba a mano (`git pull`,
`docker compose pull`, `up -d`). La VPS ha pasado a 2 vCPU y 4 GB, pero el disco sigue en 20 GB.
Queremos aprender orquestación de contenedores con lo que se usa en empresas (manifiestos, sondas,
Secrets, RBAC) y que cada merge en `main` llegue solo a producción, sin pagar nada más.

## Decisión

1. **k3s de un nodo**, con su Traefik como Ingress y **cert-manager** para Let's Encrypt. k3s cabe
   en la Pi y en la VPS; un clúster gestionado costaría dinero.
2. **Kustomize**: `base/` sin dominio y `produccion/` encima. Sin Helm para la app: son ocho recursos
   y se leen tal cual.
3. **Postgres dentro del clúster** (StatefulSet + volumen `local-path`) y **copia diaria** con un
   CronJob. Sin operador (CloudNativePG): más memoria y más piezas para una base de una persona.
4. **Una réplica de la API con `Recreate`** (ADR 0002: limitador en memoria; el volumen de fotos es
   `ReadWriteOnce`). Cada despliegue corta unos segundos.
5. **Migraciones en un `initContainer`**, no en un `Job`. Garantiza que el esquema está al día antes
   de que arranque cada versión sin orquestar nada fuera (un `Job` es inmutable y habría que borrarlo
   y esperarlo antes de cada despliegue). Con una réplica y `Recreate` nunca hay dos a la vez.
6. **Seguridad por capas**: namespace con Pod Security `restricted` (sin root, sin escalada, sin
   capacidades, disco raíz de solo lectura), `NetworkPolicy` que solo deja llegar a la API desde
   Traefik y a la BD desde la API y la copia, Secrets cifrados en reposo (`secrets-encryption`).
7. **Despliegue desde CI por SSH con *forced command***. GitHub Actions entra como `alforjas-deploy`
   con una clave cuyo `authorized_keys` solo permite ejecutar `alforjas-desplegar <sha>`. El script
   aplica los manifiestos de ese commit con la imagen `sha-…` que publicó el CI para él, usando una
   ServiceAccount que solo puede tocar el namespace (ni leer Secrets ni hacer `exec`). Si la versión
   nueva no queda lista, hace `rollout undo`.
8. **La IP real del cliente** se conserva con `externalTrafficPolicy: Local` en el servicio de Traefik:
   el limitador de intentos cuenta por IP.

## Alternativas descartadas

- **Exponer la API de Kubernetes (6443) a GitHub.** Los runners no tienen IP fija: habría que abrirla a
  Internet. SSH ya está abierto y la clave no sirve para nada más que desplegar.
- **GitOps con Flux o Argo CD** (el clúster tira del repositorio). Es lo más limpio a escala, pero son
  varios controladores (~200-300 MB de RAM e imágenes en un disco justo) y oculta el paso de despliegue,
  que aquí queremos ver. Es el siguiente paso natural si hubiera más de un servicio o de un clúster.
- **Seguir con Compose.** Funciona, pero no enseña orquestación, que es el requisito de la oferta.

## Consecuencias

- **Disco.** k3s, cert-manager y las imágenes suman ~2 GB, que se duplican con Docker durante la
  migración. `k3s-config.yaml` baja los umbrales de desalojo a 8 % y adelanta la limpieza de imágenes;
  `instalar.sh` exige 3 GB libres. Las fotos (3,6 GB en un disco de 19) no cabían dos veces, así que
  `migrar.sh` las mueve del volumen de Docker al de k3s en vez de copiarlas: es un cambio de nombre en
  el mismo disco. A cambio, volver a Compose ya no es solo arrancarlo: `volver.sh` las devuelve.
- **El primer certificado tarda un minuto** tras pasar los puertos de Caddy a Traefik. Mientras Caddy
  siga en marcha, k3s se instala sin balanceador para no competir por 80/443 en iptables.
- **Las migraciones deben ser compatibles hacia atrás** (añadir antes de quitar): si una versión falla y
  se vuelve atrás, la anterior arranca con el esquema nuevo.
- **Las copias siguen en la misma máquina.** Sacarlas fuera es manual (README de `deploy/k8s`).
- **Quien puede fusionar en `main` puede desplegar** cualquier manifiesto en el namespace, pero no salir
  de él ni saltarse Pod Security: el límite lo pone el clúster, no la buena fe del YAML.
- **Probado sin k3s real**: los manifiestos se aplicaron contra un `kube-apiserver` 1.37 con el
  controlador de Pod Security y RBAC, como la cuenta del CI, incluida la vuelta atrás. Lo que depende
  del nodo (sondas, volúmenes, red, certificado) se comprueba en la migración, que se detiene si los
  datos no cuadran.
