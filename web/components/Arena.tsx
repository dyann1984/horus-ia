"use client";

import { locale } from "@/i18n/core";
import { useState } from "react";
import { api, type BenchResult, type BenchRow, type Evidence, type Run } from "@/lib/api";
import { duration, num } from "@/lib/format";
import { useApi } from "@/lib/useApi";
import { Problem, Share, Waiting } from "./Bits";

const SETS: Record<string, string> = { pharaoh: "PHARAOH", dev: "Desarrollo", holdout: "Reserva" };
const AREA: Record<string, string> = { structural: "Estructuras y civil", electrical: "Eléctrica", hydraulic: "Hidráulica", mechanical: "Mecánica", financial: "Costos" };

function LiveRun() {
  const [set, setSet] = useState("pharaoh");
  const [r, setR] = useState<BenchResult | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [at, setAt] = useState<BenchRow | null>(null);
  const run = async () => {
    setBusy(true); setError(""); setR(null); setAt(null);
    try {
      const job = await api<Run & { result: BenchResult; error?: string }>("benchmark", { set });
      if (job.state !== "done") throw new Error(job.error ?? "La medición no terminó.");
      setR(job.result);
    } catch (e) { setError((e as Error).message); } finally { setBusy(false); }
  };
  return (
    <section className="mt-10 border border-seam bg-slab p-5 sm:p-7">
      <h2>Mide el motor ahora</h2>
      <p className="mt-2 max-w-[65ch] text-ash">El servidor resuelve cada problema, compara con la solución exacta y luego mete un error del 5 % para ver si AEGIS lo detecta. No usa modelo ni cuota.</p>
      <div className="mt-5 flex flex-wrap items-end gap-2">
        <div><label htmlFor="set" className="mb-1 block text-ash">Conjunto</label>
          <select id="set" className="field w-auto" value={set} onChange={(e) => setSet(e.target.value)}>
            <option value="pharaoh">PHARAOH, 135 problemas</option><option value="dev">Desarrollo, 200 problemas</option><option value="holdout">Reserva, 120 problemas</option>
          </select></div>
        <button className="btn btn-main" onClick={run} disabled={busy}>{busy ? "Midiendo…" : "Ejecutar medición"}</button>
      </div>
      <div aria-live="polite">
        {busy && <Waiting>Resolviendo los problemas en el servidor. Tarda unos segundos.</Waiting>}
        {error && <div className="mt-5"><Problem>{error}</Problem></div>}
        {r && (
          <div className="mt-7">
            <p className="text-lg">{r.exact} de {r.problems} exactos, {r.faults_detected} errores detectados y {r.false_alarms} falsas alarmas, en {num(r.seconds)} s.</p>
            <div className="mt-5 space-y-4" onPointerLeave={() => setAt(null)}>
              {Object.entries(Object.groupBy(r.rows, (x) => x.discipline)).map(([d, rows]) => (
                <div key={d}>
                  <p className="mb-1.5 text-ash">{AREA[d] ?? d}: {rows!.filter((x) => x.ok).length} de {rows!.length}</p>
                  <div className="flex flex-wrap gap-[3px]" aria-hidden>
                    {rows!.map((x) => (
                      <span key={x.id} onPointerEnter={() => setAt(x)} className={`grid size-5 place-items-center text-[13px] leading-none ${x.ok && x.fault_detected ? "bg-gold-mark" : "border border-fail text-fail"}`}>{x.ok && x.fault_detected ? "" : "✕"}</span>
                    ))}
                  </div>
                </div>
              ))}
            </div>
            <p className="mt-3 min-h-6 text-ash">{at ? `${at.id}: ${at.ok ? "exacto" : "no coincide"}, error ${at.fault_detected ? "detectado" : "no detectado"}, ${num(at.ms)} ms` : "Cada cuadro es un problema."}</p>
          </div>
        )}
      </div>
    </section>
  );
}

const Scroll = ({ label, children }: { label: string; children: React.ReactNode }) => <div className="overflow-x-auto" tabIndex={0} role="group" aria-label={label}>{children}</div>;

