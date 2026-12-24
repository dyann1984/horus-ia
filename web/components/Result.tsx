"use client";

import { useState } from "react";
import { t } from "@/i18n/core";
import { download, type CalcResult, type Quantity, type Seal } from "@/lib/api";
import { csv, decimal, duration, isQuantity, num, quantity, reading, save, unit } from "@/lib/format";
import { InCalc, useLabel } from "@/lib/names";
import { Problem, Sealed } from "./Bits";
import { Costs } from "./Costs";
import { Beam, Section, Truss } from "./Diagram";
import { GateBar, GateList } from "./Gates";

const TEXT: Record<string, string> = {
  tension: "tensión", compression: "compresión", zero: "cero", "positive = downward": "positivo hacia abajo",
  "statically determinate": "isostática", "statically indeterminate": "hiperestática",
};

function Value({ v, at = "" }: { v: unknown; at?: string }) {
  const label = useLabel();
  if (isQuantity(v)) return <>{quantity(v)}</>;
  if (typeof v === "number") return <>{num(v)}</>;
  if (typeof v === "boolean") return <>{v ? "sí" : "no"}</>;
  if (v === null || v === undefined) return <>—</>;
  if (Array.isArray(v) && v.every((x) => typeof x !== "object" || x === null || isQuantity(x)))
    return <>{v.map((x, i) => <span key={i}>{i ? ", " : ""}<Value v={x} at={at} /></span>)}</>;
  if (Array.isArray(v)) return <Table rows={v as Record<string, unknown>[]} at={at} />;
  if (typeof v === "object")
    return <dl className="grid grid-cols-[auto_1fr] gap-x-3">{Object.entries(v).map(([k, x]) => <div key={k} className="contents"><dt className="text-ash">{label(k, at)}</dt><dd><Value v={x} at={k} /></dd></div>)}</dl>;
  return <>{TEXT[String(v)] ?? decimal(String(v))}</>;
}

function Table({ rows, at }: { rows: Record<string, unknown>[]; at: string }) {
  const label = useLabel();
  const cols = [...new Set(rows.flatMap((r) => Object.keys(r)))];
  return (
    <div className="overflow-x-auto" tabIndex={0} role="group" aria-label="Tabla de resultados">
      <table className="data">
        <thead><tr>{cols.map((c) => <th key={c} scope="col">{label(c, at)}</th>)}</tr></thead>
        <tbody>{rows.map((r, i) => <tr key={i}>{cols.map((c) => <td key={c}>{c in r ? <Value v={r[c]} at={c} /> : ""}</td>)}</tr>)}</tbody>
      </table>
    </div>
  );
}

const isTable = (v: unknown) => typeof v === "object" && v !== null && !isQuantity(v);

type ApuItem = { description: string; unit: string; quantity: string; unit_price: string; cost: string; category?: string };
const GROUPS = [["materials", "Materiales"], ["labor", "Mano de obra"], ["equipment", "Equipo"], ["minor_tools", "Herramienta menor"]] as const;
const PERIOD: Record<string, string> = { hour: "h", day: "jornada", lump: "global" };
const money = (v: unknown) => Number(v).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });

