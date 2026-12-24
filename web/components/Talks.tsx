"use client";

import { usePathname, useRouter } from "next/navigation";
import { useState } from "react";
import { choose, create, drop, useTalks } from "@/lib/talks";
import { Icon } from "./Icon";

/** The conversations of this browser or of the account. */
export function TalkList({ done = () => {} }: { done?: () => void }) {
  const path = usePathname(), router = useRouter(), s = useTalks(), [asking, setAsking] = useState<string | null>(null), [error, setError] = useState("");
  const talks = s.talks.filter((t) => t.turns.length || t.remote), go = (work: () => void) => { work(); router.push("/consulta"); done(); };
  return (
    <section aria-label="Conversaciones" className="flex min-h-0 flex-1 flex-col">
      <div className="flex items-center justify-between gap-3">
        <h2 className="!text-base">Conversaciones</h2>
        <button className="btn btn-small !px-2.5" onClick={() => go(() => create())} aria-label="Conversación nueva"><Icon name="plus" className="size-4" />Nueva</button>
      </div>
      <div className="mt-2 min-h-24 flex-1 overflow-y-auto">
        {!talks.length && <p className="py-2 text-[0.95rem] text-ash">Aquí quedarán tus conversaciones.</p>}
        <ul className="border-t border-seam">
          {talks.map((t) => (
            <li key={t.id} className="group relative border-b border-seam">
              {asking === t.id ? (
                <div className="flex items-center gap-2 py-1">
                  <button className="btn btn-small border-fail text-fail" onClick={() => { setAsking(null); drop(t.id).then(() => setError(""), (e: Error) => setError(e.message)); }}>Borrar</button>
                  <button className="btn btn-small" onClick={() => setAsking(null)}>Cancelar</button>
                </div>
              ) : (
                <>
                  <button onClick={() => go(() => void choose(t.id))} aria-current={path === "/consulta" && s.current === t.id ? "true" : undefined}
                    className="block min-h-11 w-full truncate py-2 pl-2 pr-10 text-left text-[0.95rem] text-ash hover:text-platinum aria-[current]:font-semibold aria-[current]:text-platinum" translate="no">{t.title}</button>
                  <button onClick={() => setAsking(t.id)} aria-label={`Borrar ${t.title}`}
                    className="absolute right-0 top-0 grid size-11 place-items-center text-ash hover:text-fail focus-visible:opacity-100 xl:opacity-0 xl:group-hover:opacity-100"><Icon name="trash" className="size-4" /></button>
                </>
              )}
            </li>
          ))}
        </ul>
      </div>
      {(error || s.saving) && <p role="alert" className="py-2 text-[0.9rem] text-fail">{error || s.saving}</p>}
    </section>
  );
}
