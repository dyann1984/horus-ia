"use client";

import { useState } from "react";
import { api, download, type Seal } from "@/lib/api";
import { save } from "@/lib/format";
import { mxn, qty, runProject, type Origin, type Project, type Spec, type Summary } from "@/lib/projects";
import { Problem, Sealed, Waiting } from "./Bits";
import { Icon } from "./Icon";
import { useWidth } from "./Diagram";
import { useOptions } from "./ProjectForm";

type Change = Record<string, string | number>;
type Alternative = { name: string; change: Change; summary: Summary | null; error: string | null; problems: { level: string; title: string; detail: string }[]; chapters: { name: string; amount: number }[] };
type Point = { name: string; change: Change; total: number; days: number; U: number; per_m2: number; feasible: boolean; front: boolean };
type Search = { tried: number; discarded: number; options: Point[]; best: Partial<Record<"cost" | "time" | "balance", Point>> };
const PRESETS: [string, (s: Spec) => Change | null][] = [
  ["Losa maciza", (s) => (s.roof === "maciza" ? null : { roof: "maciza" })], ["Vigueta y bovedilla", (s) => (s.roof === "vigueta" ? null : { roof: "vigueta" })], ["Muros de tabique", (s) => (s.wall === "tabique" ? null : { wall: "tabique" })],
  ["Muros con aislante", (s) => (s.wall === "block_aislado" ? null : { wall: "block_aislado" })], ["Una cuadrilla más", (s) => (s.crews >= 4 ? null : { crews: s.crews + 1 })], ["10 % menos superficie", (s) => (s.area * 0.9 < 40 ? null : { area: Math.round(s.area * 0.9) })],
  ["Dos niveles", (s) => (s.levels === 2 ? null : { levels: 2 })], ["Un nivel", (s) => (s.levels === 1 ? null : { levels: 1 })], ["Acabados medios", (s) => (s.finish === "medio" ? null : { finish: "medio" })],
];
const ROWS: [string, keyof Summary, (v: number) => string, "low" | "high" | null][] = [["Costo sin IVA", "total", (v) => mxn(v), "low"], ["Costo por m²", "per_m2", (v) => mxn(v), "low"], ["Días hábiles", "days", (v) => qty(v, 0), "low"], ["Concreto, m³", "concrete_m3", (v) => qty(v, 1), null], ["Acero, kg", "steel_kg", (v) => qty(v, 0), null], ["Muro, m²", "wall_m2", (v) => qty(v, 0), null], ["Transmitancia, W/m²K", "U", (v) => qty(v), "low"], ["Claro crítico, m", "span", (v) => qty(v), null]];

