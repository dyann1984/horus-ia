"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import type { Agent, Seal } from "@/lib/api";
import { t } from "@/i18n/core";
import { save, when } from "@/lib/format";
import { advance, day, deliver, difference, dropProject, mxn, qty, runProject, setProgress, unit, useProjects, type Origin, type Project, type Result, type Spec } from "@/lib/projects";
import { openFar } from "@/lib/sync";
import { useApi } from "@/lib/useApi";
import { Problem, Sealed, Waiting } from "./Bits";
import { Bar, Chapters, HEAT, LEVEL as RISK, RiskMatrix } from "./Charts";
import { Clash, Cloud, Moved } from "./Cloud";
import { Director } from "./Director";
import { Icon } from "./Icon";
import { Iso } from "./Iso";
import { PriceTable, ProjectForm, useOptions } from "./ProjectForm";
import { CalcRow, ProjectNet } from "./ProjectNet";
import { ScenarioLab } from "./ScenarioLab";

const GROUPS = [
  ["Proyecto", [["resumen", "Resumen"], ["amon", "AMON"], ["editar", "Editar"]]],
  ["Ingeniería", [["plano", "Modelo y planta"], ["calculos", "Cálculos"], ["red", "Especialistas"]]],
  ["Obra", [["presupuesto", "Presupuesto"], ["generadores", "Generadores"], ["programa", "Programa"], ["riesgos", "Riesgos"]]],
  ["Decidir", [["escenarios", "Escenarios"], ["entregables", "Entregables"]]],
] as const;
type Tab = (typeof GROUPS)[number][1][number][0];
const TABS = GROUPS.flatMap(([, list]) => list.map(([k]) => k as Tab));
const MARK = { ok: ["✓", "text-ok", "Correcta"], aviso: ["!", "text-gold", "Aviso"], falla: ["✕", "text-fail", "Falla"] } as const;
const LEVEL = { alta: "text-fail", media: "text-gold", baja: "text-ash" }, SAID = { alta: "Alta", media: "Media", baja: "Baja" };
const FROM: Record<Origin, string> = { texto: "Tu encargo", tuyo: "Editado por ti", supuesto: "Supuesto de HORUS", falta: "Sin definir" };

function Overview({ p, r, go }: { p: Project; r: Result; go: (t: Tab) => void }) {
  const a = advance(p);
  return (
    <div className="grid gap-6 xl:grid-cols-[minmax(0,1.15fr)_minmax(0,1fr)]">
      <div className="min-w-0 space-y-6">
        <section className="panel p-4 sm:p-6"><Iso plan={r.plan} footing={r.design.foundation} slab={r.design.slab.thickness_cm / 100} height={440} /></section>
        <section className="panel p-5 sm:p-6">
          <div className="mb-4 flex flex-wrap items-baseline justify-between gap-3"><h2>Costo por capítulo</h2><button className="underline" onClick={() => go("presupuesto")}>Ver presupuesto</button></div>
          <Chapters list={r.budget.chapters} />
        </section>
      </div>
      <div className="min-w-0 space-y-6">
        <section className="panel p-5 sm:p-6"><h2 className="mb-3">Alertas técnicas</h2>
          {r.alerts.length ? <ul className="divide-y divide-seam">{r.alerts.map((x, i) => <li key={i} className="py-3"><span className="flex justify-between gap-3"><b className="font-semibold">{x.title}</b><span className={LEVEL[x.level]}>{SAID[x.level]}</span></span><span className="block text-ash">{x.detail}</span></li>)}</ul> : <p className="text-ash">Sin alertas con los datos actuales.</p>}
        </section>
        {r.risk && <section className="panel p-5 sm:p-6"><div className="mb-2 flex flex-wrap items-baseline justify-between gap-3"><h2>Riesgos principales</h2><button className="underline" onClick={() => go("riesgos")}>Ver riesgos</button></div>
          <ul className="divide-y divide-seam">{r.risk.items.slice(0, 4).map((x) => <li key={x.id} className="grid grid-cols-[4.6rem_minmax(0,1fr)_auto] items-center gap-3 py-2.5"><span className={`px-1.5 py-0.5 text-center text-[0.88rem] ${HEAT[x.level]}`}>{RISK[x.level]}</span><span>{x.title}</span><span className="tabular-nums">{x.cost ? `+${mxn(x.cost)}` : ""}</span></li>)}</ul>
          <p className="mt-2 flex justify-between gap-4 border-t border-edge pt-3"><span>Reserva sugerida</span><b className="tabular-nums">{mxn(r.risk.reserve)}</b></p></section>}
        <section className="panel p-5 sm:p-6"><h2 className="mb-3">Avance de obra</h2>
          <p className="figure mb-2 text-3xl">{(a.done * 100).toFixed(1)} %</p><Bar value={a.done} />
          <p className="mt-3 text-ash">{a.planned === null ? "Pon una fecha de inicio para compararlo con el programa." : `El programa pide ${(a.planned * 100).toFixed(1)} % a hoy.`} {a.done === 0 && "Lo registras por actividad en Programa."}</p>
          <button className="btn btn-small mt-3" onClick={() => go("programa")}>Registrar avance</button>
        </section>
        <section className="panel p-5 sm:p-6"><h2 className="mb-3">Requisitos</h2>
          <dl className="divide-y divide-seam">{r.requirements.map((n) => <div key={n.key} className="grid grid-cols-[minmax(0,1fr)_auto] gap-x-4 py-2"><dt>{n.label}<span className={`block text-[0.9rem] ${n.origin === "supuesto" ? "text-gold" : "text-ash"}`}>{FROM[n.origin]}</span></dt><dd className="text-right tabular-nums">{n.value === null ? "—" : typeof n.value === "number" ? `${qty(n.value)} ${n.unit}` : n.value}</dd></div>)}</dl>
        </section>
      </div>
    </div>
  );
}

