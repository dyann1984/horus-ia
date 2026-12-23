"use client";

import { language } from "@/i18n/core";
import Link from "next/link";
import { useCallback, useEffect, useState, type ReactNode } from "react";
import { api, type Agent, type Metrics, type Provider, type Run, type Status } from "@/lib/api";
import { duration, num, when } from "@/lib/format";
import { useTalks } from "@/lib/talks";
import { useApi } from "@/lib/useApi";
import { Facts, Problem, Waiting } from "./Bits";
import { useWidth } from "./Diagram";

const KIND: Record<string, string> = { project: "Proyecto", calc: "Cálculo", chat: "Conversación", solve: "Problema", benchmark: "Benchmark", documents: "Documentos" };
const RUN: Record<string, string> = { running: "En curso", done: "Terminada", failed: "Falló", cancelled: "Cancelada" };
const VERDICT: Record<string, string> = { UNKNOWN: "Sin fuente de datos", PASS: "Correcto", FAIL: "Rechazado", NO_MODEL: "Sin modelo", TRACED: "Rastreado", PARTIAL: "Rastreo parcial", UNVERIFIED: "Sin comprobar", FOUND: "Encontrado", "NOT FOUND": "No encontrado", NUMERIC: "Numérico", SOURCED: "Con fuentes" };
const EVERY = 10_000;

export function Providers({ list }: { list: Provider[] }) {
  return (
    <div className="overflow-x-auto" tabIndex={0} role="group" aria-label="Proveedores">
      <table className="data min-w-[34rem]">
        <thead><tr><th scope="col">Proveedor</th><th scope="col">Modelo</th><th scope="col">Estado</th><th scope="col" className="num">Tokens hoy</th><th scope="col" className="num">Límite diario</th></tr></thead>
        <tbody>{list.map((p) => (
          <tr key={p.name}><td className="capitalize">{p.name}</td><td>{p.model}</td>
            <td>{!p.configured ? "Sin clave" : p.quota_exhausted ? "Cuota agotada" : p.usable ? "Disponible" : "En pausa"}</td>
            <td className="num">{num(p.tokens_today)}</td><td className="num">{p.tpd ? num(p.tpd) : "—"}</td></tr>
        ))}</tbody>
      </table>
    </div>
  );
}

export function Runs({ runs, cancel }: { runs: Run[]; cancel?: (id: string) => void }) {
  if (!runs.length) return <p className="py-3 text-ash">Todavía no hay ejecuciones en esta instancia. <Link href="/consulta" className="underline">Empieza una conversación</Link>.</p>;
  return (
    <div className="overflow-x-auto" tabIndex={0} role="group" aria-label="Ejecuciones">
      <table className="data min-w-[40rem]">
        <thead><tr><th scope="col">Ejecución</th><th scope="col">Tipo</th><th scope="col">Estado</th><th scope="col">Veredicto</th><th scope="col" className="num">Tiempo</th><th scope="col">Fecha</th></tr></thead>
        <tbody>{runs.map((r) => (
          <tr key={r.id}><td className="max-w-80 [overflow-wrap:anywhere]">{r.title}</td><td>{KIND[r.kind] ?? r.kind}</td>
            <td>{RUN[r.state] ?? r.state}{r.state === "running" && cancel && <button className="btn btn-small ml-3" onClick={() => cancel(r.id)}>Cancelar</button>}</td>
            <td>{r.verdict ? VERDICT[r.verdict] ?? r.verdict : "—"}</td><td className="num">{duration(r.ms)}</td><td className="whitespace-nowrap">{when(r.created)}</td></tr>
        ))}</tbody>
      </table>
    </div>
  );
}

type Sample = { at: number; ms: number | null };

