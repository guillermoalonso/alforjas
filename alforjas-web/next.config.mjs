/** @type {import('next').NextConfig} */

// Dos formas de hablar con el backend (ver README):
//  - NEXT_PUBLIC_API_URL=https://api.tudominio.com  → el navegador llama directamente a la API.
//  - BACKEND_URL=http://localhost:8000              → Next reenvía /api/* (mismo origen, útil en local).
const backend = process.env.BACKEND_URL;

const nextConfig = {
  output: "standalone",
  poweredByHeader: false,
  async rewrites() {
    return backend ? [{ source: "/api/:path*", destination: `${backend}/api/:path*` }] : [];
  },
  async headers() {
    return [
      {
        source: "/:path*",
        headers: [
          { key: "X-Robots-Tag", value: "noindex, nofollow" },
          { key: "Referrer-Policy", value: "no-referrer" },
          { key: "X-Content-Type-Options", value: "nosniff" },
          { key: "X-Frame-Options", value: "DENY" },
        ],
      },
    ];
  },
};

export default nextConfig;
