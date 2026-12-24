"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState, type FormEvent } from "react";
import type { BeamDrawing } from "@/lib/api";
import demo from "@/lib/demo.json";
import { bootProjects, createProject, getDemo, getProject, mxn, runProject, useProjects, type Origin, type Plan2, type Risk, type Spec } from "@/lib/projects";
import { Problem } from "./Bits";
import { Chapters, Flow, Frame, HEAT, LEVEL } from "./Charts";
import { Beam } from "./Diagram";
import { Iso } from "./Iso";

const plan = demo.plan as unknown as Plan2, s = demo.summary, risks = demo.risks as unknown as Risk[];

/** Opens the demonstration, which is calculated again on the server like any other project. */
export function useDemo() {
  const router = useRouter(), [busy, setBusy] = useState(false), [error, setError] = useState("");
  const go = async () => {
    setBusy(true); setError("");
    await bootProjects(); // it may be saved already
    const old = getDemo();
    if (old?.result) { setBusy(false); return router.push(`/projects/${old.id}`); }
    const id = old?.id ?? createProject(demo.spec as unknown as Spec, demo.origins as Record<string, Origin>, demo.text, true);
    if (await runProject(id, { spec: demo.spec as unknown as Spec, origins: demo.origins as Record<string, Origin> })) router.push(`/projects/${id}`);
    else setError(getProject(id)?.error ?? "No se pudo abrir la demostración.");
    setBusy(false);
  };
  return { go, busy, error };
}

function Ask() {
  const router = useRouter(), [text, setText] = useState("");
  const go = (e: FormEvent) => { e.preventDefault(); try { sessionStorage.setItem("horus-brief", text.trim()); } catch { /* it is written again there */ } router.push("/projects/new"); };
  return (
    <form onSubmit={go} className="mt-7">
      <label htmlFor="work" className="mb-2 block font-semibold">¿Qué vas a construir?</label>
      <textarea id="work" rows={3} maxLength={6000} className="field !text-[1.05rem]" value={text} onChange={(e) => setText(e.target.value)} placeholder="Superficie, niveles, recámaras, terreno, ciudad, presupuesto…" />
      <div className="mt-3 flex flex-wrap items-center gap-3"><button className="btn btn-main !min-h-12 !px-6">Iniciar proyecto</button><Link href="/projects" className="btn !min-h-12">Abrir proyecto existente</Link></div>
    </form>
  );
}

