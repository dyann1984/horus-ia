"use client";

import { useRef, useState, type FormEvent } from "react";
import type { Space } from "@/lib/api";
import { attach, configure, create, send, stop, useTalks, type Talk } from "@/lib/talks";
import { useApi } from "@/lib/useApi";
import { Files } from "./Files";
import { Icon } from "./Icon";

/** Where a problem is written. Who works on it is chosen by HORUS, or by hand. */
export function Composer({ talk, text, setText }: { talk?: Talk; text: string; setText: (t: string) => void }) {
  const s = useTalks(), box = useRef<HTMLTextAreaElement>(null), [team, setTeam] = useState(false);
  const spaces = useApi<{ spaces: Space[]; specialists: string[] }>("spaces").data;
  const live = !!talk?.turns.at(-1)?.live, docs = talk ? s.docs[talk.id] ?? [] : [], picked = talk?.specialists ?? [];
  const own = () => talk?.id ?? create();
  const go = (e?: FormEvent) => {
    e?.preventDefault();
    if (!text.trim() || live) return;
    const id = own();
    setText("");
    if (box.current) box.current.style.height = "";
    void send(id, text);
  };
  const toggle = (name: string) => configure(own(), { specialists: picked.includes(name) ? picked.filter((p) => p !== name) : [...picked, name] });
  return (
    <form onSubmit={go} className="panel !bg-none bg-slab p-2.5 focus-within:border-volt-mark">
      <label htmlFor="ask" className="sr-only">Escribe a HORUS</label>
      <textarea id="ask" ref={box} rows={1} maxLength={8000} value={text} placeholder="Describe el problema y sus datos"
        className="block max-h-56 min-h-11 sm:min-h-14 w-full resize-none bg-transparent px-2 py-1.5 text-[1.05rem] outline-none placeholder:text-ash"
        onChange={(e) => { setText(e.target.value); e.target.style.height = ""; e.target.style.height = `${e.target.scrollHeight}px`; }}
        onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); go(); } }} />
      {team && (
        <fieldset id="team" className="mx-1 my-2 border-y border-seam py-3">
          <legend className="sr-only">Especialistas</legend>
          <p className="mb-2 text-[0.95rem] text-ash">{picked.length ? "Trabajarán solo los que marques, con HORUS CORE, AEGIS y OSIRIS." : "Ahora los elige HORUS. Marca alguno para decidir tú."}</p>
          <div className="flex flex-wrap gap-1.5">
            {spaces?.specialists.map((n) => (
              <label key={n} className="cut flex min-h-10 cursor-pointer items-center border border-edge px-3 text-[0.95rem] has-checked:border-gold has-checked:bg-gold/15 has-focus-visible:outline-2 has-focus-visible:outline-volt">
                <input type="checkbox" className="sr-only" checked={picked.includes(n)} onChange={() => toggle(n)} />{n}
              </label>
            ))}
            {picked.length > 0 && <button type="button" className="btn btn-small btn-bare" onClick={() => configure(own(), { specialists: [] })}>Volver a automático</button>}
          </div>
        </fieldset>
      )}
      <div className="flex flex-wrap items-start gap-1.5">
        <Files id="chat-files" compact docs={docs} setDocs={(d) => attach(own(), d)} />
        <label className="sr-only" htmlFor="space">Módulo de trabajo</label>
        <select id="space" className="field !min-h-10 !w-auto min-w-0 max-sm:flex-1 sm:max-w-[11.5rem] !border-edge !py-0 text-[0.95rem]" value={talk?.space ?? "general"} onChange={(e) => configure(own(), { space: e.target.value })}>
          {(spaces?.spaces ?? [{ id: "general", name: "Problema abierto" }]).map((x) => <option key={x.id} value={x.id}>{x.name}</option>)}
        </select>
        <button type="button" className="btn btn-small !min-h-10" aria-expanded={team} aria-controls="team" onClick={() => setTeam(!team)}>
          <Icon name="team" /><span className={picked.length ? "" : "max-sm:sr-only"}>{picked.length ? <>{picked.length}<span className="max-sm:sr-only"> {picked.length === 1 ? "elegido" : "elegidos"}</span></> : "Automático"}</span><span className="sr-only">, especialistas</span>
        </button>
        <span className="flex-1 max-sm:hidden" />
        {live ? <button type="button" className="btn !min-h-10" onClick={() => stop(talk!.id)}><Icon name="stop" /><span className="max-sm:sr-only">Detener</span></button>
          : <button className="btn btn-main !min-h-10" disabled={!text.trim()}><Icon name="send" /><span className="max-sm:sr-only">Enviar</span></button>}
      </div>
    </form>
  );
}
