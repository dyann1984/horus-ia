/** Projects. They live in this browser (IndexedDB) and travel as a JSON file. With an account they are also kept there: see sync.ts. */
import { locale } from "@/i18n/core";
import { useSyncExternalStore } from "react";
import { ApiError, api, download, stream, type Doc, type Hit, type Seal, type Step } from "./api";
import { save } from "./format";
import type { Remote } from "./sync";

export type Origin = "texto" | "tuyo" | "supuesto" | "falta";
export type Spec = {
  name: string; place: string; start: string | null; area: number; levels: number; bedrooms: number; bathrooms: number; lot_width: number | null; lot_depth: number | null; height: number; soil_kpa: number;
  crews: number; budget: number | null; indirect_pct: number; profit_pct: number; wage_factor: number; wall: string; roof: string; finish: string; prices: Record<string, number>;
};
export type Room = { kind: string; name: string; x: number; y: number; w: number; d: number; level: number; net_w: number; net_d: number; area: number };
export type Wall = { id: string; level: number; x1: number; y1: number; x2: number; y2: number; bearing: boolean; exterior: boolean };
export type Opening = { kind: string; wall: string; room: string; level: number; at: number; w: number; h: number; sill: number };
export type Plan2 = { width: number; depth: number; front: number; levels: number; height: number; thickness: number; span: number; rooms: Room[]; walls: Wall[]; openings: Opening[] };
export type Task = { id: string; agent: string; title: string; after: string[]; tools: string[]; state: "running" | "done" | "warn" | "failed"; at: number; ms: number | null; result: string; calcs: number };
export type Handoff = { from: string; to: string; what: string };
export type Check = { state: "ok" | "aviso" | "falla"; title: string; detail: string; by: string };
export type Alert = { level: "alta" | "media" | "baja"; task: string; title: string; detail: string };
export type Item = { id: string; chapter: string; text: string; unit: string; quantity: number; price: number; amount: number; matrix: { name: string; unit: string; quantity: number; price: number; cost: number; group: string }[] };
export type Activity = { id: string; name: string; days: number; start: number; end: number; slack: number; critical: boolean; date_start?: string; date_end?: string; before: { id: string; lag: number }[]; parts: { item: string; share: number }[] };
export type Price = { name: string; unit: string; price: number; low: number | null; high: number | null; basis: string; source: string; url: string; date: string };
export type Calc = { id: number; task: string; calc: string; purpose: string; inputs: Record<string, unknown>; outputs: Record<string, unknown>; formula: string; references: string[]; gates: Record<string, string>; second_method: string[] };
export type Summary = { total: number; per_m2: number; days: number; weeks: number; area: number; levels: number; concrete_m3: number; steel_kg: number; wall_m2: number; U: number; span: number; footing: number; failed: number; warnings: number; passed: number; checks: number };
export type Result = {
  spec: Spec; requirements: { key: string; label: string; value: string | number | null; unit: string; origin: Origin }[]; plan: Plan2; summary: Summary; checks: Check[]; alerts: Alert[]; tasks: Task[]; handoffs: Handoff[]; calcs: Calc[];
  design: { slab: { span: number; thickness_cm: number; own_kpa: number; levels: Record<string, number | string | boolean>[] }; foundation: { width: number; thickness: number; depth: number; pressure_kpa: number; allowable_kpa: number; use: number; line_kn_m: number }; electric: Record<string, number>; water: Record<string, number>; envelope: { U: number }; quantities: Record<string, number> };
  schedule: { activities: Activity[]; days: number; weeks: number; months: number; week: number };
  budget: { items: Item[]; chapters: { name: string; amount: number; share: number }[]; total: number; per_m2: number };
  supplies: { key: string; name: string; unit: string; quantity: number; price: number; amount: number; basis: string; source: string; url: string; date: string }[];
  prices: Record<string, Price>; assumptions: string[]; disclaimer: string; ms: number; drawings: { plan: string; gantt: string; facades?: string; sections?: string; single_line?: string; cash?: string };
  /** V9. A result kept by V8 does not have them. */
  cashflow?: { weeks: { n: number; amount: number; cumulative: number; share: number }[]; total: number; peak: { n: number; amount: number }; half: number; note: string }; single_line?: { note: string }; elevations?: { note: string };
  takeoff?: { items: Measured[]; lines: number; note: string }; risk?: { items: Risk[]; reserve: number; reserve_share: number; chance: Record<string, number>; note: string };
};
/** A line of the take-off: place, element, pieces, length, width, height, factor and partial. */
export type Line = [string, string, number, number | null, number | null, number | null, number | null, number];
export type Measured = { id: string; chapter: string; text: string; unit: string; quantity: number; total: number; ok: boolean; rows: Line[] };
/** m2 and m3 as they are written on paper. */
export const unit = (u: string) => u.replace(/^m2/, "m²").replace(/^m3/, "m³");
export type Risk = { id: string; title: string; cause: string; chance: number; impact: number; score: number; level: "bajo" | "medio" | "alto" | "crítico"; cost: number | null; days: number | null; basis: string; measure: string; owner: string };
export type Version = { n: number; at: number; note: string; spec: Spec; origins: Record<string, Origin>; summary: Summary };
export type Delivered = { format: string; name: string; version: number; at: number; bytes: number; sha256: string; passed: number; of: number };
export type Proposal = {
  change: Record<string, string | number>; name: string; error: string | null; before: Outcome; after: Outcome | null; money?: number; days?: number; money_pct?: number; days_pct?: number;
  new_alerts: { level: "alta" | "media" | "baja"; title: string; detail: string }[]; solved: string[];
};
type Outcome = { total: number; days: number; passed: number; checks: number };
export type Said = { who: "user" | "amon"; text: string; lead?: string; at: number; version: number; mode?: "model" | "deterministic"; reason?: string | null; model?: string | null; error?: string; steps?: Step[]; reads?: { part: string; title: string; rows: [string, string][] }[]; proposals?: Proposal[]; sources?: Hit[]; taken?: number };
export type Project = {
  id: string; name: string; text: string; demo?: boolean; created: number; updated: number; spec: Spec; origins: Record<string, Origin>; version: number; versions: Version[]; result: Result | null; progress: Record<string, number>; files: Delivered[];
  /** What was said to AMON. It stays in this browser. */
  talk?: Said[];
  live?: { tasks: Task[]; handoffs: Handoff[] }; error?: string;
  /** The account: whose it is, the last revision seen, when it changed here without being saved there, and the other copy when two devices changed it. */
  owner?: string; rev?: number; dirty?: number; far?: boolean; clash?: Remote; cloud?: string;
};
type State = { projects: Project[]; loaded: boolean; problem: string; cloud: string }; // cloud: "" without account, "on", or what went wrong

