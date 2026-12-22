"use client";

import { useEffect, useRef, useState, type FormEvent } from "react";
import { api, setToken, stream, type Answer, type Doc } from "@/lib/api";
import { Problem } from "./Bits";
import { Files } from "./Files";
import { Markdown } from "./Markdown";

type Step = { name: string; calc?: string; ok: boolean; error?: string | null };
type Turn = { who: "user" | "horus"; text: string; steps: Step[]; answer?: Answer; error?: string };
type Me = { role: string; name: string; can_chat: boolean };

const VERDICT: Record<string, string> = {
  TRACED: "Todas las cantidades de esta respuesta coinciden con un cálculo del motor o con tus datos.",
  PARTIAL: "Algunas cantidades no se pudieron rastrear hasta un cálculo. Compruébalas.",
  UNVERIFIED: "El modelo respondió sin usar el motor de cálculo. Trátalo como una opinión, no como un resultado.",
  FAIL: "AEGIS rechazó un cálculo de esta respuesta. No la uses.",
  NO_MODEL: "Respuesta sin modelo: solo selección automática de calculadoras.",
};
const EXAMPLES = [
  "Una viga simplemente apoyada de 6 m lleva 12 kN/m. ¿Cuál es el momento máximo?",
  "¿Qué caída de tensión tiene un alimentador trifásico de 400 V, 80 m y 150 A?",
];

