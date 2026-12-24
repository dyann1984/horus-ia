"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState, type FormEvent } from "react";
import { api, type Calculator, type CalcResult, type Capability, type CurveStudy, type Space } from "@/lib/api";
import { isQuantity, label, unit } from "@/lib/format";
import { InCalc } from "@/lib/names";
import { choose, useTalks } from "@/lib/talks";
import { useApi } from "@/lib/useApi";
import { Problem, Waiting } from "./Bits";
import { Calculate } from "./Calculate";
import { Curve } from "./Curve";
import { Documents } from "./Documents";
import { Icon } from "./Icon";
import { report, startIn } from "./Intelligence";
import { JsonForm, blank, filled, type Json } from "./JsonForm";
import { Result } from "./Result";

const said = (c: Capability) => (c.state === "pending" ? "Pendiente" : c.available ? "Disponible" : "Necesita un modelo");
const tone = (c: Capability) => (c.state === "pending" ? "border-dashed border-edge text-ash" : c.available ? "border-gold bg-gold/15 text-gold" : "border-volt text-volt");

export function SpaceList() {
  const { data, error, reload } = useApi<{ spaces: Space[] }>("spaces");
  if (error) return <div className="mt-6"><Problem retry={reload}>{error}</Problem></div>;
  if (!data) return <Waiting />;
  return (
    <ul className="mt-8 border-t border-seam">
      {data.spaces.map((s) => {
        const now = s.capabilities.filter((c) => c.available).length, later = s.capabilities.filter((c) => c.state === "pending").length, model = s.capabilities.length - now - later;
        return (
          <li key={s.id} className="border-b border-seam">
            <Link href={`/spaces/${s.id}`} className="group grid gap-x-8 gap-y-2 py-5 no-underline hover:bg-slab lg:grid-cols-[17rem_minmax(0,1fr)_11rem] lg:px-3">
              <h2 className="!text-xl group-hover:text-gold">{s.name}</h2>
              <div><p>{s.summary}</p><p className="mt-1 text-[0.95rem] text-ash">{s.capabilities.filter((c) => c.available).map((c) => c.name).join(". ")}.</p></div>
              <p className="lg:text-right"><span className="text-gold">{now} {now === 1 ? "disponible" : "disponibles"}</span><span className="ml-3 text-ash lg:ml-0 lg:block">{[model ? `${model} con modelo` : "", later ? `${later} ${later === 1 ? "pendiente" : "pendientes"}` : ""].filter(Boolean).join(", ")}</span></p>
            </Link>
          </li>
        );
      })}
    </ul>
  );
}

function MathTool() {
  const [f, setF] = useState("x^3 - 4x + 1"), [a, setA] = useState("-3"), [b, setB] = useState("3"), [out, setOut] = useState<CurveStudy | null>(null), [error, setError] = useState(""), [busy, setBusy] = useState(false);
  const go = async (e: FormEvent) => {
    e.preventDefault(); setBusy(true); setError("");
    try { setOut(await api<CurveStudy>("math", { expression: f, a: Number(a.replace(",", ".")), b: Number(b.replace(",", ".")) })); }
    catch (err) { setOut(null); setError((err as Error).message); } finally { setBusy(false); }
  };
  return (
    <div className="grid gap-8 lg:grid-cols-[21rem_minmax(0,1fr)]">
      <form onSubmit={go} className="space-y-4">
        <div><label htmlFor="fx" className="mb-1 block text-ash">f(x)</label><input id="fx" className="field font-mono" maxLength={200} required value={f} onChange={(e) => setF(e.target.value)} /></div>
        <div className="grid grid-cols-2 gap-3">
          <div><label htmlFor="xa" className="mb-1 block text-ash">Desde</label><input id="xa" className="field" inputMode="decimal" required value={a} onChange={(e) => setA(e.target.value)} /></div>
          <div><label htmlFor="xb" className="mb-1 block text-ash">Hasta</label><input id="xb" className="field" inputMode="decimal" required value={b} onChange={(e) => setB(e.target.value)} /></div>
        </div>
        <p className="text-[0.95rem] text-ash">Usa ^ para potencias. Funciones: sin, cos, tan, exp, ln, log, sqrt, abs y sus inversas.</p>
        {error && <Problem>{error}</Problem>}
        <button className="btn btn-main" disabled={busy}>{busy ? "Calculando…" : "Estudiar función"}</button>
      </form>
      <div className="min-w-0" aria-live="polite">{out ? <Curve d={out} /> : <p className="border border-dashed border-seam px-6 py-14 text-center text-ash">Aquí verás la curva, sus raíces, extremos e integral.</p>}</div>
    </div>
  );
}

