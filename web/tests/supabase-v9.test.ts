import { readFileSync } from "node:fs";
import { PGlite } from "@electric-sql/pglite";
import { beforeAll, expect, it } from "vitest";

/** deploy/supabase-v9.sql over deploy/supabase.sql, on a real Postgres in memory: whose each row is, and that V8 is left as it was. */
const ANA = "11111111-1111-1111-1111-111111111111", LUIS = "22222222-2222-2222-2222-222222222222", ONE = "aaaaaaaa-0000-0000-0000-000000000001", TWO = "aaaaaaaa-0000-0000-0000-000000000002";
const db = new PGlite();
const as = async (user: string | null, sql: string) => {
  await db.exec(`reset role; select set_config('test.uid', '${user ?? ""}', false); set role ${user ? "authenticated" : "anon"}`);
  try { return (await db.query<Record<string, unknown>>(sql)).rows; } finally { await db.exec("reset role"); }
};
const file = (name: string) => readFileSync(new URL(`../../deploy/${name}`, import.meta.url), "utf8");
const v = (...ns: number[]) => JSON.stringify(ns.map((n) => ({ n, at: n, note: "", body: { spec: {} } })));
const save = async (user: string | null, id: string, base: number, name: string, versions = "[]") => (await as(user, `select save_project('${id}', ${base}, '${name}', 1, 5, '{"spec":{}}', '${versions}') as rev`))[0].rev;
/** Everything V8 owns: columns, policies, grants, triggers and functions. */
const v8 = async () => JSON.stringify(await Promise.all([
  "select column_name, data_type, column_default from information_schema.columns where table_name in ('conversations','message_count') order by 1",
  "select * from pg_policies where tablename in ('conversations','message_count') order by policyname",
  "select grantee, table_name, privilege_type from information_schema.role_table_grants where table_name in ('conversations','message_count') order by 1, 2, 3",
  "select proname, prosrc, proacl::text from pg_proc where proname in ('take_message','limit_conversations') order by 1",
  "select tgname from pg_trigger where tgrelid = 'public.conversations'::regclass order by 1", "select id, title from conversations"].map((q) => db.query(q).then((r) => r.rows))));

beforeAll(async () => {
  await db.exec(`create schema auth; create table auth.users (id uuid primary key); create role anon; create role authenticated;
    create function auth.uid() returns uuid language sql stable as $$ select nullif(current_setting('test.uid', true), '')::uuid $$;
    grant usage on schema auth, public to anon, authenticated; grant execute on function auth.uid() to anon, authenticated;
    insert into auth.users values ('${ANA}'), ('${LUIS}');`);
  await db.exec(file("supabase.sql"));
  await as(ANA, `insert into conversations (id, title, updated, body) values ('${ONE}', 'De Ana', 1, '{}')`);
});

it("adds the tables and changes nothing of V8, also when it runs twice", async () => {
  const before = await v8();
  await db.exec(file("supabase-v9.sql"));
  await db.exec(file("supabase-v9.sql"));
  expect(await v8()).toBe(before);
});

it("each person reads and changes only their own projects", async () => {
  expect(await save(ANA, ONE, 0, "De Ana", v(1))).toBe(1);
  expect(await as(LUIS, "select * from projects")).toEqual([]);
  expect(await as(LUIS, "select * from project_versions")).toEqual([]);
  expect([await save(LUIS, ONE, 0, "x"), await save(LUIS, ONE, 1, "x")]).toEqual([0, 0]);
  await as(LUIS, "delete from projects");
  await expect(as(LUIS, `insert into project_versions (project_id, n, at, body) values ('${ONE}', 2, 1, '{}')`)).rejects.toThrow(/policy/);
  await expect(as(LUIS, `insert into projects (id, user_id, name, version, updated, body) values (gen_random_uuid(), '${ANA}', 'x', 1, 1, '{}')`)).rejects.toThrow(/policy/);
  expect(await as(ANA, "select name, rev from projects")).toEqual([{ name: "De Ana", rev: 1 }]);
  await expect(as(null, "select * from projects")).rejects.toThrow(/permission/);
  await expect(save(null, ONE, 0, "x")).rejects.toThrow(/permission/);
});

it("a change made without seeing the last one writes nothing", async () => {
  expect(await save(ANA, ONE, 1, "Segundo", v(2))).toBe(2);
  expect(await save(ANA, ONE, 1, "Tarde", v(3))).toBe(0);
  expect(await as(ANA, "select name from projects")).toEqual([{ name: "Segundo" }]);
  expect((await as(ANA, "select n from project_versions order by n")).map((r) => r.n)).toEqual([1, 2]);
});

it("a version is never rewritten and only the last forty stay", async () => {
  await expect(as(ANA, "update project_versions set note = 'x'")).rejects.toThrow(/permission/);
  expect(await save(ANA, ONE, 2, "Muchas", v(...Array.from({ length: 45 }, (_, i) => i + 1)))).toBe(3);
  expect(await as(ANA, "select count(*)::int as n, min(n) as low from project_versions")).toEqual([{ n: 40, low: 6 }]);
});

it("deleting a project deletes its versions, and nobody fills the storage", async () => {
  await as(ANA, `delete from projects where id = '${ONE}'`);
  expect(await as(ANA, "select * from project_versions")).toEqual([]);
  await expect(as(LUIS, "insert into projects (id, name, version, updated, body) select gen_random_uuid(), 't', 1, n, '{}' from generate_series(1, 61) n")).rejects.toThrow(/limit/);
  await expect(as(LUIS, `insert into projects (id, name, version, updated, body) values ('${TWO}', 't', 1, 1, to_jsonb(repeat('x', 50000)))`)).rejects.toThrow(/check/);
});
