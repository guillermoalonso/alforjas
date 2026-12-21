"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { Icon, Wordmark } from "./Icons";
import { api, DEMO } from "@/lib/api";

/** Comprueba la sesión antes de pintar nada. Si no hay sesión, `api()` manda a /login. */
export function Protected({ children }: { children: React.ReactNode }) {
  const [ok, setOk] = useState(false);
  useEffect(() => {
    api("/api/auth/me").then(() => setOk(true)).catch(() => (window.location.href = "/login"));
  }, []);
  return ok ? <>{children}</> : <div className="booting" aria-busy="true" />;
}

export function TopBar({ children }: { children?: React.ReactNode }) {
  const logout = async () => {
    await api("/api/auth/logout", { method: "POST" }).catch(() => {});
    window.location.href = "/login";
  };
  return (
    <header className="topbar">
      <Link href="/" className="topbar-home" aria-label="Todos los viajes">
        <Wordmark size={24} />
      </Link>
      {DEMO && <span className="demo-flag">Demo</span>}
      <div className="topbar-fill">{children}</div>
      <Link href="/planificar" className="btn-quiet topbar-search">
        <Icon name="flag" size={16} /> Planificar
      </Link>
      <Link href="/buscar" className="btn-quiet topbar-search">
        <Icon name="search" size={16} /> Buscar
      </Link>
      <button className="btn-quiet" onClick={logout}>
        Salir
      </button>
    </header>
  );
}
