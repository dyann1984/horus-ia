// One catalogue, applied where a text is drawn. The interface is written in Spanish; `en` turns it into English and `es` turns
// into Spanish what the engine writes in English. The same rules live in amonra/i18n.py; both files come from amonra/locale.
import es from "./es.json";

export type Lang = "es" | "en";
type Dict = Record<string, string>;
type Pattern = { re: RegExp; to: string; weak: boolean };
type Book = { exact: Map<string, string>; patterns: Pattern[]; seen: Map<string, string> };

const KEY = "horus-lang", HOLE = /\{(\d+)\}/g;
const esc = (s: string) => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");

export function book(dict: Dict): Book {
  const exact = new Map<string, string>(), found: (Pattern & { size: number })[] = [];
  for (const [from, to] of Object.entries(dict)) {
    if (!/\{\d+\}/.test(from)) { exact.set(from, to); continue; }
    const words = from.replace(HOLE, "");
    found.push({ re: new RegExp(`^${from.split(/\{\d+\}/).map(esc).join("([\\s\\S]*?)")}$`), to, size: words.length, weak: Math.max(0, ...(words.match(/\p{L}+/gu) ?? []).map((w) => w.length)) < 4 });
  }
  return { exact, patterns: found.sort((a, b) => b.size - a.size), seen: new Map() };
}

const swap = (s: string) => (s[0] === s[0].toUpperCase() ? s[0].toLowerCase() : s[0].toUpperCase()) + s.slice(1);
const UNIT = "(?:kN|N|mm|cm|km|m|kPa|MPa|GPa|Pa|kWh|kW|MW|W|kVA|VA|kvar|var|kV|V|A|kJ|J|kg|g|t|s|h|K|L|l|Hz|MXN|USD|EUR|rad)";
const FIGURE = new RegExp(`^[^\\p{L}\\p{N}]*\\d[\\d.,]*\\s?${UNIT}(?:[·*/^²³\\d-]|${UNIT})*[^\\p{L}\\p{N}]*$`, "u");
const plain = (s: string) => !/\p{L}{2,}/u.test(s) || FIGURE.test(s);
/** A figure with its unit, or nothing to read: what a pattern of almost no words may hold. */
const short = (s: string) => (s.match(/\p{L}{2,}/gu) ?? []).length <= (/\d/.test(s) ? 1 : 0);

function exactly(b: Book, s: string): string | null {
  const direct = b.exact.get(s);
  if (direct !== undefined) return direct;
  const other = b.exact.get(swap(s));
  if (other !== undefined && other && s.length > 1) return s[0] === s[0].toUpperCase() ? other[0].toUpperCase() + other.slice(1) : other[0].toLowerCase() + other.slice(1);
  if (/[.:,]$/.test(s) && s.length > 2) { const cut = exactly(b, s.slice(0, -1)); if (cut !== null) return cut + s.at(-1); }
  return null;
}

/** The text in the other language, or null when the catalogue does not have it. */
function find(b: Book, s: string, depth = 0): string | null {
  const known = exactly(b, s);
  if (known !== null || depth > 4) return known;
  for (const p of b.patterns) {
    const m = p.re.exec(s);
    if (!m) continue;
    const parts = m.slice(1);
    if (p.weak && !parts.every((x) => short(x) || exactly(b, x.trim()) !== null)) continue;
    return p.to.replace(HOLE, (_, i: string) => inner(b, parts[+i] ?? "", depth + 1));
  }
  for (const sep of ["\n", "; ", " | ", ". ", ": ", ", ", " y "]) {
    if (!s.includes(sep)) continue;
    const parts = s.split(sep), done = parts.map((x) => (plain(x) ? x : find(b, x.trim(), depth + 1)));
    if (done.every((x) => x !== null) && !parts.every(plain)) return done.join(sep === " y " ? ` ${exactly(b, "y") ?? "y"} ` : sep);
  }
  return null;
}
function inner(b: Book, s: string, depth: number): string {
  const t = s.trim();
  return t && !plain(t) ? s.replace(t, () => find(b, t, depth) ?? t) : s;
}

const SPANISH = /[áéíóúñ¿¡]|(^|\s)(el|la|los|las|de|del|que|con|para|por|una?|sin|no hay|en|se|tu|su|al)(\s|$)/i;

export function render(b: Book, s: string, missed?: Set<string>): string {
  const t = s.replace(/\s+/g, " ").trim();
  if (!t || plain(t) && !b.exact.has(t)) return s;
  let out = b.seen.get(t);
  if (out === undefined) {
    const lead = /^[.,;:] /.exec(t)?.[0] ?? "";  // the end of a sentence whose beginning is a figure or a link
    let hit = find(b, t);
    if (hit === null && lead) { const rest = find(b, t.slice(2)); hit = rest === null ? null : lead + rest; }
    if (hit === null && missed && SPANISH.test(t)) missed.add(t);
    b.seen.set(t, (out = hit ?? t));
    if (b.seen.size > 5000) b.seen.clear();
  }
  return out === t ? s : (/^\s*/.exec(s)![0] + out + /\s*$/.exec(s)![0]);
}

const books: { es: Book; en: Book | null } = { es: book(es as Dict), en: null };
/** Spanish texts drawn in English mode without a translation. The browser tests read it: it must stay empty. */
export const missed = new Set<string>();
let active: Lang = "es", chosen: Lang = "es";
const listeners = new Set<() => void>();

export const language = () => active;
export const locale = () => (active === "en" ? "en-US" : "es-MX");
export const t = (s: string): string => (active === "en" ? (books.en ? render(books.en, s, missed) : s) : render(books.es, s));
export const draw = (l: Lang) => { active = l; };
export const subscribe = (f: () => void) => { listeners.add(f); return () => void listeners.delete(f); };
export const current = () => chosen;

/** What the person chose; else the language of the browser. */
export function preferred(): Lang {
  try { const saved = localStorage.getItem(KEY); if (saved === "es" || saved === "en") return saved; } catch { /* private window */ }
  const langs = navigator.languages ?? [navigator.language];
  return langs.some((l) => /^es/i.test(l)) || !langs.some((l) => /^en/i.test(l)) ? "es" : "en";
}

export async function speak(l: Lang, keep = true) {
  if (l === "en" && !books.en) books.en = book((await import("./en.json")).default as Dict);
  if (keep) try { localStorage.setItem(KEY, l); } catch { /* it lasts until the page closes */ }
  document.documentElement.lang = l;
  chosen = l;
  listeners.forEach((f) => f());
}
