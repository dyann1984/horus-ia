"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useState, type KeyboardEvent } from "react";
import type { Calculator } from "@/lib/api";
import { useApi } from "@/lib/useApi";
import { Problem, Waiting } from "./Bits";
import { Calculate } from "./Calculate";
import { Documents } from "./Documents";
import { Heading } from "./Language";

const TABS = [["calcular", "Calcular"], ["documentos", "Documentos"]] as const;

export function Lab() {
  const query = useSearchParams(), router = useRouter();
  const calc = query.get("calc"), tab = TABS.find(([id]) => id === query.get("modo"))?.[0] ?? "calcular";
  const { data, error, reload } = useApi<{ calculators: Calculator[] }>("tools");
  const go = (id: string) => router.replace(`/lab?modo=${id}`, { scroll: false });
  // the form changes at once: waiting for the address would lose what is pressed meanwhile
  const [at, setAt] = useState({ url: calc, id: calc });
  if (at.url !== calc) setAt({ url: calc, id: calc });
  const open = (id: string) => { setAt({ url: calc, id }); window.history.pushState(null, "", `/lab?calc=${id}`); };
  const keys = (e: KeyboardEvent) => {
    const step = { ArrowRight: 1, ArrowLeft: -1 }[e.key];
    if (!step) return;
    const next = TABS[(TABS.findIndex(([id]) => id === tab) + step + TABS.length) % TABS.length][0];
    go(next);
    document.getElementById(`tab-${next}`)?.focus();
  };
  return (
    <>
      <div role="tablist" aria-label="Modo de trabajo" className="mb-8 mt-5 flex flex-wrap gap-2" onKeyDown={keys}>
        {TABS.map(([id, name]) => (
          <button key={id} id={`tab-${id}`} role="tab" aria-selected={tab === id} aria-controls={`panel-${id}`} tabIndex={tab === id ? 0 : -1} onClick={() => go(id)}
            className="btn aria-selected:border-gold aria-selected:bg-ledge">{name}</button>
        ))}
      </div>
      {/* both stay mounted, so changing tab never loses the data typed */}
      <div role="tabpanel" id="panel-calcular" aria-labelledby="tab-calcular" hidden={tab !== "calcular"}>
        {error ? <Problem retry={reload}>{error}</Problem> : data ? <Calculate list={data.calculators} chosen={at.id} choose={open} /> : <Waiting />}
      </div>
      <div role="tabpanel" id="panel-documentos" aria-labelledby="tab-documentos" hidden={tab !== "documentos"}><Documents /></div>
    </>
  );
}

export function LabHeading() {
  return <Heading note={<>Las 27 calculadoras del motor, una por una, y la búsqueda en documentos. La <Link href="/arena" className="underline">Benchmark Arena</Link> mide el motor completo.</>}>Laboratorio</Heading>;
}
