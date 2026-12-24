"use client";

import { useState } from "react";
import { when } from "@/lib/format";
import { mxn, useProjects, type Project } from "@/lib/projects";
import { keepInAccount, settle } from "@/lib/sync";
import { Problem } from "./Bits";

/** Where a project is kept, in one sentence. */
export const place = (p: Project) =>
  p.clash ? "Cambió en dos equipos. Ábrelo para elegir." : p.cloud === "gone" ? "Se borró de tu cuenta en otro equipo. Esta copia sigue aquí." : !p.owner ? "Solo en este navegador" : p.cloud === "offline" ? "Guardado aquí. Se enviará a tu cuenta cuando haya conexión." : p.cloud ? `No se guardó en tu cuenta: ${p.cloud}` : p.dirty ? "Guardando en tu cuenta…" : "Guardado en tu cuenta";

export function Cloud({ p }: { p: Project }) {
  const { cloud } = useProjects(), [busy, setBusy] = useState(false);
  if (!cloud || p.demo || p.clash) return null;
  return <p className="mt-1 text-[0.95rem] text-ash" role="status">{place(p)}{!p.owner && cloud === "on" && <button className="ml-3 min-h-9 underline hover:text-platinum" disabled={busy} onClick={() => { setBusy(true); void keepInAccount(p.id).finally(() => setBusy(false)); }}>Guardar en mi cuenta</button>}</p>;
}

const row = (title: string, version: number, at: number, total?: number) => (
  <div className="bg-slab p-4"><h3>{title}</h3><p className="mt-1 text-ash">Versión {version}, {when(at / 1000)}</p>{total !== undefined && <p className="figure mt-1 text-xl">{mxn(total)}</p>}</div>
);

/** Two devices changed the same project. Nothing has been overwritten: the person decides. */
export function Clash({ p }: { p: Project }) {
  const [busy, setBusy] = useState(false), far = p.clash;
  if (!far) return null;
  const go = (choice: "mine" | "far" | "both") => { setBusy(true); void settle(p.id, choice).finally(() => setBusy(false)); };
  return (
    <section className="panel mb-6 p-5 sm:p-6" aria-labelledby="clash"><h2 id="clash">Este proyecto cambió en dos equipos</h2>
      <p className="mt-2 max-w-[70ch] text-ash">Las dos copias están guardadas. Elige con cuál sigues; ninguna se borra hasta que decidas.</p>
      <div className="my-4 grid gap-px border border-seam bg-seam sm:grid-cols-2">{row("En este equipo", p.version, p.updated, p.result?.summary.total)}{row("En tu cuenta", far.version, far.updated, far.versions.find((v) => v.n === far.version)?.body.summary.total)}</div>
      <div className="flex flex-wrap gap-3"><button className="btn btn-main" disabled={busy} onClick={() => go("both")}>Conservar las dos</button><button className="btn" disabled={busy} onClick={() => go("mine")}>Seguir con la de este equipo</button><button className="btn" disabled={busy} onClick={() => go("far")}>Seguir con la de mi cuenta</button></div>
      <p className="mt-3 max-w-[70ch] text-[0.95rem] text-ash">Conservar las dos crea una copia aparte con lo de este equipo. Seguir con la de tu cuenta descarta los cambios hechos aquí.</p>
    </section>
  );
}

/** A version is a specification: if the engine improved since it was made, its figures move, and the page says so. */
export function Moved({ p }: { p: Project }) {
  const was = p.versions.find((v) => v.n === p.version)?.summary, now = p.result?.summary;
  if (!was || !now || (Math.abs(was.total - now.total) < 0.01 && was.days === now.days)) return null;
  return <div className="mb-5"><Problem>{`El motor cambió desde que hiciste esta versión: entonces daba ${mxn(was.total)} y ${was.days} días. Las cifras de esta página son las de hoy.`}</Problem></div>;
}
