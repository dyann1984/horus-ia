import type { Gates } from "@/lib/api";
import { GATES, gate, STATUS } from "@/lib/format";

/** The six parts of the wedjat eye, one per AEGIS gate, in gate order. */
const PARTS = [
  "M18 54 C66 14 158 8 224 40 L220 53 C158 28 74 32 26 66 Z",
  "M116 64 a28 28 0 1 0 0.01 0 Z",
  "M20 95 C46 74 68 66 90 63 C80 73 77 83 77 93 C77 104 81 114 90 123 C64 119 42 111 20 95 Z",
  "M142 63 C174 66 200 78 226 90 C198 108 172 119 142 123 C151 114 155 104 155 93 C155 83 152 73 142 63 Z",
  "M126 133 C138 164 172 186 200 172 C222 160 214 133 194 137 C180 140 182 158 195 157",
  "M92 131 L112 134 C113 154 108 172 98 188 C93 170 91 150 92 131 Z",
];
const COLOR: Record<string, string> = { PASS: "var(--color-gold)", FAIL: "var(--color-fail)" };

export function Eye({ gates, className = "", active, title }: { gates?: Gates; className?: string; active?: number | null; title?: string }) {
  const states = GATES.map((g) => (gates ? gate(gates, g.key)?.status ?? "UNKNOWN" : "PASS"));
  const name = title ?? `Ojo de Horus: ${GATES.map((g, i) => `${g.name}, ${STATUS[states[i]].text}`).join("; ")}`;
  return (
    <svg viewBox="8 6 226 188" className={className} role="img" aria-label={name}>
      {PARTS.map((d, i) => {
        const color = COLOR[states[i]], tail = i === 4, off = active != null && active !== i;
        return (
          <path key={d} d={d} className="eye-part" opacity={off ? 0.3 : 1} strokeLinecap="round" strokeLinejoin="round"
            fill={tail ? "none" : color ?? "var(--color-obsidian)"} stroke={color ?? "#767c87"}
            strokeWidth={tail ? (color ? 11 : 3) : 2} strokeDasharray={!color && states[i] === "UNKNOWN" ? "5 5" : undefined} />
        );
      })}
    </svg>
  );
}

export function GateList({ gates, detail = false }: { gates: Gates; detail?: boolean }) {
  return (
    <ul className="divide-y divide-seam">
      {GATES.map((g) => {
        const v = gate(gates, g.key), s = STATUS[v?.status ?? "UNKNOWN"];
        const tone = v?.status === "PASS" ? "text-gold" : v?.status === "FAIL" ? "text-fail" : "text-ash";
        const row = (
          <span className="flex items-baseline justify-between gap-4 py-2">
            <span>{g.name}</span>
            <span className={`shrink-0 ${tone}`}><span aria-hidden>{s.mark}</span> {s.text}</span>
          </span>
        );
        return (
          <li key={g.key}>
            {detail && v?.findings.length ? (
              <details>
                <summary className="list-none">{row}</summary>
                <ul lang="en" className="space-y-1 pb-3 text-[0.9rem] text-ash [overflow-wrap:anywhere]">
                  {v.findings.map((f) => <li key={f}>{f}</li>)}
                </ul>
              </details>
            ) : row}
          </li>
        );
      })}
    </ul>
  );
}