/** The drawing travels in Spanish; its texts are translated when it is shown, like the rest of the page. */
const said = (svg: string) => svg.replace(/>([^<>]+)<\/(text|title)>/g, (_, s: string, tag: string) => {
  const plain = s.replace(/&lt;/g, "<").replace(/&gt;/g, ">").replace(/&amp;/g, "&");
  return `>${t(plain).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;")}</${tag}>`;
});

function Drawing({ svg, name }: { svg: string; name: string }) {
  const [zoom, setZoom] = useState(1);
  return (
    <div>
      <div className="mb-3 flex flex-wrap gap-2"><button className="btn btn-small" onClick={() => setZoom(Math.max(1, zoom - 0.75))} disabled={zoom <= 1}>Alejar</button><button className="btn btn-small" onClick={() => setZoom(Math.min(4, zoom + 0.75))} disabled={zoom >= 4}>Acercar</button></div>
      <div className="overflow-auto border border-seam bg-white" tabIndex={0} role="group" aria-label={name} style={{ maxHeight: "82vh" }}><img src={`data:image/svg+xml;charset=utf-8,${encodeURIComponent(said(svg))}`} alt={name} style={{ width: `${zoom * 100}%`, maxWidth: "none" }} /></div>
    </div>
  );
}

function PlanTab({ r }: { r: Result }) {
  return (
    <div className="space-y-6">
      <section className="panel p-4 sm:p-6"><h2 className="mb-4">Planta arquitectónica</h2><Drawing svg={r.drawings.plan} name={`Planta de ${r.spec.name}`} /></section>
      {r.drawings.facades && <section className="panel p-4 sm:p-6"><h2 className="mb-4">Fachadas</h2><Drawing svg={r.drawings.facades} name="Fachadas" /></section>}
      {r.drawings.sections && <section className="panel p-4 sm:p-6"><h2 className="mb-4">Cortes</h2><Drawing svg={r.drawings.sections} name="Cortes" /><p className="mt-3 max-w-[70ch] text-ash">{r.elevations!.note}</p></section>}
      <div className="grid gap-6 xl:grid-cols-2">
        <section className="panel p-4 sm:p-6"><h2 className="mb-2">Modelo estructural</h2><Iso plan={r.plan} footing={r.design.foundation} slab={r.design.slab.thickness_cm / 100} height={430} start={0.9} /></section>
        <section className="panel min-w-0 p-5 sm:p-6"><h2 className="mb-3">Locales</h2><div className="overflow-x-auto" tabIndex={0} role="group" aria-label="Locales"><table className="data"><thead><tr><th scope="col">Local</th><th scope="col" className="num">Nivel</th><th scope="col" className="num">Medida útil (m)</th><th scope="col" className="num">m²</th></tr></thead><tbody>{r.plan.rooms.map((x, i) => <tr key={i}><td>{x.name}</td><td className="num">{x.level}</td><td className="num whitespace-nowrap">{x.net_w.toFixed(2)} × {x.net_d.toFixed(2)}</td><td className="num">{x.area.toFixed(2)}</td></tr>)}</tbody></table></div></section>
      </div>
    </div>
  );
}

function CalcTab({ r }: { r: Result }) {
  const d = r.design, e = d.electric, w = d.water, solid = r.spec.roof === "maciza";
  const facts: [string, [string, string][]][] = [
    ["Losa", [["Claro crítico", `${d.slab.span.toFixed(2)} m`], ["Espesor", `${d.slab.thickness_cm} cm`], ...d.slab.levels.flatMap((x) => [[`Momento último, ${x.kind}`, `${qty(+x.Mu)} kN·m/m`], [`Cortante último, ${x.kind}`, `${qty(+x.Vu)} kN/m`], ...(solid ? [[`Acero, ${x.kind}`, `${qty(+x.As, 0)} mm²/m`], [`Flecha a cinco años, ${x.kind}`, `${x.sag_mm} mm de ${x.sag_limit_mm} mm`]] : [])] as [string, string][])]],
    ["Cimentación", [["Zapata corrida", `${d.foundation.width.toFixed(2)} × ${d.foundation.thickness.toFixed(2)} m`], ["Desplante", `${d.foundation.depth.toFixed(2)} m`], ["Carga del muro", `${qty(d.foundation.line_kn_m)} kN/m`], ["Presión", `${qty(d.foundation.pressure_kpa)} de ${qty(d.foundation.allowable_kpa)} kPa`]]],
    ["Electricidad", [["Carga demandada", `${qty(e.demand_va, 0)} VA`], ["Corriente", `${qty(e.amps)} A a ${e.volts} V`], ["Alimentador", `Cobre calibre ${e.awg}`], ["Interruptor", `${e.breaker} A`], ["Caída de tensión", `${qty(e.drop_pct)} %`]]],
    ["Agua y envolvente", [["Consumo diario", `${qty(w.daily_l, 0)} L`], ["Carga de la bomba", `${qty(w.pump_head_m)} m`], ["Drenaje", `${w.drain_peak_ls} de ${w.drain_capacity_ls} L/s`], ["Transmitancia del muro", `${qty(d.envelope.U)} W/m²K`]]],
  ];
  return (
    <div className="space-y-6">
      <div className="grid gap-6 md:grid-cols-2 2xl:grid-cols-4">{facts.map(([t, rows]) => <section key={t} className="panel p-5"><h2 className="mb-2 !text-lg">{t}</h2><dl className="divide-y divide-seam">{rows.map(([a, b]) => <div key={a} className="flex justify-between gap-4 py-2"><dt className="text-ash">{a}</dt><dd className="text-right tabular-nums">{b}</dd></div>)}</dl></section>)}</div>
      <section className="panel p-5 sm:p-6"><h2>Validación</h2><p className="mb-3 mt-1 text-ash">El costo, la duración y los volúmenes se calculan otra vez por un camino distinto.</p>
        <ul className="divide-y divide-seam">{r.checks.map((c, i) => <li key={i} className="grid grid-cols-[1.5rem_minmax(0,1fr)] gap-2 py-2.5"><span className={`font-bold ${MARK[c.state][1]}`}><span aria-hidden>{MARK[c.state][0]}</span><span className="sr-only">{MARK[c.state][2]}</span></span><span><b className="font-semibold">{c.title}</b> <span className="text-[0.92rem] text-ash">{c.by}</span><span className="block text-ash">{c.detail}</span></span></li>)}</ul></section>
      <div className="grid gap-6 xl:grid-cols-2">
        <section className="panel min-w-0 p-5 sm:p-6"><h2 className="mb-2">Registro de cálculos</h2>{r.calcs.filter((c) => c.calc !== "apu_matrix").map((c) => <CalcRow key={c.id} c={c} />)}<p className="mt-3 text-ash">Las {r.calcs.filter((c) => c.calc === "apu_matrix").length} matrices de precios están en Presupuesto.</p></section>
        <section className="panel p-5 sm:p-6"><h2 className="mb-3">Supuestos</h2><ul className="list-disc space-y-2 pl-5 marker:text-gold">{r.assumptions.map((x) => <li key={x}>{x}</li>)}</ul><p className="mt-5 border-l-[3px] border-gold-mark pl-4">{r.disclaimer}</p></section>
      </div>
    </div>
  );
}

