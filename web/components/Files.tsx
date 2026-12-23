"use client";

import { useState } from "react";
import type { Doc } from "@/lib/api";
import { readBase64 } from "@/lib/local";
import { Problem } from "./Bits";
import { Icon } from "./Icon";

const MAX_FILES = 6, MAX_BYTES = 2_500_000, ACCEPT = ".pdf,.docx,.xlsx,.txt,.md,.csv,.dxf,.svg,.ifc";

/** Picks documents. They travel with the request that uses them and the server does not store them. */
export function Files({ docs, setDocs, id, compact }: { docs: Doc[]; setDocs: (d: Doc[]) => void; id: string; compact?: boolean }) {
  const [error, setError] = useState("");
  const add = async (list: FileList | null) => {
    setError("");
    const files = [...(list ?? [])];
    if (docs.length + files.length > MAX_FILES) return setError(`Puedes adjuntar hasta ${MAX_FILES} archivos.`);
    const size = files.reduce((n, f) => n + f.size, docs.reduce((n, d) => n + d.data.length * 0.75, 0));
    if (size > MAX_BYTES) return setError("Los archivos suman más de 2.5 MB. Envía menos o recorta el documento.");
    try { setDocs([...docs, ...(await Promise.all(files.map(async (f) => ({ name: f.name, data: await readBase64(f) }))))]); }
    catch (e) { setError((e as Error).message); }
  };
  return (
    <div className="space-y-2">
      <label title="PDF, Word, Excel, DXF, SVG, IFC o texto, hasta 2.5 MB" className={`btn ${compact ? "btn-small !min-h-10" : ""} cursor-pointer focus-within:outline-2 focus-within:outline-offset-2 focus-within:outline-volt`}>
        <Icon name="clip" />{compact ? <span className="max-sm:sr-only">Adjuntar</span> : "Adjuntar documentos"}
        <input id={id} type="file" multiple accept={ACCEPT} className="sr-only" onChange={(e) => { void add(e.target.files); e.target.value = ""; }} />
      </label>
      {docs.length > 0 && (
        <ul className="flex flex-wrap gap-2">
          {docs.map((d, i) => (
            <li key={i} className="flex items-center gap-1 border border-seam pl-3 [overflow-wrap:anywhere]">{d.name}
              <button type="button" className="min-h-11 min-w-11 text-ash hover:text-platinum" aria-label={`Quitar ${d.name}`} onClick={() => setDocs(docs.filter((_, k) => k !== i))}>✕</button>
            </li>
          ))}
        </ul>
      )}
      {error && <Problem>{error}</Problem>}
    </div>
  );
}
