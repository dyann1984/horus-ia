"use client";

import { useRef, useState, type FormEvent } from "react";
import type { Doc, Step } from "@/lib/api";
import { accept, mxn, tell, type Project, type Proposal, type Said } from "@/lib/projects";
import { Problem } from "./Bits";
import { Files } from "./Files";
import { Icon } from "./Icon";
import { Markdown } from "./Markdown";
import { Timeline } from "./Timeline";

const TRY = ["Baja el costo 5 %", "Quiero terminar antes", "¿Qué pasa si la hago de dos niveles?", "¿Cuánto cuesta el cemento?"];
const WHY: Record<string, string> = {
  needs_access: "Respondió HORUS sin modelo de lenguaje. Entra en tu cuenta para preguntas abiertas.", allowance: "Respondió HORUS sin modelo de lenguaje: ya usaste tus mensajes de hoy.", quota: "Respondió HORUS sin modelo de lenguaje: la cuota gratuita de hoy se terminó.",
  busy: "Respondió HORUS sin modelo de lenguaje: el servicio gratuito está ocupado.", no_model: "Respondió HORUS sin modelo de lenguaje: no hay uno disponible ahora.",
};
const signed = (v: number, unit: string) => (v ? `${v > 0 ? "+" : "−"}${unit === "MXN" ? mxn(Math.abs(v)) : `${Math.abs(v)} ${unit}`}` : "Igual");

/** What would change, with figures of a complete run. Only the button makes a version. */
function Card({ c, p, said }: { c: Proposal; p: Project; said: Said }) {
  const [busy, setBusy] = useState(false), [error, setError] = useState(""), old = said.version !== p.version;
  if (!c.after) return <section className="panel p-4 sm:p-5"><h3>{c.name}</h3><p className="mt-1 text-fail">{c.error}</p></section>;
  const worse = (v = 0) => (v > 0 ? "text-fail" : v < 0 ? "text-volt" : "text-ash");
  return (
    <section className="panel min-w-0 p-4 sm:p-5" aria-label={c.name}><h3>{c.name}</h3>
      <table className="data mt-3 w-full"><thead><tr><th scope="col"><span className="sr-only">Dato</span></th><th scope="col" className="num">Ahora</th><th scope="col" className="num">Con el cambio</th></tr></thead>
        <tbody>
          <tr><th scope="row">Costo</th><td className="num">{mxn(c.before.total)}</td><td className="num">{mxn(c.after.total)}<span className={`block ${worse(c.money)}`}>{signed(c.money ?? 0, "MXN")}</span></td></tr>
          <tr><th scope="row">Días</th><td className="num">{c.before.days}</td><td className="num">{c.after.days}<span className={`block ${worse(c.days)}`}>{signed(c.days ?? 0, "días")}</span></td></tr>
          <tr><th scope="row">Revisiones</th><td className="num">{`${c.before.passed} de ${c.before.checks}`}</td><td className="num">{`${c.after.passed} de ${c.after.checks}`}</td></tr>
        </tbody></table>
      {c.new_alerts.length > 0 && <ul className="mt-3 space-y-1.5">{c.new_alerts.map((a) => <li key={a.title}><b className={`font-semibold ${a.level === "alta" ? "text-fail" : "text-gold"}`}>{a.title}</b> <span className="text-ash">{a.detail}</span></li>)}</ul>}
      {c.solved.length > 0 && <p className="mt-3 text-ash">Deja de aparecer: {c.solved.map((x, i) => <span key={x}>{i > 0 && ", "}<span>{x}</span></span>)}</p>}
      <div className="mt-4 flex flex-wrap items-center gap-3"><button className="btn btn-main" disabled={busy || old || !!p.live} onClick={() => { setBusy(true); setError(""); void accept(p.id, said.at, c).then((ok) => { if (!ok) setError("No se pudo crear la versión. Inténtalo de nuevo."); setBusy(false); }); }}>{busy ? "Calculando…" : "Aceptar"}</button>
        {old && <span className="text-ash">{said.taken ? `Aceptaste una propuesta y es la versión ${said.taken}.` : `Se calculó sobre la versión ${said.version}. Pídela otra vez.`}</span>}</div>
      {error && <div className="mt-3"><Problem>{error}</Problem></div>}
    </section>
  );
}