let state: State = { projects: [], loaded: false, problem: "", cloud: "" };
const EMPTY = state, listeners = new Set<() => void>();
const set = (change: Partial<State>) => { state = { ...state, ...change }; listeners.forEach((f) => f()); };
export const useProjects = () => useSyncExternalStore((f) => { listeners.add(f); return () => { listeners.delete(f); }; }, () => state, () => EMPTY);
export const getProject = (id: string) => state.projects.find((p) => p.id === id);
export const listProjects = () => state.projects;
export const getDemo = () => state.projects.find((p) => p.demo);

function open(): Promise<IDBDatabase> {
  return new Promise((ok, bad) => {
    const r = indexedDB.open("horus-projects", 1);
    r.onupgradeneeded = () => r.result.createObjectStore("projects", { keyPath: "id" });
    r.onsuccess = () => ok(r.result);
    r.onerror = () => bad(r.error);
  });
}
async function store<T>(mode: IDBTransactionMode, work: (s: IDBObjectStore) => IDBRequest<T>): Promise<T> {
  const db = await open();
  try {
    return await new Promise<T>((ok, bad) => { const t = db.transaction("projects", mode), r = work(t.objectStore("projects")); t.oncomplete = () => ok(r.result); t.onerror = t.onabort = () => bad(t.error); });
  } finally { db.close(); }
}

let booting: Promise<void> | null = null;
export const bootProjects = () => (booting ??= (async () => {
  try { const all = await store<Project[]>("readonly", (s) => s.getAll()), have = new Set(state.projects.map((p) => p.id)); // a project started meanwhile stays
    set({ projects: [...state.projects, ...all.filter((p) => !have.has(p.id))].sort((a, b) => b.updated - a.updated), loaded: true }); }
  catch { set({ loaded: true, problem: "Este navegador no permite guardar proyectos. Descarga el archivo JSON antes de cerrar." }); }
})());