function BudgetTab({ r }: { r: Result }) {
  const [on, setOn] = useState<string | null>(null), chapters = r.budget.chapters.map((c) => c.name);
  return (
    <div className="space-y-6">
      <section className="panel min-w-0 p-5 sm:p-6">
        <div className="mb-3 flex flex-wrap items-baseline justify-between gap-3"><h2>Presupuesto</h2><p className="figure text-2xl">{mxn(r.budget.total, true)} <span className="text-base font-normal text-ash">sin IVA</span></p></div>
        <div className="overflow-x-auto" tabIndex={0} role="group" aria-label="Presupuesto"><table className="data md:min-w-[44rem]">
          <thead><tr><th scope="col">Concepto</th><th scope="col" className="max-md:hidden">Unidad</th><th scope="col" className="num max-md:hidden">Cantidad</th><th scope="col" className="num max-md:hidden">Precio unitario</th><th scope="col" className="num">Importe</th></tr></thead>
          {chapters.map((c) => <tbody key={c}><tr><th scope="rowgroup" className="!pt-5 !text-platinum">{c}</th><td colSpan={3} className="max-md:hidden" /><td className="num !pt-5 font-semibold">{mxn(r.budget.chapters.find((x) => x.name === c)!.amount, true)}</td></tr>
            {r.budget.items.filter((i) => i.chapter === c).flatMap((i) => [
              <tr key={i.id}><td>{i.matrix.length ? <button className="min-h-8 text-left underline decoration-seam underline-offset-4 hover:decoration-gold-mark" aria-expanded={on === i.id} onClick={() => setOn(on === i.id ? null : i.id)}>{i.text}</button> : i.text}<span className="block text-[0.92rem] text-ash md:hidden">{qty(i.quantity)} {unit(i.unit)} × {mxn(i.price, true)}</span></td><td className="max-md:hidden">{unit(i.unit)}</td><td className="num max-md:hidden">{qty(i.quantity)}</td><td className="num max-md:hidden">{mxn(i.price, true)}</td><td className="num">{mxn(i.amount, true)}</td></tr>,
              ...(on === i.id ? [<tr key={`${i.id}-m`}><td colSpan={5} className="max-w-[80vw] overflow-x-auto bg-ledge/60 !px-4 !py-4"><table className="data"><thead><tr><th scope="col">Recurso por {unit(i.unit)}</th><th scope="col">Unidad</th><th scope="col" className="num">Cantidad</th><th scope="col" className="num">Precio</th><th scope="col" className="num">Costo</th></tr></thead><tbody>{i.matrix.map((m, k) => <tr key={k}><td>{m.name.startsWith("minor tools") ? "Herramienta menor" : m.name}</td><td>{unit(m.unit)}</td><td className="num">{qty(m.quantity, 4)}</td><td className="num">{mxn(m.price, true)}</td><td className="num">{mxn(m.cost, true)}</td></tr>)}</tbody></table><p className="mt-2 text-ash">Más {r.spec.indirect_pct} % de indirectos, 1 % de financiamiento y {r.spec.profit_pct} % de utilidad.</p></td></tr>] : []),
            ])}</tbody>)}
        </table></div>
      </section>
      <section className="panel min-w-0 p-5 sm:p-6"><h2>Materiales</h2><p className="mb-3 mt-1 text-ash">Cantidades totales con desperdicio, y de dónde sale cada precio.</p>
        <div className="overflow-x-auto" tabIndex={0} role="group" aria-label="Materiales"><table className="data min-w-[44rem]"><thead><tr><th scope="col">Material</th><th scope="col">Unidad</th><th scope="col" className="num">Cantidad</th><th scope="col" className="num">Precio</th><th scope="col" className="num">Importe</th><th scope="col">Origen</th></tr></thead>
          <tbody>{r.supplies.map((i) => <tr key={i.key}><td>{i.name}</td><td className="whitespace-nowrap">{unit(i.unit)}</td><td className="num">{qty(i.quantity)}</td><td className="num">{mxn(i.price, true)}</td><td className="num">{mxn(i.amount)}</td><td className="max-w-72 text-[0.92rem]">{i.url ? <><a href={i.url} target="_blank" rel="noreferrer" className="underline">{i.source}</a> <span className="text-ash">{i.date}</span></> : <span className={i.basis === "supuesto" ? "text-gold" : ""}>{i.source}</span>}</td></tr>)}</tbody></table></div></section>
    </div>
  );
}

