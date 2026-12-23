"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { download, type Agent, type Seal, type Status } from "@/lib/api";
import { save } from "@/lib/format";
import { choose, create, send, useTalks, type Talk } from "@/lib/talks";
import { useApi } from "@/lib/useApi";
import { useMe } from "./Access";
import { Problem, Sealed, Waiting } from "./Bits";
import { Composer } from "./Composer";
import { Icon } from "./Icon";
import { Orbit } from "./Orbit";
import { Reply } from "./Reply";
import { Timeline } from "./Timeline";

/** Four problems HORUS can solve or read on this server with or without a model. */
const TRY: [string, string][] = [
  ["Viga con carga uniforme", "Una viga simplemente apoyada de 6 m lleva 12 kN/m. ¿Cuál es el momento máximo?"],
  ["Potencia de un motor", "¿Qué potencia consume un motor trifásico de 480 V y 125 A con factor de potencia 0.86?"],
  ["Raíces de una función", "Grafica x^3 - 4x + 1 entre -3 y 3 y halla sus raíces"],
  ["Comparar inversiones", "Compara el costo de ciclo de vida de dos equipos a 20 años"],
];

export function report(talk: Talk, format: "docx" | "xlsx") {
  const messages = talk.turns.filter((t) => t.text).slice(-60).map((t) => ({ role: t.who === "user" ? "user" : "assistant", text: t.text.slice(0, 20000),
    calcs: (t.answer?.cards ?? []).flatMap((c) => (c.request ? [{ ...c.request, assumed: c.assumed ?? [], job: c.job }] : [])),
      sheets: (t.answer?.sheets ?? []).map((h) => ({ values: Object.fromEntries(h.values.map((v) => [v.name, v.value])), steps: h.steps.map(({ name, expr, unit }) => ({ name, expr, unit })), assumed: h.values.filter((v) => v.given === false).map((v) => v.name), earlier: h.values.filter((v) => v.earlier).map((v) => v.name) })) }));
  return download("report/conversation", { title: talk.title, format, messages }).then(({ blob, seal }) => { save(`horus-informe.${format}`, blob); return seal; });
}

function Opening({ pick }: { pick: (t: string) => void }) {
  return (
    <div className="stage flex flex-col items-center pb-5 pt-4 text-center">
      <div className="board" aria-hidden />
      <div className="relative flex h-[clamp(11.5rem,calc(100dvh-34rem),25rem)] w-full items-center justify-center" aria-hidden>
        <div className="stage-light" />
        <svg viewBox="0 0 400 400" className="absolute h-full" fill="none" stroke="var(--color-gold-mark)">
          <g className="turn" strokeOpacity="0.8"><circle cx="200" cy="200" r="184" strokeWidth="1.2" /><circle cx="200" cy="16" r="4.5" fill="var(--color-obsidian)" /><circle cx="359" cy="292" r="4.5" fill="var(--color-obsidian)" /><circle cx="41" cy="292" r="4.5" fill="var(--color-obsidian)" /></g>
          <g className="turn turn-back" stroke="var(--color-volt-mark)" strokeOpacity="0.7"><circle cx="200" cy="200" r="166" strokeWidth="6" strokeDasharray="1 9.86" /></g>
        </svg>
        <div className="relative aspect-[640/673] h-[74%]">
          <img src="/brand/emblem.webp" width={640} height={673} alt="" className="absolute size-full" fetchPriority="high" />
          <span className="iris" style={{ left: "70%", top: "32%" }} />
        </div>
      </div>
      <h1 className="mt-5 max-w-[22ch]">Plantea el problema. HORUS coordina, calcula y comprueba.</h1>
      <ul className="mt-6 grid w-full max-w-[46rem] gap-2 text-left sm:grid-cols-2">
        {TRY.map(([name, text]) => (
          <li key={name} className="min-w-0"><button onClick={() => pick(text)} className="cut h-full w-full border border-seam bg-slab/80 px-4 py-3 text-left hover:border-volt"><b className="font-semibold">{name}</b><span className="mt-0.5 block text-[0.95rem] text-ash sm:[@media(max-height:52rem)]:truncate">{text}</span></button></li>
        ))}
      </ul>
    </div>
  );
}