/** The unit-price matrix: what each concept costs per unit of work, its subtotals and the closing percentages. */
function Apu({ o, inputs }: { o: Record<string, unknown>; inputs: CalcResult["result"]["inputs"] }) {
  const items = o.items as ApuItem[], subtotal = o.by_category as Record<string, string>;
  const pct = (k: string) => String(inputs[k]?.value ?? 0).replace("%", "").trim();
  const closing = [["Costo directo", o.direct], [`Indirectos (${pct("indirect_pct")} %)`, o.indirect], [`Financiamiento (${pct("financing_pct")} %)`, o.financing], [`Utilidad (${pct("profit_pct")} %)`, o.profit]] as const;
  return (
    <div className="overflow-x-auto" tabIndex={0} role="group" aria-label="Matriz de precio unitario">
      <table className="w-full min-w-[28rem] text-[0.95rem] tabular-nums">
        <thead><tr className="border-b border-seam text-left text-ash">
          <th scope="col" className="py-2 pr-3 font-normal">Concepto</th><th scope="col" className="pr-3 font-normal">Unidad</th>
          <th scope="col" className="pr-3 text-right font-normal">Cantidad por {unit(String(o.output_unit))}</th><th scope="col" className="pr-3 text-right font-normal">Precio</th><th scope="col" className="text-right font-normal">Importe</th></tr></thead>
        {GROUPS.filter(([k]) => items.some((i) => i.category === k)).map(([k, name]) => (
          <tbody key={k} className="border-b border-seam">
            <tr><th scope="rowgroup" colSpan={4} className="pt-3 text-left">{name}</th><td className="pt-3 text-right font-semibold">{money(subtotal[k])}</td></tr>
            {items.filter((i) => i.category === k).map((i, n) => (
              <tr key={n} className="text-ash"><td className="py-1 pr-3">{k === "minor_tools" ? `${pct("minor_tools_pct")} % de la mano de obra` : i.description}</td><td className="pr-3">{PERIOD[i.unit] ?? unit(i.unit)}</td>
                <td className="pr-3 text-right">{Number(Number(i.quantity).toPrecision(6))}</td><td className="pr-3 text-right">{money(i.unit_price)}</td><td className="text-right">{money(i.cost)}</td></tr>
            ))}
          </tbody>
        ))}
        <tbody>
          {closing.map(([name, v]) => <tr key={name}><th scope="row" colSpan={4} className="py-1 text-left font-normal text-ash">{name}</th><td className="text-right">{money(v)}</td></tr>)}
          <tr className="border-t border-gold text-lg"><th scope="row" colSpan={4} className="py-2 text-left">Precio unitario por {unit(String(o.output_unit))}, sin impuestos</th><td className="text-right font-semibold text-gold">{money(o.unit_price_before_tax)}</td></tr>
        </tbody>
      </table>
    </div>
  );
}

/** One formula per line: the engine writes them in a row, separated by semicolons. */
const steps = (f: string) => f.split(/;\s+(?![^()]*\))/).map((x) => x.trim()).filter(Boolean);
function Notes({ title, list }: { title: string; list: string[] }) {
  const shown = [...new Set(list.filter(Boolean))];
  return shown.length ? <section><h4 className="mb-1 font-semibold">{title}</h4><ul className="list-disc pl-5 text-ash">{shown.map((a) => <li key={a}>{a}</li>)}</ul></section> : null;
}
const FIRST: Record<string, string[]> = { beam: ["M_max", "V_abs_max", "deflection_max"], truss2d: ["max_displacement"], member_stress: ["sigma_max_abs", "utilisation_sigma", "tau_max"] };
/** The three figures somebody opens the result for. */
function headline(calc: string, o: Record<string, unknown>): [string, Quantity][] {
  const all = Object.entries(o).filter((e): e is [string, Quantity] => isQuantity(e[1])), first = FIRST[calc];
  // a cantilever has its governing moment on the negative side: "Momento máximo 0" would hide it
  const size = (k: string) => Math.abs(Number((o[k] as Quantity | undefined)?.value ?? 0)), swap = calc === "beam" && size("M_min") > size("M_max");
  return (first ? first.map((k) => all.find(([x]) => x === (swap && k === "M_max" ? "M_min" : k))).filter((e) => e !== undefined) : all).slice(0, 3);
}

/** compact: inside a reply, where the drawing and the numbers lead and the checks open on demand. */
export function Result(p: { r: CalcResult; request: unknown; compact?: boolean }) {
  return <InCalc value={p.r.calc}><Sheet {...p} /></InCalc>;
}

