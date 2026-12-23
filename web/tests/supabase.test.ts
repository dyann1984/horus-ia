import { readFileSync } from "node:fs";
import { PGlite } from "@electric-sql/pglite";
import { beforeAll, expect, it } from "vitest";

/** deploy/supabase.sql on a real Postgres in memory, with the two things Supabase adds: the auth schema and its roles. */
const ANA = "11111111-1111-1111-1111-111111111111", LUIS = "22222222-2222-2222-2222-222222222222";
const ONE = "aaaaaaaa-0000-0000-0000-000000000001";
const db = new PGlite();
const as = async (user: string | null, sql: string) => {
  await db.exec(`reset role; select set_config('test.uid', '${user ?? ""}', false); set role ${user ? "authenticated" : "anon"}`);
  try { return (await db.query<Record<string, unknown>>(sql)).rows; } finally { await db.exec("reset role"); }
};

beforeAll(async () => {
  await db.exec(`create schema auth; create table auth.users (id uuid primary key); create role anon; create role authenticated;
    create function auth.uid() returns uuid language sql stable as $$ select nullif(current_setting('test.uid', true), '')::uuid $$;
    grant usage on schema auth, public to anon, authenticated; grant execute on function auth.uid() to anon, authenticated;
    insert into auth.users values ('${ANA}'), ('${LUIS}');`);
  const sql = readFileSync(new URL("../../deploy/supabase.sql", import.meta.url), "utf8");
  await db.exec(sql);
  await db.exec(sql); // it can be run again
});

it("each person reads and changes only their own conversations", async () => {
  await as(ANA, `insert into conversations (id, title, updated, body) values ('${ONE}', 'De Ana', 1, '{}')`);
  expect(await as(ANA, "select title from conversations")).toEqual([{ title: "De Ana" }]);
  expect(await as(LUIS, "select * from conversations")).toEqual([]);
  await as(LUIS, "update conversations set title = 'x'");
  await as(LUIS, "delete from conversations");
  expect(await as(ANA, "select title from conversations")).toEqual([{ title: "De Ana" }]);
  await expect(as(LUIS, `insert into conversations (id, title, updated, body) values ('${ONE}', 'x', 1, '{}') on conflict (id) do update set title = 'x'`)).rejects.toThrow();
  await expect(as(LUIS, `insert into conversations (id, user_id, title, updated, body) values (gen_random_uuid(), '${ANA}', 'x', 1, '{}')`)).rejects.toThrow();
  await expect(as(null, "select * from conversations")).rejects.toThrow(/permission/);
});

it("the daily allowance is counted and cannot be rewritten", async () => {
  const take = async (u: string) => (await as(u, "select take_message(2) as ok"))[0].ok;
  expect([await take(ANA), await take(ANA), await take(ANA), await take(LUIS)]).toEqual([true, true, false, true]);
  await expect(as(ANA, "update message_count set used = 0")).rejects.toThrow(/permission/);
  await expect(as(null, "select take_message(2)")).rejects.toThrow(/permission/);
});

it("one person cannot fill the storage", async () => {
  await expect(as(LUIS, "insert into conversations (id, title, updated, body) select gen_random_uuid(), 't', n, '{}' from generate_series(1, 201) n")).rejects.toThrow(/limit/);
});
