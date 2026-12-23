"use client";

import { Fragment, useEffect, useState, useSyncExternalStore, type ReactNode } from "react";
import { current, draw, preferred, speak, subscribe, t, type Lang } from "@/i18n/core";

const useLang = (): Lang => useSyncExternalStore(subscribe, current, () => "es");

/** Draws everything below in the chosen language. Changing it draws the page again; projects and conversations live outside. */
export function LanguageProvider({ children }: { children: ReactNode }) {
  const lang = useLang();
  draw(lang);
  useEffect(() => {
    const show = () => document.documentElement.classList.remove("wait-lang"), first = preferred();
    if (first === "en") speak(first, false).then(() => requestAnimationFrame(show), show);
    else show();
  }, []);
  useEffect(() => {
    const said = new Map<string, string>();
    const name = () => {
      const now = document.title, from = [...said].find(([, v]) => v === now)?.[0] ?? now, to = from.split(" | ").map(t).join(" | ");
      said.set(from, to);
      if (to !== now) document.title = to;
    };
    name();
    const watch = new MutationObserver(name);
    watch.observe(document.head, { childList: true, subtree: true, characterData: true });
    return () => { watch.disconnect(); for (const [from, to] of said) if (to === document.title) document.title = from; };
  }, [lang]);
  return <Fragment key={lang}>{children}</Fragment>;
}

export function LanguageSwitch({ className = "" }: { className?: string }) {
  const lang = useLang(), [busy, setBusy] = useState(false);
  const pick = (l: Lang) => { setBusy(true); speak(l).finally(() => setBusy(false)); };
  return (
    <div role="group" aria-label="Idioma" className={`inline-flex border border-seam ${className}`}>
      {(["es", "en"] as const).map((l) => (
        <button key={l} lang={l} aria-label={l === "es" ? "Español" : "English"} aria-pressed={lang === l} disabled={busy} onClick={() => lang !== l && pick(l)}
          className={`min-h-11 min-w-11 px-2.5 text-[0.9rem] font-semibold ${lang === l ? "bg-gold-mark text-ink" : "text-ash hover:text-platinum"}`}>{l.toUpperCase()}</button>
      ))}
    </div>
  );
}

/** Page headings: the pages are static, so their texts are drawn here, in the browser. */
export function Heading({ children, note }: { children: ReactNode; note?: ReactNode }) {
  return <><h1>{children}</h1>{note && <p className="mt-2 max-w-[65ch] text-ash">{note}</p>}</>;
}
export function Section({ children, note, className = "" }: { children: ReactNode; note?: ReactNode; className?: string }) {
  return <><h2 className={`${className} !text-2xl`}>{children}</h2>{note && <p className="mt-2 max-w-[62ch] text-ash">{note}</p>}</>;
}
export function Skip() {
  return <a href="#contenido" className="sr-only focus:not-sr-only focus:!absolute focus:!z-50 focus:!bg-gold-mark focus:!p-3 focus:!text-ink">Ir al contenido</a>;
}
