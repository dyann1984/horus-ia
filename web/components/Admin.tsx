"use client";

import { locale } from "@/i18n/core";
import { useCallback, useEffect, useState, type FormEvent } from "react";
import { api, ApiError, getToken, setToken, type Provider, type Run, type Status } from "@/lib/api";
import { duration, num, when } from "@/lib/format";
import { useApi } from "@/lib/useApi";
import { Facts, Problem, Waiting } from "./Bits";
import { Providers, Runs } from "./Center";

type Overview = {
  limits: Record<string, number>; providers: Provider[]; runs: Run[];
  requests: { at: number; method: string; route: string; status: number; ms: number }[];
  model_calls: { provider: string; model: string; status: string; latency_ms: number | null; tokens_in: number; tokens_out: number }[];
  errors: { id: string; kind: string; title: string; error: string | null; created: number }[];
  infrastructure: { serverless: boolean; durable_history: boolean; allowed_origins: string[] };
};

function Access() {
  const [name, setName] = useState(""), [days, setDays] = useState(7);
  const [out, setOut] = useState<Record<string, unknown> | null>(null), [error, setError] = useState(""), [copied, setCopied] = useState(false);
  const make = async (e: FormEvent) => {
    e.preventDefault(); setError(""); setCopied(false);
    try { setOut(await api("admin/access", { name, days })); } catch (err) { setError((err as Error).message); }
  };
  const code = String(out?.token ?? out?.code ?? "");
  return (
    <section>
      <h2>Códigos de invitado</h2>
      <p className="mb-4 mt-2 max-w-[60ch] text-ash">Un código permite conversar con el modelo hasta que caduca. No se guardan cuentas ni contraseñas. Para anular todos los códigos, cambia el token de operador.</p>
      <form onSubmit={make} className="flex flex-wrap items-end gap-2">
        <div className="min-w-0 flex-1 basis-52"><label htmlFor="guest" className="mb-1 block text-ash">Nombre del invitado</label><input id="guest" className="field" maxLength={40} required value={name} onChange={(e) => setName(e.target.value)} /></div>
        <div className="w-28"><label htmlFor="days" className="mb-1 block text-ash">Días</label><input id="days" type="number" min={1} max={90} required className="field" value={days} onChange={(e) => setDays(+e.target.value)} /></div>
        <button className="btn btn-main">Crear código</button>
      </form>
      {error && <div className="mt-3"><Problem>{error}</Problem></div>}
      {code && (
        <div className="mt-4 border border-seam bg-slab p-4" role="status">
          <p className="mb-2">Cópialo ahora. No se volverá a mostrar.</p>
          <p className="font-mono text-[0.9rem] [overflow-wrap:anywhere]">{code}</p>
          <button className="btn btn-small mt-3" onClick={() => navigator.clipboard.writeText(code).then(() => setCopied(true))}>{copied ? "Copiado" : "Copiar código"}</button>
        </div>
      )}
    </section>
  );
}

