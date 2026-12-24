import { language } from "@/i18n/core";
import { SseParser } from "./sse";

export type Quantity = { value: number; unit: string; si: number; si_unit: string };
export type GateStatus = "PASS" | "FAIL" | "UNKNOWN" | "NOT APPLICABLE";
export type Gates = Record<string, { status: GateStatus; findings: string[] }>;
export type BeamDrawing = {
  kind: "beam"; L: number; x: number[]; V: number[]; M: number[]; D?: number[];
  supports: { x: number; type: string }[];
  loads: { type: string; x?: number; value?: number; a?: number; b?: number; w1?: number; w2?: number }[];
};
/** A cross section to scale and its stresses over the depth, in m and MPa. */
export type SectionDrawing = { kind: "section"; depth: number; axis: number; rects: [number, number, number][]; circle: [number, number] | null; y: number[]; sigma: number[]; tau: number[] };
export type TrussDrawing = {
  kind: "truss"; nodes: Record<string, [number, number]>;
  members: { name: string; i: string; j: string; force: number }[];
  supports: Record<string, string>; units: { force: string; length: string };
};
export type CalcRequest = { calc: string; inputs: unknown; claims?: unknown; limits?: unknown; rules?: unknown };
/** What the consultation says of the job besides the price. Absent terms were not given. */
export type Job = { quantity?: number; currency?: string; wage_factor?: number; vat_pct?: number };
export type PriceStudy = {
  steps: number[]; price: number; distribution: { name: string; cost: number; share: number }[];
  sensitivity: { kind: string; name: string; prices: number[] }[];
};
/** What OSIRIS and AEGIS checked on the bytes of a report, and whether this browser received exactly those bytes. */
export type Seal = { sha256: string; bytes: number; passed: number; of: number; checks: { check: string; by: string; status: string }[]; same: boolean };
export type CalcResult = {
  assumed?: string[]; job?: Job; study?: PriceStudy; scope?: string; read_as?: string;
  calc: string; title: string; agent: string; run_id?: string; request?: CalcRequest;
  result: {
    outputs: Record<string, unknown>; formula: string; references: string[];
    inputs: Record<string, { value: unknown; source: string }>;
    assumptions: string[]; validity: string[]; warnings: string[]; uncertainty: string; disclaimer: string;
    cross_checks: { quantity: string; method: string; rel_diff: number; status: string }[];
  };
  aegis: { overall: string; gates: Gates };
  oracle: { engine_ms: number; cache_hit: boolean };
  diagram: BeamDrawing | SectionDrawing | TrussDrawing | null;
};
export type Calculator = {
  id: string; title: string; agent: string; discipline: string; summary: string; inputs: string; example: Record<string, unknown>;
};
export type Agent = {
  id: string; area: string; kind: "model" | "deterministic"; summary: string; brief: string;
  state: "ready" | "needs_model" | "degraded"; tools: string[]; checks_passed: number; failures: string[];
};
export type StepState = "running" | "done" | "warn" | "failed";
export type Step = {
  id: number; module: string; phase: string; title: string; state: StepState; detail: string; at: number; ms: number | null;
  data: Record<string, unknown> | null;
};
export type Sheet = {
  values: { name: string; value: string; given?: boolean; earlier?: boolean }[]; steps: { name: string; expr: string; value: number; unit: string }[];
};
export type CurveStudy = {
  kind: "curve"; expression: string; a: number; b: number; x: number[]; y: (number | null)[]; roots: number[]; more_roots: boolean;
  extrema?: { kind: "min" | "max"; x: number; y: number }[];
  min: { x: number; y: number }; max: { x: number; y: number }; integral: number | null; notes: string[];
};
export type Capability = { name: string; by: string; state: "ready" | "model" | "pending"; available: boolean };
export type Space = { id: string; name: string; summary: string; specialists: string[]; capabilities: Capability[] };
export type Me = { role: string; name: string; can_chat: boolean; reason: string | null };
export type Status = {
  release: string; version: string; commit: string; uptime_s: number; mode: "model" | "deterministic";
  engine: { state: string; calculators: number; checks_passed: number; check_ms: number; checked_at: number };
  model: { configured: boolean; usable: boolean; public: boolean; model: string | null };
  history: { durable: boolean; note: string };
  budget: { max_usd: number; spent_usd: number; tokens: number; tokens_per_day: number };
  access: { operator_configured: boolean; public_chat: boolean }; accounts: boolean; member_chat_per_day: number;
  runs: { total: number; active: number };
};
export type Provider = {
  name: string; model: string; free: boolean; configured: boolean; usable: boolean; requests_today: number;
  tokens_today: number; tpd: number | null; quota_exhausted: boolean;
};
export type Metrics = {
  since: number; runs: number; active: number; by_kind: Record<string, Record<string, unknown>>;
  model_calls: { total: number; ok: number; median_ms: number | null; tokens_in: number; tokens_out: number };
  providers: Provider[];
  traffic: { route: string; requests: number; errors: number; median_ms: number; p95_ms: number }[];
  process: { cpu_s: number; peak_memory_mb: number | null; threads: number };
};
export type Run = {
  id: string; kind: string; title: string; state: string; created: number; finished: number | null; ms: number | null;
  verdict: string | null; tokens: number; tools: string[];
};
export type Plan = { tier: string; manual?: boolean; agents: string[]; calculators: { id: string; title: string; agent: string }[] };
export type Hit = { path: string; lines: string; sha256_12: string; score: number; text: string };
export type Answer = {
  text: string; mode: "model" | "deterministic"; model?: string; verdict: string; reason?: string; plan: Plan; tokens: number;
  assumed?: string[]; tools: string[]; note?: string; grounding?: { quantities: number; traced: number; untraced: string[] } | null; run_id?: string;
  withheld?: { kind: "norm" | "method" | "strength"; text: string; value?: string }[];
  steps: Step[]; cards: CalcResult[]; curves: CurveStudy[]; sheets?: Sheet[]; sources: Hit[];
};
export type Doc = { name: string; data: string };
export type BenchRow = { id: string; discipline: string; calc: string; ok: boolean; fault_detected: boolean; ms: number };
export type BenchResult = {
  set: string; seconds: number; date: string; problems: number; families: number; exact: number; faults_detected: number;
  false_alarms: number; engine_ms_median: number; rows: BenchRow[];
};
export type Evidence = {
  engine: { set: string; version: string; commit: string; problems: number; exact: number; faults_detected: number; false_alarms: number; ms_median: number }[];
  live_campaign: { version: string; problems: number; passed: number; of: number; tokens: number; not_run: string[]; model: string; common: { problems: number; passed: number } }[];
  osiris: { version: string; problems: number; passed: number; of: number; common: number; tokens: number; model_calls: number; seconds_median: number }[];
  ple_pilots: { version: string; date: string; score: number; seconds: number; tokens_in: number; tokens_out: number }[];
  missing: string[]; sources: { file: string; sha256: string }[];
};

