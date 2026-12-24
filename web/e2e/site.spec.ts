import { expect, test, type Page } from "@playwright/test";

/** Everything here talks to the real API and the real engine: no response is mocked, except where a test cuts the network. */
const PAGES = ["/", "/consulta", "/projects", "/projects/new", "/scenarios", "/spaces", "/spaces/engineering", "/spaces/math", "/spaces/evaluation", "/spaces/reports", "/network", "/command-center", "/lab", "/arena", "/admin"];
const shots = process.env.SHOTS;
const BEAM = "Una viga simplemente apoyada de 6 m lleva 12 kN/m. ¿Cuál es el momento máximo?";

const wide = (page: Page) => page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
const shot = async (page: Page, name: string, fullPage = true) => { if (shots) { await page.waitForTimeout(500); await page.screenshot({ path: `${shots}/${name}.png`, fullPage }); } };
const ask = async (page: Page, text: string) => {
  await page.getByLabel("Escribe a HORUS").fill(text);
  await page.getByRole("button", { name: "Enviar" }).click();
};

for (const path of PAGES)
  test(`${path} loads without errors or sideways scroll`, async ({ page }, info) => {
    const errors: string[] = [];
    page.on("console", (m) => m.type() === "error" && errors.push(m.text()));
    page.on("pageerror", (e) => errors.push(e.message));
    await page.goto(path);
    await expect(page.getByRole("heading", { level: 1 })).toBeVisible({ timeout: 30_000 });
    await expect(page.getByText(/Consultando el motor|Ejecutando la comprobación/)).toHaveCount(0, { timeout: 30_000 });
    expect(await wide(page)).toBeLessThanOrEqual(0);
    await shot(page, `${info.project.name}${path.replaceAll("/", "-")}`);
    expect(errors).toEqual([]);
  });

test("a beam written in words is solved, checked, kept and exported", async ({ page }, info) => {
  await page.goto("/consulta");
  await ask(page, BEAM);
  const reply = page.getByRole("article", { name: "Respuesta de HORUS" });
  await expect(reply.getByText("54 kN·m").first()).toBeVisible({ timeout: 30_000 });
  await expect(reply.getByText("Rastreada:")).toBeVisible();
  await expect(reply.getByText("Este servidor no tiene ahora un modelo")).toBeVisible();
  await expect(reply.getByLabel("Las seis comprobaciones de AEGIS")).toBeVisible();
  await expect(reply.getByRole("img", { name: /Viga de 6 m/ })).toBeVisible();
  expect(await wide(page)).toBeLessThanOrEqual(0);
  await shot(page, `${info.project.name}-reply`);
  for (const [name, file] of [["Informe Word", "horus-informe.docx"], ["Excel", "horus-informe.xlsx"]]) {
    const wait = page.waitForEvent("download");
    await page.getByRole("button", { name, exact: true }).click();
    expect((await wait).suggestedFilename()).toBe(file);
  }
  await page.reload(); // the conversation is still in this browser
  if (info.project.name === "phone") await page.getByRole("button", { name: "Abrir menú" }).click();
  await page.getByRole("button", { name: /^Una viga simplemente apoyada/ }).click();
  await expect(reply.getByText("54 kN·m").first()).toBeVisible();
  if (info.project.name === "phone") await page.getByRole("button", { name: "Abrir menú" }).click();
  await page.getByRole("button", { name: /^Borrar Una viga/ }).click();
  await page.getByRole("button", { name: "Borrar", exact: true }).click();
  await expect(page.getByText("Aquí quedarán tus conversaciones.").first()).toBeVisible();
});

test("a function is drawn in the conversation", async ({ page }, info) => {
  await page.goto("/consulta");
  await ask(page, "Grafica x^2 - 4 entre -5 y 5");
  await expect(page.getByRole("img", { name: /Gráfica de x\^2 - 4/ })).toBeVisible({ timeout: 30_000 });
  await expect(page.getByText("-2; 2")).toBeVisible();
  await shot(page, `${info.project.name}-curve`);
});

test("a problem HORUS cannot read gets the calculator that fits, inside the reply", async ({ page }) => {
  await page.goto("/consulta");
  await ask(page, "Caída de tensión de un alimentador trifásico de 400 V");
  await page.getByRole("button", { name: "Caída de tensión", exact: true }).click();
  // the form is empty: HORUS never answers a real problem with example data
  await expect(page.getByLabel("Tensión V", { exact: true })).toHaveValue("");
  await page.getByRole("button", { name: "Calcular", exact: true }).click();
  await expect(page.getByRole("article", { name: "Resultado: Caída de tensión" })).toHaveCount(0);
  const form = page.locator("form").filter({ has: page.getByRole("button", { name: "Calcular", exact: true }) });
  const values = ["400 V", "80 m", "150 A", "0.8", "0.32 ohm/km", "0.08 ohm/km", "3"];
  await expect(form.locator("input")).toHaveCount(values.length);
  for (const [i, v] of values.entries()) await form.locator("input").nth(i).fill(v);
  await page.getByRole("button", { name: "Calcular", exact: true }).click();
  await expect(page.getByRole("article", { name: "Resultado: Caída de tensión" })).toBeVisible();
});

