/** Conversations. They live here, outside any page, so a running answer survives a change of screen and the network view
 *  can show it as it happens. Saved in this browser (IndexedDB) and, when somebody has signed in, in their account. */
import { useSyncExternalStore } from "react";
import { api, stream, type Answer, type CalcResult, type Doc, type Step } from "./api";
import { titleOf } from "./format";
import { leaveProjects, syncProjects } from "./sync";

export type Turn = { who: "user" | "horus"; text: string; at: number; files?: string[]; steps: Step[]; answer?: Answer; error?: string; live?: boolean };
export type Talk = { id: string; title: string; space: string; specialists: string[]; updated: number; turns: Turn[]; owner?: string; remote?: boolean };
export type State = { talks: Talk[]; current: string | null; user: string | null; accounts: boolean; loaded: boolean; saving: string; docs: Record<string, Doc[]> };

let state: State = { talks: [], current: null, user: null, accounts: false, loaded: false, saving: "", docs: {} };
const listeners = new Set<() => void>(), running = new Map<string, AbortController>();
const EMPTY = state;

function set(change: Partial<State>) { state = { ...state, ...change }; listeners.forEach((f) => f()); }
const subscribe = (f: () => void) => { listeners.add(f); return () => { listeners.delete(f); }; };
export const useTalks = () => useSyncExternalStore(subscribe, () => state, () => EMPTY);
export const getTalk = (id: string | null) => state.talks.find((t) => t.id === id);

// ---------------------------------------------------------------- this browser
let db: Promise<IDBDatabase> | null = null;
const open = () => (db ??= new Promise((ok, bad) => {
  const r = indexedDB.open("horus", 1);
  r.onupgradeneeded = () => r.result.createObjectStore("talks", { keyPath: "id" });
  r.onsuccess = () => ok(r.result);
  r.onerror = () => bad(r.error);
}));
async function store<T>(mode: IDBTransactionMode, work: (s: IDBObjectStore) => IDBRequest<T>): Promise<T | null> {
  try {
    const s = (await open()).transaction("talks", mode).objectStore("talks");
    return await new Promise((ok, bad) => { const r = work(s); r.onsuccess = () => ok(r.result); r.onerror = () => bad(r.error); });
  } catch { return null; } // private windows can refuse storage: the conversation still works while the page is open
}

/** An answer that was being written when the page closed is marked as cut, never shown as finished. */
const settle = (t: Talk): Talk => ({ ...t, turns: t.turns.map((x) => (x.live ? { ...x, live: false, error: "La página se cerró antes de terminar. La respuesta está incompleta." } : x)) });

export async function boot() {
  if (state.loaded) return;
  set({ loaded: true });
  const mine = ((await store<Talk[]>("readonly", (s) => s.getAll())) ?? []).map(settle);
  const have = new Set(state.talks.map((t) => t.id));
  set({ talks: [...state.talks, ...mine.filter((t) => !have.has(t.id))].sort((a, b) => b.updated - a.updated) });
  window.addEventListener("online", () => void account()); // also when the page opened without a connection
  await account();
}

// ---------------------------------------------------------------- the account
export async function account() {
  try {
    const a = await api<{ configured: boolean; user: { email: string } | null }>("account");
    set({ accounts: a.configured, user: a.user?.email ?? null });
    void syncProjects(a.user?.email ?? null);
    if (!a.user) return;
    const { conversations } = await api<{ conversations: { id: string; title: string; space: string; updated: number }[] }>("conversations");
    const here = new Map(state.talks.map((t) => [t.id, t]));
    const far = conversations.filter((c) => (here.get(c.id)?.updated ?? -1) < c.updated)
      .map((c): Talk => ({ ...c, specialists: [], turns: [], owner: a.user!.email, remote: true }));
    const newer = new Set(far.map((f) => f.id));
    set({ talks: [...far, ...state.talks.filter((t) => !newer.has(t.id))].sort((x, y) => y.updated - x.updated) });
  } catch { /* the account is optional: the browser copy keeps working */ }
}

export async function leave() {
  await leaveProjects();
  await api("account", undefined, undefined, "DELETE");
  for (const t of state.talks) if (t.owner) void store("readwrite", (s) => s.delete(t.id)); // a shared computer keeps nothing
  const talks = state.talks.filter((t) => !t.owner);
  set({ user: null, talks, current: talks.some((t) => t.id === state.current) ? state.current : null });
}

async function save(id: string) {
  let t = getTalk(id);
  if (!t || !t.turns.length) return;
  if (state.user && !t.owner) { change(id, () => ({ owner: state.user! })); t = getTalk(id)!; }
  void store("readwrite", (s) => s.put(t));
  if (!state.user || t.turns.some((x) => x.live)) return;
  try {
    await api(`conversations/${id}`, { title: t.title, space: t.space, updated: t.updated, body: { turns: t.turns, specialists: t.specialists } }, undefined, "PUT");
    set({ saving: "" });
  } catch (e) { set({ saving: `No se guardó en tu cuenta: ${(e as Error).message}` }); }
}

