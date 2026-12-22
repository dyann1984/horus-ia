"use client";

import { useState, type FormEvent } from "react";
import { api, type Doc, type Hit } from "@/lib/api";
import { Problem } from "./Bits";
import { Files } from "./Files";

type Reply = {
  mode: "search" | "locate"; documents: { name: string; passages: number; sha256_16: string }[];
  result: { hits?: Hit[]; found?: boolean; where?: Hit; conflicts?: unknown[] };
};

export function Documents() {
  const [docs, setDocs] = useState<Doc[]>([]);
  const [query, setQuery] = useState("");
  const [mode, setMode] = useState("search");
  const [out, setOut] = useState<Reply | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const ask = async (e: FormEvent) => {
    e.preventDefault(); setBusy(true); setError(""); setOut(null);
    try { setOut(await api<Reply>("documents/search", { documents: docs, query, mode })); }
    catch (err) { setError((err as Error).message); } finally { setBusy(false); }
  };
  const hits = out ? (out.mode === "locate" ? (out.result.found && out.result.where ? [out.result.where].flat() : []) : out.result.hits ?? []) : [];
  return (
    <div className="max-w-[52rem]">
      <p className="mb-6 max-w-[62ch] text-ash">THOTH busca en tus documentos y cita el archivo, las líneas y la huella de cada pasaje. No resume ni inventa. Los archivos se analizan en memoria y no se guardan.</p>
      <form onSubmit={ask} className="space-y-5">
        <Files docs={docs} setDocs={setDocs} id="doc-files" />
        <div>
          <label htmlFor="q" className="mb-1 block">Qué buscas</label>
          <input id="q" className="field" maxLength={500} value={query} onChange={(e) => setQuery(e.target.value)} />
        </div>
        <fieldset className="flex flex-wrap gap-x-6">
          <legend className="sr-only">Tipo de búsqueda</legend>
          {[["search", "Pasajes sobre un tema"], ["locate", "Una norma o cláusula exacta"]].map(([v, t]) => (
            <label key={v} className="flex min-h-11 items-center gap-2"><input type="radio" name="mode" className="size-4 accent-gold" value={v} checked={mode === v} onChange={() => setMode(v)} />{t}</label>
          ))}
        </fieldset>
        <button className="btn btn-main" disabled={busy || !docs.length || !query.trim()}>{busy ? "Buscando…" : "Buscar"}</button>
      </form>
      {error && <div className="mt-6"><Problem>{error}</Problem></div>}
      <div aria-live="polite" className="mt-8">
        {out && !hits.length && <p>No aparece en los documentos que enviaste.</p>}
        {hits.map((h, i) => (
          <blockquote key={i} className="border-t border-seam py-5 [overflow-wrap:anywhere]">
            <p className="whitespace-pre-wrap">{h.text}</p>
            <footer className="mt-2 text-[0.95rem] text-ash">{h.path}, líneas {h.lines}, huella {h.sha256_12}</footer>
          </blockquote>
        ))}
      </div>
    </div>
  );
}
