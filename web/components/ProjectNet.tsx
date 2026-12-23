"use client";

import { useEffect, useMemo, useState } from "react";
import type { Agent } from "@/lib/api";
import { quantity, isQuantity, label } from "@/lib/format";
import type { Calc, Handoff, Task } from "@/lib/projects";
import { Icon } from "./Icon";
import { useWidth } from "./Diagram";

const STATE = { running: "Trabajando", done: "Terminada", warn: "Con avisos", failed: "Falló", waiting: "En espera" };
const INK = { running: "var(--color-volt)", done: "var(--color-gold-mark)", warn: "var(--color-platinum)", failed: "var(--color-fail)", waiting: "var(--color-edge)" };
const GATE: Record<string, string> = { PASS: "correcta", FAIL: "falla", UNKNOWN: "sin dato", "NOT APPLICABLE": "no aplica" };
const GATES: Record<string, string> = { "GATE 1": "Evidencia", "GATE 2": "Fórmulas", "GATE 3": "Física", "GATE 4": "Normas", "GATE 5": "Geometría", "GATE 6": "Archivos" };
type Def = { id: string; agent: string; title: string; after: string[]; tools: string[] };
const time = (ms: number | null) => (ms === null ? "" : ms < 1 ? "menos de 1 ms" : `${ms.toFixed(ms < 10 ? 1 : 0)} ms`);

