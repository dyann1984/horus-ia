"use client";

import { useState } from "react";
import type { CurveStudy } from "@/lib/api";
import { num, save } from "@/lib/format";
import { useWidth } from "./Diagram";

const H = 300, L = 58, R = 16, T = 26, B = 34;

/** Round tick values that fall inside [a, b]. */
export function ticks(a: number, b: number, n: number): number[] {
  const raw = (b - a) / n, p = 10 ** Math.floor(Math.log10(raw)), step = [1, 2, 2.5, 5, 10].map((k) => k * p).find((s) => s >= raw * 0.999)!;
  const out = [];
  for (let k = Math.ceil(a / step - 1e-9); k * step <= b + step * 1e-9; k++) out.push(+(k * step).toPrecision(12));
  return out;
}

/** The band of values worth drawing: a pole would flatten everything else, so extremes far from the bulk are cut. */
function range(y: (number | null)[]): [number, number, boolean] {
  const v = y.filter((q): q is number => q !== null).sort((p, q) => p - q);
  if (!v.length) return [-1, 1, false];
  const q = (f: number) => v[Math.round(f * (v.length - 1))], iqr = q(0.9) - q(0.1), cut = v[v.length - 1] - v[0] > 12 * (iqr || Infinity);
  let lo = cut ? q(0.1) - 1.5 * iqr : v[0], hi = cut ? q(0.9) + 1.5 * iqr : v[v.length - 1];
  if (lo > 0 && lo < 0.6 * hi) lo = 0;
  if (hi < 0 && hi > 0.6 * lo) hi = 0;
  const pad = (hi - lo || Math.abs(hi) || 1) * 0.06;
  return [lo - pad, hi + pad, cut];
}

export function Curve({ d }: { d: CurveStudy }) {
  const [ref, w] = useWidth(), [at, setAt] = useState<number | null>(null);
  const [lo, hi, cut] = range(d.y);
  const X = (x: number) => L + ((x - d.a) / (d.b - d.a)) * (w - L - R), Y = (y: number) => T + ((hi - y) / (hi - lo)) * (H - T - B);
  let path = "", pen = false;
  d.x.forEach((x, i) => {
    const y = d.y[i];
    if (y === null || y < lo || y > hi) { pen = false; return; }
    path += `${pen ? "L" : "M"}${X(x).toFixed(1)} ${Y(y).toFixed(1)}`;
    pen = true;
  });
  const move = (px: number) => {
    const i = Math.round(((px - L) / (w - L - R)) * (d.x.length - 1));
    setAt(Math.min(d.x.length - 1, Math.max(0, i)));
  };
  const y = at === null ? null : d.y[at];
  return (
    <figure className="space-y-3">
      <figcaption className="flex flex-wrap items-baseline justify-between gap-x-6 gap-y-1">
        <span className="font-mono text-[0.95rem]">f(x) = {d.expression}</span>
        <span className="min-h-6 tabular-nums text-ash">{at === null ? "Pasa el cursor o usa las flechas" : `x = ${num(d.x[at])}, f(x) = ${y === null ? "no definida" : num(y!)}`}</span>
      </figcaption>
      <div ref={ref}>
        {w > 0 && (
          <svg width={w} height={H} className="block touch-pan-y" role="img" tabIndex={0} aria-label={`Gráfica de ${d.expression} entre ${num(d.a)} y ${num(d.b)}`}
            onPointerMove={(e) => move(e.clientX - e.currentTarget.getBoundingClientRect().left)} onPointerLeave={() => setAt(null)}
            onKeyDown={(e) => { const s = { ArrowRight: 2, ArrowLeft: -2 }[e.key]; if (s) { e.preventDefault(); setAt(Math.min(d.x.length - 1, Math.max(0, (at ?? 120) + s))); } }}>
            {ticks(lo, hi, 5).map((v) => <g key={v}><path d={`M${L} ${Y(v)}H${w - R}`} stroke="var(--color-seam)" /><text x={L - 8} y={Y(v) + 4.5} textAnchor="end" fontSize="13" fill="var(--color-ash)">{num(v)}</text></g>)}
            {ticks(d.a, d.b, w < 480 ? 4 : 8).map((v) => <g key={v}><path d={`M${X(v)} ${H - B}v5`} stroke="var(--color-ash)" /><text x={X(v)} y={H - 10} textAnchor="middle" fontSize="13" fill="var(--color-ash)">{num(v)}</text></g>)}
            {lo < 0 && hi > 0 && <path d={`M${L} ${Y(0)}H${w - R}`} stroke="var(--color-ash)" />}
            {d.a < 0 && d.b > 0 && <path d={`M${X(0)} ${T}V${H - B}`} stroke="var(--color-seam)" />}
            <path d={path} fill="none" stroke="var(--color-volt-mark)" strokeWidth="2.25" strokeLinejoin="round" />
            {d.roots.map((r) => <circle key={r} cx={X(r)} cy={Y(0)} r="5" fill="var(--color-gold)" stroke="var(--color-obsidian)" strokeWidth="2"><title>{`Raíz: ${num(r)}`}</title></circle>)}
            {d.extrema?.filter((e) => e.y >= lo && e.y <= hi).map((e) => <circle key={e.x} cx={X(e.x)} cy={Y(e.y)} r="4.5" fill="var(--color-obsidian)" stroke="var(--color-gold)" strokeWidth="2"><title>{`${e.kind === "max" ? "Máximo" : "Mínimo"} local: ${num(e.y)} en x = ${num(e.x)}`}</title></circle>)}
            {at !== null && <path d={`M${X(d.x[at])} ${T}V${H - B}`} stroke="var(--color-ash)" strokeDasharray="2 3" />}
            {at !== null && y != null && y >= lo && y <= hi && <circle cx={X(d.x[at])} cy={Y(y)} r="5" fill="var(--color-volt-mark)" stroke="var(--color-obsidian)" strokeWidth="2" />}
          </svg>
        )}
      </div>
      <dl className="grid grid-cols-[auto_1fr] gap-x-5 gap-y-1 tabular-nums">
        <dt className="text-ash">Raíces</dt><dd>{d.roots.length ? d.roots.map((r) => num(r)).join("; ") + (d.more_roots ? "…" : "") : "Ninguna con cambio de signo"}</dd>
        {!!d.extrema?.length && <><dt className="text-ash">Extremos locales</dt><dd>{d.extrema.map((e) => `${e.kind === "max" ? "máximo" : "mínimo"} ${num(e.y)} en x = ${num(e.x)}`).join("; ")}</dd></>}
        <dt className="text-ash">Mínimo</dt><dd>{num(d.min.y)} en x = {num(d.min.x)}</dd>
        <dt className="text-ash">Máximo</dt><dd>{num(d.max.y)} en x = {num(d.max.x)}</dd>
        <dt className="text-ash">Integral</dt><dd>{d.integral === null ? "No calculada" : num(d.integral)}</dd>
      </dl>
      {(cut || d.notes.length > 0) && <p className="text-[0.95rem] text-ash">{[cut ? "La gráfica recorta los valores extremos." : "", ...d.notes].filter(Boolean).join(" ")}</p>}
      <button className="btn btn-small" onClick={() => save("horus-curva.csv", "\ufeffx,f(x)\r\n" + d.x.map((x, i) => `${x},${d.y[i] ?? ""}`).join("\r\n"), "text/csv")}>Descargar puntos (CSV)</button>
    </figure>
  );
}
