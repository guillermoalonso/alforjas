# 0006 · Servidor MCP de solo lectura dentro de la API

- Estado: aceptada
- Fecha: 2026-12-17

## Contexto

Queremos preguntar por los viajes desde un asistente. La VPS no puede con un LLM (ADR 0005), pero en MCP
el modelo lo pone el cliente: el servidor solo ofrece herramientas.

## Decisión

1. **En el proceso de la API**, en `/mcp` (HTTP). Otro proceso cargaría una segunda copia del modelo de
   embeddings (~300 MB). El SDK oficial (`mcp`) suma unos 27 MB, y solo se importa si está activado.
2. **Apagado por defecto.** Sin `MCP_TOKEN`, la ruta no existe.
3. **Token propio** en `Authorization: Bearer …`, no la cookie de sesión: un cliente MCP no es un
   navegador, y así se revoca uno sin tocar el otro. Es la excepción a `dependencies=[Owner]`.
4. **Solo lectura, garantizada por Postgres** (`SET TRANSACTION READ ONLY`), no solo por lo que declaran
   las herramientas: un diario con texto malicioso no puede acabar en un borrado.
5. **Sin sesiones ni canal de avisos:** cada `POST` se basta solo y `GET` responde 405. Con él abierto,
   cada cliente dejaría una conexión colgada que además retrasa los reinicios.
6. **Respuestas sin geometrías ni perfiles:** gastan contexto del modelo sin decirle nada.

## Consecuencias

- Lo que devuelven las herramientas (diario, lugares, pies de foto) **sale hacia el proveedor del modelo
  que use el cliente**. El servidor no llama a nadie, pero quien lo conecta debe saberlo.
- Quien tenga el token lee todos los viajes. Se revoca cambiando `MCP_TOKEN` y reiniciando la API.
- Solo sirve para clientes que permitan poner una cabecera, como Claude Code. Los que exijan OAuth
  necesitarían un servidor de autorización: demasiado para una persona.
- Los servicios que usan las herramientas servirán tal cual para el agente de la fase 5.
