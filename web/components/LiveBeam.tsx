"use client";

import { useEffect, useRef, useState } from "react";
import { api, type BeamDrawing, type CalcResult } from "@/lib/api";
import { isQuantity, num, quantity, reading } from "@/lib/format";
import { Problem } from "./Bits";
import { Beam } from "./Diagram";
import { Eye } from "./Eye";

const L = 8;
const request = (x: number) => ({
  calc: "beam",
  inputs: {
    L: `${L} m`, EI: "42000 kN*m^2",
    supports: [{ x: "0 m", type: "pin" }, { x: "6 m", type: "roller" }],
    loads: [{ type: "udl", w: "12 kN/m", a: "0 m", b: "6 m" }, { type: "point", x: `${x} m`, P: "18 kN" }],
  },
});

/** The first screen: a real calculation on the server each time the visitor moves the load. */
export function LiveBeam() {
  const [x, setX] = useState(8);
  const [r, setR] = useState<CalcResult | null>(null);
  const [error, setError] = useState("");
  const [turn, setTurn] = useState(0);
  const first = useRef(true);
  useEffect(() => {
    const stop = new AbortController();
    const t = setTimeout(() => {
      api<CalcResult>("solve", request(x), stop.signal)
        .then((d) => { setR(d); setError(""); })
        .catch((e: Error) => { if (!stop.signal.aborted) setError(e.message); });
    }, first.current ? 0 : 350);
    first.current = false;
    return () => { clearTimeout(t); stop.abort(); };
  }, [x, turn]);
  const out = r?.result.outputs ?? {};
  const say = (k: string) => (!error && isQuantity(out[k]) ? quantity(out[k]) : "—");
  return (
    <div className="grid gap-x-12 gap-y-6 lg:grid-cols-[minmax(0,1fr)_17rem]">
      <div className="min-w-0">
        <label htmlFor="carga" className="flex flex-wrap items-baseline justify-between gap-x-4">
          <span>Mueve la carga de 18 kN</span>
          <span className="tabular-nums text-ash">a {num(x)} m del apoyo izquierdo</span>
        </label>
        <div className="px-0.5">
          <input id="carga" type="range" min={0} max={L} step={0.25} value={x} onChange={(e) => setX(+e.target.value)}
            aria-valuetext={`${num(x)} metros`} className="load-slider" />
        </div>
        {error && <Problem retry={() => setTurn((t) => t + 1)}>{error}</Problem>}
        <div className="min-h-[412px]">{r?.diagram && !error ? <Beam d={r.diagram as BeamDrawing} /> : !error && <p role="status" className="pt-24 text-center text-ash">Calculando la viga…</p>}</div>
      </div>
      <div className="flex flex-col gap-5 sm:flex-row lg:flex-col lg:pt-8">
        <Eye gates={r && !error ? r.aegis.gates : {}} className="mx-auto w-44 shrink-0 sm:mx-0 lg:w-full" />
        <div className="space-y-4" aria-live="polite">
          <p>{r && !error ? reading(r.aegis.gates).text : "AEGIS revisará el resultado."}</p>
          <dl className="grid grid-cols-[1fr_auto] gap-x-4 gap-y-1 tabular-nums">
            <dt className="text-ash">Momento máximo</dt><dd>{say("M_max")}</dd>
            <dt className="text-ash">Momento mínimo</dt><dd>{say("M_min")}</dd>
            <dt className="text-ash">Flecha máxima</dt><dd>{say("deflection_max")}</dd>
            <dt className="text-ash">Tiempo del motor</dt><dd>{r && !error ? (r.oracle.cache_hit ? "en caché" : `${num(Math.round(r.oracle.engine_ms))} ms`) : "—"}</dd>
          </dl>
        </div>
      </div>
    </div>
  );
}
