"use client";

import { useState } from "react";
import { Wordmark } from "@/components/Icons";
import { api, DEMO, json } from "@/lib/api";

export default function LoginPage() {
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      await api("/api/auth/login", { method: "POST", body: json({ password }) });
      window.location.href = "/";
    } catch (err) {
      setError((err as Error).message);
      setBusy(false);
    }
  };

  return (
    <main className="login">
      <div className="login-copy">
        <Wordmark size={64} />
        <p className="login-lede">Tus viajes en bici, sus montañas y lo que pasó en cada una.</p>
        <form onSubmit={submit} className="login-form">
          <label>
            Contraseña
            <input
              type="password"
              autoComplete="current-password"
              autoFocus
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              aria-invalid={!!error}
              aria-describedby={error ? "login-error" : undefined}
            />
          </label>
          {error && (
            <p className="error" id="login-error">
              {error}
            </p>
          )}
          <button className="btn btn-big" disabled={busy || !password}>
            {busy ? "Entrando…" : "Entrar"}
          </button>
          {DEMO && <p className="muted small">Modo demo: cualquier contraseña vale.</p>}
        </form>
      </div>
      <svg className="login-range" viewBox="0 0 1440 420" preserveAspectRatio="none" aria-hidden>
        <path fill="#B9CAD9" d="M0 260 L120 190 L210 230 L330 120 L420 170 L520 90 L610 150 L700 110 L820 200 L930 130 L1040 180 L1150 80 L1260 150 L1340 120 L1440 170 L1440 420 L0 420Z" />
        <path fill="#4C6A92" d="M0 320 L90 280 L200 310 L310 220 L400 260 L470 230 L580 300 L690 210 L770 250 L880 190 L990 270 L1100 230 L1200 290 L1300 240 L1440 280 L1440 420 L0 420Z" />
        <path fill="#2F4858" d="M0 370 L140 330 L260 360 L380 300 L500 350 L640 320 L760 370 L900 310 L1020 350 L1150 320 L1290 360 L1440 330 L1440 420 L0 420Z" />
        <path d="M684 212 L690 210 L706 222" fill="none" stroke="#F2C14E" strokeWidth="4" strokeLinecap="round" />
      </svg>
    </main>
  );
}
