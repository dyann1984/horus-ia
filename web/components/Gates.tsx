import type { Gates, GateStatus } from "@/lib/api";
import { GATES, gate, STATUS } from "@/lib/format";

const TONE: Record<GateStatus, string> = {
  PASS: "border-gold bg-gold/15 text-gold", FAIL: "border-fail bg-fail/15 text-fail",
  UNKNOWN: "border-dashed border-edge text-ash", "NOT APPLICABLE": "border-seam text-[var(--color-edge)]",
};
const statusOf = (gates: Gates, key: string) => gate(gates, key)?.status ?? "UNKNOWN"; // a gate that did not arrive is not assumed to pass

/** The six checks of AEGIS at a glance: a mark and a word for each, never colour alone. */
export function GateBar({ gates }: { gates: Gates }) {
  return (
    <ul className="grid grid-cols-3 gap-1.5 sm:grid-cols-6" aria-label="Las seis comprobaciones de AEGIS">
      {GATES.map((g) => {
        const s = statusOf(gates, g.key);
        return (
          <li key={g.key} className={`cut flex min-w-0 flex-col border px-2 py-1.5 ${TONE[s]}`}>
            <span className="text-sm font-semibold leading-tight"><span aria-hidden>{STATUS[s].mark}</span> {STATUS[s].text}</span>
            <span className="mt-0.5 text-[0.8rem] leading-tight text-platinum">{g.name}</span>
          </li>
        );
      })}
    </ul>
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