export class ApiError extends Error {
  constructor(message: string, public status: number) { super(message); }
}

const TOKEN = "horus-token", SESSION = "horus-session";

export const getToken = () => (typeof window === "undefined" ? "" : sessionStorage.getItem(TOKEN) ?? "");
export const setToken = (t: string) => (t ? sessionStorage.setItem(TOKEN, t) : sessionStorage.removeItem(TOKEN));

/** A random id kept in this browser: the server shows a run only to the session that made it. */
export function sessionId(): string {
  let id = localStorage.getItem(SESSION);
  if (!id) localStorage.setItem(SESSION, (id = crypto.randomUUID()));
  return id;
}

async function call(path: string, body?: unknown, signal?: AbortSignal, method = body === undefined ? "GET" : "POST"): Promise<Response> {
  const headers: Record<string, string> = { "X-Horus-Session": sessionId(), "X-Horus-Lang": language() };
  if (getToken()) headers.Authorization = `Bearer ${getToken()}`;
  if (body !== undefined) headers["Content-Type"] = "application/json";
  let res: Response;
  try {
    res = await fetch(`/api/${path}`, { method, headers, signal,
      body: body === undefined ? undefined : JSON.stringify(body) });
  } catch (e) {
    if (signal?.aborted) throw e;
    throw new ApiError("No hay conexión con el motor. Comprueba tu red e inténtalo de nuevo.", 0);
  }
  if (!res.ok) {
    const doc = await res.json().catch(() => null);
    throw new ApiError(doc?.error ?? `El motor no responde ahora (error ${res.status}). Inténtalo de nuevo en un momento.`, res.status);
  }
  return res;
}

export const api = async <T,>(path: string, body?: unknown, signal?: AbortSignal, method?: string): Promise<T> =>
  (await call(path, body, signal, method)).json() as Promise<T>;

export async function download(path: string, body: unknown): Promise<{ blob: Blob; seal: Seal | null; name: string | null }> {
  const res = await call(path, body), said = res.headers.get("X-Horus-Integrity"), blob = await res.blob();
  const name = /filename="([^"]+)"/.exec(res.headers.get("Content-Disposition") ?? "")?.[1] ?? null;
  if (!said) return { blob, seal: null, name };
  const seal = JSON.parse(said) as Seal, hash = new Uint8Array(await crypto.subtle.digest("SHA-256", await blob.arrayBuffer()));
  seal.same = Array.from(hash, (b) => b.toString(16).padStart(2, "0")).join("") === seal.sha256;
  if (!seal.same) throw new ApiError("El archivo llegó distinto del que se verificó. Descárgalo otra vez.", 0);
  return { blob, seal, name };
}

export type ChatEvent = { event: string; data: Record<string, unknown> };

/** The server speaks at least every 10 s. After `idle` ms of silence the connection is dead: say so instead of waiting for ever. */
export async function* stream(path: string, body: unknown, signal: AbortSignal, idle = 120_000): AsyncGenerator<ChatEvent> {
  const halt = new AbortController(), quit = () => halt.abort();
  let silent = false, timer: ReturnType<typeof setTimeout> | undefined;
  const wait = () => { clearTimeout(timer); timer = setTimeout(() => { silent = true; quit(); }, idle); };
  if (signal.aborted) quit();
  signal.addEventListener("abort", quit);
  try {
    wait();
    const res = await call(path, body, halt.signal);
    const reader = res.body!.pipeThrough(new TextDecoderStream()).getReader();
    const parser = new SseParser();
    for (;;) {
      const { done, value } = await reader.read();
      if (done) return;
      wait();
      for (const e of parser.push(value)) yield e;
    }
  } catch (e) {
    if (silent) throw new ApiError("El motor dejó de responder. Inténtalo de nuevo.", 0);
    throw e;
  } finally {
    clearTimeout(timer);
    signal.removeEventListener("abort", quit);
  }
}
