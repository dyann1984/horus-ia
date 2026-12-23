"use client";

import { useEffect, useRef, useState, type FormEvent } from "react";
import { api, type Calculator, type CalcResult } from "@/lib/api";
import { when } from "@/lib/format";
import { forget, keep, saved, type Saved } from "@/lib/local";
import { InCalc } from "@/lib/names";
import { Problem } from "./Bits";
import { JsonForm, blank, filled, type Json } from "./JsonForm";
import { Result } from "./Result";

type Shown = { r: CalcResult; request: unknown };

export function Calculate({ list, chosen, choose }: { list: Calculator[]; chosen: string | null; choose: (id: string) => void }) {
  const calc = list.find((c) => c.id === chosen) ?? list.find((c) => c.id === "beam") ?? list[0];
  const [inputs, setInputs] = useState<Json>(() => blank(calc.example as Json));
  const [raw, setRaw] = useState<string | null>(null);
  const [shown, setShown] = useState<Shown | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [mine, setMine] = useState<Saved[]>([]);
  const [last, setLast] = useState(calc.id);
  const resultRef = useRef<HTMLDivElement>(null);
  const [demo, setDemo] = useState(0); // counts the times the example was loaded; 0: the data are the visitor's
  const keepInputs = useRef(false);

  if (last !== calc.id) { // another calculator was opened: start empty
    setLast(calc.id); setInputs(blank(calc.example as Json)); setDemo(0); setRaw(null); setShown(null); setError("");
  }
  useEffect(() => setMine(saved()), []);
  useEffect(() => { keepInputs.current = false; }, [calc.id]);

  const run = async (e: FormEvent) => {
    e.preventDefault(); setError("");
    let data = filled(inputs);
    if (raw !== null) {
      try { data = JSON.parse(raw); } catch { setError("El JSON no es válido. Revisa comas, comillas y llaves."); return; }
    }
    setBusy(true);
    try {
      const request = { calc: calc.id, inputs: data }, r = await api<CalcResult>("solve", request);
      setShown({ r, request });
      setMine(keep({ at: Date.now() / 1000, calc: calc.id, title: r.title, request, result: r }));
      if (window.innerWidth < 1024) requestAnimationFrame(() => resultRef.current?.scrollIntoView());
    } catch (err) { setShown(null); setError((err as Error).message); }
    finally { setBusy(false); }
  };
  const groups = Object.entries(Object.groupBy(list, (c) => c.discipline));
  return (
    <div className="grid gap-x-12 gap-y-10 lg:grid-cols-[minmax(0,25rem)_minmax(0,1fr)]">
      <div className="min-w-0">
        <form onSubmit={run} className="space-y-5">
          <div>
            <label htmlFor="calc" className="mb-1 block text-ash">Calculadora</label>
            <select id="calc" className="field font-semibold" value={calc.id} onChange={(e) => choose(e.target.value)}>
              {groups.map(([g, cs]) => <optgroup key={g} label={g}>{cs!.map((c) => <option key={c.id} value={c.id}>{c.title}</option>)}</optgroup>)}
            </select>
          </div>
          <div>
            <p className="text-ash">Escribe cada valor con su unidad: 6 m, 12 kN/m, 200 GPa.</p>
            {demo ? <p className="mt-2 text-gold">Datos de ejemplo. El resultado no describe tu problema.</p>
              : <button type="button" className="mt-2 min-h-9 underline hover:text-platinum" onClick={() => { setInputs(calc.example as Json); setRaw(null); setDemo(demo + 1); }}>Cargar un ejemplo</button>}
          </div>
          {raw === null ? <InCalc value={calc.id}><JsonForm key={`${calc.id}${demo}`} value={inputs} onChange={setInputs} name="" path="" /></InCalc> : (
            <div>
              <label htmlFor="raw" className="mb-1 block text-ash">Datos en JSON</label>
              <textarea id="raw" className="field font-mono text-[0.9rem]" rows={16} spellCheck={false} value={raw} onChange={(e) => setRaw(e.target.value)} />
              <p lang="en" className="mt-2 text-[0.9rem] text-ash [overflow-wrap:anywhere]">{calc.inputs}</p>
            </div>
          )}
          {error && <Problem>{error}</Problem>}
          <div className="flex flex-wrap gap-2">
            <button className="btn btn-main" disabled={busy}>{busy ? "Calculando…" : "Calcular"}</button>
            <button type="button" className="btn" onClick={() => {
              if (raw === null) setRaw(JSON.stringify(inputs, null, 2));
              else try { setInputs(JSON.parse(raw)); setRaw(null); setError(""); } catch { setError("El JSON no es válido. Corrígelo antes de volver al formulario."); }
            }}>{raw === null ? "Editar como JSON" : "Volver al formulario"}</button>
          </div>
        </form>
        {mine.length > 0 && (
          <section className="mt-10">
            <h3>Cálculos recientes</h3>
            <p className="mb-2 text-[0.95rem] text-ash">Guardados solo en este navegador.</p>
            <ul className="divide-y divide-seam border-y border-seam">
              {mine.slice(0, 8).map((s) => (
                <li key={s.at}>
                  <button className="flex min-h-11 w-full items-center justify-between gap-3 text-left hover:text-gold" onClick={() => { setShown({ r: s.result, request: s.request }); resultRef.current?.scrollIntoView({ block: "nearest" }); }}>
                    <span>{s.title}</span><span className="shrink-0 text-[0.9rem] text-ash">{when(s.at)}</span>
                  </button>
                </li>
              ))}
            </ul>
            <button className="btn btn-small mt-3" onClick={() => { forget(); setMine([]); }}>Borrar mis cálculos</button>
          </section>
        )}
      </div>
      <div ref={resultRef} className="min-w-0 scroll-mt-4" aria-live="polite">
        {shown ? <Result r={shown.r} request={shown.request} /> : (
          <div className="border border-dashed border-seam px-6 py-14 text-center text-ash">
            <p>Aquí verás el resultado, su diagrama y las seis comprobaciones.</p>
          </div>
        )}
      </div>
    </div>
  );
}
