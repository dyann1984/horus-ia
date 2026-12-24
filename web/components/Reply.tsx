"use client";

import Link from "next/link";
import { useState, type FormEvent } from "react";
import { api, type Answer, type Calculator, type CalcResult, type Sheet } from "@/lib/api";
import { addCard, type Turn } from "@/lib/talks";
import { duration, num } from "@/lib/format";
import { t } from "@/i18n/core";
import { useApi } from "@/lib/useApi";
import { openAccess } from "./Access";
import { Problem } from "./Bits";
import { Curve } from "./Curve";
import { Icon } from "./Icon";
import { JsonForm, blank, filled, type Json } from "./JsonForm";
import { Markdown } from "./Markdown";
import { Result } from "./Result";
import { Timeline } from "./Timeline";

function checked(a: Answer): { tone: string; mark: string; text: string } {
  const g = a.grounding, some = g && g.quantities ? `${g.traced} de ${g.quantities} cantidades coinciden con un cálculo o con tus datos.` : "";
  switch (a.verdict) {
    case "TRACED": return { tone: "text-gold", mark: "✓", text: `Rastreada: ${some}` };
    case "PARTIAL": return { tone: "text-platinum", mark: "!", text: ["Rastreo parcial.", some, g?.untraced.length ? `Sin respaldo: ${g.untraced.join("; ")}.` : "", a.assumed?.length ? `Precios o cantidades que no aparecen en tu mensaje: ${a.assumed.join("; ")}.` : ""].filter(Boolean).map((x) => t(x)).join(" ") };
    case "FAIL": return { tone: "text-fail", mark: "✕", text: "AEGIS rechazó un cálculo de esta respuesta. No la uses." };
    case "NUMERIC": return { tone: "text-gold", mark: "✓", text: `Los valores coinciden con el cálculo numérico${g?.quantities ? ` (${g.traced} de ${g.quantities})` : ""}. Es una aproximación, no una demostración.` };
    case "SOURCED": return { tone: "text-platinum", mark: "!", text: "Consultó tus documentos. Compara la respuesta con los pasajes citados." };
    case "NO_MODEL": return { tone: "text-ash", mark: "–", text: "Sin cálculo que comprobar todavía." };
    default: return { tone: "text-platinum", mark: "!", text: "Ninguna herramienta comprobó esta respuesta. Revísala antes de usarla." };
  }
}

/** The calculator that fits, inside the reply. Its result joins the conversation. */
function Fill({ talk, turn, offers }: { talk: string; turn: number; offers: Answer["plan"]["calculators"] }) {
  const tools = useApi<{ calculators: Calculator[] }>("tools").data;
  const [id, setId] = useState<string | null>(null), [inputs, setInputs] = useState<Json>({}), [error, setError] = useState(""), [busy, setBusy] = useState(false);
  const open = (cid: string) => { const c = tools?.calculators.find((x) => x.id === cid); if (c) { setId(cid); setInputs(blank(c.example as Json)); setError(""); } };
  const run = async (e: FormEvent) => {
    e.preventDefault(); setBusy(true); setError("");
    const request = { calc: id!, inputs: filled(inputs) };
    try { const r = await api<CalcResult>("solve", request); setId(null); addCard(talk, turn, { ...r, request }); }
    catch (err) { setError((err as Error).message); } finally { setBusy(false); }
  };
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap gap-2">{offers.map((c) => <button key={c.id} className="btn btn-small !min-h-11 aria-pressed:border-gold" aria-pressed={id === c.id} disabled={!tools} onClick={() => open(c.id)}><Icon name="lab" className="size-4 text-gold" />{c.title}</button>)}</div>
      {id && (
        <form key={id} onSubmit={run} className="panel space-y-4 p-4 sm:p-5">
          <div><h3>{offers.find((o) => o.id === id)!.title}</h3><p className="text-ash">Escribe los datos de tu problema, cada uno con su unidad. No hay valores de ejemplo.</p></div>
          <JsonForm value={inputs} onChange={setInputs} name="" path="" />
          {error && <Problem>{error}</Problem>}
          <button className="btn btn-main" disabled={busy}>{busy ? "Calculando…" : "Calcular"}</button>
        </form>
      )}
    </div>
  );
}

/** The arithmetic of a reply, step by step. A value the visitor did not give is marked as assumed. */
function Worksheet({ h }: { h: Sheet }) {
  return (
    <section className="panel space-y-4 p-4 sm:p-5">
      <h3>Hoja de cálculo</h3>
      <div className="overflow-x-auto" tabIndex={0} role="group" aria-label="Datos y pasos">
        <table className="data">
          <thead><tr><th scope="col">Nombre</th><th scope="col">Dato o fórmula</th><th scope="col">Valor</th></tr></thead>
          <tbody>
            {h.values.map((v) => <tr key={v.name}><td className="font-mono">{v.name}</td><td className={v.given === false ? "text-gold" : "text-ash"}>{v.given === false ? "Supuesto por el modelo" : v.earlier ? "Resultado anterior" : "Dato"}</td><td className="tabular-nums">{v.value}</td></tr>)}
            {h.steps.map((r) => <tr key={r.name}><td className="font-mono">{r.name}</td><td className="font-mono">{r.expr}</td><td className="tabular-nums font-semibold">{num(r.value)} {r.unit}</td></tr>)}
          </tbody>
        </table>
      </div>
      <p className="text-[0.95rem] text-ash">Aritmética y unidades comprobadas. La elección de las fórmulas es del modelo: revísala.</p>
    </section>
  );
}

