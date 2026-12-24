/** Projects in the account. This browser always keeps its own copy and works without a connection; what changed travels when there is one.
 *  If two devices changed the same project, nothing is overwritten: both copies stay until the person chooses. */
import { ApiError, api } from "./api";
import { bootProjects, change, getProject, hooks, kept, listProjects, putProject, recalculate, showCloud, show, type Origin, type Project, type Spec, type Summary, type Version } from "./projects";

type Row = { id: string; name: string; version: number; rev: number; updated: number };
export type Remote = Row & {
  body: { created: number; text: string; spec: Spec; origins: Record<string, Origin>; progress: Record<string, number> };
  versions: { n: number; at: number; note: string; body: { spec: Spec; origins: Record<string, Origin>; summary: Summary } }[];
};

let user: string | null = null, wait: ReturnType<typeof setTimeout> | undefined;
const sending = new Map<string, Promise<void>>();
const versionsOf = (r: Remote): Version[] => r.versions.map((v) => ({ n: v.n, at: v.at, note: v.note, spec: v.body.spec, origins: v.body.origins, summary: v.body.summary }));
const said = (e: unknown) => (e instanceof ApiError && e.status === 0 ? "offline" : (e as Error).message);

/** What the account has, with what the person made here on top: the versions of both, the ones made here numbered after the others. */
export function together(mine: Project, far: Remote): Pick<Project, "versions" | "version"> {
  const theirs = versionsOf(far), seen = new Set(theirs.map((v) => `${v.n}/${v.at}`)), last = Math.max(0, ...theirs.map((v) => v.n));
  const own = mine.versions.filter((v) => !seen.has(`${v.n}/${v.at}`)).sort((a, b) => a.n - b.n), move = new Map(own.map((v, i) => [v.n, last + i + 1]));
  return { versions: [...theirs, ...own.map((v) => ({ ...v, n: move.get(v.n)! }))].slice(-40), version: move.get(mine.version) ?? mine.version };
}

const adopt = (p: Project | undefined, r: Remote): Project => ({
  id: r.id, name: r.name, text: r.body.text, created: r.body.created, updated: r.updated, spec: r.body.spec, origins: r.body.origins, version: r.version, versions: versionsOf(r),
  result: null, progress: r.body.progress, files: p?.files ?? [], talk: p?.talk, owner: user!, rev: r.rev });

async function fetchFar(id: string): Promise<Remote | null> {
  try { return await api<Remote>(`account/projects/${id}`); } catch (e) { if (e instanceof ApiError && e.status === 404) return null; throw e; }
}

async function push(id: string): Promise<void> {
  const p = getProject(id);
  if (!user || !p || p.demo || p.live || p.clash || p.owner !== user || !p.dirty || !p.versions.length) return;
  try {
    const clean = (o: Record<string, Origin>) => Object.fromEntries(Object.entries(o).filter(([, v]) => v !== "falta"));
    const { saved, rev } = await api<{ saved: boolean; rev: number }>(`account/projects/${id}`, { base: p.rev ?? 0, version: p.version, created: p.created, updated: p.updated, text: p.text, spec: p.spec, origins: clean(p.origins), progress: p.progress,
      versions: p.versions.map((v) => ({ n: v.n, at: v.at, note: v.note, spec: v.spec, origins: clean(v.origins) })) }, undefined, "PUT");
    if (!getProject(id)) return; // deleted meanwhile
    if (saved) { const again = getProject(id)!.dirty !== p.dirty; change(id, { rev, cloud: undefined, ...(!again && { dirty: undefined }) }); if (again) await push(id); return; }
    const far = await fetchFar(id);
    change(id, far ? { clash: far } : { owner: undefined, rev: undefined, dirty: undefined, cloud: "gone" });
  } catch (e) { if (getProject(id)) change(id, { cloud: said(e) }); }
}
const send = (id: string) => { const job = (sending.get(id) ?? Promise.resolve()).then(() => push(id)); sending.set(id, job); return job; };

