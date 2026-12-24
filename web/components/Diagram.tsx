"use client";

import { useEffect, useRef, useState } from "react";
import type { BeamDrawing, SectionDrawing, TrussDrawing } from "@/lib/api";
import { num } from "@/lib/format";

export function useWidth() {
  const ref = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(0);
  useEffect(() => {
    const ro = new ResizeObserver(([e]) => setWidth(Math.round(e.contentRect.width)));
    ro.observe(ref.current!);
    return () => ro.disconnect();
  }, []);
  return [ref, width] as const;
}

const PAD = 16;

function Support({ x, y, type }: { x: number; y: number; type: string }) {
  if (type === "fixed")
    return <path d={`M${x} ${y - 24} V${y + 24} ${[-20, -8, 4, 16].map((d) => `M${x} ${y + d} l-8 8`).join(" ")}`} stroke="var(--color-ash)" strokeWidth="2" fill="none" />;
  return (
    <g stroke="var(--color-ash)" strokeWidth="1.5" fill="var(--color-obsidian)">
      <path d={`M${x} ${y + 4} l11 17 h-22 Z`} />
      {type === "roller" ? <path d={`M${x - 13} ${y + 26} h26`} /> : <path d={`M${x - 14} ${y + 21} h28`} />}
    </g>
  );
}

