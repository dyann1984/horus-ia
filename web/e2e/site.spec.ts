import { expect, test, type Page } from "@playwright/test";

/** Everything here talks to the real API and the real engine: no response is mocked, except where a test cuts the network. */
const PAGES = ["/", "/command-center", "/lab", "/agents", "/arena", "/admin"];
const shots = process.env.SHOTS;

const wide = (page: Page) => page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);

for (const path of PAGES)
  test(`${path} loads without errors or sideways scroll`, async ({ page }, info) => {
    const errors: string[] = [];
    page.on("console", (m) => m.type() === "error" && errors.push(m.text()));
    page.on("pageerror", (e) => errors.push(e.message));
    await page.goto(path);
    await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
    await expect(page.getByText(/Consultando el motor|Calculando la viga|Ejecutando la/)).toHaveCount(0, { timeout: 30_000 });
    expect(await wide(page)).toBeLessThanOrEqual(0);
    if (shots) { await page.waitForTimeout(500); await page.screenshot({ path: `${shots}/${info.project.name}${path.replace("/", "-")}.png`, fullPage: true }); }
    expect(errors).toEqual([]);
  });

test("the first screen recalculates when the load moves", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByText("37.5 kN·m")).toBeVisible({ timeout: 30_000 });
  await page.getByLabel(/Mueve la carga/).fill("3");
  // superposition at midspan: wL²/8 + PL/4 = 54 + 27
  await expect(page.getByText("81 kN·m")).toBeVisible();
});

test("a calculation from the form, its checks and its downloads", async ({ page }, info) => {
  await page.goto("/lab?calc=beam");
  await page.getByLabel("Fuerza P").fill("36 kN");
  await page.getByRole("button", { name: "Calcular", exact: true }).click();
  const result = page.getByRole("article", { name: "Resultado: Viga" });
  await expect(result.getByText("-72 kN·m", { exact: true }).first()).toBeVisible();
  await expect(result.getByText("Fórmulas y unidades")).toBeVisible();
  if (shots) await page.screenshot({ path: `${shots}/${info.project.name}-result.png`, fullPage: true });
  expect(await wide(page)).toBeLessThanOrEqual(0);
  for (const [name, file] of [["Descargar Word", "horus-beam.docx"], ["Descargar CSV", "horus-beam.csv"], ["Descargar JSON", "horus-beam.json"]]) {
    const wait = page.waitForEvent("download");
    await result.getByRole("button", { name }).click();
    expect((await wait).suggestedFilename()).toBe(file);
  }
  await page.reload();
  await page.getByRole("button", { name: /^Viga/ }).first().click();
  await expect(result.getByText("-72 kN·m", { exact: true }).first()).toBeVisible();
});

test("every calculator solves its example", async ({ page }, info) => {
  test.skip(info.project.name === "phone", "same code on every width");
  await page.goto("/lab");
  await expect(page.getByLabel("Calculadora").locator("option")).toHaveCount(27);
  const ids = await page.getByLabel("Calculadora").locator("option").evaluateAll((o) => o.map((x) => (x as HTMLOptionElement).value));
  for (const id of ids) {
    await page.getByLabel("Calculadora").selectOption(id);
    await expect(page).toHaveURL(new RegExp(`calc=${id}$`));
    await page.getByRole("button", { name: "Calcular", exact: true }).click();
    await expect(page.getByRole("article"), id).toBeVisible();
    await expect(page.getByRole("article").getByText("AEGIS rechaza"), id).toHaveCount(0);
  }
});

test("a wrong unit is explained and leaves no old result", async ({ page }) => {
  await page.goto("/lab?calc=beam");
  await page.getByLabel("Longitud L").fill("8 kg");
  await page.getByRole("button", { name: "Calcular", exact: true }).click();
  await expect(page.getByRole("alert").filter({ hasText: "L" })).toBeVisible();
  await expect(page.getByRole("article")).toHaveCount(0);
});

test("without a model the chat says so and offers the right calculator", async ({ page }) => {
  await page.goto("/lab?modo=conversar");
  await page.getByLabel("Tu problema").fill("Caída de tensión de un alimentador trifásico de 400 V");
  await page.getByRole("button", { name: "Enviar" }).click();
  await expect(page.getByText("Respuesta sin modelo")).toBeVisible();
  await page.getByRole("button", { name: "Abrir Caída de tensión" }).click();
  await expect(page.getByLabel("Calculadora")).toHaveValue("voltage_drop");
});

test("documents are searched and cited", async ({ page }) => {
  await page.goto("/lab?modo=documentos");
  await page.locator("#doc-files").setInputFiles({ name: "memoria.txt", mimeType: "text/plain", buffer: Buffer.from("La viga V-1 tiene una luz de 6 m.\nSe aplica ASTM A992.") });
  await page.getByLabel("Qué buscas").fill("luz de la viga");
  await page.getByRole("button", { name: "Buscar" }).click();
  await expect(page.getByText(/memoria\.txt, líneas/)).toBeVisible();
  await page.getByLabel("Una norma o cláusula exacta").check();
  await page.getByLabel("Qué buscas").fill("ASTM A992");
  await page.getByRole("button", { name: "Buscar" }).click();
  await expect(page.getByText(/memoria\.txt, líneas/)).toBeVisible();
  await page.getByLabel("Qué buscas").fill("ISO 9001");
  await page.getByRole("button", { name: "Buscar" }).click();
  await expect(page.getByText("No aparece en los documentos")).toBeVisible();
});

test("the arena measures the engine live", async ({ page }) => {
  await page.goto("/arena");
  await page.getByRole("button", { name: "Ejecutar medición" }).click();
  await expect(page.getByText("135 de 135 exactos, 135 errores detectados y 0 falsas alarmas")).toBeVisible({ timeout: 55_000 });
});

test("the network shows who would work on a problem", async ({ page }) => {
  await page.goto("/agents");
  await page.getByLabel("¿Quién atendería este problema?").fill("caída de tensión de un alimentador trifásico");
  await page.getByRole("button", { name: "Mostrar agentes" }).click();
  await expect(page.getByRole("heading", { name: "TESLA" })).toBeVisible();
});

test("admin stays closed without the operator token", async ({ page }) => {
  await page.goto("/admin");
  await page.getByLabel("Token de operador").fill("not-the-token-not-the-token");
  await page.getByRole("button", { name: "Entrar" }).click();
  await expect(page.getByText("necesita el token de operador")).toBeVisible();
});

test("a lost connection is explained and can be retried", async ({ page }) => {
  await page.route("**/api/evidence", (r) => r.abort());
  await page.goto("/arena");
  await expect(page.getByText("No hay conexión con el motor")).toBeVisible();
  await page.unroute("**/api/evidence");
  await page.getByRole("button", { name: "Reintentar" }).click();
  await expect(page.getByRole("heading", { name: "El motor, versión por versión" })).toBeVisible();
});
