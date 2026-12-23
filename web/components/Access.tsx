"use client";

import { useEffect, useRef, useState, type FormEvent } from "react";
import { api, setToken, type Me, type Status } from "@/lib/api";
import { account, leave, useTalks } from "@/lib/talks";
import { useApi } from "@/lib/useApi";
import { Problem } from "./Bits";
import { Icon } from "./Icon";

const OPEN = "horus-access", CHANGED = "horus-access-changed";
export const openAccess = () => window.dispatchEvent(new Event(OPEN));

/** What this visitor may do right now. It asks again after an access change. */
export function useMe() {
  const me = useApi<Me>("me");
  useEffect(() => { window.addEventListener(CHANGED, me.reload); return () => window.removeEventListener(CHANGED, me.reload); }, [me.reload]);
  return me.data;
}

/** The confirmation link of the e-mail comes back here with its result in the address. Its tokens are erased and never used: a link
 *  somebody else prepared could otherwise sign a person in to an account that is not theirs. */
export function returning(hash: string): "confirmed" | "expired" | null {
  const p = new URLSearchParams(hash.replace(/^#/, ""));
  return p.get("error") || p.get("error_code") ? "expired" : p.get("access_token") ? "confirmed" : null;
}

function Account() {
  const [mode, setMode] = useState<"login" | "signup">("login");
  const [email, setEmail] = useState(""), [password, setPassword] = useState(""), [error, setError] = useState(""), [sent, setSent] = useState(false), [busy, setBusy] = useState(false);
  const go = async (e: FormEvent) => {
    e.preventDefault(); setBusy(true); setError("");
    try {
      const r = await api<{ confirm: boolean }>(`account/${mode}`, { email, password });
      setPassword("");
      if (r.confirm) setSent(true); else { await account(); window.dispatchEvent(new Event(CHANGED)); }
    } catch (err) { setError((err as Error).message); } finally { setBusy(false); }
  };
  if (sent) return <p>Te enviamos un enlace a {email}. Ábrelo para confirmar el correo y después entra aquí. <button className="underline" onClick={() => { setSent(false); setMode("login"); }}>Entrar</button></p>;
  return (
    <form onSubmit={go} className="space-y-3">
      <div><label htmlFor="email" className="mb-1 block text-ash">Correo</label><input id="email" type="email" required autoComplete="email" className="field" value={email} onChange={(e) => setEmail(e.target.value)} /></div>
      <div><label htmlFor="password" className="mb-1 block text-ash">Contraseña{mode === "signup" && ", 10 caracteres o más"}</label><input id="password" type="password" required minLength={10} autoComplete={mode === "login" ? "current-password" : "new-password"} className="field" value={password} onChange={(e) => setPassword(e.target.value)} /></div>
      {error && <Problem>{error}</Problem>}
      <div className="flex flex-wrap items-center gap-3">
        <button className="btn btn-main" disabled={busy}>{mode === "login" ? "Entrar" : "Crear cuenta"}</button>
        <button type="button" className="min-h-11 underline" onClick={() => { setError(""); setMode(mode === "login" ? "signup" : "login"); }}>{mode === "login" ? "Crear una cuenta" : "Ya tengo cuenta"}</button>
      </div>
    </form>
  );
}

export function AccessDialog() {
  const ref = useRef<HTMLDialogElement>(null), s = useTalks(), me = useMe();
  const status = useApi<Status>("status");
  const [code, setCode] = useState(""), [error, setError] = useState("");
  const [back, setBack] = useState<"confirmed" | "expired" | null>(null);
  useEffect(() => {
    const r = returning(location.hash);
    if (!r) return;
    history.replaceState(history.state, "", location.pathname + location.search);
    setBack(r); ref.current?.showModal();
  }, []);
  useEffect(() => { const show = () => { if (!ref.current?.open) ref.current?.showModal(); }; window.addEventListener(OPEN, show); return () => window.removeEventListener(OPEN, show); }, []);
  const use = async (e: FormEvent) => {
    e.preventDefault(); setError(""); setToken(code.trim());
    try {
      const m = await api<Me>("me");
      if (m.role === "visitor") { setToken(""); setError("Ese código no es válido o ya caducó."); } else setCode("");
    } catch (err) { setToken(""); setError((err as Error).message); }
    window.dispatchEvent(new Event(CHANGED));
  };
  const usable = status.data?.model.usable;
  return (
    <dialog ref={ref} className="panel p-6" aria-labelledby="access-title" onClick={(e) => e.target === ref.current && ref.current?.close()}>
      <div className="mb-4 flex items-start justify-between gap-4">
        <h2 id="access-title">Acceso</h2>
        <button className="btn btn-bare !min-w-11 !px-2" aria-label="Cerrar" onClick={() => ref.current?.close()}><Icon name="close" /></button>
      </div>
      <p className="mb-5 text-ash">
        {me?.can_chat ? "Puedes conversar con el modelo de lenguaje." : usable === false ? "Este servidor todavía no tiene un modelo de lenguaje configurado. Cálculos, gráficas, documentos e informes funcionan sin él." : "Para conversar con el modelo necesitas una cuenta o un código. Lo demás funciona sin entrar."}
      </p>
      <section className="space-y-3">
        <h3>Cuenta</h3>
        {back && !s.user && <p role="status" className={back === "confirmed" ? "text-gold" : "text-fail"}>{back === "confirmed" ? "Tu correo está confirmado. Entra con tu contraseña." : "El enlace no es válido o ya caducó. Entra con tu cuenta o crea una para recibir otro."}</p>}
        {!s.accounts ? <p className="text-ash">Las cuentas aún no están activas en este servidor. Tus conversaciones se guardan en este navegador.</p>
          : s.user ? <div className="flex flex-wrap items-center justify-between gap-3"><p>{s.user}</p><button className="btn" onClick={() => leave().then(() => window.dispatchEvent(new Event(CHANGED)), (e: Error) => setError(e.message))}>Salir</button></div>
          : <Account />}
      </section>
      <section className="mt-7 border-t border-seam pt-5">
        <h3>Código de invitado</h3>
        {me && me.role !== "visitor" ? (
          <div className="mt-3 flex flex-wrap items-center justify-between gap-3"><p>{me.role === "operator" ? "Entraste como operador." : `Código activo: ${me.name}.`}</p><button className="btn" onClick={() => { setToken(""); window.dispatchEvent(new Event(CHANGED)); }}>Quitar código</button></div>
        ) : (
          <form onSubmit={use} className="mt-3 flex items-end gap-2">
            <div className="min-w-0 flex-1"><label htmlFor="code" className="mb-1 block text-ash">Código</label><input id="code" type="password" autoComplete="off" className="field" value={code} onChange={(e) => setCode(e.target.value)} /></div>
            <button className="btn" disabled={!code.trim()}>Usar</button>
          </form>
        )}
        {error && <div className="mt-3"><Problem>{error}</Problem></div>}
      </section>
    </dialog>
  );
}
