"use client";

import { useRouter, useSearchParams } from "next/navigation";
import type { KeyboardEvent } from "react";
import type { Calculator } from "@/lib/api";
import { useApi } from "@/lib/useApi";
import { Problem, Waiting } from "./Bits";
import { Calculate } from "./Calculate";
import { Chat } from "./Chat";
import { Documents } from "./Documents";

const TABS = [["calcular", "Calcular"], ["conversar", "Conversar"], ["documentos", "Documentos"]] as const;

export function Lab() {
  const query = useSearchParams(), router = useRouter();
  const calc = query.get("calc"), tab = TABS.find(([id]) => id === query.get("modo"))?.[0] ?? "calcular";
  const { data, error, reload } = useApi<{ calculators: Calculator[] }>("tools");
  const go = (id: string) => router.replace(`/lab?modo=${id}`, { scroll: false });
  const open = (id: string) => router.push(`/lab?calc=${id}`, { scroll: false });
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
      {/* the three stay mounted, so changing tab never loses a conversation or the data typed */}
      <div role="tabpanel" id="panel-calcular" aria-labelledby="tab-calcular" hidden={tab !== "calcular"}>
        {error ? <Problem retry={reload}>{error}</Problem> : data ? <Calculate list={data.calculators} chosen={calc} choose={open} /> : <Waiting />}
      </div>
      <div role="tabpanel" id="panel-conversar" aria-labelledby="tab-conversar" hidden={tab !== "conversar"}><Chat open={open} /></div>
      <div role="tabpanel" id="panel-documentos" aria-labelledby="tab-documentos" hidden={tab !== "documentos"}><Documents /></div>
    </>
  );
}
