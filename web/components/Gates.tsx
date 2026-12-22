"use client";

import { useState } from "react";
import { GATES } from "@/lib/format";
import { Eye } from "./Eye";

/** Which part of the eye is which gate. Pointing at or focusing a gate lights its part. */
export function GatesKey() {
  const [on, setOn] = useState<number | null>(null);
  return (
    <div className="grid items-center gap-10 md:grid-cols-[minmax(0,5fr)_minmax(0,6fr)]">
      <Eye active={on} className="mx-auto w-full max-w-md" title="El Ojo de Horus dividido en seis partes, una por comprobación" />
      <ol className="divide-y divide-seam" onMouseLeave={() => setOn(null)}>
        {GATES.map((g, i) => (
          <li key={g.key}>
            <button className="w-full py-3 text-left" onMouseEnter={() => setOn(i)} onFocus={() => setOn(i)} onBlur={() => setOn(null)} onClick={() => setOn(i)}>
              <span className={`font-display text-lg ${on === i ? "text-gold" : ""}`}>{g.name}</span>
              <span className="block text-ash">{g.text}</span>
            </button>
          </li>
        ))}
      </ol>
    </div>
  );
}