export function Arena() {
  const { data: d, error, reload } = useApi<Evidence>("evidence");
  const versions = d ? [...new Set(d.engine.map((e) => e.version))] : [];
  const versus = (v: string, s: string) => d!.engine.find((e) => e.version === v && e.set === s)!;
  return (
    <>
      <LiveRun />
      {error && <div className="mt-10"><Problem retry={reload}>{error}</Problem></div>}
      {!d && !error && <Waiting />}
      {d && (
        <div className="mt-16 space-y-16">
          <section>
            <h2>El motor, versión por versión</h2>
            <p className="mb-5 mt-2 max-w-[65ch] text-ash">Problemas con solución exacta conocida. V7 usa el motor de V6 con una corrección en vigas: los momentos junto a un empotramiento o un momento aplicado salían algo bajos. V8 conserva ese motor sin cambios.</p>
            <Scroll label="Motor por versión">
              <table className="data min-w-[46rem]">
                <thead><tr><th scope="col">Versión</th>{Object.keys(SETS).map((s) => <th key={s} scope="col">{SETS[s]}: exactos</th>)}{Object.keys(SETS).map((s) => <th key={s} scope="col">{SETS[s]}: errores detectados</th>)}</tr></thead>
                <tbody>{versions.map((v) => (
                  <tr key={v}><th scope="row" className="!text-platinum">{v}</th>
                    {Object.keys(SETS).map((s) => <td key={s}>{versus(v, s).exact}/{versus(v, s).problems}<Share value={versus(v, s).exact} of={versus(v, s).problems} /></td>)}
                    {Object.keys(SETS).map((s) => <td key={s}>{versus(v, s).faults_detected}/{versus(v, s).problems}<Share value={versus(v, s).faults_detected} of={versus(v, s).problems} /></td>)}
                  </tr>
                ))}</tbody>
              </table>
            </Scroll>
          </section>
          <section>
            <h2>Con modelo de lenguaje: V3, V4 y V5</h2>
            <p className="mb-5 mt-2 max-w-[65ch] text-ash">Los mismos {d.live_campaign[0].common.problems} problemas resueltos por cada versión con {d.live_campaign[0].model}. La cuota diaria detuvo parte de la campaña: esos problemas no cuentan ni a favor ni en contra.</p>
            <Scroll label="Campaña con modelo">
              <table className="data min-w-[34rem]">
                <thead><tr><th scope="col">Versión</th><th scope="col">Aciertos en los comunes</th><th scope="col">Aciertos en todo lo resuelto</th><th scope="col" className="num">Tokens</th></tr></thead>
                <tbody>{d.live_campaign.map((c) => (
                  <tr key={c.version}><th scope="row" className="!text-platinum">{c.version}</th><td>{c.common.passed}/{c.common.problems}<Share value={c.common.passed} of={c.common.problems} /></td><td>{c.passed}/{c.problems}</td><td className="num">{num(c.tokens)}</td></tr>
                ))}</tbody>
              </table>
            </Scroll>
          </section>
          <section>
            <h2>Entregables completos: V5 y V6</h2>
            <p className="mb-5 mt-2 max-w-[65ch] text-ash">La prueba OSIRIS tiene 24 problemas. Solo se ha ejecutado uno por versión, y no es el mismo, así que todavía no permite decir cuál es mejor.</p>
            <Scroll label="Prueba OSIRIS">
              <table className="data min-w-[34rem]">
                <thead><tr><th scope="col">Versión</th><th scope="col">Superados</th><th scope="col" className="num">Llamadas al modelo</th><th scope="col" className="num">Tokens</th><th scope="col" className="num">Tiempo</th></tr></thead>
                <tbody>{d.osiris.map((o) => <tr key={o.version}><th scope="row" className="!text-platinum">{o.version}</th><td>{`${o.passed} de ${o.problems} ejecutados`}</td><td className="num">{o.model_calls}</td><td className="num">{num(o.tokens)}</td><td className="num">{duration(o.seconds_median * 1000)}</td></tr>)}</tbody>
              </table>
            </Scroll>
          </section>
          <section>
            <h2>Pilotos con tareas de PLE</h2>
            <p className="mb-5 mt-2 max-w-[65ch] text-ash">La misma tarea de desarrollo, ejecutada una vez por piloto y evaluada en local. Las dos veces obtuvo 0: por eso HORUS todavía no se ha presentado al concurso.</p>
            <Scroll label="Pilotos PLE">
              <table className="data min-w-[34rem]">
                <thead><tr><th scope="col">Versión</th><th scope="col">Fecha</th><th scope="col" className="num">Puntuación</th><th scope="col" className="num">Tokens</th><th scope="col" className="num">Tiempo</th></tr></thead>
                <tbody>{d.ple_pilots.map((p) => <tr key={p.date}><th scope="row" className="!text-platinum">{p.version}</th><td>{new Date(p.date).toLocaleDateString(locale(), { dateStyle: "medium" })}</td><td className="num">{p.score.toFixed(1)}</td><td className="num">{num(p.tokens_in + p.tokens_out)}</td><td className="num">{num(Math.round(p.seconds / 60))} min</td></tr>)}</tbody>
              </table>
            </Scroll>
          </section>
          <details>
            <summary className="min-h-11 py-2 font-semibold">Archivos de origen y sus huellas ({d.sources.length})</summary>
            <ul className="mt-2 space-y-1 font-mono text-[0.85rem] text-ash [overflow-wrap:anywhere]">{d.sources.map((s) => <li key={s.file + s.sha256}>{s.sha256.slice(0, 16)} {s.file}</li>)}</ul>
          </details>
        </div>
      )}
    </>
  );
}