/** Round trips from this browser to the API while this page is open. One bar per sample; a failed one is marked with a cross. */
function Pulse({ samples }: { samples: Sample[] }) {
  const [ref, w] = useWidth(), [on, setOn] = useState<number | null>(null), h = 104;
  const top = Math.max(100, ...samples.map((s) => s.ms ?? 0)), n = Math.max(12, Math.floor(w / 16)), shown = samples.slice(-n);
  const pick = on === null ? shown.at(-1) : shown[on];
  return (
    <div>
      <p className="mb-2 flex justify-between gap-4 text-ash"><span>{on === null ? "Última muestra" : when((pick?.at ?? 0) / 1000)}</span><span className="tabular-nums text-platinum">{!pick ? "Midiendo…" : pick.ms === null ? "Sin respuesta" : duration(pick.ms)}</span></p>
      <div ref={ref}>{w > 0 && (
        <svg width={w} height={h} role="img" aria-label={`${shown.length} mediciones de respuesta`} className="block" onPointerLeave={() => setOn(null)}
          onPointerMove={(e) => { const i = Math.floor(((e.clientX - e.currentTarget.getBoundingClientRect().left) / w) * n); setOn(i < shown.length ? i : null); }}>
          <path d={`M0 ${h - 1}H${w}`} stroke="var(--color-seam)" /><path d={`M0 12H${w}`} stroke="var(--color-seam)" strokeDasharray="2 5" />
          <text x={w} y={10} textAnchor="end" fontSize="12.5" fill="var(--color-ash)">{duration(top)}</text>
          {shown.map((s, i) => { const x = (i * w) / n, bar = s.ms === null ? 0 : Math.max(3, (s.ms / top) * (h - 16)); return s.ms === null
            ? <text key={s.at} x={x + 2} y={h - 6} fontSize="14" fill="var(--color-fail)">✕</text>
            : <rect key={s.at} x={x} y={h - bar} width={w / n - 2} height={bar} rx="2" fill="var(--color-volt-mark)" opacity={on === null || on === i ? 1 : 0.45} />; })}
        </svg>)}</div>
    </div>
  );
}

function Link2({ name, ok, text }: { name: string; ok: boolean | null; text: ReactNode }) {
  return (
    <li className="flex items-baseline justify-between gap-4 border-b border-seam py-2.5">
      <span><span aria-hidden className={`mr-2.5 inline-block w-4 text-center font-bold ${ok === null ? "text-ash" : ok ? "text-gold" : "text-fail"}`}>{ok === null ? "–" : ok ? "✓" : "✕"}</span>{name}</span>
      <span className="text-right text-ash">{text}</span>
    </li>
  );
}

function Meter({ name, value, of, text }: { name: string; value: number; of: number; text: string }) {
  return (
    <div>
      <div className="mb-1.5 flex justify-between gap-4"><span className="text-ash">{name}</span><span className="tabular-nums">{text}</span></div>
      <div className="h-2 rounded-[3px] bg-ledge" role="meter" aria-label={name} aria-valuemin={0} aria-valuemax={of} aria-valuenow={value}><div className="h-full rounded-[3px] bg-gold-mark" style={{ width: `${Math.min(100, (100 * value) / Math.max(1, of))}%` }} /></div>
    </div>
  );
}