/** A project saved by an earlier version lacks what this one adds, until it is calculated again. */
function Older({ p, title }: { p: Project; title: string }) {
  return <section className="panel p-6"><h2>{title}</h2><p className="mt-2 max-w-[60ch] text-ash">Este proyecto se calculó antes de que HORUS hiciera esta parte. Calcúlalo otra vez para obtenerla.</p><button className="btn btn-main mt-4" disabled={!!p.live} onClick={() => void runProject(p.id, { spec: p.spec, origins: p.origins, note: "Vuelve a calcular" })}>{p.live ? "Calculando…" : "Calcular de nuevo"}</button></section>;
}

function TakeoffTab({ p, r }: { p: Project; r: Result }) {
  const k = r.takeoff, [chapter, setChapter] = useState("");
  if (!k) return <Older p={p} title="Generadores de obra" />;
  const m = (v: number | null) => (v === null ? "" : v.toLocaleString("es-MX", { minimumFractionDigits: 3, maximumFractionDigits: 3 })), names = [...new Set(k.items.map((i) => i.chapter))], list = k.items.filter((i) => !chapter || i.chapter === chapter);
  return (
    <section className="panel min-w-0 p-5 sm:p-6">
      <div className="mb-4 flex flex-wrap items-end justify-between gap-4"><div><h2>Generadores de obra</h2><p className="mt-1 max-w-[70ch] text-ash">{k.note}</p></div>
        <div><label htmlFor="chap" className="mb-1 block text-ash">Capítulo</label><select id="chap" className="field !w-auto" value={chapter} onChange={(e) => setChapter(e.target.value)}><option value="">Todos</option>{names.map((n) => <option key={n} value={n}>{n}</option>)}</select></div></div>
      <p className="mb-3 tabular-nums">{`${k.items.length} conceptos, ${k.lines} renglones, ${k.items.filter((i) => i.ok).length} coinciden con el presupuesto`}</p>
      {list.map((i) => (
        <details key={i.id} className="border-t border-seam"><summary className="py-3"><span className="inline-grid w-[calc(100%-1.5rem)] grid-cols-[minmax(0,1fr)_auto] gap-x-5 align-top"><span>{i.text}<span className="block text-[0.92rem] text-ash">{i.chapter}</span></span><span className="text-right tabular-nums"><b className="font-semibold">{qty(i.total)}</b> {unit(i.unit)}<span className={`block text-[0.92rem] ${i.ok ? "text-ok" : "text-fail"}`}>{i.ok ? "Coincide" : `Presupuesto: ${qty(i.quantity)}`}</span></span></span></summary>
          <div className="overflow-x-auto pb-5" tabIndex={0} role="group" aria-label={i.text}><table className="data min-w-[46rem]"><thead><tr><th scope="col">Lugar</th><th scope="col">Elemento</th>{["Piezas", "Largo", "Ancho", "Alto", "Factor", "Parcial"].map((h) => <th key={h} scope="col" className="num">{h}</th>)}</tr></thead>
            <tbody>{i.rows.map((x, n) => <tr key={n}><td>{x[0]}</td><td>{x[1]}</td><td className="num">{qty(x[2])}</td><td className="num">{m(x[3])}</td><td className="num">{m(x[4])}</td><td className="num">{m(x[5])}</td><td className="num">{x[6] === null ? "" : qty(x[6], 4)}</td><td className="num">{m(x[7])}</td></tr>)}</tbody>
            <tfoot><tr><th scope="row" colSpan={7} className="!pt-3 !text-platinum">Total</th><td className="num !pt-3 font-semibold">{m(i.total)} {unit(i.unit)}</td></tr></tfoot></table></div></details>
      ))}
    </section>
  );
}

function RiskTab({ p, r }: { p: Project; r: Result }) {
  const k = r.risk;
  if (!k) return <Older p={p} title="Riesgos" />;
  return (
    <div className="space-y-6">
      <div className="grid gap-6 xl:grid-cols-[minmax(0,1fr)_minmax(0,1.1fr)]">
        <section className="panel min-w-0 p-5 sm:p-6"><h2 className="mb-4">Matriz de riesgos</h2><RiskMatrix items={k.items} chance={k.chance} /></section>
        <section className="panel min-w-0 p-5 sm:p-6"><h2>Reserva sugerida</h2><p className="figure mt-2 text-4xl">{mxn(k.reserve)}</p><p className="mt-1">{`${(k.reserve_share * 100).toFixed(1)} % del presupuesto`}</p><p className="mt-3 text-ash">{k.note}</p></section>
      </div>
      <section className="panel min-w-0 p-5 sm:p-6"><h2 className="mb-2">Riesgos del proyecto</h2>
        <ol className="divide-y divide-seam">{k.items.map((x, i) => (
          <li key={x.id} className="grid gap-x-6 gap-y-2 py-4 md:grid-cols-[2rem_6rem_minmax(0,1fr)_10rem]">
            <span className="figure text-lg max-md:hidden">{i + 1}</span><span><span className={`inline-block min-w-20 px-2 py-0.5 text-center text-[0.92rem] ${HEAT[x.level]}`}>{RISK[x.level]}</span></span>
            <div className="min-w-0"><h3>{x.title}</h3><p className="text-ash">{x.cause}</p><p className="mt-2">{x.measure}</p><p className="mt-1 text-[0.92rem] text-ash">{x.basis} <span>{`Responsable: ${t(x.owner)}`}</span></p></div>
            <p className="tabular-nums md:text-right">{x.cost === null ? "Costo sin definir" : x.cost ? `+${mxn(x.cost)}` : "Sin costo adicional"}<span className="block text-ash">{x.days === null ? "Plazo sin definir" : x.days ? `+${qty(x.days, 0)} días` : "Sin atraso"}</span></p>
          </li>))}</ol></section>
    </div>
  );
}

