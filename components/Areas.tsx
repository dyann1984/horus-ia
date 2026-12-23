"use client";

import Link from "next/link";
import type { Capability } from "@/lib/api";
import { useApi } from "@/lib/useApi";
import { Problem, Waiting } from "./Bits";

type Area = { id: string; name: string; summary: string; agent: string; calculators: { id: string; title: string }[]; capabilities: Capability[] };
const said = (c: Capability) => (c.state === "pending" ? "En desarrollo" : c.available ? "Disponible" : "Necesita un modelo");

export function Areas() {
  const { data, error, reload } = useApi<{ areas: Area[] }>("disciplines");
  if (error) return <div className="mt-6"><Problem retry={reload}>{error}</Problem></div>;
  if (!data) return <Waiting />;
  return (
    <ul className="mt-7 border-t border-seam">{data.areas.map((a) => (
      <li key={a.id} className="grid gap-x-10 gap-y-3 border-b border-seam py-6 lg:grid-cols-[19rem_minmax(0,1fr)]">
        <div><h2>{a.name}</h2><p className="mt-1.5 text-ash">{a.summary}</p><p className="caps mt-2 text-[0.92rem] text-gold">{a.agent}</p></div>
        <div className="min-w-0"><ul className="grid gap-x-8 sm:grid-cols-2">{a.capabilities.map((c) => <li key={c.name} className={`flex justify-between gap-4 py-1.5 ${c.state === "pending" ? "text-ash" : ""}`}><span>{c.name}</span><span className={`shrink-0 text-[0.92rem] ${c.state === "pending" ? "text-ash" : c.available ? "text-volt" : "text-gold"}`}>{said(c)}</span></li>)}</ul>
          {a.calculators.length > 0 && <p className="mt-3 text-[0.95rem] text-ash">Calculadoras: {a.calculators.map((c, i) => <span key={c.id}>{i > 0 && ", "}<Link href={`/lab?calc=${c.id}`} className="underline hover:text-platinum">{c.title}</Link></span>)}</p>}</div>
      </li>))}</ul>
  );
}
