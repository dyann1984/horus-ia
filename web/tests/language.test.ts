import { expect, it } from "vitest";
import { returning } from "@/components/Access";
import en from "@/i18n/en.json";
import es from "@/i18n/es.json";
import { book, render } from "@/i18n/core";

const EN = book(en as Record<string, string>), ES = book(es as Record<string, string>);

it("translates whole texts, sentences with figures and the end of a sentence", () => {
  expect(render(EN, "Proyectos")).toBe("Projects");
  expect(render(EN, "  Proyectos ")).toBe("  Projects ");
  expect(render(EN, "Vivienda de 140 m², Tecámac")).toBe("House of 140 m², Tecámac");
  expect(render(EN, ". Aquí resuelves un problema puntual con el mismo motor.")).toBe(". Here you solve a single problem with the same engine.");
  expect(render(ES, "current out of plus")).toBe("corriente que sale del positivo");
});

it("does not eat the words of a text nobody translated, and does not translate twice", () => {
  const missed = new Set<string>(), words = "un texto de alguien de fuera que nadie tradujo";
  expect(render(EN, words, missed)).toBe(words);
  expect([...missed]).toEqual([words]);
  expect(render(EN, render(EN, "Vivienda de 140 m², Estado de México"))).toBe("House of 140 m², State of Mexico");
  expect(render(EN, "54 kN·m")).toBe("54 kN·m");
});

it("understands how the visitor comes back from the confirmation e-mail", () => {
  expect(returning("#access_token=x&type=signup")).toBe("confirmed");
  expect(returning("#error=access_denied&error_code=otp_expired")).toBe("expired");
  expect(returning("")).toBeNull();
});