function Cash({ r }: { r: Result }) {
  const c = r.cashflow;
  if (!c || !r.drawings.cash) return null; // a project saved by V8 has it once it is calculated again
  return (
    <section className="panel min-w-0 p-5 sm:p-6"><h2>Flujo de efectivo</h2>
      <p className="mb-1 mt-1">{`La semana de mayor gasto es la ${c.peak.n}, con ${mxn(c.peak.amount)}.`} {`La mitad del presupuesto se gasta en las primeras ${c.half} semanas.`}</p><p className="mb-4 max-w-[70ch] text-ash">{c.note}</p>
      <Drawing svg={r.drawings.cash} name="Flujo de efectivo" />
      <details className="mt-4"><summary className="min-h-9 cursor-pointer underline">Ver las semanas</summary><div className="overflow-x-auto" tabIndex={0} role="group" aria-label="Flujo de efectivo"><table className="data"><thead><tr><th scope="col" className="num">Semana</th><th scope="col" className="num">Gasto</th><th scope="col" className="num">Acumulado</th><th scope="col" className="num">Avance</th></tr></thead><tbody>{c.weeks.map((w) => <tr key={w.n}><td className="num">{w.n}</td><td className="num">{mxn(w.amount, true)}</td><td className="num">{mxn(w.cumulative, true)}</td><td className="num">{(w.share * 100).toFixed(1)} %</td></tr>)}</tbody></table></div></details>
    </section>
  );
}

function ScheduleTab({ p, r }: { p: Project; r: Result }) {
  const s = r.schedule, a = advance(p), weeks = Math.ceil(s.days / s.week), step = weeks > 40 ? 4 : 2;
  return (
    <section className="panel p-5 sm:p-6">
      <div className="mb-5 flex flex-wrap items-baseline justify-between gap-3"><h2>Programa de obra</h2><p><span className="figure text-2xl">{s.days}</span> días hábiles, {qty(s.weeks, 1)} semanas</p></div>
      <div aria-hidden className="mb-1 hidden grid-cols-[14rem_minmax(0,1fr)_13rem] gap-5 text-[0.85rem] text-ash lg:grid"><span /><span className="relative h-5">{Array.from({ length: Math.ceil(weeks / step) }, (_, i) => (100 * i * step * s.week) / s.days).filter((x) => x < 95).map((x, i) => <span key={i} className="absolute" style={{ left: `${x}%` }}>S{i * step + 1}</span>)}</span><span>Avance real</span></div>
      <ol>{s.activities.map((x) => {
        const v = p.progress[x.id] ?? 0;
        return (
          <li key={x.id} className="grid items-center gap-x-5 gap-y-1 border-t border-seam py-2.5 lg:grid-cols-[14rem_minmax(0,1fr)_13rem]">
            <span><b className="font-semibold">{x.name}</b><span className="block text-[0.9rem] text-ash">{x.days} {x.days === 1 ? "día" : "días"}{x.date_start ? `, desde el ${day(x.date_start)}` : `, desde el día ${x.start + 1}`}{x.critical ? ", crítica" : `, ${x.slack} de holgura`}</span></span>
            <span className="relative block h-6 bg-ledge/50"><span className={`absolute inset-y-0 ${x.critical ? "bg-fail/40" : "bg-edge/60"}`} style={{ left: `${(100 * x.start) / s.days}%`, width: `${(100 * x.days) / s.days}%` }}><span className={`block h-full ${x.critical ? "bg-fail" : "bg-volt-mark"}`} style={{ width: `${v}%` }} /></span></span>
            <label className="flex min-h-11 items-center gap-3"><span className="sr-only">Avance de {x.name}</span><input type="range" min={0} max={100} step={5} value={v} onChange={(e) => setProgress(p.id, x.id, +e.target.value)} className="min-w-0 flex-1" /><span className="w-12 text-right tabular-nums">{v} %</span></label>
          </li>
        );
      })}</ol>
      <div className="mt-5 flex flex-wrap items-baseline gap-x-8 gap-y-2 border-t border-seam pt-5"><p>Avance ponderado por costo <span className="figure ml-2 text-2xl">{(a.done * 100).toFixed(1)} %</span></p><p className="text-ash">Obra ejecutada por {mxn(a.earned)}</p>{a.planned !== null && <p className={a.done + 0.005 < a.planned ? "text-fail" : "text-ash"}>{a.done + 0.005 < a.planned ? `Atraso de ${((a.planned - a.done) * 100).toFixed(1)} puntos` : "En programa"}</p>}</div>
      <p className="mt-3 text-ash">Los días festivos no se descuentan. En rojo, la ruta crítica: un retraso ahí mueve la entrega.</p>
    </section>
  );
}