/** Cost against time for every combination that was run. The line joins those that no other one beats in both. */
function Scatter({ d, base, pick, on }: { d: Search; base: Summary; pick: (p: Point) => void; on: Point | null }) {
  const [ref, w] = useWidth(), h = 380, L = 74, B = 46, xs = [...d.options.map((o) => o.days), base.days], ys = [...d.options.map((o) => o.total), base.total];
  const x0 = Math.min(...xs) - 6, x1 = Math.max(...xs) + 6, y0 = Math.min(...ys) * 0.99, y1 = Math.max(...ys) * 1.01;
  const X = (v: number) => L + ((v - x0) / (x1 - x0)) * (w - L - 16), Y = (v: number) => 14 + ((y1 - v) / (y1 - y0)) * (h - B - 14);
  const front = d.options.filter((o) => o.front).sort((a, b) => a.days - b.days);
  return (
    <div ref={ref}>{w > 0 && (
      <svg width={w} height={h} role="group" aria-label={`Costo y duración de ${d.options.length} alternativas`} className="block">
        {[0, 1, 2, 3, 4].map((i) => { const v = y0 + ((y1 - y0) * i) / 4; return <g key={i}><path d={`M${L} ${Y(v)}H${w - 16}`} stroke="var(--color-seam)" /><text x={L - 8} y={Y(v) + 4} textAnchor="end" fontSize="12.5" fill="var(--color-ash)">{mxn(v / 1000).replace(/\.\d+/, "")} k</text></g>; })}
        {[0, 1, 2, 3, 4].map((i) => { const v = x0 + ((x1 - x0) * i) / 4; return <text key={i} x={X(v)} y={h - B + 20} textAnchor="middle" fontSize="12.5" fill="var(--color-ash)">{Math.round(v)}</text>; })}
        <text x={w - 16} y={h - 6} textAnchor="end" fontSize="13" fill="var(--color-ash)">Días hábiles</text>
        {front.length > 1 && <path d={`M${front.map((o) => `${X(o.days)} ${Y(o.total)}`).join("L")}`} fill="none" stroke="var(--color-gold-mark)" strokeWidth="2" />}
        {d.options.map((o, i) => <g key={i} role="button" tabIndex={0} aria-label={`${o.name}: ${mxn(o.total)}, ${o.days} días`} aria-pressed={on === o} style={{ cursor: "pointer" }} onClick={() => pick(o)} onFocus={() => pick(o)} onPointerEnter={() => pick(o)}>
          <circle cx={X(o.days)} cy={Y(o.total)} r="14" fill="transparent" /><circle cx={X(o.days)} cy={Y(o.total)} r={on === o ? 8 : 5.5} fill={o.front ? "var(--color-gold-mark)" : o.feasible ? "var(--color-volt-mark)" : "var(--color-obsidian)"} stroke={o.feasible ? "var(--color-obsidian)" : "var(--color-fail)"} strokeWidth="1.5" /></g>)}
        <g pointerEvents="none"><path d={`M${X(base.days)} ${Y(base.total)}m-9 0h18m-9 -9v18`} stroke="var(--color-platinum)" strokeWidth="2.5" /><text x={X(base.days) + (X(base.days) > w - 90 ? -13 : 13)} textAnchor={X(base.days) > w - 90 ? "end" : "start"} y={Y(base.total) - 8} fontSize="13" fontWeight="600" fill="var(--color-platinum)">Actual</text></g>
      </svg>
    )}<p className="mt-2 flex flex-wrap gap-x-6 gap-y-1 text-[0.95rem] text-ash"><span><span aria-hidden className="mr-2 inline-block size-3 rounded-full bg-gold-mark" />Ninguna otra la supera en costo y tiempo</span><span><span aria-hidden className="mr-2 inline-block size-3 rounded-full bg-volt-mark" />Otra la supera</span>{d.options.some((o) => !o.feasible) && <span><span aria-hidden className="mr-2 inline-block size-3 rounded-full border-2 border-fail" />Con alerta alta</span>}</p></div>
  );
}