test("specialists can be chosen by hand", async ({ page }, info) => {
  await page.goto("/consulta");
  await page.getByRole("button", { name: /Automático/ }).click();
  await page.getByText("MIDAS", { exact: true }).last().click();
  await expect(page.getByRole("button", { name: /1 elegido/ })).toBeVisible();
  await shot(page, `${info.project.name}-team`, false);
  await ask(page, "Analiza el costo de una viga");
  await expect(page.getByText("Sin cálculo que comprobar todavía.")).toBeVisible({ timeout: 30_000 });
  await page.goto("/network");
  await page.getByRole("tab", { name: "Trabajo en consultas" }).click();
  await expect(page.getByText("Toma tu selección")).toBeVisible({ timeout: 30_000 });
});

test("an attached document is searched and cited", async ({ page }, info) => {
  await page.goto("/consulta");
  await page.locator("#chat-files").setInputFiles({ name: "memoria.txt", mimeType: "text/plain", buffer: Buffer.from("La viga V-1 tiene una luz de 6 m.\nSe aplica ASTM A992.") });
  await ask(page, "¿Cuál es la luz de la viga V-1?");
  await expect(page.getByText(/memoria\.txt, líneas/).first()).toBeVisible({ timeout: 30_000 });
  await shot(page, `${info.project.name}-sources`);
});

test("the network runs a problem and repeats its recorded events", async ({ page }, info) => {
  await page.goto("/network");
  await page.getByRole("tab", { name: "Trabajo en consultas" }).click();
  await page.getByLabel("Problema para la red").fill(BEAM);
  await page.getByRole("button", { name: "Ejecutar", exact: true }).click();
  await expect(page.getByText("Rastrea las cantidades")).toBeVisible({ timeout: 30_000 });
  await expect(page.getByRole("button", { name: /^ATLAS, terminó/ })).toBeVisible();
  await page.getByRole("button", { name: /^AEGIS/ }).click();
  await expect(page.getByRole("heading", { name: "AEGIS" })).toBeVisible();
  await shot(page, `${info.project.name}-network-run`);
  await page.getByRole("button", { name: "Repetir" }).click();
  await expect(page.getByText("Son los eventos guardados")).toBeVisible();
  await expect(page.getByText("Rastrea las cantidades")).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Repetir" })).toBeEnabled({ timeout: 20_000 });
});

test("a declared value is checked against the engine", async ({ page }) => {
  await page.goto("/spaces/evaluation");
  await page.getByLabel("Fases").fill("3");
  await page.getByLabel("Tensión V", { exact: true }).fill("400 V");
  await page.getByLabel("Corriente I", { exact: true }).fill("50 A");
  await page.getByLabel("Factor de potencia").fill("0.9");
  await page.getByRole("button", { name: "Continuar" }).click();
  await page.locator("#c-P").fill("1 kW");
  await page.getByRole("button", { name: "Contrastar" }).click();
  await expect(page.getByText("AEGIS rechaza este resultado")).toBeVisible();
});

test("a workspace opens a conversation of its own", async ({ page }) => {
  await page.goto("/spaces/math");
  await page.getByRole("button", { name: "Estudiar función" }).click();
  await expect(page.getByRole("img", { name: /Gráfica de/ })).toBeVisible();
  await page.getByRole("button", { name: "Abrir conversación" }).click();
  await expect(page.getByLabel("Módulo de trabajo")).toHaveValue("math");
});

test("the command center shows measured figures", async ({ page }) => {
  await page.goto("/command-center");
  await expect(page.getByText("27 de 27 calculadoras respondieron bien")).toBeVisible({ timeout: 30_000 });
  await expect(page.getByText("GET /api/status")).toBeVisible();
});