/** The office at work: each box is a task that ran on the server, each line what one specialist handed to another. */
export function ProjectNet({ defs, tasks, handoffs, calcs, agents }: { defs: Def[]; tasks: Task[]; handoffs: Handoff[]; calcs: Calc[]; agents?: Agent[] }) {
  const [ref, w] = useWidth(), [on, setOn] = useState<string | null>(null), [upto, setUpto] = useState<number | null>(null);
  const done = [...tasks].sort((a, b) => defs.findIndex((d) => d.id === a.id) - defs.findIndex((d) => d.id === b.id));
  useEffect(() => { if (upto === null) return; const t = setTimeout(() => setUpto(upto + 1 < done.length ? upto + 1 : null), 750); return () => clearTimeout(t); }, [upto, done.length]);
  const rows = useMemo(() => {
    const depth: Record<string, number> = {};
    defs.forEach((d) => { depth[d.id] = d.after.length ? Math.max(...d.after.map((a) => depth[a])) + 1 : 0; });
    const out: Def[][] = []; defs.forEach((d) => (out[depth[d.id]] ??= []).push(d)); return out;
  }, [defs]);
  const slim = w < 480, small = Math.min(232, (w - 12) / 4 - (slim ? 6 : 12)), size = (n: number) => (n === 4 || slim ? small : Math.min(310, w - 8)), boxH = slim ? 46 : 58, gap = slim ? 30 : 34, h = rows.length * (boxH + gap) - gap + 8;
  const at: Record<string, [number, number, number]> = {};
  rows.forEach((r, i) => r.forEach((d, j) => { const step = w / r.length; at[d.id] = [r.length === 1 ? w / 2 : r.length === 4 ? small / 2 + 2 + (j * (w - small - 4)) / 3 : step * (j + 0.5), 4 + i * (boxH + gap), size(r.length)]; }));
  const visible = upto === null ? done : done.slice(0, upto + 1), state = (id: string) => { const i = visible.findIndex((t) => t.id === id); return i < 0 ? "waiting" : upto !== null && i === upto ? "running" : visible[i].state; };
  const def = defs.find((d) => d.id === on), task = tasks.find((t) => t.id === on), agent = agents?.find((a) => a.id === def?.agent), mine = calcs.filter((c) => c.task === on);
  const got = handoffs.filter((x) => x.to === on), gave = handoffs.filter((x) => x.from === on), name = (id: string) => { const d = defs.find((x) => x.id === id); return d ? `${d.agent}, ${d.title.toLowerCase()}` : id; };
  return (
    <div className="grid items-start gap-6 xl:grid-cols-[minmax(0,1fr)_25rem]">
      <section className="panel sheet min-w-0 p-4 sm:p-6">
        <div className="mb-5 flex flex-wrap items-center justify-between gap-3">
          <p className="text-ash" aria-live="polite">{upto !== null ? "Repetición del registro, más despacio. No se ejecuta nada nuevo." : tasks.length ? `${done.length} de ${defs.length} tareas, ${handoffs.length} entregas entre especialistas` : "Sin ejecución todavía."}</p>
          <button className="btn btn-small" disabled={!done.length || upto !== null} onClick={() => setUpto(0)}><Icon name="play" className="size-4" />Repetir</button>
        </div>
        <div ref={ref} className="w-full">{w > 200 && (
          <svg width={w} height={h} className="block" role="group" aria-label="Red de tareas del proyecto">
            {defs.flatMap((d) => d.after.map((a) => {
              const [x1, y1] = at[a], [x2, y2] = at[d.id], hot = on === a || on === d.id, live = state(d.id) !== "waiting" && state(a) !== "waiting", y = y1 + boxH;
              return <path key={a + d.id} d={`M${x1} ${y}V${y2 - gap / 2}H${x2}V${y2}`} fill="none" stroke={hot ? "var(--color-volt)" : live ? "var(--color-edge)" : "var(--color-seam)"} strokeWidth={hot ? 2.2 : 1.2} className={state(d.id) === "running" ? "signal" : undefined} />;
            }))}
            {defs.map((d) => {
              const [x, y, boxW] = at[d.id], s = state(d.id), t = tasks.find((q) => q.id === d.id);
              return (
                <g key={d.id} role="button" tabIndex={0} aria-pressed={on === d.id} aria-label={`${d.agent}: ${d.title}. ${STATE[s]}`} style={{ cursor: "pointer" }} onClick={() => setOn(on === d.id ? null : d.id)} onKeyDown={(e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); setOn(on === d.id ? null : d.id); } }}>
                  <rect x={x - boxW / 2} y={y} width={boxW} height={boxH} fill="var(--color-slab)" stroke={on === d.id ? "var(--color-volt)" : "var(--color-edge)"} strokeWidth={on === d.id ? 2 : 1} />
                  <rect x={x - boxW / 2} y={y} width="4" height={boxH} fill={INK[s]} className={s === "running" ? "node-run" : undefined} />
                  <text x={x - boxW / 2 + (slim ? 9 : 13)} y={y + (slim ? 19 : 23)} fontSize={slim ? 10.5 : 14} fontWeight="650" fill="var(--color-platinum)">{slim && d.agent === "HORUS CORE" ? "HORUS" : d.agent}</text>
                  {slim ? <text x={x - boxW / 2 + 9} y={y + 35} fontSize="10.5" fill="var(--color-ash)">{t?.ms != null ? `${t.ms.toFixed(1)} ms` : STATE[s]}</text>
                    : <foreignObject x={x - boxW / 2 + 13} y={y + 28} width={boxW - 18} height={26}><div style={{ fontSize: 12.5, lineHeight: 1.25, color: "var(--color-ash)", whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }}>{d.title}</div></foreignObject>}
                </g>
              );
            })}
          </svg>
        )}</div>
      </section>
      <section className="panel min-w-0 p-5" aria-live="polite">
        {!def ? <><h2 className="mb-3">Registro</h2>{done.length ? <ol className="divide-y divide-seam">{visible.map((t) => (
          <li key={t.id}><button onClick={() => setOn(t.id)} className="w-full py-2.5 text-left hover:text-gold"><span className="flex justify-between gap-3"><b className="font-semibold">{t.agent}</b><span className="text-[0.9rem] tabular-nums text-ash">{time(t.ms)}</span></span><span className="block text-[0.95rem] text-ash">{t.result || STATE[t.state]}</span></button></li>
        ))}</ol> : <p className="text-ash">Al calcular el proyecto, cada tarea aparece aquí cuando el servidor la termina.</p>}</> : (
          <>
            <div className="flex items-start justify-between gap-3"><div><h2>{def.agent}</h2><p className="text-ash">{agent?.area}</p></div><button className="btn btn-bare !px-2" aria-label="Volver al registro" onClick={() => setOn(null)}><Icon name="close" /></button></div>
            <p className="mt-3 font-semibold">{def.title}</p>
            <p className="mt-1">{task?.result || STATE[state(def.id)]}</p>
            <dl className="mt-4 divide-y divide-seam border-y border-seam text-[0.95rem]">
              {[["Estado", STATE[state(def.id)]], ["Duración", task ? time(task.ms) : "—"], ["Depende de", def.after.map(name).join("; ") || "Nada"], ["Herramientas", def.tools.join(", ")]].map(([a, b]) => <div key={a} className="grid grid-cols-[7rem_minmax(0,1fr)] gap-3 py-2"><dt className="text-ash">{a}</dt><dd className="[overflow-wrap:anywhere]">{b}</dd></div>)}
            </dl>
            {got.length > 0 && <><h3 className="mb-1 mt-5">Recibió</h3><ul className="space-y-1.5 text-[0.95rem]">{got.map((x, i) => <li key={i}>{x.what}<span className="block text-ash">de {name(x.from)}</span></li>)}</ul></>}
            {gave.length > 0 && <><h3 className="mb-1 mt-5">Entregó</h3><ul className="space-y-1.5 text-[0.95rem]">{gave.map((x, i) => <li key={i}>{x.what}<span className="block text-ash">a {name(x.to)}</span></li>)}</ul></>}
            {mine.length > 0 && <><h3 className="mb-1 mt-5">Cálculos revisados por AEGIS</h3>{mine.slice(0, 30).map((c) => <CalcRow key={c.id} c={c} />)}</>}
          </>
        )}
      </section>
    </div>
  );
}

export function CalcRow({ c }: { c: Calc }) {
  const out = Object.entries(c.outputs).filter(([, v]) => isQuantity(v)).slice(0, 8);
  return (
    <details className="border-b border-seam text-[0.95rem]">
      <summary className="min-h-11 py-2.5">{c.purpose}</summary>
      <div className="space-y-2 pb-4 pl-4">
        {out.length > 0 && <dl className="grid grid-cols-[auto_1fr] gap-x-4">{out.map(([k, v]) => <div key={k} className="contents"><dt className="text-ash">{label(k, "", c.calc)}</dt><dd className="tabular-nums">{isQuantity(v) && quantity(v)}</dd></div>)}</dl>}
        <p lang="en" className="text-ash [overflow-wrap:anywhere]">{c.formula}</p>
        <p>{Object.entries(c.gates).map(([k, v]) => `${GATES[k.slice(0, 6)]}: ${GATE[v]}`).join(". ")}.</p>
        <p lang="en" className="text-ash [overflow-wrap:anywhere]">{c.references.join("; ")}</p>
      </div>
    </details>
  );
}