/** A value somebody already has, against the engine: AEGIS says whether they agree. */
function Claims({ list }: { list: Calculator[] }) {
  const [id, setId] = useState("ac_power"), calc = list.find((c) => c.id === id) ?? list[0];
  const [inputs, setInputs] = useState<Json>(() => blank(calc.example as Json)), [units, setUnits] = useState<Record<string, string> | null>(null), [claims, setClaims] = useState<Record<string, string>>({});
  const [out, setOut] = useState<CalcResult | null>(null), [error, setError] = useState(""), [busy, setBusy] = useState(false);
  const reset = () => { setUnits(null); setClaims({}); setOut(null); setError(""); };
  const pick = (v: string) => { setId(v); setInputs(blank(list.find((c) => c.id === v)!.example as Json)); reset(); };
  const go = async (e: FormEvent) => {
    e.preventDefault(); setBusy(true); setError("");
    try {
      if (!units) {
        const r = await api<CalcResult>("solve", { calc: calc.id, inputs: filled(inputs) });
        setUnits(Object.fromEntries(Object.entries(r.result.outputs).flatMap(([k, v]) => (isQuantity(v) ? [[k, v.unit]] : []))));
      } else setOut(await api<CalcResult>("solve", { calc: calc.id, inputs: filled(inputs), claims: Object.fromEntries(Object.entries(claims).filter(([, v]) => v.trim())) }));
    } catch (err) { setOut(null); setError((err as Error).message); } finally { setBusy(false); }
  };
  return (
    <div className="grid gap-8 lg:grid-cols-[25rem_minmax(0,1fr)]">
      <form onSubmit={go} className="space-y-4">
        <div><label htmlFor="cc" className="mb-1 block text-ash">Cálculo que quieres revisar</label><select id="cc" className="field" value={calc.id} onChange={(e) => pick(e.target.value)}>{list.map((c) => <option key={c.id} value={c.id}>{c.title}</option>)}</select></div>
        <InCalc value={calc.id}><JsonForm key={calc.id} value={inputs} onChange={(v) => { setInputs(v); reset(); }} name="" path="" /></InCalc>
        {units && (
          <fieldset className="space-y-3 border-t border-seam pt-4">
            <legend className="sr-only">Valores declarados</legend>
            <p>Escribe los valores que quieres comprobar. Deja vacíos los demás.</p>
            {Object.entries(units).map(([k, u]) => <div key={k}><label htmlFor={`c-${k}`} className="mb-1 block text-ash">{label(k, "", calc.id)}, en {unit(u)}</label><input id={`c-${k}`} className="field" placeholder={`valor ${u}`} value={claims[k] ?? ""} onChange={(e) => setClaims({ ...claims, [k]: e.target.value })} /></div>)}
          </fieldset>
        )}
        {error && <Problem>{error}</Problem>}
        <button className="btn btn-main" disabled={busy || (!!units && !Object.values(claims).some((v) => v.trim()))}>{busy ? "Calculando…" : units ? "Contrastar" : "Continuar"}</button>
      </form>
      <div className="min-w-0" aria-live="polite">{out ? <Result r={out} request={{ calc: calc.id, inputs: filled(inputs), claims }} /> : <p className="border border-dashed border-seam px-6 py-14 text-center text-ash">Aquí verás si el valor declarado coincide con el cálculo.</p>}</div>
    </div>
  );
}

function Reports() {
  const s = useTalks(), [error, setError] = useState(""), [busy, setBusy] = useState("");
  const list = s.talks.filter((t) => t.turns.some((x) => x.answer));
  const get = async (id: string, f: "docx" | "xlsx") => { setBusy(id + f); setError(""); try { await report(list.find((t) => t.id === id)!, f); } catch (e) { setError((e as Error).message); } finally { setBusy(""); } };
  return (
    <div className="max-w-[52rem]">
      <p className="mb-4 text-ash">El servidor repite los cálculos de la conversación, escribe el archivo, lo vuelve a abrir y solo lo entrega si está completo.</p>
      {error && <div className="mb-4"><Problem>{error}</Problem></div>}
      {!list.length && <p>Todavía no hay conversaciones con respuesta. <Link href="/consulta" className="underline">Empieza una</Link> y vuelve aquí.</p>}
      <ul className="divide-y divide-seam">{list.map((t) => (
        <li key={t.id} className="flex flex-wrap items-center justify-between gap-3 py-3"><span className="min-w-0 flex-1 basis-60 [overflow-wrap:anywhere]">{t.title}</span>
          <span className="flex gap-2">{(["docx", "xlsx"] as const).map((f) => <button key={f} className="btn btn-small" disabled={!!busy} onClick={() => get(t.id, f)}>{busy === t.id + f ? "Preparando…" : f === "docx" ? "Word" : "Excel"}</button>)}</span></li>
      ))}</ul>
    </div>
  );
}