const FORMATS: [string, string, string, string][] = [["pdf", "PDF", "Memoria de cálculo", "Requisitos, plano, estructura, presupuesto, programa, comprobaciones y registro de cálculos."], ["docx", "DOCX", "Expediente técnico", "El mismo contenido en Word, para completarlo y firmarlo."], ["xlsx", "XLSX", "Presupuesto con fórmulas", "Cambias un precio y se recalculan las matrices y el total."], ["csv", "CSV", "Cantidades y precios", "Una fila por concepto."], ["takeoff", "PDF", "Generadores de obra", "Cada concepto con sus piezas, medidas y resultado, listo para firmar."], ["takeoff_csv", "CSV", "Generadores en tabla", "Una fila por renglón medido."], ["risk_matrix", "SVG", "Matriz de riesgos", "Probabilidad y efecto de cada riesgo, con su costo."], ["svg", "SVG", "Planta arquitectónica", "Con cotas y cajetín."], ["gantt", "SVG", "Programa de obra", "Barras con ruta crítica y holguras."], ["dxf", "DXF", "Planta para CAD", "Muros, vanos, textos y cotas por capas, en metros."], ["facades", "SVG", "Fachadas", "Cuatro fachadas con cotas y cajetín."], ["sections", "SVG", "Cortes", "Corte longitudinal y transversal, con cimentación."], ["elevations_dxf", "DXF", "Fachadas y cortes para CAD", "Los seis dibujos por capas, a escala real y en metros."], ["single_line", "SVG", "Diagrama unifilar", "De la acometida a cada circuito, con conductor y protección."], ["single_line_dxf", "DXF", "Unifilar para CAD", "El mismo diagrama para editarlo."], ["cashflow", "CSV", "Flujo de efectivo", "Gasto y acumulado por semana, con sus actividades."], ["cash_curve", "SVG", "Curva de gasto", "Barras por semana y línea de acumulado."], ["json", "JSON", "Datos completos", "Respaldo del proyecto. Se vuelve a abrir desde Proyectos."], ["zip", "ZIP", "Paquete completo", "Los dieciocho archivos anteriores y un manifiesto con sus huellas SHA-256."]];

function FilesTab({ p, r }: { p: Project; r: Result }) {
  const [busy, setBusy] = useState(""), [error, setError] = useState(""), [seal, setSeal] = useState<Seal | null>(null), [version, setVersion] = useState(p.version), [view, setView] = useState("");
  const get = async (f: string, v = version) => { setBusy(f + v); setError(""); setSeal(null); try { setSeal(await deliver(p.id, f, v)); } catch (e) { setError((e as Error).message); } finally { setBusy(""); } };
  const preview: Record<string, () => string> = { svg: () => r.drawings.plan, gantt: () => r.drawings.gantt, ...(r.drawings.cash && { facades: () => r.drawings.facades!, sections: () => r.drawings.sections!, single_line: () => r.drawings.single_line!, cash_curve: () => r.drawings.cash! }), csv: () => [["concepto", "unidad", "cantidad", "precio", "importe"].map(t).join(","), ...r.budget.items.slice(0, 12).map((i) => `"${t(i.text)}",${t(i.unit)},${i.quantity},${i.price},${i.amount}`), "…"].join("\n"), json: () => JSON.stringify({ spec: r.spec, summary: r.summary }, null, 2) };
  return (
    <div className="space-y-6">
      <section className="panel p-5 sm:p-6">
        <div className="mb-4 flex flex-wrap items-end justify-between gap-4"><div><h2>Entregables</h2><p className="mt-1 max-w-[62ch] text-ash">El servidor repite el proyecto, escribe el archivo, lo vuelve a abrir y solo lo entrega si coincide.</p></div>
          <div><label htmlFor="ver" className="mb-1 block text-ash">Versión</label><select id="ver" className="field !w-auto" value={version} onChange={(e) => setVersion(+e.target.value)}>{[...p.versions].reverse().map((v) => <option key={v.n} value={v.n}>{v.n}, {v.note.slice(0, 40)}</option>)}</select></div></div>
        {error && <div className="mb-4"><Problem>{error}</Problem></div>}{seal && <div className="mb-4"><Sealed s={seal} /></div>}
        <ul>{FORMATS.map(([f, ext, name, text]) => (
          <li key={f} className="border-t border-seam py-3.5"><div className="grid items-center gap-x-5 gap-y-2 sm:grid-cols-[4rem_minmax(0,1fr)_auto]"><b className="caps text-gold">{ext}</b><span><b className="font-semibold">{name}</b><span className="block text-ash">{text}</span></span>
            <span className="flex gap-2">{f in preview && version === p.version && <button className="btn btn-small" aria-expanded={view === f} onClick={() => setView(view === f ? "" : f)}>{view === f ? "Ocultar" : "Ver"}</button>}<button className="btn btn-small" disabled={!!busy} onClick={() => get(f)}><Icon name="download" className="size-4" />{busy === f + version ? "Preparando…" : "Descargar"}<span className="sr-only"> {name}</span></button></span></div>
            {view === f && <div className="mt-4">{preview[f]().startsWith("<svg") ? <Drawing svg={preview[f]()} name={name} /> : <pre translate="no" className="max-h-96 overflow-auto border border-seam bg-obsidian p-4 text-[0.88rem]" tabIndex={0}>{preview[f]()}</pre>}</div>}</li>
        ))}</ul>
      </section>
      <div className="grid gap-6 xl:grid-cols-2">
        <section className="panel min-w-0 p-5 sm:p-6"><h2 className="mb-3">Documentos generados</h2>{p.files.length ? <ul className="divide-y divide-seam">{p.files.slice(0, 20).map((f, i) => <li key={i} className="flex flex-wrap items-center justify-between gap-3 py-2.5"><span className="min-w-0 flex-1 basis-56 [overflow-wrap:anywhere]">{f.name}<span className="block text-[0.92rem] text-ash">{when(f.at / 1000)}, {qty(f.bytes / 1024, 0)} KB, {f.passed} de {f.of} comprobaciones, SHA-256 {f.sha256.slice(0, 12)}</span></span><button className="btn btn-small" disabled={!!busy} onClick={() => get(f.format, f.version)}>Regenerar</button></li>)}</ul> : <p className="text-ash">Aún no descargas ninguno.</p>}</section>
        <Versions p={p} />
      </div>
    </div>
  );
}

