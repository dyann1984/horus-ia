import { describe, expect, it } from "vitest";
import demo from "@/lib/demo.json";
import { boxes, painter } from "@/components/Iso";
import { advance, difference, type Plan2, type Project, type Spec } from "@/lib/projects";

const project = (progress: Record<string, number>, dates = false) => ({
  progress, result: { budget: { items: [{ id: "a", amount: 300 }, { id: "b", amount: 100 }] }, schedule: { activities: [
    { id: "x", parts: [{ item: "a", share: 1 }], ...(dates && { date_start: "2020-01-01", date_end: "2020-01-10" }) },
    { id: "y", parts: [{ item: "b", share: 1 }], ...(dates && { date_start: "2990-01-01", date_end: "2990-01-10" }) }] } },
}) as unknown as Project;

describe("progress", () => {
  it("weighs each activity by its cost", () => {
    expect(advance(project({ x: 50 })).done).toBeCloseTo(0.375);
    expect(advance(project({ x: 100, y: 100 })).done).toBe(1);
    expect(advance(project({ x: 50 })).earned).toBe(150);
  });
  it("compares with the programme only when there are dates", () => {
    expect(advance(project({})).planned).toBeNull();
    expect(advance(project({}, true)).planned).toBeCloseTo(0.75);
  });
});

it("names what changed between two versions", () => {
  const a = { area: 100, levels: 1, prices: {} } as unknown as Spec;
  expect(difference(a, { ...a, levels: 2, prices: { cemento: 1 } }, { levels: "Niveles" })).toBe("Niveles, Precios");
  expect(difference(a, { ...a }, {})).toBe("");
});

describe("the structural model", () => {
  const all = boxes(demo.plan as unknown as Plan2, demo.footing, demo.slab_cm / 100), walls = all.filter((b) => b.kind !== "slab" && b.kind !== "footing" && b.z0 < 1);
  it("has walls that do not share volume", () => {
    for (const [i, a] of walls.entries()) for (const b of walls.slice(i + 1))
      expect(Math.min(a.x1, b.x1) - Math.max(a.x0, b.x0) > 0.01 && Math.min(a.y1, b.y1) - Math.max(a.y0, b.y0) > 0.01).toBe(false);
  });
  it("draws what is behind first, from the four quarters", () => {
    for (const [dx, dy] of [[1, 1], [1, -1], [-1, 1], [-1, -1]]) {
      const order = painter(walls, dx, dy);
      expect(order).toHaveLength(walls.length);
      for (const [i, near] of order.entries()) for (const far of order.slice(i + 1)) { // nothing drawn later may be clearly behind
        const x = far.x0 >= near.x1 - 0.02 ? dx : near.x0 >= far.x1 - 0.02 ? -dx : 0, y = far.y0 >= near.y1 - 0.02 ? dy : near.y0 >= far.y1 - 0.02 ? -dy : 0;
        expect((x > 0 && y >= 0) || (y > 0 && x >= 0)).toBe(false);
      }
    }
  });
});
