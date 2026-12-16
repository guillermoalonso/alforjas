# 0003 · IA solo con modelos locales (Ollama)

- Estado: sustituida por [0005](0005-busqueda-sin-llm.md)
- Fecha: 2026-12-14

## Contexto

El proyecto no puede tener costes. Los datos (rutas, fotos con GPS, diario) son personales.

## Decisión

Generación y embeddings con Ollama en tu propia máquina. Ningún proveedor de pago.
El código hablará con el modelo a través de una interfaz (`Protocol`) para que cambiar de modelo,
o de motor local (llama.cpp, vLLM), no afecte a los servicios.

## Consecuencias

- Coste cero y los datos no salen de tu red.
- Calidad y velocidad limitadas por el hardware: los prompts deben ser cortos y concretos, y las
  herramientas del agente, pocas y bien descritas. Es buen entrenamiento de *prompt engineering*.
- Hacen falta evals propias para elegir modelo, porque no hay un proveedor que garantice calidad.