/** Loads, shear, moment and deflected shape on one shared x axis. V in blue, M in brass, the shape in red; each panel is titled, so colour is never alone. */
export function Beam({ d }: { d: BeamDrawing }) {
  const [ref, w] = useWidth();
  const [at, setAt] = useState<number | null>(null);
  const X = (x: number) => PAD + (x / d.L) * (w - 2 * PAD);
  const beamY = 84, panels = [
    { key: "V", unit: "kN", name: "Cortante V (kN)", data: d.V, top: 150, color: "var(--color-volt-mark)", flip: 1 },
    { key: "M", unit: "kN·m", name: "Momento M (kN·m), positivo hacia abajo", data: d.M, top: 290, color: "var(--color-gold-mark)", flip: -1 },
    ...(d.D ? [{ key: "D", unit: "mm", name: "Deformada (mm), exagerada, positiva hacia abajo", data: d.D, top: 430, color: "var(--color-fail)", flip: -1 }] : []),
  ];
  const H = 104, tall = panels.length > 2 ? 552 : 412, spread = Math.max(...d.loads.flatMap((l) => [Math.abs(l.w1 ?? 0), Math.abs(l.w2 ?? 0)]), 1e-9);
  const move = (clientX: number, box: DOMRect) => {
    const x = Math.min(d.L, Math.max(0, ((clientX - box.left - PAD) / (w - 2 * PAD)) * d.L));
    let best = 0;
    d.x.forEach((v, i) => { if (Math.abs(v - x) < Math.abs(d.x[best] - x)) best = i; });
    setAt(best);
  };
  const peak = (a: number[]) => a.reduce((k, v, i) => (Math.abs(v) > Math.abs(a[k]) ? i : k), 0);
  /** The highest and the lowest point; only one when the other is residue. */
  const ends = (a: number[]) => { const hi = a.indexOf(Math.max(...a)), lo = a.indexOf(Math.min(...a)), top = Math.max(Math.abs(a[hi]), Math.abs(a[lo])); return [...new Set([hi, lo])].filter((k) => top > 0 && Math.abs(a[k]) > top * 1e-3); };
  return (
    <div ref={ref} className="w-full">
      {w > 0 && (
        <svg width={w} height={tall} className="block touch-pan-y" role="img"
          aria-label={`Viga de ${num(d.L)} m. Cortante extremo ${num(d.V[peak(d.V)], "kN")} kN; momento extremo ${num(d.M[peak(d.M)], "kN*m")} kN·m.${d.D ? ` Flecha extrema ${num(Math.abs(d.D[peak(d.D)]))} mm.` : ""}`}
          onPointerMove={(e) => move(e.clientX, e.currentTarget.getBoundingClientRect())} onPointerLeave={() => setAt(null)}>
          {d.loads.map((l, i) => {
            if (l.type === "spread") {
              const h1 = (30 * (l.w1 ?? 0)) / spread, h2 = (30 * (l.w2 ?? 0)) / spread, x1 = X(l.a!), x2 = X(l.b!), n = Math.max(2, Math.round((x2 - x1) / 34));
              return (
                <g key={i} stroke="var(--color-ash)" fill="none">
                  <path d={`M${x1} ${beamY - 8 - h1} L${x2} ${beamY - 8 - h2}`} />
                  {Array.from({ length: n + 1 }, (_, k) => {
                    const t = k / n, x = x1 + t * (x2 - x1), h = h1 + t * (h2 - h1);
                    return Math.abs(h) > 6 ? <path key={k} d={`M${x} ${beamY - 8 - h} V${beamY - 6} m-3 ${h > 0 ? -5 : 5} l3 ${h > 0 ? 5 : -5} l3 ${h > 0 ? -5 : 5}`} /> : null;
                  })}
                  <text x={(x1 + x2) / 2} y={beamY - 14 - Math.max(h1, h2, 0)} textAnchor="middle" fill="var(--color-ash)" stroke="none" fontSize="14">
                    {l.w1 === l.w2 ? num(l.w1!) : `${num(l.w1!)} a ${num(l.w2!)}`} kN/m
                  </text>
                </g>
              );
            }
            const x = X(l.x!);
            if (l.type === "moment")
              return (
                <g key={i}>
                  <path d={`M${x - 14} ${beamY + 10} a18 18 0 1 1 28 0 m-6 -3 l6 3 l1 -7`} fill="none" stroke="var(--color-platinum)" strokeWidth="1.5" />
                  <text x={Math.min(w - 40, Math.max(40, x))} y={beamY - 26} textAnchor="middle" fill="var(--color-platinum)" fontSize="14">{num(l.value!)} kN·m</text>
                </g>
              );
            const down = l.value! >= 0;
            return (
              <g key={i}>
                <path d={down ? `M${x} 22 V${beamY - 5} m-6 -9 l6 9 l6 -9` : `M${x} 22 V${beamY - 5} M${x - 6} 31 l6 -9 l6 9`} fill="none" stroke="var(--color-platinum)" strokeWidth="2.5" />
                <text x={Math.min(w - 26, Math.max(26, x))} y={15} textAnchor="middle" fill="var(--color-platinum)" fontSize="14" fontWeight="600">{num(Math.abs(l.value!))} kN</text>
              </g>
            );
          })}
          <rect x={PAD} y={beamY - 4} width={w - 2 * PAD} height={8} fill="var(--color-platinum)" />
          {d.supports.map((s, i) => <Support key={i} x={X(s.x)} y={beamY} type={s.type} />)}
          {panels.map((p) => {
            const hi = Math.max(0, ...p.data), lo = Math.min(0, ...p.data), span = Math.max(hi - lo, 1e-6);
            const Y = (v: number) => p.top + 22 + (p.flip > 0 ? (hi - v) / span : (v - lo) / span) * (H - 22);
            const zero = Y(0), line = d.x.map((x, i) => `${i ? "L" : "M"}${X(x).toFixed(1)} ${Y(p.data[i]).toFixed(1)}`).join("");
            const spots = at !== null ? [at] : ends(p.data);
            return (
              <g key={p.key}>
                <text x={PAD} y={p.top + 6} fill="var(--color-ash)" fontSize="14">{p.name}</text>
                <path d={`${line}L${X(d.x[d.x.length - 1])} ${zero}L${X(d.x[0])} ${zero}Z`} fill={p.color} opacity="0.2" />
                <path d={`M${PAD} ${zero}H${w - PAD}`} stroke="var(--color-seam)" />
                <path d={line} fill="none" stroke={p.color} strokeWidth="2" strokeLinejoin="round" />
                {spots.map((k) => { const px = X(d.x[k]), py = Y(p.data[k]), late = px > w - 150; return (
                  <g key={k}>
                    <circle cx={px} cy={py} r="5" fill={p.color} stroke="var(--color-obsidian)" strokeWidth="2" />
                    <text x={px + (late ? -10 : 10)} y={Math.min(p.top + H + 2, Math.max(p.top + 34, py + (py > zero ? -8 : 16)))} textAnchor={late ? "end" : "start"}
                      fill="var(--color-platinum)" fontSize="15" fontWeight="600" paintOrder="stroke" stroke="var(--color-obsidian)" strokeWidth="4">{`${num(p.data[k], "kN")} ${p.unit}`}</text>
                  </g>); })}
              </g>
            );
          })}
          {at !== null && <path d={`M${X(d.x[at])} ${beamY + 4}V${tall - 16}`} stroke="var(--color-ash)" strokeDasharray="2 3" />}
          <text x={at === null ? PAD : Math.min(w - 60, Math.max(PAD, X(d.x[at]) - 24))} y={tall - 2} fill="var(--color-ash)" fontSize="14">{at === null ? "0" : `x = ${num(d.x[at])} m`}</text>
          {at === null && <text x={w - PAD} y={tall - 2} textAnchor="end" fill="var(--color-ash)" fontSize="14">{num(d.L)} m</text>}
        </svg>
      )}
    </div>
  );
}