function Sheet({ r, request, compact = false }: { r: CalcResult; request: unknown; compact?: boolean }) {
  const label = useLabel();
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(""), [seal, setSeal] = useState<Seal | null>(null);
  const said = reading(r.aegis.gates), entries = Object.entries(r.result.outputs), lead = headline(r.calc, r.result.outputs);
  const file = async (format: "docx" | "xlsx") => {
    setBusy(format); setError(""); setSeal(null);
    try { const f = await download("report", { ...(request as object), assumed: r.assumed ?? [], job: r.job, format }); save(`horus-${r.calc}.${format}`, f.blob); setSeal(f.seal); }
    catch (e) { setError((e as Error).message); }
    finally { setBusy(""); }
  };
  const checks = (
    <>
      <p className="mb-2 text-[0.95rem] text-ash">Abre una para leer su detalle técnico.</p>
      <GateList gates={r.aegis.gates} detail />
    </>
  );
  return (
    <article aria-label={`Resultado: ${r.title}`} className={compact ? "space-y-5" : "space-y-8"}>
      <div className={compact ? "" : "border-b border-seam pb-6"}>
        <h2 className={compact ? "!text-lg" : ""}>{r.title}</h2>
        <p className={`mb-4 mt-1 ${said.tone === "fail" ? "text-fail" : "text-ash"}`}>{said.text}</p>
        <GateBar gates={r.aegis.gates} />
      </div>
      {lead.length > 0 && <dl aria-label="Resultados principales" className="grid gap-px border border-seam bg-seam sm:grid-cols-[repeat(auto-fit,minmax(12rem,1fr))]">{lead.map(([k, v]) => <div key={k} className="bg-slab px-4 py-3"><dt className="text-[0.95rem] text-ash">{label(k)}</dt><dd className="mt-1 text-2xl font-semibold tabular-nums text-platinum">{quantity(v)}</dd></div>)}</dl>}
      {r.scope && <p role="note" className="border-l-[3px] border-gold-mark bg-ledge px-4 py-3"><b className="font-semibold">Alcance</b>: <span>{r.scope}</span>{r.read_as && <span className="mt-1 block">{r.read_as}</span>}</p>}
      {r.diagram?.kind === "beam" && <Beam d={r.diagram} />}
      {r.diagram?.kind === "section" && <Section d={r.diagram} />}
      {r.diagram?.kind === "truss" && <Truss d={r.diagram} />}
      {r.calc === "apu_matrix" ? <><Apu o={r.result.outputs} inputs={r.result.inputs} />{r.study && <Costs s={r.study} job={r.job ?? {}} unit={unit(String(r.result.outputs.output_unit))} />}</> : <div className="space-y-6">
        <dl className="divide-y divide-seam">
          {entries.filter(([, v]) => !isTable(v)).map(([k, v]) => (
            <div key={k} className="flex flex-wrap justify-between gap-x-6 py-2">
              <dt className="text-ash">{label(k)}</dt><dd className="text-lg tabular-nums [overflow-wrap:anywhere]"><Value v={v} /></dd>
            </div>
          ))}
        </dl>
        {entries.filter(([, v]) => isTable(v)).map(([k, v]) => <div key={k}><h3 className="mb-2">{label(k)}</h3><Value v={v} at={k} /></div>)}
      </div>}
      <section><h3 className="mb-2">Fórmula</h3><div className="space-y-1.5 border-l-[3px] border-volt-mark bg-ledge px-4 py-3 font-mono text-[0.92rem] [overflow-wrap:anywhere]">{steps(t(r.result.formula)).map((f, i) => <p key={i} translate="no">{f}</p>)}</div></section>
      <div className="flex flex-wrap gap-2">
        <button className="btn btn-small" onClick={() => file("docx")} disabled={!!busy}>{busy === "docx" ? "Preparando…" : "Descargar Word"}</button>
        <button className="btn btn-small" onClick={() => file("xlsx")} disabled={!!busy}>{busy === "xlsx" ? "Preparando…" : "Descargar Excel"}</button>
        <button className="btn btn-small" onClick={() => save(`horus-${r.calc}.csv`, csv(r), "text/csv")}>Descargar CSV</button>
        <button className="btn btn-small" onClick={() => save(`horus-${r.calc}.json`, JSON.stringify(r, null, 2))}>Descargar JSON</button>
      </div>
      {seal && <Sealed s={seal} />}
      {error && <Problem>{error}</Problem>}
      {compact ? <details><summary className="min-h-11 py-2 font-semibold">Detalle de las comprobaciones</summary>{checks}</details> : <section><h3>Comprobaciones de AEGIS</h3>{checks}</section>}
      <details className={compact ? "!mt-0" : ""}>
        <summary className="min-h-11 py-2 font-semibold">Método, supuestos y referencias</summary>
        <div className="space-y-4 [overflow-wrap:anywhere]">
          <Notes title="Hipótesis" list={r.result.assumptions} />
          <Notes title="Validez y precisión" list={[...r.result.validity, ...r.result.warnings, r.result.uncertainty]} />
          <Notes title="Referencias" list={r.result.references} />
        </div>
      </details>
      <p className="text-[0.95rem] text-ash">Calculado por {r.agent} en {r.oracle.cache_hit ? "caché" : duration(r.oracle.engine_ms)}.</p>
    </article>
  );
}