function Versions({ p }: { p: Project }) {
  return (
    <section className="panel min-w-0 p-5 sm:p-6"><h2 className="mb-3">Historial de versiones</h2>
      <ol className="divide-y divide-seam">{[...p.versions].reverse().map((v, i, all) => { const old = all[i + 1]; const d = old ? v.summary.total - old.summary.total : 0; return (
        <li key={v.n} className="flex flex-wrap items-center justify-between gap-3 py-2.5"><span className="min-w-0 flex-1 basis-56"><b className="font-semibold">Versión {v.n}</b> {v.note}<span className="block text-[0.92rem] text-ash">{when(v.at / 1000)}, {mxn(v.summary.total)}{d !== 0 && ` (${d > 0 ? "+" : "−"}${mxn(Math.abs(d))})`}, {v.summary.days} días</span></span>
          {v.n !== p.version ? <button className="btn btn-small" disabled={!!p.live} onClick={() => void runProject(p.id, { spec: v.spec, origins: v.origins, note: `Vuelve a la versión ${v.n}` })}>Restaurar</button> : <span className="text-gold">Actual</span>}</li>); })}</ol></section>
  );
}

function EditTab({ p, done }: { p: Project; done: () => void }) {
  const { options, error, reload } = useOptions(), [spec, setSpec] = useState<Spec>(p.spec), [origins, setOrigins] = useState(p.origins);
  if (error) return <Problem retry={reload}>{error}</Problem>;
  if (!options) return <Waiting />;
  const labels = { ...Object.fromEntries(Object.entries({ ...options.fields, ...options.choices }).map(([k, f]) => [k, f.label])), name: "Nombre", place: "Ubicación", start: "Inicio de obra" }, diff = difference(p.spec, spec, labels);
  return (
    <div className="space-y-6">
      <section className="panel p-5 sm:p-6"><h2 className="mb-5">Datos del proyecto</h2><ProjectForm options={options} spec={spec} origins={origins} change={(s, o) => { setSpec(s); setOrigins(o); }} /></section>
      <section className="panel min-w-0 p-5 sm:p-6"><h2>Precios</h2><p className="mb-3 mt-1 max-w-[70ch] text-ash">Los de partida son referencias, no cotizaciones. Escribe los tuyos y el presupuesto usará esos.</p><PriceTable options={options} spec={spec} change={setSpec} /></section>
      {p.error && <Problem>{p.error}</Problem>}
      <div className="sticky bottom-0 z-10 flex flex-wrap items-center gap-x-5 gap-y-2 border border-seam bg-slab px-5 py-3"><button className="btn btn-main" disabled={!diff || !!p.live} onClick={async () => { if (await runProject(p.id, { spec, origins, note: `Cambia: ${diff}`.slice(0, 120) })) done(); }}>{p.live ? "Calculando…" : "Calcular nueva versión"}</button><p className="min-w-0 flex-1 text-ash">{diff ? `Cambios: ${diff}` : "Sin cambios."}</p>{diff && <button className="btn" onClick={() => { setSpec(p.spec); setOrigins(p.origins); }}>Descartar</button>}</div>
    </div>
  );
}