/** The section to scale beside its normal and shear stress, each on its own axis and sharing the depth. */
export function Section({ d }: { d: SectionDrawing }) {
  const [ref, w] = useWidth(), [at, setAt] = useState<number | null>(null), H = 230, top = 46;
  const wide = d.circle ? d.circle[0] : Math.max(...d.rects.map((r) => r[0])), slot = (w - 2 * PAD) / 3, k = Math.min(H / d.depth, (slot - 24) / wide), high = d.depth * k, y0 = top + (H - high) / 2;
  const Y = (y: number) => y0 + (d.depth - y) * k, cx = PAD + slot / 2, mm = (v: number) => `${num(v * 1000)} mm`;
  const move = (clientY: number, box: DOMRect) => { const y = d.depth - (clientY - box.top - y0) / k; let best = 0; d.y.forEach((v, i) => { if (Math.abs(v - y) < Math.abs(d.y[best] - y)) best = i; }); setAt(best); };
  const panels = [{ name: "Esfuerzo normal (MPa)", data: d.sigma, color: "var(--color-gold-mark)" }, { name: "Esfuerzo cortante (MPa)", data: d.tau, color: "var(--color-volt-mark)" }];
  return (
    <div ref={ref} className="w-full">{w > 0 && (
      <svg width={w} height={H + top + 40} className="block touch-pan-y" role="img" aria-label={`Sección de ${mm(d.depth)} de canto con sus esfuerzos`} onPointerMove={(e) => move(e.clientY, e.currentTarget.getBoundingClientRect())} onPointerLeave={() => setAt(null)}>
        <text x={PAD} y={16} fontSize="14" fill="var(--color-ash)">Sección</text>
        <g fill="var(--iso-left)" stroke="var(--color-platinum)" strokeWidth="1.4">
          {d.circle ? <><circle cx={cx} cy={Y(d.depth / 2)} r={(d.circle[0] / 2) * k} />{d.circle[1] > 0 && <circle cx={cx} cy={Y(d.depth / 2)} r={(d.circle[1] / 2) * k} fill="var(--color-slab)" />}</>
            : d.rects.map(([b, h, y], i) => <rect key={i} x={cx - (b * k) / 2} y={Y(y + h / 2)} width={b * k} height={h * k} />)}
        </g>
        <text x={cx} y={H + top + 30} textAnchor="middle" fontSize="13" fill="var(--color-ash)">{`${mm(wide)} × ${mm(d.depth)}`}</text>
        <path d={`M${PAD} ${Y(d.axis)}H${w - PAD}`} stroke="var(--color-volt)" strokeDasharray="10 4 2 4" />
        {panels.map((p, n) => {
          const left = PAD + slot * (n + 1) + 14, room = slot - 28, lo = Math.min(0, ...p.data), hi = Math.max(0, ...p.data), span = Math.max(hi - lo, 1e-9), X = (v: number) => left + ((v - lo) / span) * room, ends = [...new Set(n ? [p.data.indexOf(hi)] : [0, p.data.length - 1])];
          return (
            <g key={n}><text x={left - 6} y={16} fontSize={w < 520 ? 11 : 14} fill="var(--color-ash)">{w < 520 ? (n ? "Cortante (MPa)" : "Normal (MPa)") : p.name}</text>
              <path d={`M${X(0)} ${Y(0)}${d.y.map((y, i) => `L${X(p.data[i]).toFixed(1)} ${Y(y).toFixed(1)}`).join("")}L${X(0)} ${Y(d.depth)}Z`} fill={p.color} fillOpacity="0.22" stroke={p.color} strokeWidth="2" strokeLinejoin="round" />
              <path d={`M${X(0)} ${Y(0)}V${Y(d.depth)}`} stroke="var(--color-platinum)" />
              {(at === null ? ends : [at]).map((i) => { const x = X(p.data[i]), end = x > left + room / 2; return <g key={i}><circle cx={x} cy={Y(d.y[i])} r="4.5" fill={p.color} stroke="var(--color-slab)" strokeWidth="2" /><text x={x + (end ? -8 : 8)} y={Math.min(Y(0) + 17, Math.max(Y(d.depth) - 7, Y(d.y[i]) + (d.y[i] > d.axis ? -7 : 17)))} textAnchor={end ? "end" : "start"} fontSize="14" fontWeight="650" fill="var(--color-platinum)" paintOrder="stroke" stroke="var(--color-slab)" strokeWidth="4">{num(p.data[i])}</text></g>; })}
            </g>);
        })}
      </svg>)}
    </div>
  );
}

