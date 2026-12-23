import { locale, t } from "@/i18n/core";
import type { CalcResult, Gates, GateStatus, Quantity } from "./api";

export const isQuantity = (v: unknown): v is Quantity =>
  typeof v === "object" && v !== null && "value" in v && "unit" in v && typeof (v as Quantity).value === "number";

const noise = new Set(["kN", "kN*m", "N", "N*m"]);

/** Five significant figures. A force or moment below a millionth of its unit is numerical residue, shown as 0. */
export function num(v: number, unit = ""): string {
  if (!Number.isFinite(v)) return String(v);
  if (v === 0 || (noise.has(unit) && Math.abs(v) < 1e-6)) return "0";
  const a = Math.abs(v);
  if (a >= 1e7 || a < 1e-3) return v.toExponential(3).replace("e", " × 10^").replace("+", "");
  return new Intl.NumberFormat("es-MX", { maximumSignificantDigits: a >= 1e5 ? 8 : 5 }).format(v);
}

/** The cost tools answer with exact decimals as text. Two places are enough to read; the files keep them all. */
export const decimal = (v: string) => /^-?\d+\.\d+$/.test(v) ? new Intl.NumberFormat("es-MX", Math.abs(+v) >= 1 || +v === 0 ? { maximumFractionDigits: 2 } : { maximumSignificantDigits: 4 }).format(+v) : v;

export const unit = (u: string) =>
  u.replace(/\^(-?\d+)/g, (_, d: string) => [...d].map((c) => (c === "-" ? "⁻" : "⁰¹²³⁴⁵⁶⁷⁸⁹"[+c])).join(""))
    .replace(/\*/g, "·").replace("ohm", "Ω").replace("degC", "°C").replace("deg", "°");

export const quantity = (q: Quantity) => `${num(q.value, q.unit)}${q.unit && q.unit !== "1" ? ` ${unit(q.unit)}` : ""}`;

const WORDS: Record<string, string> = {
  L: "Longitud L", EI: "Rigidez EI", E: "Módulo E", A: "Área A", supports: "Apoyos", loads: "Cargas", type: "Tipo", x: "Posición x",
  y: "Posición y", w: "Carga w", w1: "Carga inicial w1", w2: "Carga final w2", a: "Desde", b: "Hasta", P: "Fuerza P", M: "Momento M",
  reactions: "Reacciones", force: "Fuerza", moment: "Momento", M_max: "Momento máximo", M_min: "Momento mínimo",
  x_M_max: "Posición del momento máximo", x_M_min: "Posición del momento mínimo", V_abs_max: "Cortante máximo",
  x_V_abs_max: "Posición del cortante máximo", elements: "Elementos de la malla", deflection_max: "Flecha máxima",
  x_deflection_max: "Posición de la flecha máxima", deflection_note: "Signo de la flecha", nodes: "Nudos", members: "Barras",
  member: "Barra", member_forces: "Fuerzas en barras", state: "Estado", max_displacement: "Desplazamiento máximo",
  classification: "Clasificación", length_unit: "Unidad de longitud", force_unit: "Unidad de fuerza", name: "Nombre",
  shape: "Forma", section: "Sección", materials: "Materiales", labor: "Mano de obra", equipment: "Equipo", description: "Descripción",
  quantity: "Cantidad", unit_price: "Precio unitario", rate: "Tarifa", rate_per: "Tarifa por", productivity: "Rendimiento", per: "Por",
  value: "Valor", source: "Fuente", initial: "Costo inicial", annual: "Costo anual", discount_pct: "Tasa de descuento (%)",
  years: "Años", year: "Año", cost: "Costo", replacements: "Reemplazos", alternatives: "Alternativas", layers: "Capas",
  thickness: "Espesor", factor_of_safety: "Factor de seguridad", phi: "Ángulo de fricción φ", c: "Cohesión c", gamma: "Peso específico γ",
  B: "Ancho B", Df: "Profundidad Df", waste_pct: "Desperdicio (%)", density: "Densidad", kind: "Tipo", length: "Longitud",
  width: "Ancho", height: "Alto", diameter: "Diámetro", count: "Cantidad", phase: "Fase", phases: "Fases", pf: "Factor de potencia",
  output_unit: "Unidad de obra", indirect_pct: "Indirectos (%)", profit_pct: "Utilidad (%)", system: "Sistema", V: "Tensión V",
  I: "Corriente I", resistors: "Resistencias", voltage_sources: "Fuentes de tensión", correction_factors: "Factores de corrección",
  limit_pct: "Límite (%)", mode: "Modo", forces: "Fuerzas", geometry: "Geometría", flow: "Flujo",
  present_value: "Valor presente", equivalent_annual_cost: "Costo anual equivalente", pv_initial: "Valor presente inicial",
  pv_annual: "Valor presente de los costos anuales", pv_replacements: "Valor presente de los reemplazos", pv_salvage: "Valor presente del rescate",
  S: "Potencia aparente S", Q: "Potencia reactiva Q", salvage: "Valor de rescate", escalation_pct: "Escalación (%)",
  direct: "Costo directo", indirect: "Indirectos", financing: "Financiamiento", profit: "Utilidad", unit_price_before_tax: "Precio unitario sin impuestos",
  by_category: "Por categoría", items: "Matriz de conceptos", minor_tools: "Herramienta menor", minor_tools_pct: "Herramienta menor (%)", financing_pct: "Financiamiento (%)",
  hours_per_day: "Horas por jornada", category: "Categoría", rounded: "Redondeado", unit: "Unidad",
  allowable_bearing: "Capacidad admisible", ultimate_bearing: "Capacidad última", settlement: "Asentamiento",
};