export function Admin() {
  const status = useApi<Status>("status");
  const [token, type] = useState(""), [data, setData] = useState<Overview | null>(null), [error, setError] = useState(""), [busy, setBusy] = useState(true);
  const load = useCallback(async () => {
    setBusy(true);
    try { setData(await api<Overview>("admin/overview")); setError(""); }
    catch (e) { setData(null); if (e instanceof ApiError && e.status === 401) setToken(""); setError((e as Error).message); }
    finally { setBusy(false); }
  }, []);
  useEffect(() => { if (getToken()) void load(); else setBusy(false); }, [load]);
  if (busy && !data) return <Waiting>Abriendo el panel…</Waiting>;
  if (!data)
    return (
      <form className="mt-6 max-w-lg space-y-4" onSubmit={(e) => { e.preventDefault(); setToken(token.trim()); void load(); }}>
        <p className="text-ash">Esta sección muestra cuotas, errores e infraestructura. Escribe el token de operador que configuraste en el servidor.</p>
        {status.data && !status.data.access.operator_configured && <p>Este servidor todavía no tiene token de operador. Define la variable HORUS_ADMIN_TOKEN, de 24 caracteres o más, y vuelve a desplegar.</p>}
        <div><label htmlFor="token" className="mb-1 block">Token de operador</label><input id="token" type="password" autoComplete="off" className="field" value={token} onChange={(e) => type(e.target.value)} /></div>
        {error && <Problem>{error}</Problem>}
        <button className="btn btn-main" disabled={!token.trim()}>Entrar</button>
      </form>
    );
  const l = data.limits, i = data.infrastructure;
  return (
    <div className="mt-6 space-y-14">
      <div className="flex flex-wrap gap-2"><button className="btn" onClick={load}>Actualizar</button><button className="btn" onClick={() => { setToken(""); setData(null); type(""); }}>Salir</button></div>
      <section><h2 className="mb-3">Proveedores</h2><Providers list={data.providers} />
        <p className="mt-3 text-ash">Las claves se configuran como variables del servidor. Aquí nunca se muestran ni se escriben.</p></section>
      <div className="grid gap-x-14 gap-y-12 lg:grid-cols-2">
        <section><h2 className="mb-3">Presupuesto y cuotas</h2>
          <Facts rows={[["Presupuesto máximo", "0 USD"], ["Conversaciones hoy", `${num(l.chat_used_today)} de ${num(l.chat_per_day)}`], ["Tokens al día", num(l.tokens_per_day)],
            ["Cálculos por minuto y visitante", num(l.compute_per_min)], ["Mensajes por minuto y visitante", num(l.chat_per_min)], ["Tiempo máximo por respuesta", `${l.chat_seconds} s`]]} /></section>
        <section><h2 className="mb-3">Infraestructura</h2>
          <Facts rows={[["Servidor", i.serverless ? "Función sin servidor" : "Proceso permanente"], ["Historial", i.durable_history ? "Permanente" : "Temporal"], ["Orígenes permitidos", i.allowed_origins.join(", ")],
            ["Versión", status.data ? `${status.data.version} (${status.data.commit})` : "—"]]} /></section>
      </div>
      <Access />
      <section><h2 className="mb-3">Errores recientes</h2>
        {data.errors.length ? <ul className="divide-y divide-seam border-y border-seam">{data.errors.map((e) => <li key={e.id} className="py-3 [overflow-wrap:anywhere]"><p>{e.title}</p><p className="text-ash">{e.error ?? "Sin detalle"}, {when(e.created)}</p></li>)}</ul> : <p className="text-ash">Sin errores registrados en esta instancia.</p>}</section>
      <section><h2 className="mb-3">Registro de peticiones</h2>
        <p className="mb-3 text-ash">Las últimas 60 de esta instancia. No guarda direcciones ni contenidos.</p>
        <div className="max-h-96 overflow-auto" tabIndex={0} role="group" aria-label="Registro de peticiones"><table className="data min-w-[34rem]"><thead><tr><th scope="col">Hora</th><th scope="col">Ruta</th><th scope="col" className="num">Código</th><th scope="col" className="num">Tiempo</th></tr></thead>
          <tbody>{data.requests.map((q, k) => <tr key={k}><td className="whitespace-nowrap">{new Date(q.at * 1000).toLocaleTimeString(locale())}</td><td className="font-mono text-[0.88rem]">{q.method} {q.route}</td><td className={`num ${q.status >= 400 ? "text-fail" : ""}`}>{q.status}</td><td className="num">{duration(q.ms)}</td></tr>)}</tbody></table></div></section>
      <section><h2 className="mb-3">Llamadas al modelo</h2>
        {data.model_calls.length ? <div className="overflow-x-auto" tabIndex={0} role="group" aria-label="Llamadas al modelo"><table className="data min-w-[34rem]"><thead><tr><th scope="col">Proveedor</th><th scope="col">Modelo</th><th scope="col">Estado</th><th scope="col" className="num">Tiempo</th><th scope="col" className="num">Tokens</th></tr></thead>
          <tbody>{data.model_calls.map((q, k) => <tr key={k}><td>{q.provider}</td><td>{q.model}</td><td>{q.status}</td><td className="num">{duration(q.latency_ms)}</td><td className="num">{num((q.tokens_in ?? 0) + (q.tokens_out ?? 0))}</td></tr>)}</tbody></table></div> : <p className="text-ash">Ninguna en esta instancia.</p>}</section>
      <section><h2 className="mb-3">Todas las ejecuciones</h2><Runs runs={data.runs} /></section>
    </div>
  );
}
