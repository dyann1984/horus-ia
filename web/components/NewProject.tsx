"use client";

import { useRouter } from "next/navigation";
import { t } from "@/i18n/core";
import { useEffect, useState, type FormEvent } from "react";
import { api } from "@/lib/api";
import { createProject, dropProject, getProject, runProject, useProjects, type Origin, type Spec } from "@/lib/projects";
import { Problem, Waiting } from "./Bits";
import { ProjectForm, useOptions } from "./ProjectForm";
import { ProjectNet } from "./ProjectNet";
import { useDemo } from "./Welcome";

type Brief = { supported: boolean; kind: string; said: Record<string, unknown>; spec: Spec | null; questions: { key: string; question: string; label: string }[]; notes: string[] };
const EXAMPLES = ["Necesito construir una vivienda de 120 m² en México. Genera el anteproyecto, cuantificación de materiales, presupuesto y cronograma", "Casa de dos niveles y 140 m² con 4 recámaras y 3 baños, terreno de 8 x 20 m en Tecámac, presupuesto de 1.5 millones", "Vivienda económica de 60 m² con 2 recámaras y losa maciza, suelo de 80 kPa, en Puebla"];

export function NewProject() {
  const router = useRouter(), { options, error: noOptions, reload } = useOptions(), { projects } = useProjects(), demo = useDemo();
  const [text, setText] = useState(""), [brief, setBrief] = useState<Brief | null>(null), [spec, setSpec] = useState<Spec | null>(null), [origins, setOrigins] = useState<Record<string, Origin>>({}), [busy, setBusy] = useState(false), [error, setError] = useState(""), [id, setId] = useState<string | null>(null);
  useEffect(() => { try { const said = sessionStorage.getItem("horus-brief"); if (said) { sessionStorage.removeItem("horus-brief"); setText(said); } } catch { /* it is written again by hand */ } }, []); // what was written on the first page
  const live = projects.find((p) => p.id === id)?.live;
  const read = async (e: FormEvent) => {
    e.preventDefault(); setBusy(true); setError("");
    try {
      const b = await api<Brief>("project/brief", { text });
      setBrief(b); setSpec(b.spec); setOrigins(Object.fromEntries(Object.keys(b.said).map((k) => [k, "texto" as Origin])));
    } catch (err) { setError((err as Error).message); } finally { setBusy(false); }
  };
  const go = async () => {
    setBusy(true); setError("");
    const p = createProject(spec!, origins, text); setId(p);
    if (await runProject(p)) router.push(`/projects/${p}`);
    else { setError(getProject(p)?.error ?? "No se pudo calcular."); await dropProject(p); setId(null); setBusy(false); }
  };
  if (live && options) return <div className="mt-6"><ProjectNet defs={options.tasks} tasks={live.tasks} handoffs={live.handoffs} calcs={[]} /></div>;
  return (
    <div className="mt-6 space-y-8">
      <form onSubmit={read} className="max-w-[60rem]">
        <label htmlFor="brief" className="mb-2 block text-lg">Describe la obra con tus palabras</label>
        <textarea id="brief" rows={4} maxLength={6000} required minLength={8} className="field !text-[1.08rem]" value={text} onChange={(e) => setText(e.target.value)} placeholder="Superficie, niveles, recámaras, terreno, ciudad, presupuesto…" />
        <div className="mt-3 flex flex-wrap items-center gap-3"><button className={`btn ${brief?.spec ? "" : "btn-main"}`} disabled={busy || text.trim().length < 8}>{busy && !spec ? "Leyendo…" : brief ? "Leer de nuevo" : "Leer encargo"}</button>
          {!brief && <button type="button" className="btn" onClick={demo.go} disabled={demo.busy}>{demo.busy ? "Calculando…" : "Ver el proyecto demostrativo"}</button>}</div>
        {!brief && <ul className="mt-7 border-t border-seam">{EXAMPLES.map((x) => <li key={x} className="border-b border-seam"><button type="button" onClick={() => setText(t(x))} className="min-h-11 w-full py-3 text-left text-ash hover:text-platinum">{x}</button></li>)}</ul>}
      </form>
      {demo.error && <Problem>{demo.error}</Problem>}
      {brief && !brief.supported && <Problem>{brief.notes[0]}</Problem>}
      {spec && brief?.supported && (
        <section aria-labelledby="req" className="space-y-6">
          <div><h2 id="req">Requisitos</h2><p className="mt-1 max-w-[68ch] text-ash">Leí {Object.keys(brief.said).length} datos en tu encargo. Lo marcado como supuesto lo propone HORUS: confírmalo o cámbialo.</p></div>
          {brief.notes.map((n) => <p key={n} className="border-l-[3px] border-gold-mark pl-4">{n}</p>)}
          {brief.questions.length > 0 && <div className="panel p-5"><h3 className="mb-2">Faltan estos datos</h3><ul className="grid gap-x-8 gap-y-1.5 sm:grid-cols-2">{brief.questions.filter((q) => origins[q.key] !== "tuyo").map((q) => <li key={q.key}><label htmlFor={`f-${q.key}`} className="cursor-pointer underline decoration-seam hover:decoration-gold-mark">{q.question}</label></li>)}</ul><p className="mt-3 text-ash">Puedes calcular sin responderlas. Quedarán señaladas como supuestos o pendientes.</p></div>}
          {options ? <ProjectForm options={options} spec={spec} origins={origins} change={(s, o) => { setSpec(s); setOrigins(o); }} asked={brief.questions.map((q) => q.key)} /> : noOptions ? <Problem retry={reload}>{noOptions}</Problem> : <Waiting />}
          {error && <Problem>{error}</Problem>}
          <button className="btn btn-main !min-h-12 !px-6" onClick={go} disabled={busy || !options}>{busy ? "Calculando…" : "Calcular proyecto"}</button>
        </section>
      )}
      {error && !spec && <Problem>{error}</Problem>}
    </div>
  );
}