export const label = (key: string) => WORDS[key] ?? key.replaceAll("_", " ");

export const GATES: { key: string; name: string; text: string }[] = [
  { key: "GATE 1", name: "Evidencia", text: "Cada dato de entrada declara de dónde sale." },
  { key: "GATE 2", name: "Fórmulas y unidades", text: "Análisis dimensional, rangos y una segunda ruta de cálculo." },
  { key: "GATE 3", name: "Física", text: "Equilibrio, conservación y límites físicos." },
  { key: "GATE 4", name: "Normas", text: "Límites normativos, si los das con su fuente." },
  { key: "GATE 5", name: "Geometría", text: "Piezas, apoyos y cargas caben donde deben." },
  { key: "GATE 6", name: "Entregables", text: "Los archivos existen, se abren y no están vacíos." },
];

export const STATUS: Record<GateStatus, { text: string; mark: string }> = {
  PASS: { text: "Correcta", mark: "✓" }, FAIL: { text: "Falla", mark: "✕" },
  UNKNOWN: { text: "Sin dato", mark: "?" }, "NOT APPLICABLE": { text: "No aplica", mark: "–" },
};

export const gate = (gates: Gates, key: string) => Object.entries(gates).find(([k]) => k.startsWith(key))?.[1];

/** One honest sentence for the six gates. AEGIS says UNKNOWN overall when the data has no declared source. */
export function reading(gates: Gates): { tone: "ok" | "fail" | "open"; text: string } {
  const bad = GATES.filter((g) => gate(gates, g.key)?.status === "FAIL").map((g) => g.name.toLowerCase());
  if (bad.length) return { tone: "fail", text: `AEGIS rechaza este resultado: ${bad.join(", ")}. No lo uses.` };
  const open = GATES.filter((g) => (gate(gates, g.key)?.status ?? "UNKNOWN") === "UNKNOWN").map((g) => g.key);
  if (!open.length) return { tone: "ok", text: "Todas las puertas que aplican están correctas." };
  if (open.length === 1 && open[0] === "GATE 1")
    return { tone: "ok", text: "El cálculo está comprobado. Los datos no declaran su fuente: confirmar de dónde salen te toca a ti." };
  return { tone: "open", text: "El cálculo es consistente, pero faltan datos para cerrar todas las puertas." };
}

export function flatten(value: unknown, path = ""): [string, string, string][] {
  if (isQuantity(value)) return [[path, String(value.value), value.unit]];
  if (Array.isArray(value)) return value.flatMap((v, i) => flatten(v, `${path}[${i + 1}]`));
  if (typeof value === "object" && value !== null)
    return Object.entries(value).flatMap(([k, v]) => flatten(v, path ? `${path}.${k}` : k));
  return [[path, String(value), ""]];
}

/** Text a spreadsheet would run as a formula gets a leading apostrophe. Numbers, negative ones included, stay as they are. */
const cell = (s: string) => {
  const safe = /^[=+\-@\t\r]/.test(s) && !Number.isFinite(Number(s)) ? `'${s}` : s;
  return /[",\n]/.test(safe) ? `"${safe.replaceAll('"', '""')}"` : safe;
};

export function csv(r: CalcResult): string {
  const rows: string[][] = [["grupo", "campo", "valor", "unidad"].map(t)];
  for (const [k, v] of Object.entries(r.result.inputs)) for (const f of flatten(v.value, k)) rows.push([t("entrada"), ...f]);
  for (const f of flatten(r.result.outputs)) rows.push([t("resultado"), ...f]);
  for (const [k, v] of Object.entries(r.aegis.gates)) rows.push(["AEGIS", k, v.status, ""]);
  return "\ufeff" + rows.map((row) => row.map(cell).join(",")).join("\r\n") + "\r\n";
}

export function save(name: string, data: Blob | string, type = "application/json") {
  const url = URL.createObjectURL(typeof data === "string" ? new Blob([data], { type }) : data);
  const a = Object.assign(document.createElement("a"), { href: url, download: name });
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

/** Titles of a conversation: its first words, cut at a word. */
export function titleOf(text: string): string {
  const s = text.replace(/\s+/g, " ").trim();
  return s.length <= 60 ? s || "Conversación" : `${s.slice(0, 60).replace(/\s\S*$/, "")}…`;
}
export const when = (seconds: number) =>
  new Date(seconds * 1000).toLocaleString(locale(), { dateStyle: "medium", timeStyle: "short" });
export const duration = (ms: number | null | undefined) =>
  ms == null ? "—" : ms < 1000 ? `${Math.round(ms)} ms` : `${(ms / 1000).toFixed(1)} s`;
