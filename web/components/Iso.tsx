"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import type { Plan2 } from "@/lib/projects";
import { useWidth } from "./Diagram";

type Kind = "footing" | "slab" | "wall" | "light";
type Box = { x0: number; x1: number; y0: number; y1: number; z0: number; z1: number; kind: Kind; lift: number; holes?: { a: number; b: number; z0: number; z1: number; door: boolean }[] };
const LAYERS = [["footing", "Cimentación"], ["wall", "Muros"], ["slab", "Losas"]] as const;
const FACE: Record<Kind, [string, string, string]> = {
  footing: ["#ffb35c", "#ff8a00", "#cc6e00"], slab: ["var(--iso-slab)", "var(--iso-slab-left)", "var(--iso-slab-right)"], wall: ["var(--iso-top)", "var(--iso-left)", "var(--iso-right)"], light: ["var(--iso-top)", "var(--iso-left)", "var(--iso-right)"],
};

/** The boxes of the structure, from the same plan that is measured and paid. lift: how many storeys it rises when the model is taken apart. */
export function boxes(p: Plan2, footing: { width: number; thickness: number; depth: number }, slab: number): Box[] {
  const out: Box[] = [], t = p.thickness / 2, step = p.height + slab;
  for (const w of p.walls) {
    const flat = w.y1 === w.y2, z = (w.level - 1) * step, f = footing.width / 2;
    // walls meet without sharing volume: the front and the back run from side to side, the others stop at them
    const e0 = w.exterior || (w.bearing && w.x1 > 0.01) ? -t : t, e1 = w.exterior || (w.bearing && w.x2 < p.width - 0.01) ? t : -t;
    const [x0, x1, y0, y1] = flat ? [w.x1 + e0, w.x2 + e1, w.y1 - t, w.y1 + t] : [w.x1 - t, w.x1 + t, w.y1 + t, w.y2 - t];
    if (w.level === 1 && w.bearing) out.push({ x0: flat ? w.x1 - f : w.x1 - f, x1: flat ? w.x2 + f : w.x1 + f, y0: flat ? w.y1 - f : w.y1 + f, y1: flat ? w.y1 + f : w.y2 - f, z0: -footing.depth, z1: -footing.depth + footing.thickness, kind: "footing", lift: -1 });
    if (y1 > y0) out.push({ x0, x1, y0, y1, z0: z, z1: z + p.height, kind: w.bearing ? "wall" : "light", lift: w.level - 1, holes: p.openings.filter((o) => o.wall === w.id).map((o) => {
      const at = (flat ? w.x1 : w.y1) + o.at; return { a: at - o.w / 2, b: at + o.w / 2, z0: z + o.sill, z1: z + o.sill + o.h, door: o.kind !== "ventana" }; }) });
  }
  out.push({ x0: -t, x1: p.width + t, y0: -t, y1: p.depth + t, z0: -0.1, z1: 0, kind: "slab", lift: 0 });
  for (let n = 1; n <= p.levels; n++) out.push({ x0: -t, x1: p.width + t, y0: -t, y1: p.depth + t, z0: n * step - slab, z1: n * step, kind: "slab", lift: n - 0.35 });
  return out.filter((b) => b.x1 - b.x0 > 0.01 && b.y1 - b.y0 > 0.01);
}

/** From the farthest to the nearest among boxes of one storey, for a view that looks along (dx, dy). */
export function painter<T extends { x0: number; x1: number; y0: number; y1: number }>(list: T[], dx: number, dy: number): T[] {
  const n = list.length, before: number[][] = list.map(() => []), waits = new Array<number>(n).fill(0), e = 0.02;
  for (let i = 0; i < n; i++) for (let j = i + 1; j < n; j++) {
    const a = list[i], b = list[j], votes: number[] = [];
    if (a.x0 >= b.x1 - e) votes.push(dx > 0 ? 1 : -1); else if (b.x0 >= a.x1 - e) votes.push(dx > 0 ? -1 : 1);
    if (a.y0 >= b.y1 - e) votes.push(dy > 0 ? 1 : -1); else if (b.y0 >= a.y1 - e) votes.push(dy > 0 ? -1 : 1);
    if (!votes.length || votes.some((v) => v !== votes[0])) continue; // one does not hide the other
    const [far, near] = votes[0] > 0 ? [i, j] : [j, i];
    before[far].push(near); waits[near]++;
  }
  const out: T[] = [], left = new Set(list.map((_, i) => i));
  while (left.size) {
    let k = -1;
    for (const i of left) if (waits[i] === 0) { k = i; break; }
    if (k < 0) k = left.values().next().value!;
    left.delete(k); out.push(list[k]); before[k].forEach((j) => waits[j]--);
  }
  return out;
}