export function Welcome() {
  const { projects } = useProjects(), open = useDemo(), mine = projects.find((p) => !p.demo);
  return (
    <div className="page !pt-6 lg:!pt-9">
      <section className="grid items-center gap-x-12 gap-y-9 lg:grid-cols-[minmax(0,5fr)_minmax(0,7fr)]">
        <div>
          <h1 className="!text-[clamp(2.1rem,1.5rem+2.4vw,3.5rem)] !leading-[1.04]">De una idea a un proyecto de ingeniería verificable</h1>
          <p className="mt-5 max-w-[52ch] text-[1.1rem] text-ash">Describe la obra. HORUS dibuja el anteproyecto, revisa la estructura, mide cada muro y calcula presupuesto, programa y riesgos. Cada cifra muestra su fórmula y su comprobación.</p>
          <Ask />
          {mine && <p className="mt-5 text-ash">Último proyecto: <Link href={`/projects/${mine.id}`} className="text-platinum underline">{mine.name}</Link></p>}
        </div>
        <Frame stamp={
          <div className="stamp grid sm:grid-cols-[1.5fr_1fr_0.8fr_auto] [&>*]:px-4 [&>*]:py-3">
            <div className="sm:border-r"><h2 id="demo" className="!text-base">{demo.spec.name}</h2><p className="text-[0.9rem] text-ash">El modelo y estas cifras son su cálculo real.</p></div>
            {[[mxn(s.total), "sin IVA"], [`${s.days} días`, "hábiles de obra"]].map(([a, b]) => <p key={b} className="sm:border-r max-sm:!py-1"><span className="figure block text-xl">{a}</span><span className="text-[0.9rem] text-ash">{b}</span></p>)}
            <div className="grid place-items-center"><button className="btn btn-small w-full" onClick={open.go} disabled={open.busy}>{open.busy ? "Calculando…" : "Abrir demostración"}</button></div>
          </div>}>
          <Iso plan={plan} footing={demo.footing} slab={demo.slab_cm / 100} height={470} controls={false} start={0.42} />
        </Frame>
      </section>
      {open.error && <div className="mt-5"><Problem retry={open.go}>{open.error}</Problem></div>}

      <section className="mt-16">
        <h2 className="!text-[1.7rem]">Lo que recibes de esa misma obra</h2>
        <div className="mt-6 grid gap-x-12 gap-y-12 lg:grid-cols-2">
          <div><h3 className="border-b-[1.5px] border-platinum pb-2">Presupuesto por capítulo</h3><p className="mb-4 mt-2 text-ash">{demo.items} conceptos medidos en {demo.lines} renglones de generador, con matriz de precio unitario.</p><Chapters list={demo.chapters} limit={7} /></div>
          <div><h3 className="border-b-[1.5px] border-platinum pb-2">Flujo de efectivo</h3><p className="mb-4 mt-2 text-ash">Cuánto dinero pide la obra cada semana, según el programa.</p><Flow weeks={demo.weeks} high={300} /></div>
          <div className="min-w-0"><h3 className="border-b-[1.5px] border-platinum pb-2">Cargas, cortante, momento y deformada</h3><p className="mb-4 mt-2 text-ash">Viga de 5 m resuelta con elementos finitos y comprobada con una segunda ruta.</p><Beam d={demo.beam as unknown as BeamDrawing} /></div>
          <div><h3 className="border-b-[1.5px] border-platinum pb-2">Riesgos con su costo</h3><p className="mb-2 mt-2 text-ash">Cada efecto sale de volver a calcular el proyecto con ese cambio.</p>
            <ul className="divide-y divide-seam">{risks.map((r) => <li key={r.title} className="grid grid-cols-[5.2rem_minmax(0,1fr)_auto] items-center gap-3 py-2.5"><span className={`px-2 py-0.5 text-center text-[0.88rem] ${HEAT[r.level]}`}>{LEVEL[r.level]}</span><span>{r.title}</span><span className="text-right tabular-nums">{r.cost === null ? <span className="text-ash">Falta el estudio</span> : r.cost ? `+${mxn(r.cost)}` : <span className="text-ash">Sin costo adicional</span>}</span></li>)}</ul>
            <p className="mt-3 flex justify-between gap-4 border-t-[1.5px] border-platinum pt-3 font-semibold"><span>Reserva sugerida</span><span className="tabular-nums">{mxn(demo.reserve)}</span></p></div>
        </div>
      </section>

      <section className="mt-16">
        <h2 className="!text-[1.7rem]">Lo que hizo cada especialista en ese proyecto</h2>
        <ol className="mt-5 grid gap-x-12 lg:grid-cols-2">
          {demo.tasks.map((t) => (
            <li key={t.id} className="grid grid-cols-[7rem_minmax(0,1fr)] gap-x-4 border-t border-seam py-3"><span className="caps text-volt">{t.agent}</span><span><b className="font-semibold">{t.title}</b><span className="block text-ash">{t.result}</span></span></li>
          ))}
        </ol>
      </section>
      <footer className="mt-14 border-t-[1.5px] border-platinum pt-5">
        <p className="max-w-[78ch] text-ash">HORUS entrega anteproyectos. Un Director Responsable de Obra y los ingenieros con cédula deben revisarlos y firmarlos antes de construir.</p>
        <p className="mt-4 flex flex-wrap justify-between gap-3 text-ash"><span translate="no">HORUS IA, ANURYX SYSTEMS</span><Link href="/command-center" className="underline">Ver el estado del sistema</Link></p>
      </footer>
    </div>
  );
}
