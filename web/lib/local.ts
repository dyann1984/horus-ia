/** The visitor's own copy of recent calculations. The free server can restart and lose its history; this stays. */
import type { CalcResult } from "./api";

export type Saved = { at: number; calc: string; title: string; request: unknown; result: CalcResult };
const KEY = "horus-calcs", KEEP = 20;

export function saved(): Saved[] {
  try { return JSON.parse(localStorage.getItem(KEY) ?? "[]"); } catch { return []; }
}

export function keep(entry: Saved): Saved[] {
  const list = [entry, ...saved()].slice(0, KEEP);
  try { localStorage.setItem(KEY, JSON.stringify(list)); } catch { /* storage full or blocked: the result is still on screen */ }
  return list;
}

export const forget = () => localStorage.removeItem(KEY);

export const readBase64 = (file: File): Promise<string> =>
  new Promise((ok, bad) => {
    const r = new FileReader();
    r.onload = () => ok(String(r.result).split(",")[1] ?? "");
    r.onerror = () => bad(new Error(`No se pudo leer ${file.name}.`));
    r.readAsDataURL(file);
  });
