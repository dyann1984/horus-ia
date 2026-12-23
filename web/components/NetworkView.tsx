"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useMemo, useState, type FormEvent } from "react";
import type { Agent, Step } from "@/lib/api";
import { create, choose as openTalk, send, useTalks } from "@/lib/talks";
import { useApi } from "@/lib/useApi";
import { Problem } from "./Bits";
import { Icon } from "./Icon";
import { Orbit } from "./Orbit";
import { PHASE, Timeline } from "./Timeline";

const STATE = { ready: "Listo", needs_model: "Funciona en proyectos; en consultas necesita un modelo", degraded: "Con fallos" };
const PHASES = Object.keys(PHASE);

export function NetworkView() {
  const s = useTalks(), router = useRouter(), agents = useApi<{ agents: Agent[] }>("agents");
  const [ask, setAsk] = useState(""), [picked, setPicked] = useState<string | null>(null), [module, setModule] = useState<string | null>(null), [upto, setUpto] = useState<number | null>(null);
  const runs = useMemo(() => s.talks.flatMap((t) => t.turns.flatMap((x, i) => (x.who === "horus" && (x.steps.length || x.live || x.error) ? [{ key: `${t.id}:${i}`, talk: t.id, question: t.turns[i - 1]?.text ?? t.title, turn: x }] : [])))
    .sort((a, b) => b.turn.at - a.turn.at).slice(0, 15), [s.talks]);
  const run = runs.find((r) => r.key === picked) ?? runs[0], all = run?.turn.steps ?? [];
  // a repetition shows the recorded events again, one by one; the module that is speaking is lit
  const steps: Step[] = upto === null ? all : all.slice(0, upto + 1).map((x, i) => (i === upto ? { ...x, state: "running" } : x));
  useEffect(() => {
    if (upto === null) return;
    const t = setTimeout(() => setUpto(upto + 1 < all.length ? upto + 1 : null), 900);
    return () => clearTimeout(t);
  }, [upto, all.length]);
  const go = (e: FormEvent) => { e.preventDefault(); if (!ask.trim()) return; const id = create(); setPicked(null); setUpto(null); void send(id, ask); setAsk(""); };
  const info = agents.data?.agents.find((a) => a.id === module), reached = new Set(steps.map((x) => x.phase));
  const mine = module ? all.filter((x) => x.module === module || (module === "PTAH" && x.data?.calc)) : [];
  return (
    <>
      <form onSubmit={go} className="mt-6 flex max-w-[52rem] flex-wrap gap-2">
        <label htmlFor="net-ask" className="sr-only">Problema para la red</label>
        <input id="net-ask" className="field !w-auto min-w-0 flex-1 basis-64" value={ask} maxLength={8000} onChange={(e) => setAsk(e.target.value)} placeholder="Escribe un problema y mira quién trabaja" />
        <button className="btn btn-main" disabled={!ask.trim()}><Icon name="send" />Ejecutar</button>
      </form>
      {agents.error && <div className="mt-6"><Problem retry={agents.reload}>{agents.error}</Problem></div>}
      <div className="mt-6 grid items-start gap-6 xl:grid-cols-[minmax(0,1fr)_25rem]">
        <section className="panel min-w-0 p-3 sm:p-6">
          {run ? (
            <div className="flex flex-wrap items-center gap-2 px-1">
              <label htmlFor="run" className="sr-only">Ejecución</label>
              <select id="run" className="field !w-auto min-w-0 flex-1 basis-56" value={run.key} onChange={(e) => { setPicked(e.target.value); setUpto(null); }}>
                {runs.map((r) => <option key={r.key} value={r.key} translate="no">{r.question.slice(0, 90)}</option>)}
              </select>
              <button className="btn" disabled={run.turn.live || upto !== null || !all.length} onClick={() => setUpto(0)}><Icon name="play" />{upto === null ? "Repetir" : "Repitiendo…"}</button>
              <button className="btn" onClick={() => { void openTalk(run.talk); router.push("/consulta"); }}>Abrir conversación</button>
            </div>
          ) : <p className="px-1 text-ash">Sin ejecuciones en este navegador. Elige un módulo para ver qué hace y en qué estado está.</p>}
          <Orbit steps={steps} agents={agents.data?.agents} chosen={module} choose={(m) => setModule(m === module ? null : m)} />
          <ol className="mt-2 grid grid-cols-[repeat(auto-fit,minmax(6.6rem,1fr))] gap-x-3 gap-y-2 border-t border-seam pt-4" aria-label="Fases de la ejecución">
            {PHASES.map((p) => <li key={p} className={`border-t-2 pt-1.5 text-[0.9rem] ${reached.has(p) ? "border-gold text-platinum" : "border-seam text-ash"}`}>{PHASE[p]}{reached.has(p) && <span className="sr-only">, realizada</span>}</li>)}
          </ol>
          <p className="mt-4 flex flex-wrap gap-x-6 gap-y-1 text-[0.95rem] text-ash">
            <span><svg width="16" height="16" className="mr-1.5 inline" aria-hidden><circle cx="8" cy="8" r="5.5" fill="none" stroke="currentColor" strokeWidth="2" /></svg>Trabaja con modelo de lenguaje</span>
            <span><svg width="18" height="18" className="mr-1.5 inline" aria-hidden><path d="M9 2l7 7l-7 7l-7-7z" fill="none" stroke="currentColor" strokeWidth="2" /></svg>Herramienta determinista, no es un agente autónomo</span>
          </p>
        </section>
        <div className="min-w-0 space-y-6">
          {info && (
            <section className="panel p-5" aria-live="polite">
              <div className="flex items-start justify-between gap-3"><div><h2>{info.id}</h2><p className="text-ash">{info.area}</p></div><button className="btn btn-bare !px-2" aria-label="Cerrar módulo" onClick={() => setModule(null)}><Icon name="close" /></button></div>
              <p className="mt-3">{info.summary}</p>
              <p className="mt-3 text-ash">{info.kind === "model" ? "Trabaja con modelo de lenguaje." : "Determinista: la misma entrada da la misma salida."} {STATE[info.state]}{info.tools.length > 0 && `, ${info.checks_passed} de ${info.tools.length} calculadoras comprobadas`}.</p>
              {info.failures.length > 0 && <ul lang="en" className="mt-2 text-fail">{info.failures.map((f) => <li key={f}>{f}</li>)}</ul>}
              {mine.length > 0 && <div className="mt-4 border-t border-seam pt-4"><h3 className="mb-3">En esta ejecución</h3><Timeline steps={mine} answer={run?.turn.answer} open /></div>}
            </section>
          )}
          <section className="panel p-5">
            <h2 className="mb-4">{upto !== null ? "Repetición" : run?.turn.live ? "En curso" : "Registro de la ejecución"}</h2>
            {upto !== null && <p className="mb-4 text-ash">Son los eventos guardados, mostrados más despacio. No se ejecuta nada nuevo.</p>}
            {run?.turn.error && <div className="mb-4"><Problem>{run.turn.error}</Problem></div>}
            {steps.length ? <Timeline steps={steps} answer={run?.turn.answer} open /> : <p className="text-ash">Cada paso del servidor aparecerá aquí al ocurrir. <Link href="/consulta" className="underline">Empezar una conversación</Link></p>}
          </section>
        </div>
      </div>
    </>
  );
}
