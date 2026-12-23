"use client";

import type { Answer, Gates, Step } from "@/lib/api";
import { duration, isQuantity, label, quantity } from "@/lib/format";
import { GateList } from "./Gates";

export const PHASE: Record<string, string> = {
  receive: "Recepción", classify: "Clasificación", select: "Selección", reason: "Razonamiento", work: "Trabajo", consult: "Consulta", verify: "Verificación", answer: "Respuesta",
};
const MARK = { running: "◌", done: "✓", warn: "!", failed: "✕" }, TONE = { running: "text-volt", done: "text-gold", warn: "text-platinum", failed: "text-fail" };
const SAID = { running: "En curso", done: "Terminado", warn: "Con avisos", failed: "Falló" };

/** What a step left behind, from its own data and the answer it belongs to. */
function Trail({ s, answer }: { s: Step; answer?: Answer }) {
  const d = s.data ?? {}, card = typeof d.card === "number" ? answer?.cards[d.card] : undefined;
  const hits = (d.hits as { path: string; lines: string }[] | undefined) ?? [], missing = (d.untraced as string[] | undefined) ?? [];
  if (d.gates && card) return <GateList gates={card.aegis.gates as Gates} detail />;
  if (card) {
    const out = Object.entries(card.result.outputs).filter(([, v]) => isQuantity(v));
    return <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1">{out.map(([k, v]) => <div key={k} className="contents"><dt className="text-ash">{label(k, "", card.calc)}</dt><dd className="tabular-nums">{isQuantity(v) && quantity(v)}</dd></div>)}</dl>;
  }
  if (hits.length) return <ul className="space-y-1">{hits.map((h, i) => <li key={i} className="[overflow-wrap:anywhere]">{h.path}, líneas {h.lines}</li>)}</ul>;
  if (missing.length) return <p>Sin respaldo: {missing.join("; ")}</p>;
  if (Array.isArray(d.agents)) return <p>Equipo: {(d.agents as string[]).join(", ")}</p>;
  return null;
}

export function Timeline({ steps, answer, open = false }: { steps: Step[]; answer?: Answer; open?: boolean }) {
  return (
    <ol className="relative">
      {steps.map((s, i) => {
        const trail = open ? <Trail s={s} answer={answer} /> : null, has = open && s.data && (s.data.card !== undefined || s.data.hits || (s.data.untraced as unknown[] | undefined)?.length || s.data.agents);
        const head = (
          <span className="flex min-w-0 flex-1 flex-wrap items-baseline justify-between gap-x-3">
            <span className="min-w-0"><b className="font-semibold">{s.title}</b> <span className="text-[0.92rem] text-ash">{s.module}</span></span>
            <span className="text-[0.88rem] tabular-nums text-ash">{s.ms === null ? "" : s.ms < 1 ? "<1 ms" : duration(s.ms)}</span>
            {s.detail && <span className="w-full text-[0.95rem] text-ash [overflow-wrap:anywhere]">{s.detail}</span>}
          </span>
        );
        return (
          <li key={s.id} className="arrive relative flex gap-3 pb-4">
            {i < steps.length - 1 && <span aria-hidden className="absolute bottom-0 left-[0.72rem] top-6 w-px bg-seam" />}
            <span className={`cut z-10 mt-0.5 grid size-6 shrink-0 place-items-center border border-current bg-obsidian text-[0.8rem] font-bold ${TONE[s.state]} ${s.state === "running" ? "node-run" : ""}`}><span aria-hidden>{MARK[s.state]}</span><span className="sr-only">{SAID[s.state]}: </span></span>
            {has ? <details className="min-w-0 flex-1"><summary className="flex list-none gap-2">{head}<span aria-hidden className="text-ash">+</span></summary><div className="mt-2 border-l border-seam pl-3 text-[0.95rem]">{trail}</div></details> : head}
          </li>
        );
      })}
    </ol>
  );
}
