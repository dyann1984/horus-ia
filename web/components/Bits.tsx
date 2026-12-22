import type { ReactNode } from "react";

export function Problem({ children, retry }: { children: ReactNode; retry?: () => void }) {
  return (
    <div role="alert" className="flex flex-wrap items-center gap-x-4 gap-y-2 border border-fail/60 px-4 py-3 [overflow-wrap:anywhere]">
      <p className="min-w-0 flex-1"><span aria-hidden className="mr-2 text-fail">✕</span>{children}</p>
      {retry && <button className="btn btn-small" onClick={retry}>Reintentar</button>}
    </div>
  );
}

export const Waiting = ({ children = "Consultando el motor…" }: { children?: ReactNode }) => (
  <p role="status" className="py-6 text-ash">{children}</p>
);

/** Rows of "name: value", for facts that are not a table. */
export function Facts({ rows }: { rows: [string, ReactNode][] }) {
  return (
    <dl className="divide-y divide-seam">
      {rows.map(([k, v]) => (
        <div key={k} className="flex flex-wrap justify-between gap-x-6 py-2.5">
          <dt className="text-ash">{k}</dt>
          <dd className="tabular-nums [overflow-wrap:anywhere]">{v}</dd>
        </div>
      ))}
    </dl>
  );
}

export function Share({ value, of }: { value: number; of: number }) {
  return (
    <span className="mt-1.5 block h-1.5 w-full max-w-40 bg-ledge" aria-hidden>
      <span className="block h-full rounded-r-[3px] bg-gold-mark" style={{ width: `${(100 * value) / Math.max(1, of)}%` }} />
    </span>
  );
}
