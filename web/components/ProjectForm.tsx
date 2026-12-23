"use client";

import { locale } from "@/i18n/core";
import { useEffect, useState } from "react";
import { getOptions, mxn, type Options, type Origin, type Spec } from "@/lib/projects";

const ORIGIN: Record<Origin, string> = { texto: "de tu encargo", tuyo: "editado por ti", supuesto: "supuesto de HORUS", falta: "sin definir" };
const GROUPS: [string, string[]][] = [["Programa", ["area", "levels", "bedrooms", "bathrooms"]], ["Terreno y suelo", ["lot_width", "lot_depth", "soil_kpa"]], ["Construcción", ["wall", "roof", "finish", "height"]], ["Obra y costo", ["budget", "crews", "indirect_pct", "profit_pct", "wage_factor"]]];

export function useOptions() {
  const [o, setO] = useState<Options | null>(null), [error, setError] = useState(""), [turn, setTurn] = useState(0);
  useEffect(() => { getOptions().then((v) => { setO(v); setError(""); }, (e: Error) => setError(e.message)); }, [turn]);
  return { options: o, error, reload: () => setTurn((t) => t + 1) };
}

/** Every datum of the project with its origin. Editing one makes it yours. */
export function ProjectForm({ options, spec, origins, change, asked = [] }: { options: Options; spec: Spec; origins: Record<string, Origin>; change: (s: Spec, o: Record<string, Origin>) => void; asked?: string[] }) {
  const put = (k: string, v: unknown) => change({ ...spec, [k]: v } as Spec, { ...origins, [k]: v === null || v === "" ? "falta" : "tuyo" });
  const from = (k: string): Origin => origins[k] ?? ((spec as unknown as Record<string, unknown>)[k] == null || (spec as unknown as Record<string, unknown>)[k] === "" ? "falta" : "supuesto");
  const Tag = ({ k }: { k: string }) => <span className={`block text-[0.88rem] ${from(k) === "supuesto" ? "text-gold" : "text-ash"}`}>{ORIGIN[from(k)]}</span>;
  return (
    <div className="space-y-7">
      <div className="grid gap-4 sm:grid-cols-3">
        <div className="sm:col-span-1"><label htmlFor="f-name" className="mb-1 block">Nombre</label><input id="f-name" className="field" maxLength={120} value={spec.name} onChange={(e) => change({ ...spec, name: e.target.value }, origins)} /></div>
        <div><label htmlFor="f-place" className="mb-1 block">Ubicación</label><input id="f-place" className="field" maxLength={80} value={spec.place} onChange={(e) => put("place", e.target.value)} /></div>
        <div><label htmlFor="f-start" className="mb-1 block">Inicio de obra</label><input id="f-start" type="date" className="field" value={spec.start ?? ""} onChange={(e) => change({ ...spec, start: e.target.value || null }, origins)} /></div>
      </div>
      {GROUPS.map(([title, keys]) => (
        <fieldset key={title}>
          <legend className="mb-3 w-full border-b border-seam pb-2 text-[1.05rem] font-semibold">{title}</legend>
          <div className="grid gap-x-5 gap-y-4 sm:grid-cols-2 lg:grid-cols-4">{keys.map((k) => {
            const c = options.choices[k], f = options.fields[k];
            if (c) return <div key={k}><label htmlFor={`f-${k}`} className="mb-1 block">{c.label}<Tag k={k} /></label><select id={`f-${k}`} className="field" value={(spec as unknown as Record<string, string>)[k]} onChange={(e) => put(k, e.target.value)}>{Object.entries(c.options).map(([v, n]) => <option key={v} value={v}>{n}</option>)}</select></div>;
            return <Num key={k} id={k} f={f} value={(spec as unknown as Record<string, number | null>)[k]} put={(v) => put(k, v)} tag={<Tag k={k} />} hot={asked.includes(k)} />;
          })}</div>
        </fieldset>
      ))}
    </div>
  );
}

function Num({ id, f, value, put, tag, hot }: { id: string; f: Options["fields"][string]; value: number | null; put: (v: number | null) => void; tag: React.ReactNode; hot: boolean }) {
  const [text, setText] = useState(value === null ? "" : String(value));
  useEffect(() => { if (Number(text.replace(",", ".")) !== value && !(text === "" && value === null)) setText(value === null ? "" : String(value)); }, [value]); // eslint-disable-line react-hooks/exhaustive-deps
  const n = Number(text.replace(/,(?=\d{3}\b)/g, "").replace(",", ".")), bad = text !== "" && (!Number.isFinite(n) || n < f.min || n > f.max || (f.whole && n % 1 !== 0));
  return (
    <div>
      <label htmlFor={`f-${id}`} className="mb-1 block">{f.label}{f.unit && `, ${f.unit}`}{tag}</label>
      <input id={`f-${id}`} className={`field ${hot && value === null ? "!border-gold-mark" : ""}`} inputMode="decimal" value={text} placeholder={f.default === null ? "Opcional" : String(f.default)} aria-invalid={bad} aria-describedby={bad ? `e-${id}` : undefined}
        onChange={(e) => { setText(e.target.value); const v = Number(e.target.value.replace(/,(?=\d{3}\b)/g, "").replace(",", ".")); put(e.target.value.trim() === "" ? f.default : Number.isFinite(v) ? v : f.default); }} />
      {bad && <p id={`e-${id}`} className="mt-1 text-[0.92rem] text-fail">De {f.min.toLocaleString(locale())} a {f.max.toLocaleString(locale())}{f.whole ? ", entero" : ""}.</p>}
    </div>
  );
}

export function PriceTable({ options, spec, change, only }: { options: Options; spec: Spec; change: (s: Spec) => void; only?: string[] }) {
  const put = (k: string, text: string) => { const v = Number(text.replace(",", ".")), next = { ...spec.prices }; if (text.trim() && Number.isFinite(v) && v > 0) next[k] = v; else delete next[k]; change({ ...spec, prices: next }); };
  return (
    <div className="overflow-x-auto" tabIndex={0} role="group" aria-label="Precios">
      <table className="data min-w-[46rem]">
        <thead><tr><th scope="col">Recurso</th><th scope="col">Unidad</th><th scope="col" className="num">Precio de partida</th><th scope="col">Tu precio</th><th scope="col">Origen</th></tr></thead>
        <tbody>{Object.entries(options.prices).filter(([k]) => !only || only.includes(k)).map(([k, p]) => (
          <tr key={k}><td>{p.name}</td><td className="whitespace-nowrap">{p.unit}</td><td className="num whitespace-nowrap">{mxn(p.price, true)}{p.low !== null && p.low !== p.high && <span className="block text-[0.88rem] text-ash">{mxn(p.low, true)} a {mxn(p.high!, true)}</span>}</td>
            <td><input aria-label={`Tu precio de ${p.name}`} inputMode="decimal" className="field !min-h-10 !w-32" defaultValue={spec.prices[k] ?? ""} onBlur={(e) => put(k, e.target.value)} /></td>
            <td className="max-w-72 text-[0.92rem]">{spec.prices[k] ? "Precio que escribiste" : p.url ? <><a href={p.url} target="_blank" rel="noreferrer" className="underline">{p.source}</a><span className="block text-ash">{p.date}</span></> : <span className="text-gold">{p.source}</span>}</td></tr>
        ))}</tbody>
      </table>
    </div>
  );
}
