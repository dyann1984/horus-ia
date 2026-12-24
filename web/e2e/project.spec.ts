import { expect, test, type Page } from "@playwright/test";

/** The whole life of a project against the real engine: nothing is mocked except where a test cuts the network. */
const TEXT = "Casa de 100 m² con 2 recámaras en Puebla, terreno de 9 x 18 m, presupuesto de 1.2 millones";
const wide = (page: Page) => page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
const tab = (page: Page, name: string) => page.getByRole("tab", { name, exact: true }).click();

async function start(page: Page) {
  await page.goto("/projects/new");
  await page.getByLabel("Describe la obra con tus palabras").fill(TEXT);
  await page.getByRole("button", { name: "Leer encargo" }).click();
  await page.getByRole("button", { name: "Calcular proyecto" }).click();
  await page.waitForURL(/\/projects\/[0-9a-f-]{36}/, { timeout: 30_000 });
  await expect(page.getByRole("heading", { level: 1, name: "Vivienda de 100 m², Puebla" })).toBeVisible();
}

test("a sentence becomes a project that can be changed, compared, followed and kept", async ({ page }) => {
  test.setTimeout(120_000);
  const errors: string[] = [];
  page.on("console", (m) => m.type() === "error" && errors.push(m.text()));
  page.on("pageerror", (e) => errors.push(e.message));
  await start(page);
  await expect(page.getByRole("img", { name: /Modelo estructural/ })).toBeVisible();
  for (const name of ["Modelo y planta", "Cálculos", "Presupuesto", "Programa", "Especialistas", "Escenarios", "Entregables", "Editar"]) { await tab(page, name); expect(await wide(page), name).toBeLessThanOrEqual(0); }

  // another version, with a price of the visitor and one more storey
  await page.getByLabel("Tu precio de Cemento gris CPC 30R").fill("300");
  await page.getByLabel(/^Niveles/).fill("2");
  await expect(page.getByText(/^Cambios: .*Niveles.*Precios|^Cambios: .*Precios.*Niveles/)).toBeVisible();
  await page.getByRole("button", { name: "Calcular nueva versión" }).click();
  await expect(page.getByText(/Versión 2,/)).toBeVisible({ timeout: 30_000 });
  await tab(page, "Presupuesto");
  await expect(page.getByText("Precio que escribiste").first()).toBeVisible();

  // real progress, weighted by cost
  await tab(page, "Programa");
  await page.getByLabel("Avance de Preliminares y excavación").fill("100");
  await expect(page.getByText("Avance ponderado por costo")).toBeVisible();
  await expect(page.getByText("Obra ejecutada por $0", { exact: true })).toHaveCount(0);

  // the network only shows what ran
  await tab(page, "Especialistas");
  await expect(page.getByText(/^17 de 17 tareas/)).toBeVisible();
  await page.getByRole("button", { name: /^MIDAS: Calcula precios/ }).click();
  await expect(page.getByRole("heading", { name: "MIDAS" })).toBeVisible();
  await expect(page.getByText("Cálculos revisados por AEGIS")).toBeVisible();

  // what V9 adds, from the same run
  await tab(page, "Modelo y planta");
  for (const name of ["Fachadas", "Cortes"]) await expect(page.getByRole("img", { name, exact: true })).toBeVisible();
  await tab(page, "Cálculos");
  await expect(page.getByRole("img", { name: "Diagrama unifilar" })).toBeVisible();
  await tab(page, "Presupuesto");
  await expect(page.getByText(/^La semana de mayor gasto es la \d+/)).toBeVisible();
  expect(await wide(page)).toBeLessThanOrEqual(0);

  await tab(page, "Generadores"); // every item measured line by line, against the same budget
  await expect(page.getByText(/^(\d+) conceptos, \d+ renglones, \1 coinciden con el presupuesto$/)).toBeVisible();
  await page.locator("summary", { hasText: "Excavación" }).first().click();
  await expect(page.getByRole("columnheader", { name: "Parcial" }).first()).toBeVisible();
  expect(await wide(page)).toBeLessThanOrEqual(0);
  await tab(page, "Riesgos");
  await expect(page.getByRole("img", { name: /^Matriz de \d+ riesgos/ })).toBeVisible();
  await expect(page.getByText("Revisión estructural pendiente")).toBeVisible();
  expect(await wide(page)).toBeLessThanOrEqual(0);

  // files, checked by the server and compared here by their hash
  await tab(page, "Entregables");
  for (const [name, ext, kind = ""] of [["Memoria de cálculo", "pdf"], ["Expediente técnico", "docx"], ["Presupuesto con fórmulas", "xlsx"], ["Planta para CAD", "dxf", "planta-"], ["Generadores de obra", "pdf", "generadores-"], ["Generadores en tabla", "csv", "generadores-"], ["Matriz de riesgos", "svg", "riesgos-"], ["Datos completos", "json"], ["Paquete completo", "zip"]]) {
    const wait = page.waitForEvent("download");
    await page.getByRole("button", { name: `Descargar ${name}` }).click();
    expect((await wait).suggestedFilename()).toBe(`horus-vivienda-de-100-m2-puebla-${kind}v2.${ext}`);
    await expect(page.getByText(/Documento verificado por OSIRIS y AEGIS: (\d) de \1 /)).toBeVisible();
  }
  await page.getByRole("button", { name: "Restaurar" }).click();
  await expect(page.getByText(/Versión 3,/)).toBeVisible({ timeout: 30_000 });

  await page.reload(); // it is still in this browser
  await expect(page.getByText(/Versión 3,/)).toBeVisible();
  await page.goto("/command-center");
  await expect(page.getByRole("link", { name: "Vivienda de 100 m², Puebla" }).first()).toBeVisible();
  await expect(page.getByText("horus-vivienda-de-100-m2-puebla-v2.zip")).toBeVisible();
  expect(errors).toEqual([]);
});

