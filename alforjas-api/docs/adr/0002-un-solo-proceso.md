# 0002 · Un solo proceso de API y limitador de intentos en memoria

- Estado: aceptada
- Fecha: 2026-12-14

## Contexto

Una sola persona usa la app. El límite de intentos de login necesita recordar fallos por IP.

## Decisión

Un único proceso de Uvicorn (una réplica en Kubernetes) con el limitador en memoria.

## Consecuencias

- Sin Redis ni otra pieza que mantener.
- Si se reinicia el proceso, el contador de intentos vuelve a cero. Aceptable: el retardo de 1 s por
  fallo y el hash costoso siguen frenando la fuerza bruta.
- **Si algún día hay varias réplicas**, el limitador debe pasar a un almacén compartido (Redis o una
  tabla de Postgres). Este ADR quedaría sustituido.
