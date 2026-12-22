"use client";

import Link from "next/link";
import { useState, type FormEvent } from "react";
import { api, type Agent, type Calculator, type Plan } from "@/lib/api";
import { useApi } from "@/lib/useApi";
import { Problem, Waiting } from "./Bits";

/** Position of each agent in the drawing (percent of width and height). The columns are the real order of work. */
const AT: Record<string, [number, number]> = {
  "HORUS CORE": [9, 50], ORACLE: [30, 14], THEMIS: [30, 50], THOTH: [30, 86],
  ATLAS: [54, 8], IMHOTEP: [54, 25], TESLA: [54, 42], VULCAN: [54, 58], MIDAS: [54, 75], DAEDALUS: [54, 92],
  AEGIS: [76, 50], OSIRIS: [93, 50],
};
const PREP = ["ORACLE", "THEMIS", "THOTH"], WORK = ["ATLAS", "IMHOTEP", "TESLA", "VULCAN", "MIDAS", "DAEDALUS"];
const LINKS: [string, string][] = [
  ...PREP.map((p): [string, string] => ["HORUS CORE", p]), ...PREP.flatMap((p) => WORK.map((w): [string, string] => [p, w])),
  ...WORK.map((w): [string, string] => [w, "AEGIS"]), ["AEGIS", "OSIRIS"],
];
const STATE = { ready: "Listo", needs_model: "Necesita un modelo", degraded: "Con fallos" };
const ALWAYS = new Set(["HORUS CORE", "AEGIS", "OSIRIS"]);

export function Network() {
  const agents = useApi<{ agents: Agent[] }>("agents"), tools = useApi<{ calculators: Calculator[] }>("tools");
  const [sel, setSel] = useState("ATLAS");
  const [text, setText] = useState("Diseñar una viga de acero y calcular su costo por metro");
  const [plan, setPlan] = useState<Plan | null>(null);
  const [error, setError] = useState("");
  if (agents.error) return <Problem retry={agents.reload}>{agents.error}</Problem>;
  if (!agents.data) return <Waiting>Ejecutando las calculadoras de cada agente…</Waiting>;
  const by = Object.fromEntries(agents.data.agents.map((a) => [a.id, a])), a = by[sel];
  const lit = (id: string) => !plan || ALWAYS.has(id) || plan.agents.includes(id);
  const ask = async (e: FormEvent) => {
    e.preventDefault(); setError("");
    try {
      const p = await api<Plan>("plan", { problem: text });
      setPlan(p);
      const first = p.agents.find((x) => WORK.includes(x));
      if (first) setSel(first);
    } catch (err) { setError((err as Error).message); }
  };
  return (
    <>
      <form onSubmit={ask} className="mb-8 flex flex-wrap items-end gap-2">
        <div className="min-w-0 flex-1 basis-80">
          <label htmlFor="who" className="mb-1 block">¿Quién atendería este problema?</label>
          <input id="who" className="field" maxLength={2000} value={text} onChange={(e) => setText(e.target.value)} />
        </div>
        <button className="btn btn-main" disabled={!text.trim()}>Mostrar agentes</button>
        {plan && <button type="button" className="btn" onClick={() => setPlan(null)}>Ver todos</button>}
      </form>
      {error && <div className="mb-6"><Problem>{error}</Problem></div>}
      <div className="grid gap-10 lg:grid-cols-[minmax(0,1fr)_20rem]">
        <div className="relative md:h-[34rem]">
          <svg className="absolute inset-0 hidden h-full w-full md:block" viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden>
            {LINKS.map(([p, q]) => {
              const [x1, y1] = AT[p], [x2, y2] = AT[q], m = (x1 + x2) / 2, near = p === sel || q === sel, on = lit(p) && lit(q);
              return <path key={p + q} d={`M${x1} ${y1} C${m} ${y1} ${m} ${y2} ${x2} ${y2}`} fill="none" vectorEffect="non-scaling-stroke"
                stroke={near && on ? "var(--color-gold)" : "#565c67"} strokeWidth={near && on ? 1.75 : 1} opacity={on ? (near ? 1 : 0.55) : 0.12} />;
            })}
          </svg>
          <ul className="grid grid-cols-2 gap-2 md:block">
            {Object.entries(AT).map(([id, [x, y]]) => (
              <li key={id} className="md:absolute md:-translate-x-1/2 md:-translate-y-1/2" style={{ left: `${x}%`, top: `${y}%` }}>
                <button aria-pressed={sel === id} onClick={() => setSel(id)}
                  className={`flex min-h-11 w-full items-center gap-2 border bg-obsidian px-3 font-semibold hover:border-ash aria-pressed:border-gold aria-pressed:bg-ledge md:whitespace-nowrap ${lit(id) ? "border-[#565c67]" : "border-seam text-[#8d939d]"}`}>
                  <span aria-hidden className={by[id].state === "ready" ? "text-gold" : by[id].state === "degraded" ? "text-fail" : "text-ash"}>{by[id].state === "ready" ? "●" : by[id].state === "degraded" ? "✕" : "○"}</span>
                  {id}<span className="sr-only">, {STATE[by[id].state]}</span>
                </button>
              </li>
            ))}
          </ul>
        </div>
        <section aria-live="polite" className="lg:border-l lg:border-seam lg:pl-8">
          <h2>{a.id}</h2>
          <p className="text-ash">{a.area}</p>
          <p className="mt-4">{a.summary}</p>
          <p className="mt-4">{STATE[a.state]}{a.tools.length ? `: ${a.checks_passed} de ${a.tools.length} calculadoras comprobadas.` : "."}</p>
          <p className="mt-1 text-ash">{a.kind === "model" ? "Es un papel que asume el modelo de lenguaje." : "Es código determinista. Funciona sin modelo."}</p>
          {a.failures.map((f) => <Problem key={f}>{f}</Problem>)}
          {a.tools.length > 0 && tools.data && (
            <ul className="mt-5 border-t border-seam">
              {a.tools.map((t) => (
                <li key={t} className="border-b border-seam">
                  <Link href={`/lab?calc=${t}`} className="flex min-h-11 items-center justify-between no-underline hover:text-gold">{tools.data!.calculators.find((c) => c.id === t)?.title ?? t}<span aria-hidden className="text-gold">→</span></Link>
                </li>
              ))}
            </ul>
          )}
        </section>
      </div>
    </>
  );
}