test("Scenario Lab compares complete runs and the best one can be adopted", async ({ page }) => {
  test.setTimeout(90_000);
  await start(page);
  await page.goto("/scenarios");
  await page.getByRole("button", { name: "Losa maciza", exact: true }).click();
  await expect(page.getByRole("columnheader", { name: /Losa maciza/ })).toBeVisible({ timeout: 20_000 });
  for (const [name, ext] of [["Comparación en PDF", "pdf"], ["Comparación en Excel", "xlsx"]]) {
    const wait = page.waitForEvent("download");
    await page.getByRole("button", { name }).click();
    expect((await wait).suggestedFilename()).toBe(`horus-vivienda-de-100-m2-puebla-escenarios.${ext}`);
    await expect(page.getByText(/Documento verificado por OSIRIS y AEGIS: (\d) de \1 /)).toBeVisible();
  }
  await page.getByRole("button", { name: "Buscar", exact: true }).click();
  await page.getByRole("button", { name: /^Menor plazo/ }).click({ timeout: 40_000 });
  await page.getByRole("button", { name: "Usar en el proyecto" }).first().click();
  await expect(page.getByRole("button", { name: /^Menor plazo/ })).toHaveCount(0, { timeout: 20_000 });
  await page.getByRole("link", { name: "Abrir proyecto" }).click();
  await expect(page.getByText(/Versión 2,/)).toBeVisible();
  expect(await wide(page)).toBeLessThanOrEqual(0);
});

test("a saved file opens as the same project, and another file does not", async ({ page }) => {
  await start(page);
  const total = await page.locator("dd").first().innerText();
  await page.goto("/projects");
  const wait = page.waitForEvent("download");
  await page.getByRole("button", { name: /^Respaldar/ }).click();
  const path = await (await wait).path();
  const input = page.getByLabel("Archivo de proyecto");
  await input.setInputFiles({ name: "x.json", mimeType: "application/json", buffer: Buffer.from('{"a":1}') });
  await expect(page.getByText("Ese archivo no es un proyecto de HORUS.")).toBeVisible();
  await input.setInputFiles({ name: "p.json", mimeType: "application/json", buffer: (await import("node:fs")).readFileSync(path) });
  await page.waitForURL(/\/projects\/[0-9a-f-]{36}/, { timeout: 30_000 });
  await expect(page.locator("dd").first()).toHaveText(total);
});