/** sync.ts listens here; without it the projects live only in this browser. */
export const hooks = { changed: (_id: string) => {}, owner: () => null as string | null, dropped: async (_p: Project) => {}, forget: async (id: string) => { const job = line.then(() => store("readwrite", (s) => s.delete(id))); line = job.catch(() => {}); await job; set({ projects: state.projects.filter((p) => p.id !== id) }); } };
export const kept = () => store<Project[]>("readonly", (s) => s.getAll()).catch(() => [] as Project[]);
export const show = (list: Project[]) => set({ projects: [...list].sort((a, b) => b.updated - a.updated) });
export const showCloud = (cloud: string) => set({ cloud });

/** One write after another: two quick changes can never land in the wrong order. */
let line: Promise<unknown> = Promise.resolve();
function write(p: Project): Promise<unknown> {
  const { live, ...rest } = p; void live;
  return (line = line.then(() => store("readwrite", (s) => s.put(rest))).then(() => state.problem && set({ problem: "" }), () => set({ problem: "No se pudo guardar el proyecto en este navegador. Descarga el archivo JSON." })));
}
function put(p: Project, keep = true) {
  set({ projects: [p, ...state.projects.filter((x) => x.id !== p.id)].sort((a, b) => b.updated - a.updated) });
  if (keep) void write(p);
}
export { put as putProject };
/** A change the person made: the account must hear of it. */
const edit = (id: string, c: Partial<Project>) => { const p = getProject(id); if (!p) return; put({ ...p, ...c, ...(p.owner && { dirty: Math.max(Date.now(), (p.dirty ?? 0) + 1) }) }); hooks.changed(id); };
export const change = (id: string, c: Partial<Project>, keep = true) => { const p = getProject(id); if (p) put({ ...p, ...c }, keep); };

export function createProject(spec: Spec, origins: Record<string, Origin>, text: string, demo = false): string {
  const id = crypto.randomUUID(), now = Date.now();
  put({ id, name: spec.name, text, demo, created: now, updated: now, spec, origins, version: 0, versions: [], result: null, progress: {}, files: [], ...(!demo && hooks.owner() && { owner: hooks.owner()! }) });
  return id;
}

/** What changed between two specifications, in words. */
export function difference(a: Spec, b: Spec, labels: Record<string, string>): string {
  const keys = (Object.keys(b) as (keyof Spec)[]).filter((k) => JSON.stringify(a[k]) !== JSON.stringify(b[k]));
  return keys.map((k) => (k === "prices" ? "Precios" : labels[k] ?? k)).join(", ");
}

/** Calculates on the server. The tasks arrive one by one and show while they run. */
async function calculate(id: string, spec: Spec, origins: Record<string, Origin>, version: number): Promise<Result | null> {
  const known = Object.fromEntries(Object.entries(origins).filter(([, v]) => v !== "falta"));
  let tasks: Task[] = [], handoffs: Handoff[] = [], result: Result | null = null, error = "";
  change(id, { live: { tasks, handoffs }, error: undefined }, false);
  try {
    for await (const { event, data } of stream("project/run", { spec, origins: known, version }, new AbortController().signal, 45_000)) {
      if (event === "task") { const t = data as unknown as Task; tasks = [...tasks.filter((x) => x.id !== t.id), t]; change(id, { live: { tasks, handoffs } }, false); }
      else if (event === "handoff") { handoffs = [...handoffs, data as unknown as Handoff]; change(id, { live: { tasks, handoffs } }, false); }
      else if (event === "final") result = data as unknown as Result;
      else if (event === "error") error = String(data.error);
    }
    if (!result && !error) error = "La conexión se cortó antes de terminar. Vuelve a calcular.";
  } catch (e) { error = e instanceof ApiError ? e.message : "No se pudo calcular el proyecto. Inténtalo de nuevo."; }
  if (!result) change(id, { live: undefined, error });
  return result;
}