function Reply({ x, p }: { x: Said; p: Project }) {
  if (x.error) return <Problem>{x.error}</Problem>;
  return (
    <div className="space-y-4">
      {x.text && (x.mode === "model" ? <Markdown text={x.text} /> : (x.lead ?? x.text).split("\n\n").map((line, i) => <p key={i} className="max-w-[70ch]">{line}</p>))}
      {!!x.proposals?.length && <div className="grid gap-4 xl:grid-cols-2">{x.proposals.map((c, i) => <Card key={i} c={c} p={p} said={x} />)}</div>}
      {x.reads?.map((r) => <section key={r.part + r.rows.length} className="panel p-4 sm:p-5"><h3 className="mb-2">{r.title}</h3><dl className="divide-y divide-seam">{r.rows.map(([k, v], i) => <div key={i} className="flex flex-wrap justify-between gap-x-6 py-2"><dt>{k}</dt><dd className="tabular-nums text-ash">{v}</dd></div>)}</dl></section>)}
      {!!x.sources?.length && <section className="panel p-4 sm:p-5"><h3 className="mb-2">En tus documentos</h3>{x.sources.slice(0, 4).map((h, i) => <blockquote key={i} className="border-t border-seam py-3 [overflow-wrap:anywhere]"><p className="whitespace-pre-wrap" translate="no">{h.text.slice(0, 600)}</p><footer className="mt-1 text-[0.95rem] text-ash">{h.path}, líneas {h.lines}</footer></blockquote>)}</section>}
      {!!x.steps?.length && <details><summary className="min-h-9 cursor-pointer text-[0.95rem] text-ash">{x.reason ? WHY[x.reason] ?? WHY.no_model : x.mode === "model" ? "Respondió AMON con un modelo de lenguaje. Las cifras son del motor." : "Lo resolvió HORUS sin modelo de lenguaje."}</summary><div className="mt-3"><Timeline steps={x.steps} /></div></details>}
    </div>
  );
}

export function Director({ p }: { p: Project }) {
  const [text, setText] = useState(""), [docs, setDocs] = useState<Doc[]>([]), [steps, setSteps] = useState<Step[] | null>(null), halt = useRef<AbortController | null>(null), talk = p.talk ?? [];
  const go = async (say: string) => {
    if (!say.trim() || steps) return;
    setText(""); setSteps([]);
    halt.current = new AbortController();
    await tell(p.id, say.trim(), docs, halt.current.signal, (s) => setSteps((all) => [...(all ?? []).filter((x) => x.id !== s.id), s].sort((a, b) => a.id - b.id)));
    setSteps(null);
  };
  const send = (e?: FormEvent) => { e?.preventDefault(); void go(text); };
  return (
    <div className="mx-auto max-w-[64rem] space-y-6">
      <p className="max-w-[70ch] text-ash">Dile a AMON qué quieres cambiar o qué quieres saber. Calcula el proyecto completo con cada cambio y te muestra el antes y el después. Nada cambia hasta que aceptas.</p>
      <div aria-live="polite" className="space-y-6">
        {talk.map((x, i) => x.who === "user" ? <p key={i} className="ml-auto w-fit max-w-[85%] border border-seam bg-ledge px-4 py-2.5 [overflow-wrap:anywhere]" translate="no">{x.text}</p> : <Reply key={i} x={x} p={p} />)}
        {steps && (steps.length ? <Timeline steps={steps} /> : <p className="text-ash">Leyendo tu petición…</p>)}
      </div>
      {!talk.length && !steps && <div className="flex flex-wrap gap-2">{TRY.map((x) => <button key={x} className="btn btn-small" onClick={(e) => void go(e.currentTarget.textContent ?? x)}>{x}</button>)}</div>}
      <form onSubmit={send} className="panel !bg-none bg-slab p-2.5 focus-within:border-volt-mark">
        <label htmlFor="amon" className="sr-only">Escribe a AMON</label>
        <textarea id="amon" rows={2} maxLength={2000} value={text} placeholder="Por ejemplo: agrega un baño" onChange={(e) => setText(e.target.value)} onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); send(); } }}
          className="block w-full resize-none bg-transparent px-2 py-1.5 text-[1.05rem] outline-none placeholder:text-ash" />
        <div className="flex flex-wrap items-start justify-between gap-2"><Files id="amon-files" compact docs={docs} setDocs={setDocs} />
          {steps ? <button type="button" className="btn !min-h-10" onClick={() => halt.current?.abort()}><Icon name="stop" />Detener</button> : <button className="btn btn-main !min-h-10" disabled={!text.trim()}><Icon name="send" />Enviar</button>}</div>
      </form>
      {docs.length > 0 && <p className="text-[0.95rem] text-ash">AMON puede consultar tus documentos, pero lo que digan no cambia el proyecto. Los cambios los pides tú.</p>}
    </div>
  );
}
