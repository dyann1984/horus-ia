"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import demo from "@/lib/demo.json";
import { bootProjects, createProject, getDemo, getProject, mxn, runProject, useProjects, type Origin, type Plan2, type Spec } from "@/lib/projects";
import { Problem } from "./Bits";
import { Icon } from "./Icon";
import { Iso } from "./Iso";

const plan = demo.plan as unknown as Plan2, s = demo.summary;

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

export function Welcome() {
  const { projects } = useProjects(), open = useDemo(), mine = projects.filter((p) => !p.demo);
  return (
    <div>
      <section className="sheet relative border-b border-seam">
        <div className="mx-auto grid max-w-[92rem] items-center gap-x-6 px-5 pb-6 pt-9 sm:px-9 lg:min-h-[calc(100dvh-8.5rem)] lg:grid-cols-[minmax(0,1fr)_minmax(0,1.08fr)] lg:py-8">
          <div>
            <h1 className="caps !text-[clamp(3.6rem,2rem+7vw,7.6rem)] !font-bold !leading-[0.86] !tracking-[-0.03em]">HORUS<span className="mt-3 block !text-[clamp(1.13rem,0.6rem+1.75vw,2.12rem)] !font-medium !leading-none !tracking-[0.005em]">ENGINEERING INTELLIGENCE</span></h1>
            <p className="mt-6 max-w-[34ch] text-[clamp(1.15rem,1.05rem+0.5vw,1.45rem)] leading-snug">De una idea a un proyecto de ingeniería verificable.</p>
            <div className="mt-8 flex flex-wrap gap-3">
              <Link href="/projects/new" className="btn btn-main !min-h-12 !px-6">Iniciar proyecto</Link>
              <Link href="/projects" className="btn !min-h-12">Abrir proyecto existente</Link>
              <Link href="/spaces" className="btn !min-h-12">Explorar capacidades</Link>
            </div>
            {mine[0] && <p className="mt-6 text-ash">Último proyecto: <Link href={`/projects/${mine[0].id}`} className="text-platinum underline">{mine[0].name}</Link></p>}
          </div>
          <div className="min-w-0 max-lg:mt-4"><Iso plan={plan} footing={demo.footing} slab={demo.slab_cm / 100} height={560} controls={false} start={0.42} /></div>
        </div>
      </section>
      <section aria-labelledby="demo" className="border-b border-seam bg-slab">
        <div className="mx-auto grid max-w-[92rem] sm:grid-cols-2 lg:grid-cols-[1.7fr_1fr_1fr_1fr_auto]">
          <div className="border-seam px-5 py-5 sm:px-9 lg:border-r"><h2 id="demo" className="!text-lg">{demo.spec.name}</h2><p className="mt-1 text-ash">El modelo y estas cifras son su cálculo real.</p></div>
          {[[mxn(s.total), "sin IVA"], [`${s.days} días`, "hábiles de obra"], [`${s.passed} de ${s.checks}`, "comprobaciones correctas"]].map(([a, b]) => <p key={b} className="px-5 py-5 max-lg:py-2 sm:px-6 sm:max-lg:px-9 lg:border-r lg:border-seam"><span className="figure block text-2xl">{a}</span><span className="text-ash">{b}</span></p>)}
          <div className="grid place-items-center px-5 py-5 max-sm:place-items-stretch sm:px-7"><button className="btn w-full" onClick={open.go} disabled={open.busy}>{open.busy ? "Calculando…" : "Abrir demostración"}</button></div>
        </div>
        {open.error && <div className="mx-auto max-w-[92rem] px-5 pb-5 sm:px-9"><Problem retry={open.go}>{open.error}</Problem></div>}
      </section>
      <section className="mx-auto max-w-[92rem] px-5 py-14 sm:px-9">
        <h2 className="max-w-[26ch] !text-[clamp(1.5rem,1.2rem+1.2vw,2.2rem)]">Lo que hizo cada especialista en ese proyecto</h2>
        <ol className="mt-8 grid gap-x-10 lg:grid-cols-2">
          {demo.tasks.map((t) => (
            <li key={t.id} className="grid grid-cols-[7.5rem_minmax(0,1fr)] gap-x-4 border-t border-seam py-3.5 sm:grid-cols-[8.5rem_minmax(0,1fr)]"><span className="caps text-[0.95rem] text-gold">{t.agent}</span><span><b className="font-semibold">{t.title}</b><span className="block text-ash">{t.result}</span></span></li>
          ))}
        </ol>
        <p className="mt-9 max-w-[70ch] text-ash">HORUS entrega anteproyectos. Un Director Responsable de Obra y los ingenieros con cédula deben revisarlos y firmarlos antes de construir. <Link href="/command-center" className="underline">Ver el estado del sistema</Link></p>
      </section>
      <footer className="border-t border-seam px-5 py-6 sm:px-9"><p className="mx-auto flex max-w-[92rem] flex-wrap justify-between gap-3 text-ash"><span>HORUS IA. Engineer the Future.</span><span>Powered by ANURYX SYSTEMS</span></p></footer>
    </div>
  );
}
