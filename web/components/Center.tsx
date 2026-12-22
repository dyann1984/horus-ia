"use client";

import Link from "next/link";
import { useEffect } from "react";
import { api, type Agent, type Metrics, type Provider, type Run, type Status } from "@/lib/api";
import { duration, num, when } from "@/lib/format";
import { useApi } from "@/lib/useApi";
import { Facts, Problem, Waiting } from "./Bits";

const KIND: Record<string, string> = { calc: "Cálculo", chat: "Conversación", solve: "Problema", benchmark: "Benchmark", documents: "Documentos" };
const RUN: Record<string, string> = { running: "En curso", done: "Terminada", failed: "Falló", cancelled: "Cancelada" };
const VERDICT: Record<string, string> = { UNKNOWN: "Sin fuente de datos", PASS: "Correcto", FAIL: "Rechazado", NO_MODEL: "Sin modelo", TRACED: "Rastreado", PARTIAL: "Rastreo parcial", UNVERIFIED: "Sin comprobar", FOUND: "Encontrado", "NOT FOUND": "No encontrado" };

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
  if (!runs.length) return <p className="py-4 text-ash">Todavía no hay ejecuciones. <Link href="/lab" className="underline">Haz tu primer cálculo</Link>.</p>;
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

export function Center() {
  const status = useApi<Status>("status"), agents = useApi<{ agents: Agent[] }>("agents"), metrics = useApi<Metrics>("metrics"), history = useApi<{ runs: Run[] }>("history");
  useEffect(() => {
    const t = setInterval(() => { if (!document.hidden) { status.reload(); metrics.reload(); history.reload(); } }, 15000);
    return () => clearInterval(t);
  }, [status.reload, metrics.reload, history.reload]);
  if (status.error && !status.data) return <div className="mt-6"><Problem retry={() => { status.reload(); agents.reload(); metrics.reload(); history.reload(); }}>{status.error}</Problem></div>;
  if (!status.data) return <Waiting>Ejecutando la comprobación del motor…</Waiting>;
  const s = status.data, m = metrics.data, ok = s.engine.state === "ready";
  return (
    <>
      <p className="mt-3 max-w-[60ch] text-lg">
        <span className={ok ? "text-gold" : "text-fail"} aria-hidden>{ok ? "● " : "✕ "}</span>
        {ok ? `El motor está listo: ${s.engine.checks_passed} de ${s.engine.calculators} calculadoras respondieron bien en la última comprobación.` : `El motor tiene fallos: solo ${s.engine.checks_passed} de ${s.engine.calculators} calculadoras respondieron bien.`}{" "}
        {s.model.usable ? "El modelo gratuito está disponible." : "No hay un modelo de lenguaje disponible; el resto funciona sin él."}
      </p>
      <p className="mt-2 text-ash">Última comprobación: {when(s.engine.checked_at)}</p>
      <div className="mt-10 grid gap-x-14 gap-y-12 lg:grid-cols-2">
        <section>
          <h2 className="mb-3">Recursos de esta instancia</h2>
          <Facts rows={[
            ["Presupuesto gastado", `${num(s.budget.spent_usd)} de ${num(s.budget.max_usd)} USD`],
            ["Tokens de modelo", `${num(s.budget.tokens)} de ${num(s.budget.tokens_per_day)} al día`],
            ["Ejecuciones atendidas", num(s.runs.total)], ["En curso ahora", num(s.runs.active)],
            ["Comprobación del motor", duration(s.engine.check_ms)], ["Encendida desde hace", s.uptime_s < 90 ? `${s.uptime_s} s` : `${num(Math.round(s.uptime_s / 60))} min`],
            ["Historial del servidor", s.history.durable ? "Permanente" : "Temporal"], ["Versión", `${s.version} (${s.commit})`],
          ]} />
        </section>
        <section>
          <h2 className="mb-3">Agentes</h2>
          {agents.data ? <Facts rows={agents.data.agents.map((a) => [a.id, a.state === "ready" ? (a.tools.length ? `Listo, ${a.checks_passed}/${a.tools.length}` : "Listo") : a.state === "needs_model" ? "Necesita un modelo" : "Con fallos"])} /> : <Waiting />}
        </section>
      </div>
      <section className="mt-14">
        <h2 className="mb-3">Proveedores de modelos</h2>
        {m ? <Providers list={m.providers} /> : <Waiting />}
        {m && m.model_calls.total > 0 && <p className="mt-3 text-ash">{num(m.model_calls.ok)} de {num(m.model_calls.total)} llamadas correctas, mediana {duration(m.model_calls.median_ms)}.</p>}
      </section>
      <section className="mt-14">
        <h2 className="mb-1">Tus ejecuciones</h2>
        <p className="mb-3 text-ash">Solo las de este navegador.{s.history.durable ? "" : " El servidor gratuito puede reiniciarse y perderlas; el laboratorio guarda tu copia."}</p>
        {history.data ? <Runs runs={history.data.runs} cancel={(id) => void api(`jobs/${id}/cancel`, {}).then(history.reload, history.reload)} /> : history.error ? <Problem>{history.error}</Problem> : <Waiting />}
      </section>
    </>
  );
}