export function Iso({ plan, footing, slab, height: wanted = 460, controls = true, start = 0.32, dims = true }: { plan: Plan2; footing: { width: number; thickness: number; depth: number }; slab: number; height?: number; controls?: boolean; start?: number; dims?: boolean }) {
  const [ref, w] = useWidth(), height = Math.min(wanted, Math.max(300, w * 1.02)), [turn, setTurn] = useState(-0.62), [apart, setApart] = useState(start), [off, setOff] = useState<string[]>([]);
  const drag = useRef<{ x: number; turn: number } | null>(null), touched = useRef(false);
  useEffect(() => { // it is put together once, from the foundation up
    if (matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    let raf = 0; const t0 = performance.now();
    const go = (t: number) => { const k = Math.min(1, (t - t0) / 1500), e = 1 - (1 - k) ** 3; if (touched.current) return; setApart(1.25 + (start - 1.25) * e); if (k < 1) raf = requestAnimationFrame(go); };
    raf = requestAnimationFrame(go);
    return () => cancelAnimationFrame(raf);
  }, [start]);
  const all = useMemo(() => boxes(plan, footing, slab), [plan, footing, slab]);
  const c = Math.cos(turn), s = Math.sin(turn), dx = s, dy = c, tilt = 0.56, rise = 0.83, quarter = `${dx > 0}${dy > 0}`;
  const ordered = useMemo(() => {
    const layer = (b: Box) => (b.kind === "footing" ? -10 : b.kind === "slab" ? (b.z1 <= 0.001 ? -5 : Math.round(b.z1 * 10) + 1) : Math.round(b.z0 * 10) + 0.5);
    const groups = new Map<number, Box[]>();
    all.forEach((b) => groups.set(layer(b), [...(groups.get(layer(b)) ?? []), b]));
    return [...groups.entries()].sort((a, b) => a[0] - b[0]).flatMap(([, g]) => painter(g, dx, dy));
  }, [all, quarter]); // eslint-disable-line react-hooks/exhaustive-deps  // the order only changes with the quarter it is seen from
  const mx = plan.width / 2, my = plan.depth / 2, gap = plan.height * 0.95;
  const up = (b: Box) => (b.lift < 0 ? -0.55 * apart * gap : b.lift * apart * gap);
  const top = plan.levels * (plan.height + slab) + (plan.levels - 0.35) * apart * gap, low = -footing.depth - 0.55 * apart * gap;
  const reach = Math.hypot(mx, my) * 2, tall = reach * tilt * 0.92 + (top - low) * rise;
  const k = Math.min((w - (dims ? 60 : 16)) / (reach * 0.98), (height - (dims ? 58 : 16)) / tall), cy = height / 2 + ((top + low) / 2) * rise * k + (dims ? -8 : 0);
  const P = (x: number, y: number, z: number): [number, number] => { const a = x - mx, b = y - my; return [w / 2 + (a * c - b * s) * k, cy - (a * s + b * c) * tilt * k - z * rise * k]; };
  const path = (...q: [number, number][]) => `M${q.map(([a, b]) => `${a.toFixed(1)} ${b.toFixed(1)}`).join("L")}Z`;
  const line = (a: [number, number], b: [number, number]) => `M${a[0].toFixed(1)} ${a[1].toFixed(1)}L${b[0].toFixed(1)} ${b[1].toFixed(1)}`;
  const sideX = dx > 0 ? "x0" : "x1", sideY = dy > 0 ? "y0" : "y1", ground = low, o = 1.1; // the two sides that face the viewer
  const yy = sideY === "y0" ? -o : plan.depth + o, xx = sideX === "x0" ? -o : plan.width + o;
  const shown = (b: Box) => !off.includes(b.kind === "light" ? "wall" : b.kind);
  return (
    <div className="w-full">
      <div ref={ref} style={{ height }} className="touch-pan-y select-none">
        {w > 0 && (
          <svg width={w} height={height} role="img" aria-label={`Modelo estructural de ${plan.width.toFixed(2)} por ${plan.depth.toFixed(2)} metros en ${plan.levels} ${plan.levels === 1 ? "nivel" : "niveles"}`} className="block cursor-grab active:cursor-grabbing"
            onPointerDown={(e) => { touched.current = true; drag.current = { x: e.clientX, turn }; e.currentTarget.setPointerCapture(e.pointerId); }}
            onPointerMove={(e) => { if (drag.current) setTurn(drag.current.turn + (e.clientX - drag.current.x) * 0.008); }} onPointerUp={() => { drag.current = null; }} onPointerCancel={() => { drag.current = null; }}>
            <g stroke="var(--iso-line)" strokeWidth="0.6" strokeLinejoin="round">
              {ordered.filter(shown).map((b, i) => {
                const z = up(b), z0 = b.z0 + z, z1 = b.z1 + z, x = b[sideX], y = b[sideY], [t, l, r] = FACE[b.kind], thin = b.x1 - b.x0 < b.y1 - b.y0;
                return (
                  <g key={i} opacity={b.kind === "slab" && b.z1 > 0 ? 0.93 : 1}>
                    <path d={path(P(x, b.y0, z0), P(x, b.y1, z0), P(x, b.y1, z1), P(x, b.y0, z1))} fill={l} />
                    <path d={path(P(b.x0, y, z0), P(b.x1, y, z0), P(b.x1, y, z1), P(b.x0, y, z1))} fill={r} />
                    <path d={path(P(b.x0, b.y0, z1), P(b.x1, b.y0, z1), P(b.x1, b.y1, z1), P(b.x0, b.y1, z1))} fill={t} />
                    {b.holes?.map((h, j) => <path key={j} strokeWidth="0.8" fill={h.door ? "var(--color-obsidian)" : "#00b8d9"} fillOpacity={h.door ? 0.85 : 0.75}
                      d={thin ? path(P(x, h.a, h.z0 + z), P(x, h.b, h.z0 + z), P(x, h.b, h.z1 + z), P(x, h.a, h.z1 + z)) : path(P(h.a, y, h.z0 + z), P(h.b, y, h.z0 + z), P(h.b, y, h.z1 + z), P(h.a, y, h.z1 + z))} />)}
                  </g>
                );
              })}
            </g>
            {dims && ([[[0, yy], [plan.width, yy], `${plan.width.toFixed(2)} m`], [[xx, 0], [xx, plan.depth], `${plan.depth.toFixed(2)} m`]] as [number[], number[], string][]).map(([a, b, text]) => {
              const p = P(a[0], a[1], ground), q = P(b[0], b[1], ground), m = [(p[0] + q[0]) / 2, (p[1] + q[1]) / 2];
              return <g key={text} stroke="var(--color-volt)" fill="none"><path d={line(p, q)} />{[p, q].map((v, i) => <path key={i} d={`M${v[0] - 4} ${v[1] + 4}l8 -8`} strokeWidth="1.8" />)}
                <text x={m[0]} y={m[1] + 17} textAnchor="middle" fontSize="13" fontWeight="600" fill="var(--color-volt)" stroke="none">{text}</text></g>;
            })}
          </svg>
        )}
      </div>
      {controls && (
        <div className="mt-3 flex flex-wrap items-center gap-x-6 gap-y-2 text-[0.95rem]">
          <label className="flex min-h-11 items-center gap-3"><span className="text-ash">Girar</span><input type="range" min={-3.14} max={3.14} step={0.02} value={Math.atan2(Math.sin(turn), Math.cos(turn))} onChange={(e) => { touched.current = true; setTurn(+e.target.value); }} className="w-28" /></label>
          <label className="flex min-h-11 items-center gap-3"><span className="text-ash">Despiezar</span><input type="range" min={0} max={1.4} step={0.02} value={apart} onChange={(e) => { touched.current = true; setApart(+e.target.value); }} className="w-28" /></label>
          <fieldset className="flex flex-wrap gap-x-4"><legend className="sr-only">Capas</legend>{LAYERS.map(([key, name]) => (
            <label key={key} className="flex min-h-11 items-center gap-2"><input type="checkbox" className="size-4 accent-[#ff8a00]" checked={!off.includes(key)} onChange={() => setOff(off.includes(key) ? off.filter((x) => x !== key) : [...off, key])} />{name}</label>
          ))}</fieldset>
        </div>
      )}
    </div>
  );
}