const WHY = { norm: "Norma sin respaldo", method: "Dato del método", strength: "Conclusión sin comprobar" };

/** What HORUS took out of the model's text because nothing supports it. It stays readable, apart from the answer. */
function Withheld({ list }: { list: NonNullable<Answer["withheld"]> }) {
  return (
    <details className="border-l-2 border-gold-mark pl-3">
      <summary className="min-h-9 py-1 font-semibold">Corregido y retirado por HORUS ({list.length})</summary>
      <p className="py-1 text-ash">HORUS quitó de esta respuesta lo que ningún cálculo ni documento respalda.</p>
      <ul className="space-y-1.5 pb-2 text-[0.95rem]">{list.map((w, i) => <li key={i}><b className="font-semibold">{WHY[w.kind]}</b>: <s translate="no" className="text-ash">{w.text}</s>{w.value && <> <span>{`Corregido a ${w.value}`}</span></>}</li>)}</ul>
    </details>
  );
}

export function Reply({ t, talk, turn, again }: { t: Turn; talk: string; turn: number; again: () => void }) {
  const a = t.answer, [copied, setCopied] = useState(false), now = t.steps.at(-1);
  const total = t.steps.reduce((n, s) => n + (s.ms ?? 0), 0), check = a && checked(a);
  return (
    <article aria-label="Respuesta de HORUS" className="min-w-0 space-y-5">
      <div className="flex items-center gap-3">
        <img src="/brand/emblem-small.webp" width={30} height={32} alt="" className={t.live ? "node-run" : ""} />
        <p className="font-semibold" style={{ fontFamily: "var(--font-display)" }}>HORUS</p>
        {t.live && <p role="status" className="min-w-0 truncate text-volt">{now ? `${now.title}, ${now.module}` : "Enviando el problema…"}</p>}
      </div>
      {t.text && <Markdown text={t.text} />}
      {a?.curves.map((c, i) => <div key={i} className="panel p-4 sm:p-5"><Curve d={c} /></div>)}
      {a?.sheets?.map((h, i) => <Worksheet key={i} h={h} />)}
      {a?.cards.map((c, i) => <div key={i} className="panel p-4 sm:p-5"><Result r={c} request={c.request} compact /></div>)}
      {a && a.mode === "deterministic" && !a.cards.length && a.plan.calculators.length > 0 && !a.curves.length && <Fill talk={talk} turn={turn} offers={a.plan.calculators} />}
      {a && a.sources.length > 0 && (
        <section>
          <h3 className="mb-2">Fuentes</h3>
          <ul className="space-y-1">{a.sources.map((h, i) => (
            <li key={i}><details className="border-l-2 border-gold-mark pl-3"><summary className="min-h-9 py-1 [overflow-wrap:anywhere]"><span translate="no">{h.path}</span>, líneas {h.lines}</summary>
              <p translate="no" className="whitespace-pre-wrap py-2 text-ash [overflow-wrap:anywhere]">{h.text}</p><p className="pb-2 text-[0.9rem] text-ash">Huella SHA-256: {h.sha256_12}</p></details></li>
          ))}</ul>
        </section>
      )}
      {!!a?.withheld?.length && <Withheld list={a.withheld} />}
      {t.error && <Problem retry={again}>{t.error}</Problem>}
      {a?.note && <p className="text-ash">{a.note} {(a.reason === "needs_access" || a.reason === "allowance") && <button className="underline hover:text-platinum" onClick={openAccess}>Abrir acceso</button>}</p>}
      {a && check && (
        <div className="space-y-3 border-t border-seam pt-3 text-[0.95rem]">
          <p><span aria-hidden className={`mr-2 font-bold ${check.tone}`}>{check.mark}</span>{check.text}</p>
          <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-ash">
            <span>{a.mode === "model" ? `${a.model}, ${num(a.tokens)} tokens` : "Sin modelo de lenguaje, 0 tokens"}</span>
            <button className="flex min-h-9 items-center gap-1.5 hover:text-platinum" onClick={() => navigator.clipboard.writeText(t.text).then(() => setCopied(true), () => undefined)}><Icon name="copy" className="size-4" />{copied ? "Copiada" : "Copiar"}</button>
            <Link href="/network" className="flex min-h-9 items-center gap-1.5 no-underline hover:text-platinum"><Icon name="network" className="size-4" />Ver en la red</Link>
          </div>
        </div>
      )}
      {t.steps.length > 0 && (
        <details className="wide:hidden">
          <summary className="min-h-11 py-2 text-ash">{t.steps.length} pasos en {duration(total)}</summary>
          <div className="pt-2"><Timeline steps={t.steps} answer={a} open /></div>
        </details>
      )}
    </article>
  );
}
