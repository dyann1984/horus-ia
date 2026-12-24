import { expect, test, type Page } from "@playwright/test";

/** The whole product in each language, against the real engine. A text of the other language on the page is a failure. */
const PAGES = ["/", "/consulta", "/projects", "/projects/new", "/scenarios", "/spaces", "/spaces/engineering", "/spaces/math", "/spaces/evaluation", "/spaces/reports", "/network", "/command-center", "/lab", "/arena", "/admin"];
const SPANISH = "[áéíóúñ¿¡]|(^|[\\s(«])(el|la|los|las|del|de|con|por|para|una?|según|que|se|su|es|sin|muro|losa|obra|cálculo|proyecto|ninguna?)([\\s).,:;]|$)";
const ENGLISH = "(^|[\\s(])(the|of|and|with|is|are|not|from|by|for|this|which|given|must|per|its|check|required)([\\s).,:;]|$)";
// names of places, prices sources, standards and books are written the same in both languages
const NAMES = "Tecámac|México|Querétaro|Cuántos Materiales|Michoacán|Nuevo León|San Luis Potosí|Yucatán|Español|Ley Federal[^.;]*|Reglamento de [^.;]*|Normas Técnicas[^.;]*|Horus IA|Command Center|Scenario Lab|Knowledge|Engineering intelligence|Intelligence|sin, cos|.*(Timoshenko|Gere, J|Glover|Das, B|Bowles|Incropera|Newnan|Manning, R|Przemieniecki).*";

/** What a person or a screen reader gets, outside what the page marks as somebody's own words. */
const foreign = (page: Page, pattern: string) => page.evaluate(([words, names]) => {
  const rx = new RegExp(words), skip = new RegExp(names, "gi"), out = new Set<string>();
  const own = (e: Element | null) => !e || e.closest("[translate=no], script, style, noscript, .katex, code, pre, textarea, [lang]:not(html)");
  const look = (s: string | null) => { const t = (s ?? "").replace(/\s+/g, " ").trim(); if (t && rx.test(t.replace(skip, ""))) out.add(t.slice(0, 160)); };
  const walk = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  while (walk.nextNode()) if (!own(walk.currentNode.parentElement)) look(walk.currentNode.textContent);
  document.querySelectorAll("[aria-label], [placeholder], [title], [alt]").forEach((e) => { if (!own(e)) for (const a of ["aria-label", "placeholder", "title", "alt"]) look(e.getAttribute(a)); });
  look(document.title);
  return [...out];
}, [pattern, NAMES]);
const speak = (page: Page, lang: string) => page.addInitScript((l) => { if (!localStorage.getItem("horus-lang")) localStorage.setItem("horus-lang", l); }, lang);
const ready = async (page: Page) => {
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible({ timeout: 30_000 });
  await expect(page.getByText(/Consultando el motor|Ejecutando la comprobación|Asking the engine|Checking the engine|Running the check/)).toHaveCount(0, { timeout: 30_000 });
};

for (const path of PAGES)
  test(`${path} is all in English`, async ({ page }) => {
    await speak(page, "en");
    await page.goto(path);
    await ready(page);
    await expect(page.locator("html")).toHaveAttribute("lang", "en");
    await expect.poll(() => foreign(page, SPANISH), { timeout: 15_000 }).toEqual([]);
    expect(await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth)).toBeLessThanOrEqual(0);
  });

test("a wrong address is explained in the chosen language", async ({ page }) => {
  await speak(page, "en");
  expect((await page.goto("/operations"))?.status()).toBe(404);
  await expect(page.getByRole("heading", { level: 1, name: "Page not found" })).toBeVisible();
  await page.getByRole("button", { name: "Español" }).first().click();
  await expect(page.getByRole("heading", { level: 1, name: "Página no encontrada" })).toBeVisible();
});