export function Workspace({ id }: { id: string }) {
  const { projects, loaded, problem } = useProjects(), router = useRouter(), p = projects.find((x) => x.id === id), agents = useApi<{ agents: Agent[] }>("agents").data?.agents, { options } = useOptions();
  const [tab, setTab] = useState<Tab>("resumen"), [asking, setAsking] = useState(false), [trouble, setTrouble] = useState("");
  useEffect(() => { const read = () => { const h = location.hash.slice(1) as Tab; if (TABS.includes(h)) setTab(h); }; read(); window.addEventListener("hashchange", read); return () => window.removeEventListener("hashchange", read); }, []);
  const go = (t: Tab) => { setTab(t); history.replaceState(null, "", `#${t}`); document.getElementById("tabs")?.scrollIntoView({ block: "nearest" }); document.getElementById(`t-${t}`)?.scrollIntoView({ block: "nearest", inline: "center" }); };
  const far = p?.far && !p.live;
  useEffect(() => { if (far) void openFar(id); }, [far, id]);
  if (!loaded) return <div className="page"><h1>Proyecto</h1><Waiting>Abriendo el proyecto…</Waiting></div>;
  if (!p) return <div className="page"><h1>Proyecto no encontrado</h1><p className="mt-3 max-w-[60ch] text-ash">Los proyectos se guardan en el navegador donde se crearon. Si tienes su archivo JSON, ábrelo desde <Link href="/projects" className="underline">Proyectos</Link>.</p></div>;
  const r = p.result;
  if (!r) return <div className="page"><h1>{p.name}</h1>{p.live && options ? <div className="mt-6"><ProjectNet defs={options.tasks} tasks={p.live.tasks} handoffs={p.live.handoffs} calcs={[]} agents={agents} /></div> : <div className="mt-6"><Problem retry={() => void (p.far ? openFar(id) : runProject(id))}>{p.error ?? (p.far ? "Trayendo el proyecto de tu cuenta…" : "Este proyecto todavía no se ha calculado.")}</Problem></div>}</div>;
  const s = r.summary, a = advance(p);
  return (
    <div className="page !pt-0">
      <header className="pb-5 pt-6">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="min-w-0"><h1 className="[overflow-wrap:anywhere]">{p.name}</h1><p className="mt-1.5 text-ash">{r.spec.place || "Ubicación por definir"}. Anteproyecto sin validez para construir. Versión {p.version}, {when(p.versions.at(-1)!.at / 1000)}</p><Cloud p={p} /></div>
          <div className="flex flex-wrap gap-2"><button className="btn btn-small" onClick={() => go("editar")}>Editar</button><button className="btn btn-small" onClick={() => go("entregables")}>Descargar</button>
            {asking ? <><button className="btn btn-small !border-fail text-fail" onClick={() => void dropProject(id).then(() => router.push("/projects"), (e: Error) => { setAsking(false); setTrouble(e.message); })}>Borrar proyecto</button><button className="btn btn-small" onClick={() => setAsking(false)}>Cancelar</button></> : <button className="btn btn-small" onClick={() => setAsking(true)} aria-label="Borrar"><Icon name="trash" className="size-4" /></button>}</div>
        </div>
        <dl className="mt-4 grid grid-cols-2 gap-px border border-edge bg-edge sm:grid-cols-3 xl:grid-cols-6">{[["Costo sin IVA", mxn(s.total)], ["Por m²", mxn(s.per_m2)], ["Duración", `${s.days} días`], ["Avance real", `${(a.done * 100).toFixed(0)} %`], ["Comprobaciones", `${s.passed} de ${s.checks}`], ["Alertas", String(r.alerts.length)]].map(([k, v]) => <div key={k} className="bg-slab px-4 py-2.5"><dt className="text-[0.92rem] text-ash">{k}</dt><dd className="figure text-xl">{v}</dd></div>)}</dl>
      </header>
      <div className="xl:grid xl:grid-cols-[11.5rem_minmax(0,1fr)] xl:gap-x-8">
      <div id="tabs" className="tabs sticky top-16 z-20 -mx-[1.15rem] mb-6 overflow-x-auto border-b border-seam bg-obsidian px-[1.15rem] lg:-mx-8 lg:px-8 xl:top-16 xl:mx-0 xl:max-h-[calc(100dvh-4rem)] xl:overflow-y-auto xl:pt-3 xl:mb-0 xl:self-start xl:border-0 xl:px-0" role="tablist" aria-label="Partes del proyecto">
        <div className="flex xl:block">{GROUPS.map(([group, list]) => <div key={group} role="presentation" className="flex xl:mb-5 xl:block"><p aria-hidden className="border-b border-edge pb-1 text-[0.88rem] text-ash max-xl:hidden">{group}</p>{list.map(([k, name]) => <button key={k} role="tab" id={`t-${k}`} aria-selected={tab === k} aria-controls="tabpanel" tabIndex={tab === k ? 0 : -1} onClick={() => go(k)} onKeyDown={(e) => { const i = TABS.indexOf(tab), n = ["ArrowRight", "ArrowDown"].includes(e.key) ? i + 1 : ["ArrowLeft", "ArrowUp"].includes(e.key) ? i - 1 : -1; if (n >= 0 && n < TABS.length) { e.preventDefault(); go(TABS[n]); document.getElementById(`t-${TABS[n]}`)?.focus(); } }}
          className={`min-h-12 whitespace-nowrap border-b-[3px] px-3.5 xl:block xl:min-h-10 xl:w-full xl:border-b-0 xl:border-l-[3px] xl:px-3 xl:text-left ${tab === k ? "border-gold-mark font-semibold xl:bg-slab" : "border-transparent text-ash hover:text-platinum"}`}>{name}</button>)}</div>)}</div>
      </div>
      <div className="min-w-0">
      {(problem || trouble) && <div className="mb-5"><Problem>{problem || trouble}</Problem></div>}
      <Clash p={p} />
      <Moved p={p} />
      {p.error && tab !== "editar" && <div className="mb-5"><Problem>{p.error}</Problem></div>}
      <div role="tabpanel" id="tabpanel" aria-labelledby={`t-${tab}`}>
        {tab === "resumen" && <Overview p={p} r={r} go={go} />}
        {tab === "amon" && <Director p={p} />}
        {tab === "plano" && <PlanTab r={r} />}
        {tab === "calculos" && <div className="space-y-6"><CalcTab r={r} />{r.drawings.single_line && <section className="panel p-4 sm:p-6"><h2 className="mb-4">Diagrama unifilar</h2><Drawing svg={r.drawings.single_line} name="Diagrama unifilar" /><p className="mt-3 max-w-[70ch] text-ash">{r.single_line!.note}</p></section>}</div>}
        {tab === "presupuesto" && <div className="space-y-6"><BudgetTab r={r} /><Cash r={r} /></div>}
        {tab === "generadores" && <TakeoffTab p={p} r={r} />}
        {tab === "riesgos" && <RiskTab p={p} r={r} />}
        {tab === "programa" && <ScheduleTab p={p} r={r} />}
        {tab === "red" && options && <ProjectNet defs={options.tasks} tasks={p.live?.tasks ?? r.tasks} handoffs={p.live?.handoffs ?? r.handoffs} calcs={p.live ? [] : r.calcs} agents={agents} />}
        {tab === "escenarios" && <ScenarioLab p={p} />}
        {tab === "entregables" && <FilesTab key={p.version} p={p} r={r} />}
        {tab === "editar" && <EditTab key={p.version} p={p} done={() => go("resumen")} />}
      </div>
      </div>
      </div>
    </div>
  );
}

export const backup = (p: Project) => save(`horus-${p.name.toLowerCase().normalize("NFD").replace(/[^a-z0-9]+/g, "-").slice(0, 40)}.json`, JSON.stringify({ format: "horus-project/1", version: p.version, spec: p.spec, origins: p.origins, progress: p.progress }, null, 1));