test("the demonstration opens from the welcome page and says what it is", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("heading", { level: 1, name: "De una idea a un proyecto de ingeniería verificable" })).toBeVisible();
  await page.getByRole("button", { name: "Abrir demostración" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "Casa Tecámac (demostración)" })).toBeVisible({ timeout: 30_000 });
  await page.goto("/projects");
  await expect(page.getByText("Demostración", { exact: true })).toBeVisible();
  await page.goto("/command-center");
  await expect(page.getByText("El proyecto demostrativo no cuenta en estos totales.")).toBeVisible();
});

test("a building HORUS cannot do is refused, and a cut connection is explained", async ({ page }) => {
  await page.goto("/projects/new");
  await page.getByLabel("Describe la obra con tus palabras").fill("Diseña un puente de 80 metros");
  await page.getByRole("button", { name: "Leer encargo" }).click();
  await expect(page.getByText(/todavía cubre solo vivienda/)).toBeVisible();
  await page.getByLabel("Describe la obra con tus palabras").fill(TEXT);
  await page.getByRole("button", { name: "Leer de nuevo" }).click();
  await page.route("**/api/project/run", (r) => r.abort());
  await page.getByRole("button", { name: "Calcular proyecto" }).click();
  await expect(page.getByText(/No hay conexión con el motor/)).toBeVisible();
  await page.goto("/projects");
  await expect(page.getByText("Todavía no hay proyectos en este navegador.")).toBeVisible();
});

test("the light mode is kept", async ({ page }, info) => {
  await page.goto("/projects");
  const menu = async () => { if (info.project.name === "phone") await page.getByRole("button", { name: "Abrir menú" }).click(); };
  const before = await page.evaluate(() => document.documentElement.dataset.theme);
  await menu();
  await page.getByRole("button", { name: /^Modo (claro|oscuro)$/ }).click();
  await page.reload();
  expect(await page.evaluate(() => document.documentElement.dataset.theme)).toBe(before === "light" ? "dark" : "light");
});

test("a project started before the saved ones finish loading is not lost", async ({ page }) => {
  await page.addInitScript(() => { // a slow disk: the first reading of IndexedDB ends 2.5 s late
    const open = IDBDatabase.prototype.transaction;
    IDBDatabase.prototype.transaction = function (...a: Parameters<typeof open>) {
      const t = open.apply(this, a);
      if (a[1] === "readonly") Object.defineProperty(t, "oncomplete", { set(f) { t.addEventListener("complete", (e) => setTimeout(() => f(e), 2500)); } });
      return t;
    };
  });
  await page.route("**/api/project/run", async (r) => { await new Promise((ok) => setTimeout(ok, 4000)); await r.continue(); }); // the reading ends while it calculates
  await page.goto("/");
  await page.getByRole("button", { name: "Abrir demostración" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "Casa Tecámac (demostración)" })).toBeVisible({ timeout: 15_000 });
  await page.reload();
  await expect(page.getByRole("heading", { level: 1, name: "Casa Tecámac (demostración)" })).toBeVisible({ timeout: 15_000 });
  await page.goto("/projects/new");
  await page.getByRole("button", { name: /^Vivienda económica de 60/ }).click();
  await page.getByRole("button", { name: "Leer encargo" }).click();
  await page.getByRole("button", { name: "Calcular proyecto" }).click();
  await page.waitForURL(/\/projects\/[0-9a-f-]{36}/, { timeout: 15_000 });
  await expect(page.getByText(/Versión 1,/)).toBeVisible();
  await page.goto("/projects");
  await expect(page.getByRole("link", { name: /Casa Tecámac/ }).first()).toBeVisible();
  await expect(page.getByRole("link", { name: /Vivienda de 60/ }).first()).toBeVisible();
});