export function Truss({ d }: { d: TrussDrawing }) {
  const [ref, w] = useWidth();
  const [on, setOn] = useState<number | null>(null);
  const pts = Object.values(d.nodes), xs = pts.map((p) => p[0]), ys = pts.map((p) => p[1]);
  const x0 = Math.min(...xs), y1 = Math.max(...ys), dx = Math.max(...xs) - x0 || 1, dy = y1 - Math.min(...ys) || 1;
  const k = Math.min((w - 80) / dx, 260 / dy), left = (w - dx * k) / 2, h = dy * k + 84;
  const P = (n: string) => [left + (d.nodes[n][0] - x0) * k, 30 + (y1 - d.nodes[n][1]) * k];
  const top = Math.max(...d.members.map((m) => Math.abs(m.force)), 1e-9);
  return (
    <div ref={ref} className="w-full">
      {w > 0 && (
        <svg width={w} height={h} className="block" role="img" aria-label={`Armadura de ${d.members.length} barras. La tabla de resultados da la fuerza de cada una.`}>
          {Object.entries(d.supports).map(([n, t]) => <Support key={n} x={P(n)[0]} y={P(n)[1] + 3} type={t === "pin" ? "pin" : "roller"} />)}
          {d.members.map((m, i) => {
            const [a, b] = P(m.i), [c, e] = P(m.j), color = m.force >= 0 ? "var(--color-volt-mark)" : "var(--color-gold-mark)";
            return (
              <g key={m.name} onPointerEnter={() => setOn(i)} onPointerLeave={() => setOn(null)}>
                <path d={`M${a} ${b}L${c} ${e}`} stroke="transparent" strokeWidth="24" />
                <path d={`M${a} ${b}L${c} ${e}`} stroke={color} strokeWidth={2 + (5 * Math.abs(m.force)) / top} strokeDasharray={m.force < 0 ? "9 4" : undefined} opacity={on === null || on === i ? 1 : 0.35} />
                <text x={(a + c) / 2} y={(b + e) / 2 - 8} textAnchor="middle" fontSize="13" fill="var(--color-platinum)" paintOrder="stroke" stroke="var(--color-obsidian)" strokeWidth="4">{num(m.force, "kN")}</text>
              </g>
            );
          })}
          {Object.keys(d.nodes).map((n) => {
            const [x, y] = P(n);
            return <g key={n}><circle cx={x} cy={y} r="4.5" fill="var(--color-platinum)" /><text x={x + 9} y={y + 17} fontSize="14" fill="var(--color-ash)">{n}</text></g>;
          })}
        </svg>
      )}
      <p className="mt-2 flex flex-wrap gap-x-6 gap-y-1 text-[0.95rem] text-ash">
        <span><svg width="28" height="8" className="mr-2 inline" aria-hidden><path d="M0 4h28" stroke="var(--color-volt-mark)" strokeWidth="4" /></svg>Tensión (+)</span>
        <span><svg width="28" height="8" className="mr-2 inline" aria-hidden><path d="M0 4h28" stroke="var(--color-gold-mark)" strokeWidth="4" strokeDasharray="9 4" /></svg>Compresión (−)</span>
        <span>Fuerzas en kN</span>
      </p>
    </div>
  );
}
