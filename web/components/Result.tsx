"use client";

import { useState } from "react";
import { download, type CalcResult } from "@/lib/api";
import { csv, decimal, duration, isQuantity, label, num, quantity, reading, save } from "@/lib/format";
import { Problem } from "./Bits";
import { Beam, Truss } from "./Diagram";
import { GateBar, GateList } from "./Gates";

const TEXT: Record<string, string> = {
  tension: "tensión", compression: "compresión", zero: "cero", "positive = downward": "positivo hacia abajo",
  "statically determinate": "isostática", "statically indeterminate": "hiperestática",
};

function Value({ v }: { v: unknown }) {
  if (isQuantity(v)) return <>{quantity(v)}</>;
  if (typeof v === "number") return <>{num(v)}</>;
  if (typeof v === "boolean") return <>{v ? "sí" : "no"}</>;
  if (v === null || v === undefined) return <>—</>;
  if (Array.isArray(v) && v.every((x) => typeof x !== "object" || x === null || isQuantity(x)))
    return <>{v.map((x, i) => <span key={i}>{i ? ", " : ""}<Value v={x} /></span>)}</>;
  if (Array.isArray(v)) return <Table rows={v as Record<string, unknown>[]} />;
  if (typeof v === "object")
    return <dl className="grid grid-cols-[auto_1fr] gap-x-3">{Object.entries(v).map(([k, x]) => <div key={k} className="contents"><dt className="text-ash">{label(k)}</dt><dd><Value v={x} /></dd></div>)}</dl>;
  return <>{TEXT[String(v)] ?? decimal(String(v))}</>;
}

function Table({ rows }: { rows: Record<string, unknown>[] }) {
  const cols = [...new Set(rows.flatMap((r) => Object.keys(r)))];
  return (
    <div className="overflow-x-auto" tabIndex={0} role="group" aria-label="Tabla de resultados">
      <table className="data">
        <thead><tr>{cols.map((c) => <th key={c} scope="col">{label(c)}</th>)}</tr></thead>
        <tbody>{rows.map((r, i) => <tr key={i}>{cols.map((c) => <td key={c}>{c in r ? <Value v={r[c]} /> : ""}</td>)}</tr>)}</tbody>
      </table>
    </div>
  );
}

const isTable = (v: unknown) => typeof v === "object" && v !== null && !isQuantity(v);

/** compact: inside a reply, where the drawing and the numbers lead and the checks open on demand. */
export function Result({ r, request, compact = false }: { r: CalcResult; request: unknown; compact?: boolean }) {
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const said = reading(r.aegis.gates), entries = Object.entries(r.result.outputs);
  const word = async () => {
    setBusy(true); setError("");
    try { save(`horus-${r.calc}.docx`, await download("report", request)); }
    catch (e) { setError((e as Error).message); }
    finally { setBusy(false); }
  };
  const checks = (
    <>
      <p className="mb-2 text-[0.95rem] text-ash">Abre una para leer el detalle técnico, que el motor escribe en inglés.</p>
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
      {r.diagram?.kind === "beam" && <Beam d={r.diagram} />}
      {r.diagram?.kind === "truss" && <Truss d={r.diagram} />}
      <div className="space-y-6">
        <dl className="divide-y divide-seam">
          {entries.filter(([, v]) => !isTable(v)).map(([k, v]) => (
            <div key={k} className="flex flex-wrap justify-between gap-x-6 py-2">
              <dt className="text-ash">{label(k)}</dt><dd className="text-lg tabular-nums [overflow-wrap:anywhere]"><Value v={v} /></dd>
            </div>
          ))}
        </dl>
        {entries.filter(([, v]) => isTable(v)).map(([k, v]) => <div key={k}><h3 className="mb-2">{label(k)}</h3><Value v={v} /></div>)}
      </div>
      <div className="flex flex-wrap gap-2">
        <button className="btn btn-small" onClick={word} disabled={busy}>{busy ? "Preparando…" : "Descargar Word"}</button>
        <button className="btn btn-small" onClick={() => save(`horus-${r.calc}.csv`, csv(r), "text/csv")}>Descargar CSV</button>
        <button className="btn btn-small" onClick={() => save(`horus-${r.calc}.json`, JSON.stringify(r, null, 2))}>Descargar JSON</button>
      </div>
      {error && <Problem>{error}</Problem>}
      {compact ? <details><summary className="min-h-11 py-2 font-semibold">Detalle de las comprobaciones</summary>{checks}</details> : <section><h3>Comprobaciones de AEGIS</h3>{checks}</section>}
      <details className={compact ? "!mt-0" : ""}>
        <summary className="min-h-11 py-2 font-semibold">Método, supuestos y referencias</summary>
        <div lang="en" className="space-y-3 text-ash [overflow-wrap:anywhere]">
          <p>{r.result.formula}</p>
          <ul className="list-disc pl-5">{[...r.result.assumptions, ...r.result.validity, ...r.result.warnings, r.result.uncertainty].filter(Boolean).map((a) => <li key={a}>{a}</li>)}</ul>
          <ul className="list-disc pl-5">{r.result.references.map((a) => <li key={a}>{a}</li>)}</ul>
        </div>
      </details>
      <p className="text-[0.95rem] text-ash">Calculado por {r.agent} en {r.oracle.cache_hit ? "caché" : duration(r.oracle.engine_ms)}.</p>
    </article>
  );
}