/** Runs the project on the server and keeps the result as a new version. */
export async function runProject(id: string, next?: { spec: Spec; origins: Record<string, Origin>; note?: string }): Promise<boolean> {
  const p = getProject(id);
  if (!p || p.live) return false;
  if (!next && !p.result && p.versions.length) return recalculate(id);
  const spec = next?.spec ?? p.spec, origins = next?.origins ?? p.origins, version = Math.max(0, ...p.versions.map((v) => v.n)) + 1;
  const result = await calculate(id, spec, origins, version);
  if (!result) return false;
  const now = Date.now(), v: Version = { n: version, at: now, note: next?.note ?? (version === 1 ? "Primer cálculo" : "Nuevo cálculo"), spec: result.spec, origins, summary: result.summary };
  const acts = new Set(result.schedule.activities.map((a) => a.id)), now_ = getProject(id);
  if (!now_) return false; // deleted while it was calculated
  const made = (q: Project): Partial<Project> => ({ live: undefined, error: undefined, name: result.spec.name, spec: result.spec, origins, version, versions: [...q.versions, v].slice(-40), result, updated: now, progress: Object.fromEntries(Object.entries(q.progress).filter(([k]) => acts.has(k))) });
  await write({ ...now_, ...made(now_) }); // saved first and shown after: closing the page now loses nothing
  const last = getProject(id);
  if (!last) { await hooks.forget(id); return false; }
  edit(id, made(last));
  return true;
}

/** The figures of a project that came from the account without them. It is the same version: nothing new is written. */
export async function recalculate(id: string): Promise<boolean> {
  const p = getProject(id);
  if (!p || p.live) return false;
  const result = await calculate(id, p.spec, p.origins, p.version);
  if (result) change(id, { live: undefined, error: undefined, result });
  return !!result;
}

/** A request to AMON. It answers with proposals; none of them touches the project. */
export async function tell(id: string, text: string, docs: Doc[], halt: AbortSignal, step: (s: Step) => void): Promise<void> {
  const p = getProject(id);
  if (!p?.result) return;
  const past = (p.talk ?? []).filter((x) => x.text && !x.error).slice(-6).map((x) => ({ role: x.who === "user" ? "user" : "assistant", content: x.text.slice(0, 3000) }));
  const say = (x: Said) => change(id, { talk: [...(getProject(id)?.talk ?? []), x].slice(-40) });
  say({ who: "user", text, at: Date.now(), version: p.version });
  let got: Omit<Said, "who" | "at" | "version"> | null = null;
  try {
    for await (const { event, data } of stream("project/director", { spec: p.result.spec, messages: [...past, { role: "user", content: text }], documents: docs }, halt)) {
      if (event === "step") step(data as unknown as Step);
      else if (event === "final") got = data as unknown as Said;
      else if (event === "error") got = { text: "", error: String(data.error) };
    }
  } catch (e) { got = { text: "", error: halt.aborted ? "Detuviste esta respuesta." : (e as Error).message }; }
  say({ who: "amon", at: Date.now(), version: p.version, ...(got ?? { text: "", error: "La conexión se cortó antes de terminar. La respuesta está incompleta." }) });
}

/** The person accepts a proposal: only now there is a new version, and the engine calculates it again. */
export async function accept(id: string, at: number, c: Proposal): Promise<boolean> {
  const p = getProject(id);
  if (!p || p.live) return false;
  const origins = { ...p.origins, ...Object.fromEntries(Object.keys(c.change).map((k) => [k, "tuyo" as Origin])) };
  if (!(await runProject(id, { spec: { ...p.spec, ...c.change } as Spec, origins, note: `AMON: ${c.name}`.slice(0, 120) }))) return false;
  const now = getProject(id)!;
  change(id, { talk: now.talk?.map((x) => (x.at === at && x.who === "amon" ? { ...x, taken: now.version } : x)) });
  return true;
}

export const setProgress = (id: string, activity: string, pct: number) => { const p = getProject(id); if (p) edit(id, { progress: { ...p.progress, [activity]: Math.min(100, Math.max(0, Math.round(pct))) }, updated: Date.now() }); };
export async function dropProject(id: string) { const p = getProject(id); if (p) await hooks.dropped(p); await hooks.forget(id); }

