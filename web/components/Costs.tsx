import type { Job, PriceStudy } from "@/lib/api";
import { Facts } from "./Bits";

const money = (v: number) => v.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const cents = (v: number) => Math.round(Number((v * 100).toFixed(6))) / 100;
const pct = (v: number) => `${v > 0 ? "+" : "−"}${Math.abs(v * 100)} %`;

/** The budget of the job, where the money goes and how the price moves. Every figure was calculated by PTAH. */
export function Costs({ s, job, unit }: { s: PriceStudy; job: Job; unit: string }) {
  const q = job.quantity ?? 0, code = job.currency ? ` ${job.currency}` : "";
  const net = cents(s.price * q), tax = cents((net * (job.vat_pct ?? 0)) / 100);
  const lo = s.steps.indexOf(-0.1), hi = s.steps.indexOf(0.1);
  const reach = Math.max(1e-9, ...s.sensitivity.flatMap((r) => [Math.abs(r.prices[lo] - s.price), Math.abs(r.prices[hi] - s.price)]));
  const top = Math.max(1e-9, ...s.distribution.map((d) => d.cost));
  const bar = (v: number, color: string) => <span className="absolute inset-y-0" style={{ background: color, width: `${(50 * Math.abs(v)) / reach}%`, ...(v < 0 ? { right: "50%" } : { left: "50%" }) }} />;
  return (
    <div className="mt-6 space-y-7">
      {q > 0 && (
        <section aria-label="Presupuesto">
          <h3 className="mb-1">Presupuesto de {q.toLocaleString("en-US")} {unit}</h3>
          <Facts rows={[["Subtotal sin IVA", `${money(net)}${code}`], ...(job.vat_pct !== undefined
            ? [[`IVA (${job.vat_pct} %)`, `${money(tax)}${code}`], ["Total con IVA", <b key="t" className="text-lg text-gold">{money(cents(net + tax))}{code}</b>]] as [string, React.ReactNode][]
            : [["IVA", "No indicaste la tasa"]] as [string, React.ReactNode][])]} />
          {job.wage_factor && <p className="mt-2 text-[0.95rem] text-ash">Los salarios llevan el factor de salario real que diste: {job.wage_factor}.</p>}
        </section>
      )}
      <section aria-label="Distribución de costos">
        <h3 className="mb-3">Distribución de costos por {unit}</h3>
        <ul className="space-y-2">
          {s.distribution.map((d) => (
            <li key={d.name} className="grid grid-cols-[1fr_auto] gap-x-4 sm:grid-cols-[11rem_1fr_9.5rem] sm:items-center" title={`${d.name}: ${money(d.cost)}${code}`}>
              <span>{d.name}</span>
              <span className="order-3 col-span-2 h-3 sm:order-none sm:col-span-1" aria-hidden><span className="block h-full rounded-r-[4px] bg-gold-mark" style={{ width: `${(100 * d.cost) / top}%` }} /></span>
              <span className="text-right tabular-nums text-ash">{money(d.cost)} · {(d.share * 100).toFixed(1)} %</span>
            </li>
          ))}
        </ul>
      </section>
      <section aria-label="Sensibilidad de precios">
        <h3>Sensibilidad del precio</h3>
        <p className="mb-2 mt-1 text-[0.95rem] text-ash">Precio por {unit} si cambia un solo dato. Las barras comparan el efecto de moverlo 10 %.</p>
        <p className="mb-2 flex gap-5 text-[0.95rem]"><span><i aria-hidden className="mr-2 inline-block size-3 bg-[var(--color-edge)]" />Baja 10 %</span><span><i aria-hidden className="mr-2 inline-block size-3 bg-gold-mark" />Sube 10 %</span></p>
        <div className="overflow-x-auto" tabIndex={0} role="group" aria-label="Tabla de sensibilidad">
          <table className="data min-w-[29rem] text-[0.95rem] [&_td]:!pr-2.5 [&_th]:!pr-2.5">
            <thead><tr><th scope="col">Dato</th><th scope="col"><span className="sr-only">Efecto</span></th>{s.steps.map((x) => <th key={x} scope="col" className="num">{pct(x)}</th>)}</tr></thead>
            <tbody>{s.sensitivity.map((r, i) => (
              <tr key={i}><th scope="row" className="!font-normal !text-platinum">{r.name}</th>
                <td className="w-24" aria-hidden><span className="relative mt-1.5 block h-3 w-20"><span className="absolute inset-y-[-4px] left-1/2 w-px bg-ash/50" />{bar(r.prices[lo] - s.price, "var(--color-edge)")}{bar(r.prices[hi] - s.price, "var(--color-gold-mark)")}</span></td>
                {r.prices.map((p, k) => <td key={k} className="num">{money(p)}</td>)}</tr>
            ))}</tbody>
          </table>
        </div>
      </section>
    </div>
  );
}