"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useRef, useState } from "react";
import { when } from "@/lib/format";
import { advance, importProject, mxn, useProjects } from "@/lib/projects";
import { Problem, Waiting } from "./Bits";
import { place } from "./Cloud";
import { Icon } from "./Icon";
import { useDemo } from "./Welcome";
import { backup } from "./Workspace";

export function ProjectList() {
  const { projects, loaded, problem, cloud } = useProjects(), router = useRouter(), demo = useDemo(), file = useRef<HTMLInputElement>(null), [error, setError] = useState(""), [busy, setBusy] = useState(false);
  const load = async (f?: File) => { if (!f) return; setBusy(true); setError(""); try { if (f.size > 5_000_000) throw new Error("El archivo es demasiado grande para ser un proyecto."); router.push(`/projects/${await importProject(await f.text())}`); } catch (e) { setError((e as Error).message); } finally { setBusy(false); if (file.current) file.current.value = ""; } };
  if (!loaded) return <Waiting>Abriendo tus proyectos…</Waiting>;
  return (
    <div className="mt-6 space-y-6">
      <div className="flex flex-wrap gap-3"><Link href="/projects/new" className="btn btn-main"><Icon name="plus" />Iniciar proyecto</Link><button className="btn" onClick={() => file.current?.click()} disabled={busy}><Icon name="upload" />{busy ? "Calculando…" : "Abrir archivo JSON"}</button><button className="btn" onClick={demo.go} disabled={demo.busy}>{demo.busy ? "Calculando…" : "Proyecto demostrativo"}</button>
        <input ref={file} type="file" accept=".json,application/json" className="sr-only" aria-label="Archivo de proyecto" tabIndex={-1} onChange={(e) => void load(e.target.files?.[0])} /></div>
      {(error || demo.error || problem) && <Problem>{error || demo.error || problem}</Problem>}
      {!projects.length ? <p className="border border-dashed border-seam px-6 py-14 text-center text-ash">Todavía no hay proyectos en este navegador.</p> : (
        <ul className="border-t border-seam">{projects.map((p) => { const s = p.result?.summary, a = advance(p); return (
          <li key={p.id} className="grid items-center gap-x-6 gap-y-2 border-b border-seam py-4 lg:grid-cols-[minmax(0,1fr)_auto_auto]">
            <Link href={`/projects/${p.id}`} className="group min-w-0 no-underline"><b className="text-lg font-semibold group-hover:text-gold">{p.name}</b>{p.demo && <span className="cut ml-3 border border-gold-mark px-2 py-0.5 text-[0.88rem] text-gold">Demostración</span>}<span className="block text-ash">{p.spec.place || "Ubicación por definir"}. Versión {p.version}, {when(p.updated / 1000)}</span>{cloud && !p.demo && <span className={`block text-[0.95rem] ${p.clash ? "text-fail" : "text-ash"}`}>{place(p)}</span>}</Link>
            <p className="tabular-nums lg:text-right">{s ? <>{mxn(s.total)}<span className="block text-ash">{s.days} días, {(a.done * 100).toFixed(0)} % de avance</span></> : <span className="text-ash">{p.far ? "Se calcula al abrirlo" : "Sin calcular"}</span>}</p>
            {p.versions.length === 0 ? <span /> : <button className="btn btn-small justify-self-start" onClick={() => backup(p)} aria-label={`Respaldar ${p.name}`}><Icon name="download" className="size-4" />Respaldo</button>}
          </li>); })}</ul>
      )}
      <p className="max-w-[72ch] text-ash">{cloud === "on" ? "Los proyectos de tu cuenta se abren en cualquier equipo donde entres. Este navegador guarda una copia para trabajar sin conexión." : cloud ? "Tus proyectos están guardados en este navegador. Se enviarán a tu cuenta cuando haya conexión." : "Los proyectos se guardan solo en este navegador. Descarga un respaldo para abrirlos en otro equipo o conservarlos si borras los datos del sitio."}</p>
    </div>
  );
}