test("the language follows the browser, changes at once and is kept", async ({ browser, baseURL }, info) => {
  const english = await browser.newContext({ baseURL, locale: "en-US" }), page = await english.newPage();
  await page.goto("/projects");
  await expect(page.getByRole("heading", { level: 1, name: "Projects" })).toBeVisible();
  if (info.project.name === "phone") await page.setViewportSize({ width: 360, height: 740 });
  await page.getByRole("button", { name: "Español" }).first().click();
  await expect(page.getByRole("heading", { level: 1, name: "Proyectos" })).toBeVisible();
  await expect(page.locator("html")).toHaveAttribute("lang", "es");
  await page.reload();
  await expect(page.getByRole("heading", { level: 1, name: "Proyectos" })).toBeVisible();
  await page.goto("/arena");
  await expect(page.locator("html")).toHaveAttribute("lang", "es");
  await english.close();
});

test("a project is read, calculated, shown and delivered in English", async ({ page }) => {
  test.setTimeout(150_000);
  await speak(page, "en");
  await page.goto("/projects/new");
  await page.getByLabel("Describe the building in your own words").fill("Two-storey house of 140 m² with 3 bedrooms and 3 bathrooms on a 9 x 18 m lot in Puebla, budget of 1.4 million");
  await page.getByRole("button", { name: "Read brief" }).click();
  await expect(page.getByRole("button", { name: "Calculate project" })).toBeVisible();
  expect(await foreign(page, SPANISH), "brief").toEqual([]);
  await page.getByRole("button", { name: "Calculate project" }).click();
  await page.waitForURL(/\/projects\/[0-9a-f-]{36}/, { timeout: 30_000 });
  await expect(page.getByRole("heading", { level: 1, name: "House of 140 m², Puebla" })).toBeVisible();
  const tabs = page.getByRole("tab"), left: Record<string, string[]> = {};
  for (let i = 0; i < await tabs.count(); i++) {
    await tabs.nth(i).click();
    const words = await foreign(page, SPANISH);
    if (words.length) left[(await tabs.nth(i).textContent()) ?? i] = words;
  }
  expect(left).toEqual({});
  await page.getByRole("tab", { name: "Model and plan" }).click();
  const plan = decodeURIComponent((await page.locator('img[src^="data:image/svg+xml"]').first().getAttribute("src")) ?? "");
  expect(plan).toContain("PRELIMINARY DESIGN");
  expect(plan).not.toMatch(/Recámara|Baño|ANTEPROYECTO|Planta/);
  await page.getByRole("tab", { name: "Deliverables" }).click();
  for (const [name, file] of [["Calculation report", /^horus-house-.*\.pdf$/], ["Floor plan", /^horus-house-.*-plan-.*\.svg$/]] as const) {
    const wait = page.waitForEvent("download", { timeout: 60_000 });
    await page.getByRole("button", { name: `Download ${name}` }).click();
    expect((await wait).suggestedFilename()).toMatch(file);
    await expect(page.getByText(/verified by OSIRIS/)).toBeVisible();
  }
});

test("a consultation is answered in the chosen language", async ({ page }) => {
  await speak(page, "en");
  await page.goto("/consulta");
  await page.getByLabel("Write to HORUS").fill("A simply supported beam of 6 m carries 12 kN/m. What is the maximum moment?");
  await page.getByRole("button", { name: "Send" }).click();
  const reply = page.getByRole("article", { name: "HORUS answer" });
  await expect(reply.getByText("Maximum moment").first()).toBeVisible({ timeout: 30_000 });
  await expect(reply.getByText("54 kN·m").first()).toBeVisible();
  await expect.poll(() => foreign(page, SPANISH), { timeout: 15_000 }).toEqual([]);
  const wait = page.waitForEvent("download");
  await page.getByRole("button", { name: "Word report", exact: true }).click();
  expect((await wait).suggestedFilename()).toBe("horus-report.docx");
});

for (const [lang, words] of [["en", SPANISH], ["es", ENGLISH]] as const)
  test(`every calculator shows its result in ${lang}`, async ({ page }, info) => {
    test.skip(info.project.name === "phone", "same code on every width");
    test.setTimeout(240_000);
    await speak(page, lang);
    await page.goto("/lab");
    await ready(page);
    const pick = page.locator("#calc"), names = await pick.locator("option").evaluateAll((o) => o.map((x) => (x as HTMLOptionElement).value)), left: Record<string, string[]> = {};
    expect(names.length).toBeGreaterThanOrEqual(27);
    for (const n of names) {
      await pick.selectOption(n);
      await page.getByRole("button", { name: lang === "en" ? "Load an example" : "Cargar un ejemplo" }).click();
      await page.getByRole("button", { name: lang === "en" ? "Calculate" : "Calcular", exact: true }).click();
      await expect(page.getByRole("article"), n).toBeVisible({ timeout: 20_000 });
      const found = await foreign(page, words);
      if (found.length) left[n] = found;
    }
    expect(left).toEqual({});
  });