export function ScenarioLab({ p }: { p: Project }) {
  const { options, error: noOptions, reload } = useOptions(), base = p.result!, s = base.spec;
  const [list, setList] = useState<{ name: string; change: Change }[]>([]), [got, setGot] = useState<Alternative[] | null>(null), [found, setFound] = useState<Search | null>(null), [on, setOn] = useState<Point | null>(null), [busy, setBusy] = useState(""), [error, setError] = useState(""), [key, setKey] = useState("area"), [val, setVal] = useState(""), [seal, setSeal] = useState<Seal | null>(null);
  if (noOptions) return <Problem retry={reload}>{noOptions}</Problem>;
  if (!options) return <Waiting />;
  const said = (c: Change) => Object.entries(c).map(([k, v]) => (options.choices[k] ? options.choices[k].options[String(v)] : `${options.fields[k]?.label ?? k}: ${v}`)).join(", ");
  const add = (name: string, change: Change) => { if (list.length < 5 && !list.some((x) => JSON.stringify(x.change) === JSON.stringify(change))) void compare([...list, { name, change }]); };
  const compare = async (next: typeof list) => {
    setList(next); setError(""); setSeal(null);
    if (!next.length) return setGot(null);
    setBusy("compare");
    try { setGot((await api<{ alternatives: Alternative[] }>("project/compare", { spec: s, variants: next })).alternatives); } catch (e) { setError((e as Error).message); setList(list); } finally { setBusy(""); }
  };
  const search = async () => { setBusy("search"); setError(""); try { const r = await api<Search>("project/search", { spec: s }); setFound(r); setOn(r.best.balance ?? null); } catch (e) { setError((e as Error).message); } finally { setBusy(""); } };
  const file = async (format: "pdf" | "xlsx") => { setBusy(format); setError(""); setSeal(null); try { const f = await download("project/compare/file", { spec: s, variants: list, format }); save(f.name ?? `horus-escenarios.${format}`, f.blob); setSeal(f.seal); } catch (e) { setError((e as Error).message); } finally { setBusy(""); } };
  const adopt = async (name: string, change: Change) => { setBusy("adopt"); if (await runProject(p.id, { spec: { ...s, ...change } as Spec, origins: { ...p.origins, ...Object.fromEntries(Object.keys(change).map((k) => [k, "tuyo" as Origin])) }, note: `Adopta: ${name}`.slice(0, 120) })) { setList([]); setGot(null); setFound(null); setOn(null); } setBusy(""); };
  const choice = options.choices[key], top = Math.max(1, ...(got ?? []).map((a) => a.summary?.total ?? 0));
  return (
    <div className="space-y-6">
      <section className="panel p-5 sm:p-6">
        <h2>Buscar la mejor combinación</h2>
        <div className="mt-1 flex flex-wrap items-center justify-between gap-4"><p className="max-w-[66ch] text-ash">HORUS calcula completas las 36 combinaciones de muro, losa, niveles y cuadrillas, sin cambiar la superficie ni los locales.</p><button className="btn btn-main" onClick={search} disabled={!!busy}>{busy === "search" ? "Calculando 36 proyectos…" : found ? "Buscar de nuevo" : "Buscar"}</button></div>
        {found && <div className="mt-6 grid gap-6 xl:grid-cols-[minmax(0,1fr)_23rem]">
          <Scatter d={found} base={base.summary} pick={setOn} on={on} />
          <div className="min-w-0 space-y-4">
            <ul className="border-t border-seam">{([["cost", "Menor costo"], ["time", "Menor plazo"], ["balance", "Mejor equilibrio"]] as const).map(([k, n]) => found.best[k] && <li key={k} className="border-b border-seam"><button className={`w-full py-2.5 text-left hover:text-gold ${on === found.best[k] ? "text-gold" : ""}`} onClick={() => setOn(found.best[k]!)}><b className="font-semibold">{n}</b><span className="block text-[0.95rem] text-ash">{found.best[k]!.name}</span></button></li>)}</ul>
            {on && <div aria-live="polite"><h3>{on.name}</h3><p className="mt-1">{mxn(on.total)} <span className="text-ash">({on.total <= base.summary.total ? "−" : "+"}{mxn(Math.abs(on.total - base.summary.total))})</span></p><p>{on.days} días <span className="text-ash">({on.days <= base.summary.days ? "−" : "+"}{Math.abs(on.days - base.summary.days)})</span></p><p className="text-ash">Transmitancia de {qty(on.U)} W/m²K</p>
              {Object.keys(on.change).length > 0 && <div className="mt-3 flex flex-wrap gap-2"><button className="btn btn-small btn-main" disabled={!!busy} onClick={() => adopt(on.name, on.change)}>Usar en el proyecto</button><button className="btn btn-small" disabled={!!busy || list.length >= 5} onClick={() => add(on.name.slice(0, 60), on.change)}>Comparar</button></div>}</div>}
            {found.discarded > 0 && <p className="text-ash">{found.discarded} combinaciones no caben en esa superficie o terreno.</p>}
          </div></div>}
      </section>
      <section className="panel min-w-0 p-5 sm:p-6">
        <h2>Comparar alternativas</h2>
        <p className="mb-4 mt-1 text-ash">Agrega hasta cinco. Cada una es un cálculo completo del proyecto.</p>
        <div className="flex flex-wrap gap-2">{PRESETS.map(([name, f]) => { const c = f(s); return c && <button key={name} className="btn btn-small" disabled={!!busy || list.length >= 5 || list.some((x) => x.name === name)} onClick={() => add(name, c)}>{name}</button>; })}</div>
        <form className="mt-4 flex flex-wrap items-end gap-3" onSubmit={(e) => { e.preventDefault(); const v = choice ? val || Object.keys(choice.options)[0] : Number(val.replace(",", ".")); if (choice || (val.trim() && Number.isFinite(v))) { add(said({ [key]: v }).slice(0, 60), { [key]: v }); setVal(""); } }}>
          <div><label htmlFor="sk" className="mb-1 block text-ash">Dato</label><select id="sk" className="field" value={key} onChange={(e) => { setKey(e.target.value); setVal(""); }}>{options.scenario_changes.map((k) => <option key={k} value={k}>{options.choices[k]?.label ?? options.fields[k]?.label}</option>)}</select></div>
          <div><label htmlFor="sv" className="mb-1 block text-ash">Nuevo valor</label>{choice ? <select id="sv" className="field" value={val} onChange={(e) => setVal(e.target.value)}>{Object.entries(choice.options).map(([k, n]) => <option key={k} value={k}>{n}</option>)}</select> : <input id="sv" className="field !w-40" inputMode="decimal" value={val} onChange={(e) => setVal(e.target.value)} placeholder={String((s as unknown as Record<string, unknown>)[key] ?? "")} />}</div>
          <button className="btn" disabled={!!busy || list.length >= 5}>Agregar</button>
        </form>
        {error && <div className="mt-4"><Problem>{error}</Problem></div>}
        {busy === "compare" && <Waiting>Calculando la alternativa…</Waiting>}
        {got && got.length > 1 && <div className="mt-6 flex flex-wrap items-center gap-2">{(["pdf", "xlsx"] as const).map((f) => <button key={f} className="btn btn-small" disabled={!!busy} onClick={() => void file(f)}><Icon name="download" className="size-4" />{busy === f ? "Preparando…" : f === "pdf" ? "Comparación en PDF" : "Comparación en Excel"}</button>)}{seal && <div className="w-full"><Sealed s={seal} /></div>}</div>}
        {got && (
          <div className="mt-4 overflow-x-auto" tabIndex={0} role="group" aria-label="Comparación"><table className="data" style={{ minWidth: `${11 + got.length * 11}rem` }}>
            <thead><tr><th scope="col">Indicador</th>{got.map((a, i) => <th key={i} scope="col" className="num !text-platinum">{a.name}{i > 0 && <button className="mt-1 block w-full text-right font-normal text-ash underline" onClick={() => void compare(list.filter((_, k) => k !== i - 1))}>Quitar</button>}</th>)}</tr></thead>
            <tbody>
              {ROWS.map(([name, k, show, better]) => <tr key={k}><th scope="row" className="!font-normal">{name}</th>{got.map((a, i) => { if (!a.summary) return <td key={i} className="num text-ash">—</td>; const v = a.summary[k], d = v - got[0].summary![k], good = better && Math.abs(d) > 1e-9 ? (d < 0) === (better === "low") : null; return <td key={i} className="num whitespace-nowrap">{show(v)}{i > 0 && Math.abs(d) > 1e-9 && <span className={`block text-[0.9rem] ${good === null ? "text-ash" : good ? "text-ok" : "text-fail"}`}>{d > 0 ? "+" : "−"}{show(Math.abs(d))}</span>}</td>; })}</tr>)}
              <tr><th scope="row" className="!font-normal">Costo relativo</th>{got.map((a, i) => <td key={i}>{a.summary && <span className="ml-auto block h-2 w-full bg-ledge"><span className={`block h-full ${i ? "bg-volt-mark" : "bg-gold-mark"}`} style={{ width: `${(100 * a.summary.total) / top}%` }} /></span>}</td>)}</tr>
              <tr><th scope="row" className="!font-normal">Alertas e incompatibilidades</th>{got.map((a, i) => <td key={i} className="text-right text-[0.95rem]">{a.error ? <span className="text-fail">{a.error}</span> : a.problems.length ? a.problems.map((x, j) => <span key={j} className={`block ${x.level === "alta" ? "text-fail" : "text-gold"}`}>{x.title}</span>) : "Ninguna"}</td>)}</tr>
              <tr><th scope="row" className="!font-normal"><span className="sr-only">Adoptar</span></th>{got.map((a, i) => <td key={i} className="text-right">{i > 0 && a.summary && <button className="btn btn-small" disabled={!!busy} onClick={() => adopt(a.name, a.change)}>Usar en el proyecto</button>}</td>)}</tr>
            </tbody></table></div>
        )}
      </section>
    </div>
  );
}