/** Called after every change of a project. A slider moves many times a second: the account hears of it once it rests. */
const later = new Map<string, ReturnType<typeof setTimeout>>();
hooks.changed = (id) => { if (!user || getProject(id)?.owner !== user) return; clearTimeout(later.get(id)); later.set(id, setTimeout(() => void send(id), 1200)); };
hooks.owner = () => user;
hooks.dropped = async (p) => { if (p.owner && p.owner === user && p.rev) await api(`account/projects/${p.id}`, undefined, undefined, "DELETE"); };

/** The person signs in, or the connection is back. */
export async function syncProjects(who: string | null) {
  user = who;
  await bootProjects();
  const here = new Map([...(await kept()).map((p) => [p.id, p] as const), ...listProjects().map((p) => [p.id, p] as const)]);
  show([...here.values()].filter((p) => !p.owner || !user || p.owner === user)); // what belongs to another account waits for its owner
  if (!user) return showCloud("");
  try {
    const { projects } = await api<{ projects: Row[] }>("account/projects"), far = new Map(projects.map((r) => [r.id, r]));
    showCloud("on");
    for (const r of projects) {
      const p = getProject(r.id);
      if (!p) putProject({ id: r.id, name: r.name, text: "", created: r.updated, updated: r.updated, spec: { name: r.name, place: "" } as Spec, origins: {}, version: r.version, versions: [], result: null, progress: {}, files: [], owner: user, rev: r.rev, far: true }, false);
      else if ((p.rev ?? 0) < r.rev && !p.clash) { if (!p.dirty) change(r.id, { far: true }, false); else { const all = await fetchFar(r.id); if (all) change(r.id, { clash: all }); } }
    }
    for (const p of listProjects()) if (p.owner === user) {
      if (p.rev && !far.has(p.id)) change(p.id, { owner: undefined, rev: undefined, dirty: undefined, far: undefined, clash: undefined, cloud: "gone" }); // deleted on another device: this copy stays here
      else if (p.dirty) void send(p.id);
    }
  } catch (e) { showCloud(e instanceof ApiError && e.status === 503 ? "" : said(e)); }
}

/** Brings the project from the account, when that copy is newer, and calculates it here. */
export async function openFar(id: string) {
  const p = getProject(id);
  if (!p?.far) return;
  try {
    const r = await fetchFar(id);
    if (!r) throw new Error("No existe ese proyecto en tu cuenta.");
    putProject(adopt(p, r));
    await recalculate(id);
  } catch (e) { if (!p.result) change(id, { error: said(e) === "offline" ? "Este proyecto está en tu cuenta. Conéctate para abrirlo aquí por primera vez." : (e as Error).message }, false); }
}

/** A project that only this browser has goes to the account because the person asks. */
export async function keepInAccount(id: string) { change(id, { owner: user ?? undefined, rev: undefined, dirty: Date.now(), cloud: undefined }); await send(id); }

export async function settle(id: string, choice: "mine" | "far" | "both") {
  const p = getProject(id), far = p?.clash;
  if (!p || !far) return;
  if (choice === "mine") { change(id, { ...together(p, far), rev: far.rev, clash: undefined, dirty: Date.now() }); return send(id); }
  if (choice === "both") {
    const copy = crypto.randomUUID(), name = `${p.name.slice(0, 100)} (copia)`;
    putProject({ ...p, id: copy, name, spec: { ...p.spec, name }, rev: undefined, clash: undefined, dirty: Date.now() });
    void send(copy);
  }
  putProject(adopt(p, far));
  await recalculate(id);
}

/** Before leaving: what is missing travels, and a shared computer keeps nothing of the account. What could not travel stays, so nothing is lost. */
export async function leaveProjects() {
  await Promise.all(listProjects().filter((p) => p.owner && p.dirty).map((p) => send(p.id)));
  for (const p of listProjects()) if (p.owner) { if (p.dirty || p.clash) change(p.id, { owner: undefined, rev: undefined, dirty: undefined, clash: undefined, cloud: undefined }); else await hooks.forget(p.id); }
  user = null;
  showCloud("");
}

if (typeof window !== "undefined") {
  const again = () => { if (!user) return; clearTimeout(wait); wait = setTimeout(() => void syncProjects(user), 400); };
  document.addEventListener("visibilitychange", () => document.visibilityState === "visible" && again());
}