/** Brands, module names, routes, model names and file names: the only words allowed to be equal in both languages. */
const SHARED = /^(?:[A-Z][A-Z\d ]+|HORUS .*|Engineering Intelligence|Scenario Lab|Benchmark Arena|Powered by ANURYX SYSTEMS|Español|English|Admin|Gas|Tokens|Total|min|(?:GET|POST|DELETE) \/\S+|V\d AMUN.*|\S*[\d/:.@_]\S*|\d[\d.,]* ?\S{1,7}|groq\S*|openrouter)$/;
const words = (page: Page) => page.evaluate(() => {
  const out = new Set<string>(), walk = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  while (walk.nextNode()) if (!walk.currentNode.parentElement?.closest("[translate=no], script, style, noscript, .katex, code, pre, textarea")) out.add((walk.currentNode.textContent ?? "").replace(/\s+/g, " ").trim());
  return [...out].filter((x) => /[a-záéíóúñ]{3}/i.test(x));
});

test("no text of a page is the same in both languages, other than names", async ({ browser, baseURL }) => {
  test.setTimeout(150_000);
  const [es, en] = await Promise.all(["es", "en"].map(async (lang) => {
    const context = await browser.newContext({ baseURL, locale: lang }), page = await context.newPage(), seen = new Set<string>(), all: Record<string, string[]> = {};
    for (const path of ["/", "/projects", "/projects/new", "/scenarios", "/spaces", "/network", "/command-center", "/consulta", "/lab", "/arena", "/admin"]) {
      await page.goto(path);
      await ready(page);
      await expect(page.locator("html.wait-lang")).toHaveCount(0);
      await page.waitForLoadState("networkidle");
      all[path] = await words(page);
      all[path].forEach((x) => seen.add(x));
    }
    await context.close();
    return { seen, all };
  }));
  const left = Object.entries(en.all).flatMap(([path, list]) => list.filter((x) => es.seen.has(x) && !SHARED.test(x)).map((x) => `${path}: ${x}`));
  expect(left).toEqual([]);
});
test("the headline of a cantilever is its governing moment, and the trace line is in one language", async ({ page }) => {
  await speak(page, "en");
  await page.goto("/consulta");
  await page.getByLabel("Write to HORUS").fill("A 5 m cantilever beam carries a 12 kN/m uniform load. What is the maximum moment?");
  await page.getByRole("button", { name: "Send" }).click();
  await expect(page.getByLabel("Main results").getByText("-150 kN·m")).toBeVisible({ timeout: 30_000 });
  await expect(page.getByText(/quantities match a calculation/)).toBeVisible();
  await expect(page.getByText("cantidades")).toHaveCount(0);
});
test("choosing a calculator takes effect at once, and Back returns to the one before", async ({ page }) => {
  await speak(page, "es");
  await page.goto("/lab?calc=beam");
  await ready(page);
  const both = () => page.evaluate(() => { // same instant: nothing is waited for between the two actions
    const pick = document.querySelector<HTMLSelectElement>("#calc")!;
    Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype, "value")!.set!.call(pick, "bearing_capacity");
    pick.dispatchEvent(new Event("change", { bubbles: true }));
    return new Promise<string>((done) => queueMicrotask(() => { [...document.querySelectorAll("button")].find((b) => b.textContent === "Cargar un ejemplo")!.click(); done(pick.value); }));
  });
  expect(await both()).toBe("bearing_capacity");
  await expect(page).toHaveURL(/calc=bearing_capacity/);
  await expect(page.getByLabel("Ancho B")).not.toHaveValue("");
  await page.goBack();
  await expect(page.locator("#calc")).toHaveValue("beam");
});