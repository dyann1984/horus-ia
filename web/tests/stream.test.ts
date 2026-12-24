import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { stream } from "@/lib/api";

const text = (s: string) => new TextEncoder().encode(s);
/** A server that sends these pieces, one every `gap` ms, and then stays silent with the connection open unless `ends`. */
const server = (pieces: string[], gap: number, ends: boolean) => vi.stubGlobal("fetch", async (_: string, init: RequestInit) => new Response(new ReadableStream({
  async start(c) {
    init.signal!.addEventListener("abort", () => { try { c.error(new DOMException("aborted", "AbortError")); } catch { /* closed */ } });
    for (const p of pieces) { await new Promise((ok) => setTimeout(ok, gap)); c.enqueue(text(p)); }
    if (ends) c.close();
  },
})));
const read = async (idle: number, signal = new AbortController().signal) => { const got = []; for await (const e of stream("project/run", {}, signal, idle)) got.push(e.event); return got; };

beforeEach(() => { const box = { getItem: () => "x", setItem: () => {}, removeItem: () => {} }; vi.stubGlobal("localStorage", box); vi.stubGlobal("sessionStorage", box); });
afterEach(() => vi.unstubAllGlobals());

it("a connection that goes silent ends with an explanation instead of waiting for ever", async () => {
  server(["event: task\ndata: {}\n\n"], 1, false);
  await expect(read(60)).rejects.toThrow("El motor dejó de responder");
});

it("signs of life keep a long calculation open", async () => {
  server([": sigue en curso\n\n", ": sigue en curso\n\n", ": sigue en curso\n\n", ": sigue en curso\n\n", "event: final\ndata: {}\n\n"], 60, true);
  expect(await read(200)).toEqual(["final"]);
});

it("stopping by hand is not reported as a dead connection", async () => {
  server([], 1, false);
  const stop = new AbortController();
  setTimeout(() => stop.abort(), 20);
  await expect(read(5000, stop.signal)).rejects.toMatchObject({ name: "AbortError" });
});
