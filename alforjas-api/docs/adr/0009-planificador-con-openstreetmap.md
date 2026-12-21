# 0009 · Planificador de etapas con datos de OpenStreetMap

- Estado: aceptada
- Fecha: 2026-12-21

## Contexto

Queremos preparar viajes, no solo guardarlos: subir el track de una ruta, partirla en etapas, saber
dónde hay agua, campings o talleres cerca y llevárnosla al GPS. Hace falta una fuente de puntos de
interés y no puede costar dinero (CLAUDE.md).

## Decisión

1. **Una tabla `plan` aparte de `trip`.** Un viaje es lo que ya pasó (horas, fotos, diario); un plan es
   una ruta por hacer. Compartirían poco y mezclarlos complicaría las dos cosas.
2. **Las etapas son cortes, no trozos.** Se guardan los km donde empieza cada etapa. Mover un corte,
   invertir la ruta o repartirla de nuevo es cambiar una lista de números; distancias, desnivel y
   fechas se calculan al leer.
3. **La ruta se guarda simplificada**, 5 m en planta y 2 m en el perfil, como la geometría de los viajes.
   El desnivel total se mide antes, con todos los puntos.
4. **Waypoints de OpenStreetMap por Overpass**, gratis y sin clave. La API hace la consulta (una sola,
   con `around` sobre la polilínea simplificada) y guarda el resultado en el plan: no hay caché aparte
   ni se repite la consulta al abrir el plan. Los waypoints a mano conviven con los de OSM.
5. **Varios servidores de Overpass** (`OVERPASS_URLS`), probados en orden. Los públicos se saturan o se
   averían a menudo; solo una consulta demasiado grande corta la búsqueda, porque fallaría en todos.
6. **Alojamiento por enlaces**, no por API: Booking y Airbnb se abren con el final de la etapa, la noche
   y los viajeros. No hay contrato, clave ni coste.

## Consecuencias

- Es la primera vez que la API llama a un servicio de fuera. Si Overpass no responde, el planificador
  sigue funcionando sin waypoints y el mensaje lo explica (503). La consulta lleva un `User-Agent`
  propio y nada de quien usa la app.
- Una búsqueda en una ruta larga tarda de 30 s a un par de minutos según la carga de Overpass. La
  petición espera (100 s por servidor como mucho); la web avisa de que puede tardar.
- Los datos de OSM se publican con licencia ODbL: el mapa ya lo atribuye, y el GPX los lleva tal cual.
- Las zonas de baño gratuitas salen de `leisure=bathing_place|swimming_area` y `natural=beach` sin
  `fee=yes`. Valen para cualquier país, aunque en España están mejor etiquetadas.
