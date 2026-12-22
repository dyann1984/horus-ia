"use client";

import Link from "next/link";
import type { Calculator } from "@/lib/api";
import { useApi } from "@/lib/useApi";
import { Problem, Waiting } from "./Bits";

export function Capabilities() {
  const { data, error, reload } = useApi<{ calculators: Calculator[] }>("tools");
  if (error) return <Problem retry={reload}>{error}</Problem>;
  if (!data) return <Waiting />;
  const groups = Object.entries(Object.groupBy(data.calculators, (c) => c.discipline));
  return (
    <div className="gap-x-12 sm:columns-2 lg:columns-3">
      {groups.map(([name, list]) => (
        <div key={name} className="mb-9 break-inside-avoid">
          <h3 className="mb-1">{name}</h3>
          <ul>
            {list!.map((c) => (
              <li key={c.id} className="border-b border-seam">
                <Link href={`/lab?calc=${c.id}`} className="flex min-h-11 items-center justify-between gap-3 text-ash no-underline hover:text-platinum">
                  {c.title}<span aria-hidden className="text-gold">→</span>
                </Link>
              </li>
            ))}
          </ul>
        </div>
      ))}
    </div>
  );
}
