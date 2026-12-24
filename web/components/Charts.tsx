"use client";

import { useState, type ReactNode } from "react";
import { mxn, type Risk } from "@/lib/projects";
import { useWidth } from "./Diagram";

export type Week = { n: number; amount: number; cumulative: number; share: number };

export function Bar({ value, of = 1, color = "bg-volt-mark" }: { value: number; of?: number; color?: string }) {
  return <span aria-hidden className="block h-2 w-full bg-ledge"><span className={`block h-full ${color}`} style={{ width: `${Math.min(100, (100 * value) / (of || 1))}%` }} /></span>;
}

/** What each chapter costs. The first one is the longest. */
export function Chapters({ list, limit = 20 }: { list: { name: string; amount: number; share: number }[]; limit?: number }) {
  const top = Math.max(...list.map((c) => c.share), 1e-9);
  return (
    <ul className="space-y-2.5">{list.slice(0, limit).map((c) => (
      <li key={c.name}><span className="mb-1 flex justify-between gap-4 text-[0.95rem]"><span>{c.name}</span><span className="whitespace-nowrap tabular-nums">{mxn(c.amount)}<span className="ml-2 inline-block w-14 text-right text-ash">{(c.share * 100).toFixed(1)} %</span></span></span><Bar value={c.share} of={top} /></li>
    ))}</ul>
  );
}

/** Money of each week below and its running total above: the same weeks, each amount on its own axis. */
export function Flow({ weeks, high = 230 }: { weeks: Week[]; high?: number }) {
  const [ref, w] = useWidth(), [on, setOn] = useState<number | null>(null), L = 4, R = 4, a = high * 0.5, b = high - a - 46, step = (w - L - R) / weeks.length;
  const total = weeks.at(-1)?.cumulative ?? 0, most = Math.max(...weeks.map((x) => x.amount), 1), peak = weeks.findIndex((x) => x.amount === most), X = (i: number) => L + i * step, Y = (v: number) => 20 + (1 - v / total) * (a - 20), low = high - 20, Z = (v: number) => low - (v / most) * b;
  const line = weeks.map((x, i) => `L${X(i + 1).toFixed(1)} ${Y(x.cumulative).toFixed(1)}`).join(""), now = weeks[on ?? peak];
  return (
    <div>
      <p className="mb-1 flex flex-wrap justify-between gap-x-5 text-[0.95rem] tabular-nums"><span className="text-ash">{on === null ? `Mayor gasto: semana ${now.n}` : `Semana ${now.n}`}</span><span>{mxn(now.amount)} <span className="text-ash">{`acumulado ${mxn(now.cumulative)}`}</span></span></p>
      <div ref={ref}>{w > 0 && (
        <svg width={w} height={high} role="img" aria-label={`Gasto de ${weeks.length} semanas, ${mxn(total)} en total`} className="block touch-pan-y" onPointerLeave={() => setOn(null)} onPointerMove={(e) => setOn(Math.min(weeks.length - 1, Math.max(0, Math.floor((e.clientX - e.currentTarget.getBoundingClientRect().left - L) / step))))}>
          <text x={L} y={13} fontSize="12.5" fill="var(--color-ash)">Acumulado</text><text x={L} y={a + 20} fontSize="12.5" fill="var(--color-ash)">Por semana</text>
          <path d={`M${L} ${a}${line}V${a}Z`} fill="var(--color-gold-mark)" opacity="0.18" /><path d={`M${L} ${a}${line}`} fill="none" stroke="var(--color-gold-mark)" strokeWidth="2.2" strokeLinejoin="round" />
          <path d={`M${L} ${a}H${w - R}M${L} ${low}H${w - R}`} stroke="var(--color-edge)" />
          {weeks.map((x, i) => <rect key={x.n} x={X(i) + Math.min(1.5, step * 0.12)} width={Math.max(1, step - Math.min(3, step * 0.24))} y={Z(x.amount)} height={low - Z(x.amount)} fill="var(--color-volt-mark)" opacity={on === null || on === i ? 1 : 0.4} />)}
          {on !== null && <circle cx={X(on + 1)} cy={Y(now.cumulative)} r="4.5" fill="var(--color-gold-mark)" stroke="var(--color-slab)" strokeWidth="2" />}
          {weeks.map((x, i) => (i === 0 || (i + 1) % (weeks.length > 32 ? 8 : 4) === 0) && <text key={x.n} x={X(i) + step / 2} y={high - 4} fontSize="12" textAnchor="middle" fill="var(--color-ash)">{x.n}</text>)}
        </svg>)}</div>
    </div>
  );
}

export const HEAT: Record<Risk["level"], string> = { bajo: "bg-ledge", medio: "bg-gold-mark/30", alto: "bg-fail/35", "crítico": "bg-fail text-slab" };
export const LEVEL: Record<Risk["level"], string> = { bajo: "Bajo", medio: "Medio", alto: "Alto", "crítico": "Crítico" };
const levelOf = (score: number): Risk["level"] => (score >= 20 ? "crítico" : score >= 10 ? "alto" : score >= 5 ? "medio" : "bajo");

/** Probability upwards, effect to the right. Each number is a risk of the list beside it. */
export function RiskMatrix({ items, chance }: { items: Pick<Risk, "chance" | "impact" | "title">[]; chance?: Record<string, number> }) {
  return (
    <div role="img" aria-label={`Matriz de ${items.length} riesgos por probabilidad y efecto`}>
      <p aria-hidden className="mb-2 text-[0.9rem] text-ash">Probabilidad</p>
      <div aria-hidden className="grid grid-cols-[2.6rem_repeat(5,minmax(0,1fr))] gap-[2px] text-center">
        {[5, 4, 3, 2, 1].map((c) => [
          <span key={c} className="grid place-items-center pr-1 text-[0.85rem] tabular-nums text-ash">{chance ? `${Math.round((chance[c] ?? 0) * 100)} %` : c}</span>,
          ...[1, 2, 3, 4, 5].map((e) => <span key={`${c}${e}`} className={`figure grid aspect-[1.5] place-items-center ${HEAT[levelOf(c * e)]}`}>{items.map((x, i) => (x.chance === c && x.impact === e ? i + 1 : 0)).filter(Boolean).join(", ")}</span>),
        ])}
        <span />{[1, 2, 3, 4, 5].map((e) => <span key={e} className="pt-1 text-[0.85rem] tabular-nums text-ash">{e}</span>)}
      </div>
      <p aria-hidden className="mt-1 text-right text-[0.9rem] text-ash">Efecto en costo o plazo</p>
    </div>
  );
}

const UP = [1, 2, 3, 4, 5, 6, 7, 8], SIDE = ["A", "B", "C", "D", "E", "F"];
/** A drawing sheet: the references of the margin outside and the title block below. */
export function Frame({ children, stamp }: { children: ReactNode; stamp: ReactNode }) {
  return (
    <div className="frame">
      <span aria-hidden className="frame-ref inset-x-5 top-1.5">{UP.map((n) => <i key={n} className="not-italic">{n}</i>)}</span>
      <span aria-hidden className="frame-ref inset-y-5 left-1.5 flex-col">{SIDE.map((n) => <i key={n} className="not-italic">{n}</i>)}</span>
      <div className="frame-in">{children}<div className="border-t-[1.5px] border-platinum">{stamp}</div></div>
    </div>
  );
}
