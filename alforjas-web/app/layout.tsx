import type { Metadata, Viewport } from "next";
import "@fontsource/barlow/400.css";
import "@fontsource/barlow/500.css";
import "@fontsource/barlow/600.css";
import "@fontsource/barlow-condensed/300.css";
import "@fontsource/barlow-condensed/500.css";
import "@fontsource/barlow-condensed/600.css";
import "@fontsource/barlow-condensed/700.css";
import "@fontsource/literata/400.css";
import "@fontsource/literata/400-italic.css";
import "./globals.css";

export const metadata: Metadata = {
  title: "Alforjas",
  description: "Tus viajes en bici, en un mapa.",
  robots: { index: false, follow: false },
};

export const viewport: Viewport = { themeColor: "#EDF1EF", width: "device-width", initialScale: 1 };

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="es">
      <body>{children}</body>
    </html>
  );
}