function Calculators({ list }: { list: Calculator[] }) {
  const [id, setId] = useState<string | null>(list[0]?.id ?? null);
  return <Calculate list={list} chosen={id} choose={setId} />;
}

export function SpaceView({ id }: { id: string }) {
  const router = useRouter(), s = useTalks(), [text, setText] = useState("");
  const spaces = useApi<{ spaces: Space[] }>("spaces"), tools = useApi<{ calculators: Calculator[] }>("tools");
  const here = spaces.data?.spaces.find((x) => x.id === id);
  if (spaces.error) return <Problem retry={spaces.reload}>{spaces.error}</Problem>;
  if (!spaces.data || (["engineering", "finance", "evaluation"].includes(id) && !tools.data && !tools.error)) return <Waiting />;
  if (!here) return <p>Ese módulo no existe. <Link href="/spaces" className="underline">Ver todos los módulos</Link></p>;
  const all = tools.data?.calculators ?? [], own = s.talks.filter((t) => t.space === id && t.turns.length).slice(0, 5);
  const go = (e: FormEvent) => { e.preventDefault(); startIn(id, text); router.push("/consulta"); };
  const tool: Record<string, [string, React.ReactNode]> = {
    engineering: ["Calculadoras de ingeniería", <Calculators key="e" list={all.filter((c) => c.agent !== "MIDAS")} />],
    finance: ["Calculadoras económicas", <Calculators key="f" list={all.filter((c) => c.agent === "MIDAS")} />],
    math: ["Estudio de una función", <MathTool key="m" />], science: ["Consulta tus fuentes", <Documents key="s" />], documents: ["Busca en tus archivos", <Documents key="d" />],
    evaluation: ["Contrasta un valor", <Claims key="c" list={all} />], reports: ["Informes de tus conversaciones", <Reports key="r" />],
  };
  return (
    <>
      <p className="mb-2"><Link href="/spaces" className="text-ash hover:text-platinum">Módulos de trabajo</Link></p>
      <h1>{here.name}</h1>
      <p className="mt-2 max-w-[60ch] text-lg text-ash">{here.summary}</p>
      <div className="mt-8 grid gap-8 lg:grid-cols-[minmax(0,1fr)_25rem]">
        <section>
          <h2 className="mb-3">Conversa en este módulo</h2>
          <form onSubmit={go} className="space-y-3">
            <label htmlFor="space-ask" className="sr-only">Problema</label>
            <textarea id="space-ask" rows={4} maxLength={8000} className="field" placeholder="Describe el problema con sus datos" value={text} onChange={(e) => setText(e.target.value)} />
            <button className="btn btn-main"><Icon name="talk" />{text.trim() ? "Enviar a HORUS" : "Abrir conversación"}</button>
          </form>
          {own.length > 0 && <ul className="mt-6 divide-y divide-seam border-y border-seam">{own.map((t) => <li key={t.id}><button className="min-h-11 w-full py-2 text-left hover:text-gold" onClick={() => { void choose(t.id); router.push("/consulta"); }}>{t.title}</button></li>)}</ul>}
        </section>
        <section className="panel p-5">
          <h2 className="mb-3 !text-lg">Qué hace hoy</h2>
          <ul className="space-y-3">{here.capabilities.map((c) => (
            <li key={c.name} className="flex items-start justify-between gap-4"><span>{c.name}{c.by && <span className="block text-[0.92rem] text-ash">{c.by}</span>}</span><span className={`cut shrink-0 border px-2 py-0.5 text-[0.88rem] ${tone(c)}`}>{said(c)}</span></li>
          ))}</ul>
        </section>
      </div>
      {tool[id] && <section className="mt-12 border-t border-seam pt-8"><h2 className="mb-5">{tool[id][0]}</h2>{tools.error && !all.length ? <Problem retry={tools.reload}>{tools.error}</Problem> : tool[id][1]}
        {id === "evaluation" && <p className="mt-8"><Link href="/arena" className="underline">Medir el motor completo en Benchmark Arena</Link></p>}</section>}
    </>
  );
}
