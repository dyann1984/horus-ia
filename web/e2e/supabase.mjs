/** A small Supabase for the browser tests: the real deploy/supabase.sql and deploy/supabase-v9.sql on Postgres in memory, behind the few
 *  addresses that amonra/accounts.py calls. Row level security decides who sees what, exactly as in the real one. */
import { readFileSync } from "node:fs";
import { createServer, request } from "node:http";
import { PGlite } from "@electric-sql/pglite";

const PEOPLE = { "ana@example.com": "11111111-1111-1111-1111-111111111111", "luis@example.com": "22222222-2222-2222-2222-222222222222" }, PASSWORD = "correct-horse";
const db = new PGlite(), file = (name) => readFileSync(new URL(`../../deploy/${name}`, import.meta.url), "utf8");
await db.exec(`create schema auth; create table auth.users (id uuid primary key); create role anon; create role authenticated;
  create function auth.uid() returns uuid language sql stable as $$ select nullif(current_setting('test.uid', true), '')::uuid $$;
  grant usage on schema auth, public to anon, authenticated; grant execute on function auth.uid() to anon, authenticated;
  insert into auth.users values ${Object.values(PEOPLE).map((id) => `('${id}')`).join(", ")};`);
await db.exec(file("supabase.sql"));
await db.exec(file("supabase-v9.sql"));

const b64 = (o) => Buffer.from(JSON.stringify(o)).toString("base64url");
const session = (email) => ({ access_token: `${b64({ alg: "none" })}.${b64({ sub: PEOPLE[email], email, exp: Math.floor(Date.now() / 1000) + 3600 })}.x`, refresh_token: email, user: { id: PEOPLE[email], email } });
const who = (req) => { try { return JSON.parse(Buffer.from((req.headers.authorization ?? "").split(".")[1], "base64url").toString()); } catch { return null; } };
let line = Promise.resolve();
/** One request at a time: they share a connection and its role. */
const as = (uid, sql, args = []) => (line = line.catch(() => {}).then(async () => {
  await db.query("select set_config('test.uid', $1, false)", [uid]);
  await db.exec("set role authenticated");
  try { return (await db.query(sql, args)).rows; } finally { await db.exec("reset role"); }
}));
const J = JSON.stringify, num = (rows) => rows.map((r) => ({ ...r, ...(r.updated !== undefined && { updated: Number(r.updated) }) }));

async function answer(req, url, body) {
  const path = url.pathname, id = (url.searchParams.get("id") ?? "").replace("eq.", "");
  if (path === "/auth/v1/token") { const email = body.refresh_token ?? body.email; return PEOPLE[email] && (body.refresh_token || body.password === PASSWORD) ? [200, session(email)] : [400, { error_code: "invalid_credentials" }]; }
  const me = who(req);
  if (!me?.sub) return [401, {}];
  if (path === "/auth/v1/user") return [200, { id: me.sub, email: me.email }];
  if (path === "/auth/v1/logout") return [204];
  if (path === "/rest/v1/rpc/save_project") return [200, (await as(me.sub, "select save_project($1,$2,$3,$4,$5,$6,$7) as rev", [body.p_id, body.p_base, body.p_name, body.p_version, body.p_updated, J(body.p_body), J(body.p_versions)]))[0].rev];
  if (path === "/rest/v1/project_versions") return [200, await as(me.sub, "select n from project_versions where project_id = $1", [url.searchParams.get("project_id").replace("eq.", "")])];
  if (path === "/rest/v1/projects" && req.method === "DELETE") return await as(me.sub, "delete from projects where id = $1", [id]), [204];
  if (path === "/rest/v1/projects") {
    const rows = num(await as(me.sub, `select id, name, version, rev, updated${id ? ", body" : ""} from projects ${id ? "where id = $1" : ""} order by updated desc`, id ? [id] : []));
    if (id) for (const r of rows) r.versions = (await as(me.sub, "select n, at, note, body from project_versions where project_id = $1 order by n", [id])).map((v) => ({ ...v, at: Number(v.at) }));
    return [200, rows];
  }
  if (path === "/rest/v1/conversations") return [200, req.method === "GET" ? [] : null];
  return [404, { code: "PGRST205", message: path }];
}

createServer(async (req, res) => {
  let text = "";
  for await (const part of req) text += part;
  let out;
  try { out = await answer(req, new URL(req.url, "http://x"), text ? JSON.parse(text) : {}); } catch (e) { out = [400, { code: e.code, message: e.message }]; }
  res.writeHead(out[0], { "content-type": "application/json" }).end(out[0] === 204 ? undefined : J(out[1]));
}).listen(54321, "127.0.0.1", () => console.log("supabase for tests on 54321"));

/** The same built site, with /api going to the API that has accounts (the address of the API is fixed when the site is built). */
createServer((req, res) => {
  const to = request({ host: "127.0.0.1", port: req.url.startsWith("/api/") ? 8001 : 3000, path: req.url, method: req.method, headers: req.headers }, (r) => { res.writeHead(r.statusCode, r.headers); r.pipe(res); });
  to.on("error", () => { res.writeHead(502).end(); });
  req.pipe(to);
}).listen(3001, "127.0.0.1");