// ---------------------------------------------------------------- editing
const change = (id: string, f: (t: Talk) => Partial<Talk>) => set({ talks: state.talks.map((t) => (t.id === id ? { ...t, ...f(t) } : t)) });

export function create(space = "general", specialists: string[] = []): string {
  const blank = state.talks.find((t) => !t.turns.length && !t.remote);
  if (blank) { change(blank.id, () => ({ space, specialists })); set({ current: blank.id }); return blank.id; }
  const t: Talk = { id: crypto.randomUUID(), title: "Conversación nueva", space, specialists, updated: Date.now(), turns: [] };
  set({ talks: [t, ...state.talks], current: t.id });
  return t.id;
}

export async function choose(id: string) {
  set({ current: id });
  if (!getTalk(id)?.remote) return;
  try {
    const c = await api<{ body: { turns: Turn[]; specialists?: string[] } }>(`conversations/${id}`);
    change(id, () => ({ turns: c.body.turns ?? [], specialists: c.body.specialists ?? [], remote: false }));
    void store("readwrite", (s) => s.put(getTalk(id)!));
  } catch (e) { set({ saving: (e as Error).message }); }
}

export async function drop(id: string) {
  const t = getTalk(id);
  if (t?.owner && state.user) await api(`conversations/${id}`, undefined, undefined, "DELETE");
  running.get(id)?.abort();
  set({ talks: state.talks.filter((x) => x.id !== id), current: state.current === id ? null : state.current });
  await store("readwrite", (s) => s.delete(id));
}

export const configure = (id: string, c: Partial<Pick<Talk, "space" | "specialists" | "title">>) => { change(id, () => c); void save(id); };
export const attach = (id: string, docs: Doc[]) => set({ docs: { ...state.docs, [id]: docs } });

/** A calculation made inside a reply joins that reply, so it is saved and goes into the report. */
export function addCard(id: string, turn: number, card: CalcResult) {
  change(id, (t) => ({ updated: Date.now(), turns: t.turns.map((x, i) => (i === turn && x.answer ? { ...x, answer: { ...x.answer, cards: [...x.answer.cards, card] } } : x)) }));
  void save(id);
}

export const stop = (id: string) => running.get(id)?.abort();

export async function send(id: string, question: string) {
  const talk = getTalk(id), text = question.trim();
  if (!talk || !text || running.has(id)) return;
  const docs = state.docs[id] ?? [];
  // earlier turns give the model its context; a turn that failed has nothing to add
  const past = talk.turns.filter((t) => t.text && !t.error).slice(-8).map((t) => ({ role: t.who === "user" ? "user" : "assistant", content: t.text.slice(0, 6000) }));
  const now = Date.now();
  change(id, (t) => ({ title: t.turns.length ? t.title : titleOf(text), updated: now, turns: [...t.turns,
    { who: "user", text, at: now, steps: [], files: docs.map((d) => d.name) }, { who: "horus", text: "", at: now, steps: [], live: true }] }));
  void save(id);
  const patch = (f: (t: Turn) => Partial<Turn>) => change(id, (t) => ({ turns: t.turns.map((x, i) => (i === t.turns.length - 1 ? { ...x, ...f(x) } : x)) }));
  const halt = new AbortController();
  running.set(id, halt);
  let finished = false;
  try {
    for await (const { event, data } of stream("chat", { messages: [...past, { role: "user", content: text }], documents: docs, space: talk.space, specialists: talk.specialists }, halt.signal)) {
      if (event === "turn") patch(() => ({ text: "" }));
      if (event === "token") patch((t) => ({ text: t.text + String(data.text) }));
      if (event === "step") {
        const s = data as unknown as Step;
        patch((t) => ({ steps: t.steps.some((x) => x.id === s.id) ? t.steps.map((x) => (x.id === s.id ? s : x)) : [...t.steps, s] }));
      }
      if (event === "final") { finished = true; const a = data as unknown as Answer; patch(() => ({ text: a.text, answer: a, steps: a.steps })); }
      if (event === "error") { finished = true; patch(() => ({ error: String(data.error) })); }
    }
    if (!finished) patch(() => ({ error: "La conexión se cortó antes de terminar. La respuesta está incompleta." }));
  } catch (e) {
    patch(() => ({ error: halt.signal.aborted ? "Detuviste esta respuesta." : (e as Error).message }));
  } finally {
    running.delete(id);
    // a step still open when the stream ended did not finish
    patch((t) => ({ live: false, steps: t.steps.map((s) => (s.state === "running" ? { ...s, state: "failed" } : s)) }));
    change(id, () => ({ updated: Date.now() }));
    await save(id);
  }
}