export function Chat({ open }: { open: (calc: string) => void }) {
  const [turns, setTurns] = useState<Turn[]>([]);
  const [text, setText] = useState("");
  const [docs, setDocs] = useState<Doc[]>([]);
  const [me, setMe] = useState<Me | null>(null);
  const [code, setCode] = useState("");
  const [codeError, setCodeError] = useState("");
  const [busy, setBusy] = useState(false);
  const stop = useRef<AbortController | null>(null), end = useRef<HTMLDivElement>(null);

  useEffect(() => { api<Me>("me").then(setMe).catch(() => setMe(null)); return () => stop.current?.abort(); }, []);

  const enter = async (e: FormEvent) => {
    e.preventDefault(); setCodeError(""); setToken(code.trim());
    try {
      const m = await api<Me>("me");
      if (m.role === "visitor") { setToken(""); setCodeError("Ese código no es válido o ya caducó."); } else { setMe(m); setCode(""); }
    } catch (err) { setToken(""); setCodeError((err as Error).message); }
  };

  const send = async (question: string) => {
    if (!question.trim() || busy) return;
    // earlier turns give the model its context; a turn that failed has nothing to add
    const past = turns.filter((t) => t.text && !t.error).slice(-8).map((t) => ({ role: t.who === "user" ? "user" : "assistant", content: t.text.slice(0, 6000) }));
    setTurns((t) => [...t, { who: "user", text: question, steps: [] }, { who: "horus", text: "", steps: [] }]);
    setText(""); setBusy(true);
    const patch = (f: (t: Turn) => Turn) => setTurns((all) => [...all.slice(0, -1), f(all[all.length - 1])]);
    stop.current = new AbortController();
    let finished = false;
    requestAnimationFrame(() => end.current?.scrollIntoView({ block: "nearest" }));
    try {
      for await (const { event, data } of stream("chat", { messages: [...past, { role: "user", content: question }], documents: docs }, stop.current.signal)) {
        if (event === "turn") patch((t) => ({ ...t, text: "" }));
        if (event === "token") patch((t) => ({ ...t, text: t.text + String(data.text) }));
        if (event === "tool") patch((t) => ({ ...t, steps: [...t.steps, data as unknown as Step] }));
        if (event === "final") { finished = true; const a = data as unknown as Answer; patch((t) => ({ ...t, text: a.text, answer: a })); }
        if (event === "error") { finished = true; patch((t) => ({ ...t, error: String(data.error) })); }
      }
      if (!finished) patch((t) => ({ ...t, error: "La conexión se cortó antes de terminar. La respuesta está incompleta." }));
    } catch (e) {
      patch((t) => ({ ...t, error: stop.current?.signal.aborted ? "Detuviste esta respuesta." : (e as Error).message }));
    } finally { setBusy(false); requestAnimationFrame(() => end.current?.scrollIntoView({ block: "nearest" })); }
  };

  return (
    <div className="max-w-[52rem]">
      {me && !me.can_chat && (
        <div className="mb-8 border border-seam bg-slab p-5">
          <p>Sin código de acceso, HORUS te indica qué calculadora resuelve tu problema. Con un código, un modelo gratuito conversa y calcula contigo.</p>
          <form onSubmit={enter} className="mt-4 flex flex-wrap items-end gap-2">
            <div className="min-w-0 flex-1 basis-60">
              <label htmlFor="code" className="mb-1 block text-ash">Código de acceso</label>
              <input id="code" type="password" autoComplete="off" className="field" value={code} onChange={(e) => setCode(e.target.value)} />
            </div>
            <button className="btn" disabled={!code.trim()}>Usar código</button>
          </form>
          {me.role !== "visitor" && <p className="mt-3 text-ash">Tu código es válido, pero este servidor no tiene ahora un modelo disponible.</p>}
          {codeError && <div className="mt-3"><Problem>{codeError}</Problem></div>}
        </div>
      )}
      {turns.length === 0 && (
        <div className="mb-6">
          <p className="mb-2 text-ash">Describe un problema de ingeniería, o empieza con uno de estos:</p>
          <ul className="space-y-2">{EXAMPLES.map((x) => <li key={x}><button className="btn h-auto py-2.5 text-left !font-normal" onClick={() => send(x)}>{x}</button></li>)}</ul>
        </div>
      )}
      <ol className="space-y-8" aria-live="polite" aria-busy={busy}>
        {turns.map((t, i) => (
          <li key={i}>
            <p className="mb-1 font-semibold">{t.who === "user" ? "Tú" : <span className="text-gold">HORUS</span>}</p>
            {t.steps.map((s, k) => (
              <p key={k} className="text-[0.95rem] text-ash"><span aria-hidden>{s.ok ? "✓" : "✕"}</span> {s.name}{s.calc ? `: ${s.calc}` : ""}{s.error ? `. ${s.error}` : ""}</p>
            ))}
            {t.who === "user" ? <p className="whitespace-pre-wrap [overflow-wrap:anywhere]">{t.text}</p> : t.text ? <Markdown text={t.text} /> : !t.error && <p className="text-ash">Trabajando…</p>}
            {t.answer && (
              <div className="mt-4 space-y-3 border-l-2 border-gold pl-4">
                <p>{VERDICT[t.answer.verdict]}{t.answer.grounding?.untraced.length ? ` Sin rastro: ${t.answer.grounding.untraced.join(", ")}.` : ""}</p>
                {t.answer.plan.calculators.length > 0 && (
                  <div className="flex flex-wrap gap-2">{t.answer.plan.calculators.map((c) => <button key={c.id} className="btn btn-small !min-h-11" onClick={() => open(c.id)}>Abrir {c.title}</button>)}</div>
                )}
                {t.answer.evidence?.hits.map((h) => <blockquote key={h.path + h.lines} className="[overflow-wrap:anywhere]"><p>{h.text}</p><footer className="text-[0.95rem] text-ash">{h.path}, líneas {h.lines}</footer></blockquote>)}
                {t.answer.mode === "model" && <p className="text-[0.95rem] text-ash">{t.answer.model}, {t.answer.tokens} tokens, 0 USD</p>}
              </div>
            )}
            {t.error && <div className="mt-3"><Problem>{t.error}</Problem></div>}
          </li>
        ))}
      </ol>
      <div ref={end} />
      <form className="mt-8 space-y-3" onSubmit={(e) => { e.preventDefault(); void send(text); }}>
        <label htmlFor="ask" className="block">Tu problema</label>
        <textarea id="ask" rows={3} maxLength={6000} className="field" value={text} onChange={(e) => setText(e.target.value)}
          onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); void send(text); } }} />
        <div className="flex flex-wrap items-start justify-between gap-3">
          <Files docs={docs} setDocs={setDocs} id="chat-files" />
          {busy ? <button type="button" className="btn" onClick={() => stop.current?.abort()}>Detener</button> : <button className="btn btn-main" disabled={!text.trim()}>Enviar</button>}
        </div>
      </form>
    </div>
  );
}