/** Physical progress: each activity weighs what its work costs. */
export function advance(p: Project): { done: number; planned: number | null; earned: number; weights: Record<string, number> } {
  const r = p.result;
  if (!r) return { done: 0, planned: null, earned: 0, weights: {} };
  const cost = Object.fromEntries(r.budget.items.map((i) => [i.id, i.amount])), acts = r.schedule.activities;
  const w = Object.fromEntries(acts.map((a) => [a.id, a.parts.reduce((n, x) => n + x.share * (cost[x.item] ?? 0), 0)])), all = Object.values(w).reduce((a, b) => a + b, 0) || 1;
  const earned = acts.reduce((n, a) => n + w[a.id] * ((p.progress[a.id] ?? 0) / 100), 0);
  let planned: number | null = null;
  if (acts[0]?.date_start) {
    const today = new Date().toLocaleDateString("en-CA"), day = (s: string) => Date.parse(s) / 864e5;
    planned = acts.reduce((n, a) => { const from = day(a.date_start!), to = day(a.date_end!) + 1; return n + w[a.id] * Math.min(1, Math.max(0, (day(today) + 1 - from) / Math.max(1, to - from))); }, 0) / all;
  }
  return { done: earned / all, planned, earned, weights: Object.fromEntries(Object.entries(w).map(([k, v]) => [k, v / all])) };
}

export async function deliver(id: string, format: string, version: number): Promise<Seal | null> {
  const p = getProject(id)!, v = p.versions.find((x) => x.n === version) ?? { spec: p.spec, origins: p.origins, n: p.version };
  const known = Object.fromEntries(Object.entries(v.origins).filter(([, x]) => x !== "falta"));
  const { blob, seal, name } = await download("project/file", { spec: v.spec, origins: known, format, version: v.n, progress: p.progress });
  const file = name ?? `horus-proyecto-v${v.n}.${format}`;
  save(file, blob);
  if (seal) change(id, { files: [{ format, name: file, version: v.n, at: Date.now(), bytes: blob.size, sha256: seal.sha256, passed: seal.passed, of: seal.of }, ...getProject(id)!.files].slice(0, 60) });
  return seal;
}

/** A project from a JSON file written by HORUS. Only its specification is trusted: everything else is calculated again. */
export async function importProject(text: string): Promise<string> {
  let doc: { format?: string; spec?: Spec; origins?: Record<string, Origin>; progress?: Record<string, number> };
  try { doc = JSON.parse(text); } catch { throw new Error("El archivo no es un JSON válido."); }
  if (doc?.format !== "horus-project/1" || !doc.spec || typeof doc.spec !== "object") throw new Error("Ese archivo no es un proyecto de HORUS.");
  const id = createProject({ ...doc.spec, name: String(doc.spec.name ?? "Vivienda") }, doc.origins ?? {}, "Proyecto abierto desde un archivo");
  const progress = Object.fromEntries(Object.entries(doc.progress ?? {}).filter(([, v]) => typeof v === "number"));
  change(id, { progress });
  if (!(await runProject(id))) { const why = getProject(id)?.error; await dropProject(id); throw new Error(why || "No se pudo calcular el proyecto del archivo."); }
  return id;
}

export type Options = {
  fields: Record<string, { label: string; unit: string; default: number | null; min: number; max: number; question: string; whole: boolean }>;
  choices: Record<string, { label: string; options: Record<string, string>; default: string }>; prices: Record<string, Price>; formats: Record<string, string>; scenario_changes: string[];
  tasks: { id: string; agent: string; title: string; after: string[]; tools: string[] }[];
};
let options: Promise<Options> | null = null;
export const getOptions = () => (options ??= api<Options>("project/options").catch((e) => { options = null; throw e; }));

const pesos = new Intl.NumberFormat("es-MX", { style: "currency", currency: "MXN", maximumFractionDigits: 0 }), cents = new Intl.NumberFormat("es-MX", { style: "currency", currency: "MXN" });
export const mxn = (v: number, exact = false) => (exact ? cents : pesos).format(v);
export const qty = (v: number, places = 2) => new Intl.NumberFormat("es-MX", { maximumFractionDigits: places }).format(v);
export const day = (iso: string) => new Date(`${iso}T12:00:00`).toLocaleDateString(locale(), { day: "numeric", month: "short", year: "numeric" });
