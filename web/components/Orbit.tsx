"use client";

import type { Agent, Step } from "@/lib/api";
import { useWidth } from "./Diagram";

/** The order follows the work: choose, gather evidence, solve, check, deliver. HORUS CORE is the centre. */
export const RING = ["ORACLE", "THEMIS", "THOTH", "ANUBIS", "IMHOTEP", "ATLAS", "TESLA", "VULCAN", "DAEDALUS", "MIDAS", "PTAH", "AEGIS", "AMUN", "OSIRIS"];
const RANK = { running: 3, failed: 2, warn: 1, done: 0 };

/** Which modules took part, from the events of the run and nothing else. A step with a calculator also involved PTAH. */
export function involved(steps: Step[]): Record<string, Step["state"]> {
  const out: Record<string, Step["state"]> = {};
  for (const s of steps) {
    const mark = (m: string) => { if (!(m in out) || s.state === "running" || RANK[s.state] > RANK[out[m]]) out[m] = s.state; };
    mark(s.module);
    if (s.data?.calc && s.state === "done") mark("PTAH");
  }
  return out;
}

const COLOR = { running: "var(--color-volt)", done: "var(--color-gold)", warn: "var(--color-platinum)", failed: "var(--color-fail)" };
const WORD = { running: "trabajando", done: "terminó", warn: "terminó con avisos", failed: "falló" };

/** The survey circle of the logo as a map of the modules. Lines appear when an event names a module. */
export function Orbit({ steps, agents, chosen, choose, compact = false }: { steps: Step[]; agents?: Agent[]; chosen?: string | null; choose?: (id: string) => void; compact?: boolean }) {
  const [ref, w] = useWidth();
  const on = involved(steps), busy = steps.some((s) => s.state === "running"), last = steps.at(-1)?.module;
  const side = compact ? 82 : 100, rx = Math.min(w / 2 - side, compact ? 110 : 270), ry = compact ? 138 : Math.min(255, Math.max(185, rx)), h = 2 * ry + 56, cx = w / 2, cy = h / 2, font = compact ? 12.5 : 14;
  const place = (i: number) => { const t = ((i + 0.5) / RING.length) * 2 * Math.PI; return [cx + rx * Math.sin(t), cy - ry * Math.cos(t)]; };
  const face = Math.min(rx * 0.95, compact ? 74 : 170);
  return (
    <div ref={ref} className="w-full">
      {w > 0 && (
        <svg width={w} height={h} className="block" role="group" aria-label="Mapa de módulos">
          <defs><radialGradient id="halo"><stop offset="0" stopColor="var(--color-volt-mark)" stopOpacity={busy ? 0.55 : 0.28} /><stop offset="1" stopColor="var(--color-volt-mark)" stopOpacity="0" /></radialGradient></defs>
          <ellipse cx={cx} cy={cy} rx={rx * 0.95} ry={ry * 0.8} fill="url(#halo)" />
          <g fill="none" stroke="var(--color-gold-mark)" opacity="0.65">
            <ellipse cx={cx} cy={cy} rx={rx} ry={ry} />
            <path d={`M${cx} ${cy - ry - 14}v${14 + ry * 0.24} M${cx} ${cy + ry + 14}v${-14 - ry * 0.16}`} />
            <ellipse cx={cx} cy={cy} rx={rx * 0.68} ry={ry * 0.68} strokeDasharray="3 9" className="turn" />
          </g>
          {RING.map((m, i) => {
            const [x, y] = place(i), s = on[m];
            if (!s) return null;
            const from = [cx + (x - cx) * 0.36, cy + (y - cy) * 0.36];
            return <path key={m} d={`M${from[0]} ${from[1]}L${x} ${y}`} stroke={COLOR[s]} strokeWidth={s === "running" || m === last ? 2.5 : 1.5} className={s === "running" ? "signal" : undefined} opacity={s === "running" || m === last ? 1 : 0.6} />;
          })}
          <image href="/brand/emblem.webp" x={cx - face / 2} y={cy - face / 2 - 6} width={face} height={face * 1.05} className={on["HORUS CORE"] === "running" ? "node-run" : undefined} />
          <text x={cx} y={cy + face / 2 + 18} textAnchor="middle" fontSize={font} fontWeight="600" fill={on["HORUS CORE"] ? COLOR[on["HORUS CORE"]] : "var(--color-platinum)"} style={{ fontFamily: "var(--font-display)" }}>HORUS CORE</text>
          {RING.map((m, i) => {
            const [x, y] = place(i), a = agents?.find((q) => q.id === m), s = on[m], right = x > cx, model = a?.kind === "model";
            const color = s ? COLOR[s] : a?.state === "degraded" ? "var(--color-fail)" : "var(--color-edge)", text = right ? x + 14 : x - 14;
            const said = `${m}${s ? `, ${WORD[s]}` : a?.state === "needs_model" ? ", necesita un modelo" : ""}`;
            const click = choose && { role: "button", tabIndex: 0, "aria-pressed": chosen === m, "aria-label": said, onClick: () => choose(m), style: { cursor: "pointer" },
              onKeyDown: (e: React.KeyboardEvent) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); choose(m); } } };
            return (
              <g key={m} className="node" {...click}>
                {choose && <rect x={right ? x - 12 : x - side + 4} y={y - 17} width={side + 8} height={34} fill="transparent" />}
                {chosen === m && <circle cx={x} cy={y} r="13" fill="none" stroke="var(--color-platinum)" strokeWidth="1.5" />}
                {s && <circle cx={x} cy={y} r="17" fill={color} opacity="0.22" className={s === "running" ? "halo-run" : undefined} />}
                {model ? <circle cx={x} cy={y} r="6.5" fill={s ? color : "var(--color-obsidian)"} stroke={color} strokeWidth="2" />
                  : <path d={`M${x} ${y - 8}l8 8l-8 8l-8-8z`} fill={s ? color : "var(--color-obsidian)"} stroke={color} strokeWidth="2" />}
                <text x={text} y={y + 4.5} textAnchor={right ? "start" : "end"} fontSize={font} fontWeight={s ? 600 : 500} fill={s ? "var(--color-platinum)" : "var(--color-ash)"} style={{ fontFamily: "var(--font-display)" }}>{m}</text>
              </g>
            );
          })}
        </svg>
      )}
    </div>
  );
}
