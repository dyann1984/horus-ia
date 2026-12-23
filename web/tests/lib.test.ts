import { describe, expect, it } from "vitest";
import type { CalcResult, Gates, GateStatus } from "@/lib/api";
import { csv, num, quantity, reading, unit } from "@/lib/format";
import { cells } from "@/lib/math";
import { SseParser } from "@/lib/sse";

const gates = (...s: GateStatus[]): Gates =>
  Object.fromEntries(s.map((status, i) => [`GATE ${i + 1} name`, { status, findings: [] }]));

describe("SseParser", () => {
  it("joins events cut at any point and skips keep-alives", () => {
    const text = 'event: run\ndata: {"run_id":"a"}\n\n: sigue en curso\n\nevent: token\ndata: {"text":"línea\\n2"}\n\n';
    for (let cut = 0; cut <= text.length; cut++) {
      const p = new SseParser(), got = [...p.push(text.slice(0, cut)), ...p.push(text.slice(cut))];
      expect(got).toEqual([{ event: "run", data: { run_id: "a" } }, { event: "token", data: { text: "línea\n2" } }]);
    }
  });
});

describe("numbers", () => {
  it("rounds to five figures and hides solver residue only for forces and moments", () => {
    expect(num(37.4999999557, "kN*m")).toBe("37.5");
    expect(num(-3.5e-8, "kN*m")).toBe("0");
    expect(num(3.5e-8, "m^4")).toBe("3.500 × 10^-8");
    expect(num(182997)).toBe("182,997");
  });
  it("writes units with superscripts", () => {
    expect(unit("m*kg*s^-2")).toBe("m·kg·s⁻²");
    expect(quantity({ value: 12, unit: "kN*m^2", si: 12000, si_unit: "" })).toBe("12 kN·m²");
  });
});

describe("reading of the gates", () => {
  it("never calls a failed result good", () => {
    expect(reading(gates("PASS", "PASS", "FAIL", "PASS", "PASS", "PASS")).tone).toBe("fail");
    expect(reading(gates("UNKNOWN", "FAIL", "PASS", "PASS", "PASS", "PASS")).tone).toBe("fail");
  });
  it("says what is missing", () => {
    expect(reading(gates("UNKNOWN", "PASS", "PASS", "NOT APPLICABLE", "PASS", "NOT APPLICABLE")).text).toContain("fuente");
    expect(reading(gates("UNKNOWN", "PASS", "PASS", "UNKNOWN", "PASS", "PASS")).tone).toBe("open");
    expect(reading(gates("PASS", "PASS")).tone).toBe("open"); // gates that did not arrive are not assumed to pass
  });
});

it("CSV neutralises formulas and keeps negative numbers", () => {
  const r = {
    result: { inputs: { name: { value: "=HYPERLINK(\"x\")", source: "" } }, outputs: { M: { value: -36, unit: "kN*m", si: -36000, si_unit: "" } } },
    aegis: { gates: gates("PASS") },
  } as unknown as CalcResult;
  const text = csv(r);
  expect(text).toContain(`"'=HYPERLINK(""x"")"`);
  expect(text).toContain("resultado,M,-36,kN*m");
});

describe("cells", () => {
  it("keeps a bar that belongs to a formula", () => {
    expect(cells("| $|V|_{max}$ | **85 kN** | a |")).toEqual(["$|V|_{max}$", "**85 kN**", "a"]);
    expect(cells("| a | | c |")).toEqual(["a", "", "c"]);
  });
});