test("a calculation from the form, its checks and its downloads", async ({ page }) => {
  await page.goto("/lab?calc=beam");
  await expect(page.getByLabel("Longitud L")).toHaveValue(""); // nothing is filled in until somebody asks for the example
  await page.getByRole("button", { name: "Cargar un ejemplo" }).click();
  await expect(page.getByText("Datos de ejemplo.")).toBeVisible();
  await page.getByLabel("Fuerza P").fill("36 kN");
  await page.getByRole("button", { name: "Calcular", exact: true }).click();
  const result = page.getByRole("article", { name: "Resultado: Viga" });
  await expect(result.getByText("-72 kN·m", { exact: true }).first()).toBeVisible();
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

test("a unit price shows where the money goes, how it moves and a verified workbook", async ({ page }, info) => {
  await page.goto("/lab?calc=apu_matrix");
  await page.getByRole("button", { name: "Cargar un ejemplo" }).click();
  await page.getByRole("button", { name: "Calcular", exact: true }).click();
  const result = page.getByRole("article", { name: /^Resultado/ });
  await expect(result.getByRole("region", { name: "Distribución de costos" }).getByRole("listitem").first()).toBeVisible();
  await expect(result.getByRole("region", { name: "Sensibilidad de precios" }).getByRole("row")).not.toHaveCount(1);
  expect(await wide(page)).toBeLessThanOrEqual(0);
  await page.screenshot({ path: info.outputPath("apu.png"), fullPage: true });
  for (const [name, file] of [["Descargar Excel", "horus-apu_matrix.xlsx"], ["Descargar Word", "horus-apu_matrix.docx"]]) {
    const wait = page.waitForEvent("download");
    await result.getByRole("button", { name }).click();
    expect((await wait).suggestedFilename()).toBe(file);
    await expect(result.getByText(/verificado por OSIRIS y AEGIS: (\d) de \1 /)).toBeVisible();
  }
});

test("every calculator solves its example", async ({ page }, info) => {
  test.skip(info.project.name === "phone", "same code on every width");
  await page.goto("/lab");
  await expect(page.getByLabel("Calculadora").locator("option")).toHaveCount(27);
  const ids = await page.getByLabel("Calculadora").locator("option").evaluateAll((o) => o.map((x) => (x as HTMLOptionElement).value));
  for (const id of ids) {
    await page.getByLabel("Calculadora").selectOption(id);
    await expect(page).toHaveURL(new RegExp(`calc=${id}$`));
    await page.getByRole("button", { name: "Cargar un ejemplo" }).click();
    await page.getByRole("button", { name: "Calcular", exact: true }).click();
    await expect(page.getByRole("article"), id).toBeVisible();
    await expect(page.getByRole("article").getByText("AEGIS rechaza"), id).toHaveCount(0);
  }
});

test("a wrong unit is explained and leaves no old result", async ({ page }) => {
  await page.goto("/lab?calc=beam");
  await page.getByRole("button", { name: "Cargar un ejemplo" }).click();
  await page.getByLabel("Longitud L").fill("8 kg");
  await page.getByRole("button", { name: "Calcular", exact: true }).click();
  await expect(page.getByRole("alert").filter({ hasText: "L" })).toBeVisible();
  await expect(page.getByRole("article")).toHaveCount(0);
});

test("documents are searched and cited in the laboratory", async ({ page }) => {
  await page.goto("/lab?modo=documentos");
  await page.locator("#doc-files").setInputFiles({ name: "memoria.txt", mimeType: "text/plain", buffer: Buffer.from("La viga V-1 tiene una luz de 6 m.\nSe aplica ASTM A992.") });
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

test("access explains what is missing and refuses a wrong code", async ({ page }, info) => {
  await page.goto("/");
  if (info.project.name === "phone") await page.getByRole("button", { name: "Abrir menú" }).click();
  await page.getByRole("button", { name: "Acceso" }).click();
  const box = page.getByRole("dialog");
  await box.getByLabel("Código", { exact: true }).fill("not-a-code-not-a-code-xx");
  await box.getByRole("button", { name: "Usar" }).click();
  await expect(box.getByRole("alert")).toBeVisible();
  await shot(page, `${info.project.name}-access`, false);
});

test("admin stays closed without the operator token", async ({ page }) => {
  await page.goto("/admin");
  await page.getByLabel("Token de operador").fill("not-the-token-not-the-token");
  await page.getByRole("button", { name: "Entrar" }).click();
  await expect(page.getByText("necesita el token de operador")).toBeVisible();
});

test("a lost connection is explained in the conversation and can be retried", async ({ page }) => {
  await page.goto("/consulta");
  await page.route("**/api/chat", (r) => r.abort());
  await ask(page, BEAM);
  await expect(page.getByText("No hay conexión con el motor")).toBeVisible();
  await page.unroute("**/api/chat");
  await page.getByRole("button", { name: "Reintentar" }).click();
  await expect(page.getByText("Rastreada:")).toBeVisible({ timeout: 30_000 });
});
