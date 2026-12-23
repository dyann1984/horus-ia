"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState, type ReactNode } from "react";
import type { Status } from "@/lib/api";
import { boot, choose, create, drop, useTalks } from "@/lib/talks";
import { useApi } from "@/lib/useApi";
import { AccessDialog, openAccess } from "./Access";
import { Icon, type IconName } from "./Icon";

const PAGES: [string, string, IconName][] = [
  ["/", "HORUS Intelligence", "talk"], ["/spaces", "Módulos de trabajo", "spaces"], ["/network", "Red multiagente", "network"],
  ["/command-center", "Command Center", "center"], ["/lab", "Laboratorio", "lab"],
];
const inside = (path: string, href: string) => (href === "/" ? path === "/" : path.startsWith(href) || (href === "/lab" && path.startsWith("/arena")) || (href === "/command-center" && path === "/admin"));

function Brand() {
  return (
    <Link href="/" className="flex items-center gap-3 no-underline" aria-label="HORUS IA, de ANURYX SYSTEMS">
      <img src="/brand/emblem-small.webp" width={46} height={49} alt="" />
      <span className="grid gap-1.5">
        <img src="/brand/horus.webp" width={138} height={20} alt="" />
        <img src="/brand/anuryx.webp" width={138} height={6} alt="" />
      </span>
    </Link>
  );
}

function Side({ done }: { done: () => void }) {
  const path = usePathname(), router = useRouter(), s = useTalks();
  const [asking, setAsking] = useState<string | null>(null), [error, setError] = useState("");
  const status = useApi<Status>("status");
  const talks = s.talks.filter((t) => t.turns.length || t.remote);
  const go = (work: () => void) => { work(); router.push("/"); done(); };
  const engine = status.data?.engine, live = s.talks.some((t) => t.turns.at(-1)?.live);
  return (
    <>
      <div className="px-5 pb-5 pt-5 max-lg:hidden"><Brand /></div>
      <nav aria-label="Secciones" className="px-3 max-lg:pt-3">
        <ul className="space-y-0.5">
          {PAGES.map(([href, name, icon]) => {
            const on = inside(path, href);
            return (
              <li key={href}>
                <Link href={href} onClick={done} aria-current={on ? "page" : undefined}
                  className={`cut flex min-h-11 items-center gap-3 border px-3 font-medium no-underline ${on ? "border-gold/60 bg-gradient-to-r from-gold/25 to-gold/5 text-platinum" : "border-transparent text-ash hover:bg-ledge hover:text-platinum"}`}>
                  <Icon name={icon} className={`size-5 ${on ? "text-gold" : ""}`} />{name}
                </Link>
              </li>
            );
          })}
        </ul>
      </nav>
      <div className="mt-6 flex items-center justify-between px-5">
        <h2 className="!text-base text-ash">Conversaciones</h2>
        <button className="btn btn-small !px-2.5" onClick={() => go(() => create())} aria-label="Conversación nueva"><Icon name="plus" className="size-4" />Nueva</button>
      </div>
      <div className="mt-2 min-h-24 flex-1 overflow-y-auto px-3">
        {!talks.length && <p className="px-2 py-2 text-[0.95rem] text-ash">Aquí quedarán tus conversaciones.</p>}
        <ul>
          {talks.map((t) => (
            <li key={t.id} className="group relative">
              {asking === t.id ? (
                <div className="flex items-center gap-2 px-2 py-1.5">
                  <button className="btn btn-small border-fail text-fail" onClick={() => { setAsking(null); drop(t.id).then(() => setError(""), (e: Error) => setError(e.message)); }}>Borrar</button>
                  <button className="btn btn-small" onClick={() => setAsking(null)}>Cancelar</button>
                </div>
              ) : (
                <>
                  <button onClick={() => go(() => void choose(t.id))} aria-current={path === "/" && s.current === t.id ? "true" : undefined}
                    className="block min-h-11 w-full truncate rounded-md py-2 pl-2.5 pr-10 text-left text-[0.95rem] text-ash hover:bg-ledge hover:text-platinum aria-[current]:bg-ledge aria-[current]:text-platinum">{t.title}</button>
                  <button onClick={() => setAsking(t.id)} aria-label={`Borrar ${t.title}`}
                    className="absolute right-0 top-0 grid size-11 place-items-center text-ash hover:text-fail focus-visible:opacity-100 lg:opacity-0 lg:group-hover:opacity-100"><Icon name="trash" className="size-4" /></button>
                </>
              )}
            </li>
          ))}
        </ul>
      </div>
      {(error || s.saving) && <p role="alert" className="px-5 py-2 text-[0.9rem] text-fail">{error || s.saving}</p>}
      <div className="space-y-1 border-t border-seam px-3 py-3 text-[0.95rem]">
        <Link href="/command-center" onClick={done} className="flex min-h-9 items-center gap-2.5 px-2 text-ash no-underline hover:text-platinum">
          <span aria-hidden className={`size-2.5 rounded-full ${status.error ? "bg-fail" : engine?.state === "ready" ? "bg-gold" : "bg-ash"} ${live ? "node-run" : ""}`} />
          {status.error ? "Motor sin conexión" : engine ? (engine.state === "ready" ? `Motor listo, ${engine.checks_passed}/${engine.calculators}` : "Motor con fallos") : "Comprobando el motor…"}
        </Link>
        <button onClick={() => { done(); openAccess(); }} className="flex min-h-11 w-full items-center gap-2.5 px-1.5 text-left hover:text-gold"><Icon name="user" /><span className="truncate">{s.user ?? "Acceso"}</span></button>
      </div>
    </>
  );
}

export function Shell({ children }: { children: ReactNode }) {
  const [open, setOpen] = useState(false);
  useEffect(() => { void boot(); }, []);
  useEffect(() => {
    if (!open) return;
    const esc = (e: KeyboardEvent) => e.key === "Escape" && setOpen(false);
    window.addEventListener("keydown", esc);
    return () => window.removeEventListener("keydown", esc);
  }, [open]);
  return (
    <div className="lg:grid lg:min-h-dvh lg:grid-cols-[17.5rem_minmax(0,1fr)]">
      <header className="sticky top-0 z-30 flex h-16 items-center justify-between border-b border-seam bg-obsidian px-4 lg:hidden">
        <Brand />
        <button className="btn !px-3" aria-expanded={open} aria-controls="menu" onClick={() => setOpen(!open)}><Icon name={open ? "close" : "menu"} /><span className="sr-only">{open ? "Cerrar menú" : "Abrir menú"}</span></button>
      </header>
      <aside id="menu" className={`${open ? "flex" : "hidden"} fixed inset-x-0 bottom-0 top-16 z-40 flex-col overflow-y-auto bg-[#060a14] lg:sticky lg:top-0 lg:flex lg:h-dvh lg:border-r lg:border-seam lg:bg-gradient-to-b lg:from-[#08101f] lg:to-obsidian`}>
        <Side done={() => setOpen(false)} />
      </aside>
      <main id="contenido" className="min-w-0 overflow-x-clip">{children}</main>
      <AccessDialog />
    </div>
  );
}
