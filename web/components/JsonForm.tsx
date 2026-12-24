"use client";

import { t } from "@/i18n/core";
import { useId, useState } from "react";
import { useLabel } from "@/lib/names";

export type Json = string | number | boolean | null | Json[] | { [k: string]: Json };

/** The same form without its data: options keep their first value, figures and texts start empty. */
export function blank(v: Json, name = "", path = ""): Json {
  if (Array.isArray(v)) return v.every((x) => typeof x !== "object" || x === null) ? v.map(() => null) : [blank(v[0], "", path)];
  if (typeof v === "object" && v !== null) return Object.fromEntries(Object.entries(v).map(([k, x]) => [k, blank(x, k, path ? `${path}.${k}` : k)]));
  const options = CHOICES[path] ?? CHOICES[name];
  if (options?.includes(String(v)) || FIXED_TEXT.has(name) && typeof v !== "number") return v;
  return typeof v === "number" ? null : "";
}

/** What is still empty is not sent, so the engine names what is missing instead of reading a zero. */
export function filled(v: Json): Json {
  if (Array.isArray(v)) return v.map(filled);
  if (typeof v === "object" && v !== null) return Object.fromEntries(Object.entries(v).filter(([, x]) => x !== null && x !== "").map(([k, x]) => [k, filled(x)]));
  return v;
}

const CHOICES: Record<string, string[]> = {
  "supports.type": ["pin", "roller", "fixed"], "loads.type": ["point", "udl", "linear", "moment"], phase: ["A", "B", "C", "ABC"],
  flow: ["counterflow", "parallel"], per: ["hour", "day"], rate_per: ["hour", "day"], system: ["dc", "single_phase", "three_phase"],
};
const CHOICE_TEXT: Record<string, string> = {
  pin: "Articulado", roller: "Rodillo", fixed: "Empotrado", point: "Puntual", udl: "Uniforme", linear: "Lineal", moment: "Momento",
  counterflow: "Contraflujo", parallel: "Paralelo", hour: "hora", day: "día", dc: "CC", single_phase: "Monofásico", three_phase: "Trifásico",
};
/** A beam load has different fields for each type, so changing the type replaces them. */
const LOADS: Record<string, Json> = {
  point: { type: "point", x: "2 m", P: "10 kN" }, udl: { type: "udl", w: "5 kN/m", a: "0 m", b: "4 m" },
  linear: { type: "linear", w1: "0 kN/m", w2: "8 kN/m", a: "0 m", b: "4 m" }, moment: { type: "moment", x: "2 m", M: "10 kN*m" },
};
const FIXED_TEXT = new Set(["shape", "kind", "mode", "geometry", "section"]);

/** Keeps what is being typed ("1.", "-") while the parent gets a number as soon as the text is one. */
function Entry({ id, value, onChange, unnamed, fixed }: { id: string; value: Json; onChange: (v: Json) => void; unnamed: boolean; fixed: boolean }) {
  const [numeric] = useState(typeof value === "number" || value === null);
  const [text, setText] = useState(String(value ?? ""));
  const parse = (t: string): Json => (numeric && t.trim() !== "" && Number.isFinite(Number(t)) ? Number(t) : t);
  const shown = parse(text) === value ? text : String(value ?? "");
  return <input id={id} className="field read-only:border-seam read-only:text-ash" aria-label={unnamed ? "Valor" : undefined} inputMode={numeric ? "decimal" : undefined} value={shown} readOnly={fixed}
    autoComplete="off" onChange={(e) => { setText(e.target.value); onChange(numeric && !e.target.value.trim() ? null : parse(e.target.value)); }} />;
}

type Props = { value: Json; onChange: (v: Json) => void; name: string; path: string };

export function JsonForm({ value, onChange, name, path }: Props) {
  const id = useId(), label = useLabel(), inside = path.split(".").at(-2);
  if (Array.isArray(value)) {
    const plain = value.every((v) => typeof v !== "object" || v === null);
    return (
      <fieldset className="min-w-0">
        {name && <legend className="mb-1.5 text-ash">{label(name, inside)}</legend>}
        <div className={plain ? "flex gap-2" : "space-y-3"}>
          {value.map((v, i) => (
            <div key={i} className={plain ? "min-w-0 flex-1" : "flex items-end gap-2 border-l-2 border-seam pl-3"}>
              <div className="min-w-0 flex-1">
                <JsonForm value={v} name="" path={path} onChange={(n) => onChange(value.map((o, k) => (k === i ? n : o)))} />
              </div>
              {!plain && value.length > 1 && (
                <button type="button" className="btn btn-small !min-h-11" aria-label={`${t("Quitar")} ${t(label(name).toLowerCase())} ${i + 1}`} onClick={() => onChange(value.filter((_, k) => k !== i))}>✕</button>
              )}
            </div>
          ))}
          {!plain && <button type="button" className="btn btn-small" onClick={() => onChange([...value, structuredClone(value[value.length - 1])])}>Añadir a {label(name).toLowerCase()}</button>}
        </div>
      </fieldset>
    );
  }
  if (typeof value === "object" && value !== null) {
    return (
      <div className="grid grid-cols-[repeat(auto-fit,minmax(min(100%,8.5rem),1fr))] gap-x-3 gap-y-3">
        {Object.entries(value).map(([k, v]) => {
          const wide = typeof v === "object" && v !== null;
          return (
            <div key={k} className={wide ? "col-span-full min-w-0" : "min-w-0"}>
              {wide && !Array.isArray(v) && <p className="mb-1.5 text-ash">{label(k, path.split(".").at(-1))}</p>}
              <JsonForm value={v} name={k} path={path ? `${path}.${k}` : k}
                onChange={(n) => onChange(path === "loads" && k === "type" && LOADS[n as string] ? LOADS[n as string] : { ...value, [k]: n })} />
            </div>
          );
        })}
      </div>
    );
  }
  const options = CHOICES[path] ?? CHOICES[name], isNumber = typeof value === "number";
  return (
    <div>
      {name ? <label htmlFor={id} className="mb-1 block text-[0.95rem] text-ash">{label(name, inside)}</label> : null}
      {options && options.includes(String(value)) ? (
        <select id={id} className="field" value={String(value)} onChange={(e) => onChange(e.target.value)}>
          {options.map((o) => <option key={o} value={o}>{CHOICE_TEXT[o] ?? o}</option>)}
        </select>
      ) : (
        <Entry id={id} value={value} onChange={onChange} unnamed={!name} fixed={FIXED_TEXT.has(name) && !isNumber} />
      )}
    </div>
  );
}