export function Center() {
  const talks = useTalks(), agents = useApi<{ agents: Agent[] }>("agents"), metrics = useApi<Metrics>("metrics"), history = useApi<{ runs: Run[] }>("history");
  const [s, setS] = useState<Status | null>(null), [error, setError] = useState(""), [samples, setSamples] = useState<Sample[]>([]);
  const beat = useCallback(async () => {
    const t0 = performance.now(), at = Date.now();
    try { const d = await api<Status>("status"); const ms = performance.now() - t0; setS(d); setError(""); setSamples((q) => [...q.slice(-119), { at, ms }]); }
    catch (e) { setError((e as Error).message); setSamples((q) => [...q.slice(-119), { at, ms: null }]); }
  }, []);
  const refresh = useCallback(() => { void beat(); metrics.reload(); history.reload(); }, [beat, metrics.reload, history.reload]);
  useEffect(() => { void beat(); const t = setInterval(() => { if (!document.hidden) refresh(); }, EVERY); return () => clearInterval(t); }, [beat, refresh]);
  if (!s) return error ? <div className="mt-6"><Problem retry={refresh}>{error}</Problem></div> : <Waiting>Ejecutando la comprobación del motor…</Waiting>;
  const m = metrics.data, ok = s.engine.state === "ready" && !error, list = agents.data?.agents ?? [], up = s.uptime_s < 90 ? `${s.uptime_s} s` : s.uptime_s < 5400 ? `${Math.round(s.uptime_s / 60)} min` : `${num(Math.round(s.uptime_s / 360) / 10)} h`;
  return (
    <div className="mt-6 space-y-6">
      {error && <Problem retry={refresh}>{error} Los datos de abajo son de la última respuesta.</Problem>}
      <section className="panel grid items-center gap-x-8 gap-y-4 p-5 sm:grid-cols-[auto_1fr_auto] sm:p-6">
        <span className="relative block w-24"><img src="/brand/emblem.webp" width={640} height={673} alt="" /><span className={`iris ${ok ? "iris-on" : "!opacity-0"}`} style={{ left: "70%", top: "32%" }} /></span>
        <div>
          <h2>{ok ? "Motor en servicio" : error ? "Sin conexión con el motor" : "El motor tiene fallos"}</h2>
          <p className="mt-1.5 max-w-[60ch] text-ash">{s.engine.checks_passed} de {s.engine.calculators} calculadoras respondieron bien en la comprobación de {when(s.engine.checked_at)}, que tardó {duration(s.engine.check_ms)}. {s.model.usable ? "El modelo gratuito está disponible." : "No hay modelo de lenguaje disponible: HORUS trabaja solo con herramientas deterministas."}</p>
        </div>
        <button className="btn" onClick={refresh}>Actualizar</button>
      </section>

      <div className="grid gap-6 lg:grid-cols-[minmax(0,1.15fr)_minmax(0,1fr)]">
        <section className="panel p-5 sm:p-6">
          <h2 className="mb-2">Conectividad</h2>
          <ul className="mb-6">
            <Link2 name="Navegador a servidor" ok={!error} text={error ? "Sin respuesta" : duration(samples.findLast((x) => x.ms !== null)?.ms)} />
            <Link2 name="Motor de cálculo" ok={s.engine.state === "ready"} text={s.engine.state === "ready" ? "Listo" : "Con fallos"} />
            <Link2 name="Modelo de lenguaje" ok={s.model.usable ? true : s.model.configured ? false : null} text={s.model.usable ? s.model.model : s.model.configured ? "Cuota agotada o en pausa" : "Sin clave configurada"} />
            <Link2 name="Cuentas y sincronización" ok={s.accounts ? true : null} text={s.accounts ? (talks.user ? "Sesión iniciada" : "Activas") : "Sin configurar"} />
            <Link2 name="Historial del servidor" ok={s.history.durable ? true : null} text={s.history.durable ? "Permanente" : "Temporal, se pierde al reiniciar"} />
          </ul>
          <h3 className="mb-2">Tiempo de respuesta medido aquí</h3>
          <Pulse samples={samples} />
        </section>
        <section className="panel p-5 sm:p-6">
          <h2 className="mb-4">Recursos de esta instancia</h2>
          <div className="space-y-4">
            <Meter name="Presupuesto" value={s.budget.spent_usd} of={s.budget.max_usd || 1} text={`${num(s.budget.spent_usd)} de ${num(s.budget.max_usd)} USD`} />
            <Meter name="Tokens de modelo hoy" value={s.budget.tokens} of={s.budget.tokens_per_day} text={`${num(s.budget.tokens)} de ${num(s.budget.tokens_per_day)}`} />
          </div>
          <div className="mt-4"><Facts rows={[
            ["Tiempo de procesador", m ? `${num(m.process.cpu_s)} s` : "…"], ["Memoria máxima", m ? (m.process.peak_memory_mb === null ? "El sistema no la informa" : `${num(m.process.peak_memory_mb)} MB`) : "…"],
            ["Ejecuciones atendidas", num(s.runs.total)], ["En curso", num(s.runs.active)], ["Encendida desde hace", up], ["Versión", `${s.version} (${s.commit})`],
          ]} /></div>
        </section>
      </div>

      <section className="panel p-5 sm:p-6">
        <div className="mb-4 flex flex-wrap items-baseline justify-between gap-3"><h2>Módulos</h2><Link href="/network" className="text-ash hover:text-platinum">Ver la red</Link></div>
        {agents.error ? <Problem retry={agents.reload}>{agents.error}</Problem> : !list.length ? <Waiting /> : (
          <ul className="grid gap-x-8 sm:grid-cols-2 xl:grid-cols-3">{list.map((a) => (
            <li key={a.id} className="border-b border-seam py-3">
              <div className="flex items-baseline justify-between gap-3"><h3>{a.id}</h3><span className={`text-[0.92rem] ${a.state === "ready" ? "text-gold" : a.state === "degraded" ? "text-fail" : "text-volt"}`}>{a.state === "ready" ? (a.tools.length ? `Listo, ${a.checks_passed}/${a.tools.length}` : "Listo") : a.state === "needs_model" ? "Listo en proyectos" : "Con fallos"}</span></div>
              <p className="text-[0.95rem] text-ash">{a.area}, {a.state === "needs_model" ? "en consultas necesita un modelo" : a.kind === "model" ? "con modelo" : "determinista"}</p>
            </li>
          ))}</ul>
        )}
      </section>

      <div className="grid gap-6">
        <section className="panel min-w-0 p-5 sm:p-6">
          <h2 className="mb-3">Tráfico del servidor</h2>
          {m ? (
            <div className="overflow-x-auto" tabIndex={0} role="group" aria-label="Tráfico por ruta">
              <table className="data min-w-[30rem]"><thead><tr><th scope="col">Ruta</th><th scope="col" className="num">Peticiones</th><th scope="col" className="num">Errores</th><th scope="col" className="num">Mediana</th><th scope="col" className="num">Percentil 95</th></tr></thead>
                <tbody>{m.traffic.slice(0, 10).map((r) => <tr key={r.route}><td className="font-mono text-[0.88rem]">{r.route}</td><td className="num">{num(r.requests)}</td><td className="num">{num(r.errors)}</td><td className="num">{duration(r.median_ms)}</td><td className="num">{duration(r.p95_ms)}</td></tr>)}</tbody></table>
            </div>
          ) : metrics.error ? <Problem retry={metrics.reload}>{metrics.error}</Problem> : <Waiting />}
        </section>
        <section className="panel min-w-0 p-5 sm:p-6">
          <h2 className="mb-3">Proveedores de modelos</h2>
          {m ? <Providers list={m.providers} /> : <Waiting />}
          {m && <p className="mt-3 text-ash">{m.model_calls.total ? `${num(m.model_calls.ok)} de ${num(m.model_calls.total)} llamadas correctas, mediana ${duration(m.model_calls.median_ms)}.` : "Ninguna llamada al modelo desde que arrancó esta instancia."}</p>}
        </section>
      </div>

      <section className="panel p-5 sm:p-6">
        <h2 className="mb-1">Historial de ejecuciones</h2>
        <p className="mb-3 text-ash">Las de este navegador.{s.history.durable ? "" : " El servidor gratuito puede reiniciarse y perderlas; tus conversaciones quedan en este navegador."}</p>
        {history.data ? <Runs runs={history.data.runs} cancel={(id) => void api(`jobs/${id}/cancel`, {}).then(history.reload, history.reload)} /> : history.error ? <Problem>{history.error}</Problem> : <Waiting />}
      </section>
      <p className="flex flex-wrap gap-2"><Link href="/admin" className="btn">Registros y accesos del operador</Link><a href={`/api/docs?lang=${language()}`} className="btn">Documentación de la API</a></p>
    </div>
  );
}
