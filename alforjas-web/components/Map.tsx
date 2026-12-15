"use client";

import dynamic from "next/dynamic";

// Leaflet necesita `window`: solo se carga en el navegador.
const Map = dynamic(() => import("./RouteMap"), {
  ssr: false,
  loading: () => <div className="map map-loading" />,
});

export default Map;
export type { MapLine, MapProps } from "./RouteMap";
