# 0005 · Búsqueda híbrida con un modelo de embeddings dentro de la API, sin LLM

- Estado: aceptada (sustituye a 0003)
- Fecha: 2026-12-16

## Contexto

La fase 3 (LLM local con Ollama) se salta. La API va a correr en una VPS con 1 CPU y menos de 1 GB de
RAM, que además se usa para desarrollar: ahí no cabe un LLM. La búsqueda de la fase 4 sí cabe, porque
solo necesita un modelo de embeddings (convierte texto en vectores; no genera nada).

## Decisión

1. **Modelo** `paraphrase-multilingual-MiniLM-L12-v2` cuantizado a 8 bits (Apache-2.0, 384 dimensiones,
   multilingüe), ejecutado en el propio proceso con `onnxruntime` y `sentencepiece`. Sin Ollama ni PyTorch.
2. **Va dentro de la imagen Docker**, fijado por revisión y SHA-256 (`scripts/download_model.py`).
3. **Híbrida:** vectores (pgvector, índice HNSW) y texto completo en español (GIN), fusionados por
   posiciones (RRF) en una consulta. Se descartan los vectores con similitud menor de 0,25.
4. **Índice síncrono:** se actualiza en la misma transacción que el dato. Si el modelo falla, se guarda
   igual y ese texto se encuentra solo por palabras.

Medido en la VPS antes de decidir:

| Candidato | Memoria | Resultado |
|---|---|---|
| El mismo modelo con `fastembed` | no carga (proceso eliminado) | descartado |
| `multilingual-e5-small` en 16 bits | no carga | descartado |
| `multilingual-e5-small` en 8 bits | ~300 MB de pico | correcto entre los 3 primeros en 9 de 14 |
| **MiniLM en 8 bits** | ~300 MB de pico | correcto entre los 3 primeros en 11 de 14 |

Con el umbral de 0,25 ya puesto (`make eval`): a la primera 8 de 14, entre los 3 primeros 10 de 14, y
ningún resultado en las 4 consultas sin respuesta.

## Consecuencias

- La API pasa de unos 95 MB a unos 280 MB (pico de 340) cuando carga el modelo, y la imagen crece
  unos 200 MB.
- **La calidad es modesta.** Las palabras exactas compensan parte; con más RAM se puede probar un modelo
  mayor: cambia `embeddings.py`, la dimensión en una migración y `alforjas reindex`.
- `alforjas reindex` carga una segunda copia del modelo: sin swap puede dejar la máquina sin memoria.
- No hay generación de texto. Un agente (fase 5) necesitaría un LLM; el servidor MCP (fase 6) no,
  porque el modelo lo pone el cliente.
