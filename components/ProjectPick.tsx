"use client";

import Link from "next/link";
import { useState } from "react";
import type { Agent } from "@/lib/api";
import { useProjects } from "@/lib/projects";
import { useApi } from "@/lib/useApi";
import { Waiting } from "./Bits";
import { NetworkView } from "./NetworkView";
import { useOptions } from "./ProjectForm";
import { ProjectNet } from "./ProjectNet";
import { ScenarioLab } from "./ScenarioLab";
import { useDemo } from "./Welcome";

function usePick() {
  const { projects, loaded } = useProjects(), [id, setId] = useState(""), list = projects.filter((p) => p.result || p.live), p = list.find((x) => x.id === id) ?? list[0];
  return { p, list, loaded, setId };
}
function Pick({ list, value, set }: { list: { id: string; name: string }[]; value: string; set: (v: string) => void }) {
  return <div className="max-w-[34rem]"><label htmlFor="pick" className="mb-1 block text-ash">Proyecto</label><select id="pick" className="field" value={value} onChange={(e) => set(e.target.value)}>{list.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}</select></div>;
}
function None({ text }: { text: string }) {
  const demo = useDemo();
  return <section className="panel sheet p-7"><p className="max-w-[56ch]">{text}</p><div className="mt-4 flex flex-wrap gap-3"><Link href="/projects/new" className="btn btn-main">Iniciar proyecto</Link><button className="btn" onClick={demo.go} disabled={demo.busy}>{demo.busy ? "Calculando…" : "Abrir demostración"}</button></div>{demo.error && <p role="alert" className="mt-3 text-fail">{demo.error}</p>}</section>;
}

export function Scenarios() {
  const { p, list, loaded, setId } = usePick();
  if (!loaded) return <Waiting>Abriendo tus proyectos…</Waiting>;
  if (!p?.result) return <div className="mt-6"><None text="Scenario Lab parte de un proyecto calculado. Inicia uno o abre la demostración." /></div>;
  return <div className="mt-6 space-y-6"><div className="flex flex-wrap items-end gap-4"><div className="min-w-0 flex-1"><Pick list={list} value={p.id} set={setId} /></div><Link href={`/projects/${p.id}`} className="btn">Abrir proyecto</Link></div><ScenarioLab key={`${p.id}${p.version}`} p={p} /></div>;
}

export function AgentNetwork() {
  const { p, list, loaded, setId } = usePick(), { options } = useOptions(), agents = useApi<{ agents: Agent[] }>("agents").data?.agents, [side, setSide] = useState<"project" | "talk">("project");
  return (
    <div className="mt-6">
      <div role="tablist" aria-label="Qué red ver" className="mb-6 flex border-b border-seam">{([["project", "Trabajo en proyectos"], ["talk", "Trabajo en consultas"]] as const).map(([k, n]) => <button key={k} role="tab" aria-selected={side === k} onClick={() => setSide(k)} className={`min-h-12 border-b-[3px] px-4 ${side === k ? "border-gold-mark font-semibold" : "border-transparent text-ash hover:text-platinum"}`}>{n}</button>)}</div>
      {side === "talk" ? <NetworkView /> : !loaded || !options ? <Waiting /> : (
        <div className="space-y-6">
          {p ? <Pick list={list} value={p.id} set={setId} /> : <None text="Ningún especialista está trabajando. Este es el plan que siguen en un proyecto; se enciende con una ejecución real." />}
          <ProjectNet defs={options.tasks} tasks={p?.live?.tasks ?? p?.result?.tasks ?? []} handoffs={p?.live?.handoffs ?? p?.result?.handoffs ?? []} calcs={p?.live ? [] : p?.result?.calcs ?? []} agents={agents} />
        </div>
      )}
    </div>
  );
}
