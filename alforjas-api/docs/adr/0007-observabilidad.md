# 0007 · Observabilidad: la API mide, los paneles van aparte

- Estado: aceptada
- Fecha: 2026-12-17

## Contexto

Queremos saber si la API va lenta, por qué y desde cuándo. Grafana, Prometheus, Loki y Jaeger juntos
necesitan más memoria que la que tiene la VPS entera (1 GB), y un servicio gestionado rompe el coste cero.

## Decisión

1. **La API solo emite.** Métricas en `/metrics` y trazas por OTLP, ambas apagadas por defecto. Los
   paneles (`observability/compose.yml`) son para el ordenador de cada uno, no para la VPS.
2. **`/metrics` con token propio** (`METRICS_TOKEN`). Prometheus no es un navegador: es, como `/mcp`,
   una excepción a `dependencies=[Owner]`. Sin token, la ruta no existe.
3. **Nada que escriba la persona** sale en métricas ni trazas: ni la dirección completa (`?q=…`), ni
   parámetros de SQL, ni mensajes de error. Solo plantillas de ruta, tiempos y tipos de error.
4. **Etiquetas con pocos valores.** `/api/trips/{trip_id}`, nunca `/api/trips/7`: cada valor distinto es
   una serie nueva en Prometheus. Lo que no se repite (`trace_id`) va en el log, no en una etiqueta.
5. **Instrumentación propia**, un middleware y tres eventos de SQLAlchemy, en vez de los paquetes
   `opentelemetry-instrumentation-*`, que siguen en beta. La telemetría que trae FastAPI está desactivada:
   se enciende sola al haber trazas y guardaba la dirección completa.
6. **Los logs no los envía la API.** Los escribe en su salida y Alloy los recoge.

## Consecuencias

- En la VPS, activar las trazas suma unos 7 MB. Pero necesitan un Jaeger al que llegar: en la práctica,
  del servidor se ven las métricas, y las trazas y los logs son de la API local.
- Prometheus consulta al servidor desde tu ordenador: con él apagado, quedan huecos y no hay alertas.
  Para saber si el servidor está caído haría falta vigilarlo desde otra máquina.
- Jaeger guarda en memoria: al reiniciarlo se pierden las trazas.
- Alloy necesita el socket de Docker, que equivale a ser administrador: otra razón para no llevarlo a la VPS.