export function Intelligence() {
  const s = useTalks(), talk = s.talks.find((t) => t.id === s.current), me = useMe();
  const [text, setText] = useState(""), [error, setError] = useState(""), [busy, setBusy] = useState(""), [seal, setSeal] = useState<Seal | null>(null);
  const agents = useApi<{ agents: Agent[] }>("agents").data?.agents, status = useApi<Status>("status").data;
  const end = useRef<HTMLDivElement>(null), asked = useRef<HTMLDivElement>(null), turns = talk?.turns ?? [], last = turns.at(-1), count = turns.length;
  const latest = turns.findLast((t) => t.who === "horus");
  useEffect(() => { asked.current?.scrollIntoView({ block: "start" }); }, [count, talk?.id]); // the question on top, its reply growing below
  useEffect(() => { // follow the text only if the reader is already at the end
    if (last?.live && document.documentElement.scrollHeight - window.innerHeight - window.scrollY < 260) end.current?.scrollIntoView({ block: "end" });
  }, [last]);
  const file = async (f: "docx" | "xlsx") => { setBusy(f); setError(""); setSeal(null); try { setSeal(await report(talk!, f)); } catch (e) { setError((e as Error).message); } finally { setBusy(""); } };
  return (
    <div className="wide:grid wide:grid-cols-[minmax(0,1fr)_23.5rem]">
      <div className="mx-auto flex min-h-[calc(100dvh-4rem)] w-full max-w-[56rem] flex-col px-4 sm:px-8 lg:min-h-dvh">
        {count > 0 && talk && (
          <header className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2 border-b border-seam py-4">
            <h1 className="min-w-0 flex-1 basis-60 !text-xl [overflow-wrap:anywhere]">{talk.title}</h1>
            <div className="flex gap-2">
              <button className="btn btn-small" disabled={!!busy || last?.live} onClick={() => file("docx")}><Icon name="file" className="size-4" />{busy === "docx" ? "Preparando…" : "Informe Word"}</button>
              <button className="btn btn-small" disabled={!!busy || last?.live} onClick={() => file("xlsx")}><Icon name="file" className="size-4" />{busy === "xlsx" ? "Preparando…" : "Excel"}</button>
            </div>
          </header>
        )}
        {error && <div className="mt-4"><Problem>{error}</Problem></div>}
          {seal && <div className="mt-4"><Sealed s={seal} /></div>}
        <div className="flex-1">
          {talk?.remote ? <Waiting>Abriendo la conversación…</Waiting> : !count ? <Opening pick={(t) => { setText(t); document.getElementById("ask")?.focus(); }} /> : (
            <div className="space-y-9 py-7" aria-live="polite" aria-busy={!!last?.live}>
              {turns.map((t, i) => t.who === "user" ? (
                <div key={i} ref={i >= count - 2 ? asked : undefined} className="cut ml-auto w-fit scroll-mt-24 max-w-[88%] border border-[#28406a] bg-ledge px-4 py-3 [overflow-wrap:anywhere]">
                  <p className="whitespace-pre-wrap">{t.text}</p>
                  {!!t.files?.length && <p className="mt-2 flex flex-wrap gap-x-4 text-[0.92rem] text-ash">{t.files.map((f, k) => <span key={k} className="flex items-center gap-1.5"><Icon name="file" className="size-4" />{f}</span>)}</p>}
                </div>
              ) : <div key={i} className={i === count - 1 && count > 2 ? "min-h-[62dvh]" : ""}><Reply t={t} talk={talk!.id} turn={i} again={() => void send(talk!.id, turns[i - 1].text)} /></div>)}
            </div>
          )}
        </div>
        <div className="sticky bottom-0 z-20 bg-gradient-to-t from-obsidian from-75% to-transparent pb-3 pt-5">
          <Composer talk={talk} text={text} setText={setText} />
          <p className={`mt-2 text-center text-[0.88rem] text-ash ${count ? "max-sm:hidden" : ""}`}>
            {status && !status.model.usable ? "Sin modelo de lenguaje en este servidor: HORUS calcula, grafica y busca en documentos." : me && !me.can_chat ? "Sin entrar, HORUS calcula, grafica y busca en documentos." : "Comprueba los resultados antes de usarlos en una obra o decisión."}
          </p>
        </div>
        <div ref={end} />
      </div>
      <aside aria-label="Actividad de los módulos" className="relative z-10 hidden border-l border-seam bg-[#060a14] wide:block">
        <div className="sticky top-0 flex max-h-dvh flex-col overflow-y-auto px-5 py-5">
          <div className="flex items-baseline justify-between"><h2 className="!text-lg">Módulos</h2><Link href="/network" className="text-ash hover:text-platinum">Ampliar</Link></div>
          <Orbit compact steps={latest?.steps ?? []} agents={agents} />
          <h2 className="mb-3 mt-5 border-t border-seam pt-5 !text-lg">{latest ? (latest.live ? "Trabajando ahora" : "Última respuesta") : "Actividad"}</h2>
          {latest ? <Timeline steps={latest.steps} answer={latest.answer} open /> : <p className="text-ash">Al enviar un problema verás aquí cada paso que da el servidor, con su duración y su resultado.</p>}
        </div>
      </aside>
    </div>
  );
}

/** Opens a conversation that already belongs to a workspace. */
export const startIn = (space: string, text = "") => { const id = create(space); void choose(id); if (text.trim()) void send(id, text); };
