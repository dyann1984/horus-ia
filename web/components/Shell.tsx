"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState, type ReactNode } from "react";
import type { Status } from "@/lib/api";
import { boot, useTalks } from "@/lib/talks";
import { bootProjects, useProjects } from "@/lib/projects";
import { useApi } from "@/lib/useApi";
import { AccessDialog, openAccess } from "./Access";
import { Icon, type IconName } from "./Icon";
import { LanguageSwitch } from "./Language";
import { TalkList } from "./Talks";
import { Theme } from "./Theme";

const PAGES: [string, string, IconName][] = [
  ["/command-center", "Operaciones", "center"], ["/projects", "Proyectos", "project"], ["/scenarios", "Escenarios", "scenarios"], ["/consulta", "Consultas", "talk"],
  ["/lab", "Calculadoras", "lab"], ["/spaces", "Especialidades", "areas"], ["/network", "Agentes", "network"],
];
const inside = (path: string, href: string) => path.startsWith(href) || (href === "/lab" && path.startsWith("/arena")) || (href === "/command-center" && path === "/admin");

function Brand() {
  return (
    <Link href="/" className="flex shrink-0 items-center gap-2.5 no-underline" aria-label="HORUS IA de ANURYX SYSTEMS, inicio">
      <img src="/brand/emblem-small.webp" width={42} height={45} alt="" />
      <span className="grid leading-none" translate="no"><b className="caps text-[1.35rem]">HORUS <span className="text-gold">IA</span></b><span className="mt-1 text-[0.72rem] tracking-[0.06em] text-ash">ANURYX SYSTEMS</span></span>
    </Link>
  );
}

/** Whether the calculators answer, always in sight. */
function Engine({ done, small = false }: { done?: () => void; small?: boolean }) {
  const status = useApi<Status>("status"), engine = status.data?.engine, live = useTalks().talks.some((t) => t.turns.at(-1)?.live), good = engine?.state === "ready";
  return (
    <Link href="/command-center" onClick={done} className="flex min-h-11 items-center gap-2 whitespace-nowrap text-[0.92rem] text-ash no-underline hover:text-platinum">
      <span aria-hidden className={`size-2.5 rounded-full ${status.error || (engine && !good) ? "bg-fail" : good ? "bg-ok" : "bg-edge"} ${live ? "node-run" : ""}`} />
      <span className={small ? "sr-only wide:not-sr-only" : ""}>{status.error ? "Motor sin conexión" : engine ? (good ? `Motor ${engine.checks_passed}/${engine.calculators}` : "Motor con fallos") : "Comprobando…"}</span>
    </Link>
  );
}

const Account = ({ done }: { done?: () => void }) => {
  const { user } = useTalks();
  return <button onClick={() => { done?.(); openAccess(); }} className="flex min-h-11 max-w-44 items-center gap-2 text-left hover:text-gold"><Icon name="user" /><span className="truncate">{user ?? "Acceso"}</span></button>;
};

function Menu({ done }: { done: () => void }) {
  const path = usePathname(), { projects } = useProjects();
  return (
    <div className="mx-auto flex min-h-full max-w-3xl flex-col gap-6 px-4 py-4">
      <nav aria-label="Secciones"><ul className="grid border-t border-seam sm:grid-cols-2 sm:gap-x-8">{PAGES.map(([href, name, icon]) => (
        <li key={href}><Link href={href} onClick={done} aria-current={inside(path, href) ? "page" : undefined} className="flex min-h-12 items-center gap-3 border-b border-seam font-medium text-ash no-underline hover:text-platinum aria-[current]:text-gold"><Icon name={icon} />{name}</Link></li>))}</ul></nav>
      {projects.length > 0 && <section><h2 className="mb-1 !text-base">Proyectos recientes</h2><ul>{projects.slice(0, 4).map((p) => <li key={p.id}><Link href={`/projects/${p.id}`} onClick={done} className="block min-h-11 truncate py-2.5 text-ash no-underline hover:text-platinum">{p.name}</Link></li>)}</ul></section>}
      <TalkList done={done} />
      <div className="flex flex-wrap items-center justify-between gap-x-6 border-t border-seam pt-2"><Account done={done} /><Theme /><Engine done={done} /></div>
    </div>
  );
}

export function Shell({ children }: { children: ReactNode }) {
  const [open, setOpen] = useState(false), path = usePathname();
  useEffect(() => { void boot(); void bootProjects(); }, []);
  useEffect(() => {
    if (!open) return;
    const esc = (e: KeyboardEvent) => e.key === "Escape" && setOpen(false), wide = matchMedia("(min-width: 80rem)"), shut = () => setOpen(false);
    window.addEventListener("keydown", esc); wide.addEventListener("change", shut);
    document.body.style.overflow = "hidden";
    return () => { window.removeEventListener("keydown", esc); wide.removeEventListener("change", shut); document.body.style.overflow = ""; };
  }, [open]);
  return (
    <>
      <header data-theme="dark" className="sticky top-0 z-40 flex h-16 items-center gap-4 border-b-2 wide:gap-6 border-gold-mark bg-navy px-4 text-platinum lg:px-6">
        <Brand />
        <nav aria-label="Principal" className="h-full flex-1 max-xl:hidden">
          <ul className="flex h-full">{PAGES.map(([href, name]) => (
            <li key={href}><Link href={href} aria-current={inside(path, href) ? "page" : undefined} className="relative flex h-full items-center px-2 text-[0.93rem] wide:px-3 wide:text-[0.96rem] font-medium text-ash no-underline hover:text-platinum aria-[current]:text-platinum aria-[current]:after:absolute aria-[current]:after:inset-x-2 wide:aria-[current]:after:inset-x-3 aria-[current]:after:bottom-0 aria-[current]:after:h-[3px] aria-[current]:after:bg-gold-mark">{name}</Link></li>))}</ul>
        </nav>
        <div className="ml-auto flex items-center gap-2 wide:gap-3">
          <span className="max-xl:hidden"><Engine small /></span><span className="max-xl:hidden"><Theme small /></span>
          <LanguageSwitch />
          <span className="max-xl:hidden"><Account /></span>
          <button className="btn btn-bare !px-2 xl:hidden" aria-expanded={open} aria-controls="menu" onClick={() => setOpen(!open)}><Icon name={open ? "close" : "menu"} className="size-6" /><span className="sr-only">{open ? "Cerrar menú" : "Abrir menú"}</span></button>
        </div>
      </header>
      {open && <div id="menu" data-theme="dark" className="fixed inset-x-0 bottom-0 top-16 z-30 overflow-y-auto bg-navy text-platinum xl:hidden"><Menu done={() => setOpen(false)} /></div>}
      <main id="contenido" className="min-w-0 overflow-x-clip">{children}</main>
      <AccessDialog />
    </>
  );
}
