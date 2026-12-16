# Alforjas · frontend

Tus viajes en bici en un mapa, contados por su perfil de etapa.

Frontend en Next.js + React + Leaflet, en un repositorio independiente del backend (FastAPI).
Habla con la API descrita en [CONTRATO_API.md](CONTRATO_API.md).

## Pruébalo ya, sin backend

```bash
npm install
npm run demo          # http://localhost:3000, cualquier contraseña vale
```

El modo demo trae cuatro viajes de ejemplo y un backend falso en memoria: puedes importar tus
GPX de verdad, añadir paradas y fotos, editar el diario… Nada se guarda al recargar.

## Qué hay dentro

- **Portada: tu cordillera.** Cada viaje se dibuja como la silueta de su perfil, todos a la misma
  escala: el ancho es la distancia y la altura, la altitud. Al pasar por encima se resalta su
  ruta en el mapa y aparecen sus fotos.
- **Ficha del viaje.** Perfil de etapa interactivo con los días marcados: al recorrerlo con el ratón,
  el dedo o las flechas del teclado, un punto amarillo te sigue por el mapa. Las fotos aparecen
  sobre el perfil en el km donde las hiciste y las paradas como marcas de color debajo.
  Diario para escribir, paradas agrupadas por día y hoja de contactos con las fotos.
- **Importar.** Arrastra uno o varios GPX: ves al momento la silueta, los km, el desnivel, los días
  y si el viaje entra en el criterio, antes de subir nada.
- **Fotos.** Se colocan solas con el GPS o la hora; las que no, se sitúan con un toque en el mapa.
- **Buscar.** Encuentra viajes, momentos del diario y paradas escribiendo lo que recuerdas.

## Desarrollo con el backend

```bash
cp .env.example .env.local
# Mismo origen (lo más simple en local):
echo "BACKEND_URL=http://localhost:8000" > .env.local
npm run dev
```

## Despliegue

### Docker

```bash
docker build --build-arg NEXT_PUBLIC_API_URL=https://api.tudominio.com -t alforjas-web .
docker run -p 3000:3000 alforjas-web
```

Las variables `NEXT_PUBLIC_*` se fijan **al compilar**: si cambias de API, vuelve a construir.

### Vercel

Funciona: importa el repositorio, define `NEXT_PUBLIC_API_URL` y asigna un subdominio tuyo
(`rutas.tudominio.com`) para que la cookie de sesión de `api.tudominio.com` no sea de terceros.
Las fotos y los GPX viajan directamente del navegador a tu API, sin pasar por Vercel.

## Diseño

| | |
|---|---|
| Fondo | Niebla `#EDF1EF` |
| Texto | Tinta pizarra `#1D2B3A` |
| Acento | Amarillo de baliza `#F2C14E` (marcas de sendero PR) |
| Rutas | Paleta de 8 colores de cordillera, elegible por viaje |
| Tipos | Barlow Condensed para cifras y títulos (señalética de carretera), Barlow para la interfaz, Literata para el diario |

Un solo movimiento automático: al abrir un viaje, la ruta se dibuja y el perfil se llena.
Se respeta `prefers-reduced-motion`. Todo es usable con teclado, incluido el perfil.

## Estructura

```
app/
  login/            contraseña
  page.tsx          portada: cordillera + mapa
  importar/         subir GPX con vista previa
  viajes/[id]/      ficha: perfil, diario, paradas, fotos
components/         mapa, perfil, silueta, diario, paradas, fotos, visor
lib/
  api.ts            cliente de la API (y conmutador del modo demo)
  demo.ts           backend falso para el modo demo
  gpx.ts            lectura de GPX en el navegador
  types.ts          tipos compartidos con la API
```
