"use client";

import Link from "next/link";
import { when } from "@/lib/format";
import { advance, day, mxn, useProjects } from "@/lib/projects";
import { Waiting } from "./Bits";
import { Bar, HEAT, LEVEL } from "./Charts";
import { useDemo } from "./Welcome";

/** The spend of each week, to see the shape of the job in the row of its project. */
function Spark({ weeks }: { weeks?: { n: number; amount: number }[] }) {
  if (!weeks?.length) return <span className="text-ash">—</span>;
  const top = Math.max(...weeks.map((w) => w.amount)), k = 120 / weeks.length;
  return <svg width="120" height="26" aria-hidden className="block">{weeks.map((w, i) => <rect key={w.n} x={i * k} width={Math.max(1, k - 1)} y={26 - (26 * w.amount) / top} height={(26 * w.amount) / top} fill="var(--color-volt-mark)" />)}</svg>;
}

/** Every figure comes from the projects saved in this browser. With none, there are none to show. */
export function Operations() {
  const { projects, loaded } = useProjects(), demo = useDemo();
  if (!loaded) return <Waiting>Abriendo tus proyectos…</Waiting>;
  const list = projects.filter((p) => p.result), alerts = list.flatMap((p) => p.result!.alerts.filter((a) => a.level !== "baja").map((a) => ({ ...a, p }))).sort((a, b) => (a.level === b.level ? 0 : a.level === "alta" ? -1 : 1)), files = list.flatMap((p) => p.files.map((f) => ({ ...f, p }))).sort((a, b) => b.at - a.at);
  const real = list.filter((p) => !p.demo), sum = (f: (p: (typeof list)[number]) => number) => real.reduce((n, p) => n + f(p), 0), running = projects.filter((p) => p.live);
  const next = list.flatMap((p) => p.result!.schedule.activities.filter((a) => (p.progress[a.id] ?? 0) < 100).slice(0, 1).map((a) => ({ a, p })));
  const risks = real.flatMap((p) => (p.result!.risk?.items ?? []).map((x) => ({ ...x, p }))).sort((a, b) => b.score - a.score || (b.cost ?? 0) - (a.cost ?? 0));
  if (!list.length) return (
    <section className="panel mt-6 p-7 sm:p-10"><h2>Sin proyectos activos</h2><p className="mt-2 max-w-[56ch] text-ash">Aquí verás costo, avance, alertas y documentos de tus proyectos en cuanto calcules el primero.</p><div className="mt-5 flex flex-wrap gap-3"><Link href="/projects/new" className="btn btn-main">Iniciar proyecto</Link><button className="btn" onClick={demo.go} disabled={demo.busy}>{demo.busy ? "Calculando…" : "Abrir demostración"}</button></div>{demo.error && <p role="alert" className="mt-3 text-fail">{demo.error}</p>}</section>
  );
  return (
    <div className="mt-6 space-y-6">
      <dl className="grid grid-cols-2 gap-px border border-edge bg-edge lg:grid-cols-5">{[["Proyectos activos", String(real.length)], ["Presupuesto en cartera", mxn(sum((p) => p.result!.budget.total))], ["Obra ejecutada", mxn(sum((p) => advance(p).earned))], ["Reserva para riesgos", mxn(sum((p) => p.result!.risk?.reserve ?? 0))], ["Tareas en ejecución", String(running.reduce((n, p) => n + p.live!.tasks.filter((t) => t.state === "running").length, 0))]].map(([k, v]) => <div key={k} className="bg-slab px-4 py-3.5 last:max-lg:col-span-2 sm:px-5"><dt className="text-ash">{k}</dt><dd className="figure mt-1 text-2xl">{v}</dd></div>)}</dl>
      {list.some((p) => p.demo) && <p className="text-ash">El proyecto demostrativo no cuenta en estos totales.</p>}
      <section className="panel min-w-0 p-5 sm:p-6"><div className="mb-3 flex flex-wrap items-baseline justify-between gap-3"><h2>Proyectos</h2><Link href="/projects" className="underline">Ver todos</Link></div>
        <div className="overflow-x-auto" tabIndex={0} role="group" aria-label="Proyectos"><table className="data min-w-[56rem]"><thead><tr><th scope="col">Proyecto</th><th scope="col" className="num">Costo</th><th scope="col" className="num">Días</th><th scope="col">Gasto por semana</th><th scope="col">Avance real</th><th scope="col">Programa</th><th scope="col" className="num">Comprobaciones</th></tr></thead><tbody>{list.slice(0, 12).map((p) => { const a = advance(p), s = p.result!.summary, late = a.planned !== null && a.done + 0.005 < a.planned; return (
          <tr key={p.id}><td><Link href={`/projects/${p.id}`} className="font-semibold hover:text-gold">{p.name}</Link></td><td className="num">{mxn(s.total)}</td><td className="num">{s.days}</td><td><Spark weeks={p.result!.cashflow?.weeks} /></td><td className="min-w-36"><span className="flex items-center gap-3"><span className="flex-1"><Bar value={a.done} color="bg-gold-mark" /></span><span className="tabular-nums">{(a.done * 100).toFixed(0)} %</span></span></td><td className={late ? "text-fail" : "text-ash"}>{a.planned === null ? "Sin fecha de inicio" : late ? `Atraso de ${((a.planned - a.done) * 100).toFixed(0)} puntos` : "En programa"}</td><td className="num">{s.passed} de {s.checks}</td></tr>); })}</tbody></table></div></section>
      <div className="grid gap-6 md:grid-cols-2 2xl:grid-cols-4">
        <section className="panel p-5 sm:p-6"><h2 className="mb-2">Alertas técnicas</h2>{alerts.length ? <ul className="divide-y divide-seam">{alerts.slice(0, 7).map((a, i) => <li key={i} className="py-2.5"><Link href={`/projects/${a.p.id}#calculos`} className="no-underline hover:text-gold"><b className="font-semibold">{a.title}</b> <span className={a.level === "alta" ? "text-fail" : "text-gold"}>{a.level}</span><span className="block text-[0.95rem] text-ash">{a.p.name}</span></Link></li>)}</ul> : <p className="text-ash">Ninguna alta o media.</p>}</section>
        <section className="panel p-5 sm:p-6"><h2 className="mb-2">Riesgos principales</h2>{risks.length ? <ul className="divide-y divide-seam">{risks.slice(0, 6).map((x) => <li key={x.p.id + x.id} className="py-2.5"><Link href={`/projects/${x.p.id}#riesgos`} className="grid grid-cols-[4.6rem_minmax(0,1fr)] items-center gap-3 no-underline hover:text-gold"><span className={`px-1.5 py-0.5 text-center text-[0.88rem] ${HEAT[x.level]}`}>{LEVEL[x.level]}</span><span><b className="font-semibold">{x.title}</b><span className="block text-[0.95rem] text-ash">{x.p.name}</span></span></Link></li>)}</ul> : <p className="text-ash">Sin riesgos calculados.</p>}</section>
        <section className="panel p-5 sm:p-6"><h2 className="mb-2">Siguiente actividad</h2>{next.length ? <ul className="divide-y divide-seam">{next.slice(0, 7).map(({ a, p }) => <li key={p.id} className="py-2.5"><Link href={`/projects/${p.id}#programa`} className="no-underline hover:text-gold"><b className="font-semibold">{a.name}</b><span className="block text-[0.95rem] text-ash">{p.name}, {a.date_start ? day(a.date_start) : `día ${a.start + 1}`}</span></Link></li>)}</ul> : <p className="text-ash">Todo terminado.</p>}</section>
        <section className="panel p-5 sm:p-6"><h2 className="mb-2">Documentos generados</h2>{files.length ? <ul className="divide-y divide-seam">{files.slice(0, 7).map((f, i) => <li key={i} className="py-2.5"><Link href={`/projects/${f.p.id}#entregables`} className="no-underline [overflow-wrap:anywhere] hover:text-gold">{f.name}<span className="block text-[0.95rem] text-ash">{when(f.at / 1000)}</span></Link></li>)}</ul> : <p className="text-ash">Aún no hay descargas.</p>}</section>
      </div>
    </div>
  );
}
