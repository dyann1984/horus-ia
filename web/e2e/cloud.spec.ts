import { expect, test, type Browser, type Page } from "@playwright/test";

/** Two devices, one account. Needs the API with accounts (tests/cloud_api.py and e2e/supabase.mjs): CLOUD_URL says where. */
const URL_ = process.env.CLOUD_URL;
test.skip(!URL_, "needs CLOUD_URL");

const device = async (browser: Browser, who?: string) => { const c = await browser.newContext({ baseURL: URL_, locale: "es-MX" }), page = await c.newPage(); await page.goto("/projects"); if (who) await enter(page, who); return page; };
async function enter(page: Page, who: string) {
  if (await page.getByRole("button", { name: "Abrir menú" }).isVisible()) await page.getByRole("button", { name: "Abrir menú" }).click();
  await page.getByRole("button", { name: "Acceso", exact: true }).click();
  await page.getByLabel("Correo").fill(who);
  await page.getByLabel(/^Contraseña/).fill("correct-horse");
  await page.getByRole("dialog").getByRole("button", { name: "Entrar", exact: true }).click();
  await expect(page.getByRole("dialog").getByText(who)).toBeVisible();
  await page.getByRole("dialog").getByRole("button", { name: "Cerrar" }).click();
}
async function make(page: Page, area: number) {
  await page.goto("/projects/new");
  await page.getByLabel("Describe la obra con tus palabras").fill(`Casa de ${area} m² con 2 recámaras en Puebla`);
  await page.getByRole("button", { name: "Leer encargo" }).click();
  await page.getByRole("button", { name: "Calcular proyecto" }).click();
  await page.waitForURL(/\/projects\/[0-9a-f-]{36}/, { timeout: 30_000 });
  return new URL(page.url()).pathname;
}
const total = (page: Page) => page.locator("header dl dd").first().innerText();
const saved = (page: Page) => expect(page.getByText("Guardado en tu cuenta")).toBeVisible({ timeout: 15_000 });
async function storeys(page: Page) {
  await page.getByRole("tab", { name: "Editar", exact: true }).click();
  await page.getByLabel(/^Niveles/).fill("2");
  await page.getByRole("button", { name: "Calcular nueva versión" }).click();
  await expect(page.getByText(/Versión 2,/)).toBeVisible({ timeout: 30_000 });
}
async function progress(page: Page, value: string) {
  await page.getByRole("tab", { name: "Programa", exact: true }).click();
  await page.getByLabel("Avance de Preliminares y excavación").fill(value);
}

test("a project made on one device opens on another with the same total, and nobody else sees it", async ({ browser }) => {
  test.setTimeout(120_000);
  const one = await device(browser, "ana@example.com"), path = await make(one, 101);
  await saved(one);
  const cost = await total(one);
  const two = await device(browser, "ana@example.com");
  await expect(two.getByRole("link", { name: /Vivienda de 101 m²/ }).first()).toBeVisible();
  await two.goto(path);
  await expect(two.getByRole("heading", { level: 1, name: "Vivienda de 101 m², Puebla" })).toBeVisible();
  await expect(two.getByText("Costo sin IVA")).toBeVisible({ timeout: 30_000 });
  expect(await total(two)).toBe(cost);
  const other = await device(browser, "luis@example.com");
  await other.goto(path);
  await expect(other.getByRole("heading", { level: 1, name: "Proyecto no encontrado" })).toBeVisible();
  expect((await other.request.get(`${URL_}/api/account${path}`)).status()).toBe(404);
  // deleted on the second device: the first one keeps its copy and says so
  await two.getByRole("button", { name: "Borrar", exact: true }).click();
  await two.getByRole("button", { name: "Borrar proyecto" }).click();
  await two.waitForURL(/\/projects$/);
  await one.reload();
  await expect(one.getByText(/Se borró de tu cuenta en otro equipo/)).toBeVisible();
});

test("without a connection the work continues, and two different changes are both kept", async ({ browser }) => {
  test.setTimeout(150_000);
  const one = await device(browser, "ana@example.com"), path = await make(one, 102);
  await saved(one);
  const two = await device(browser, "ana@example.com");
  await two.goto(path);
  await expect(two.getByText("Costo sin IVA")).toBeVisible({ timeout: 30_000 });
  await one.context().setOffline(true);
  await progress(one, "40");
  await expect(one.getByText(/Se enviará a tu cuenta cuando haya conexión/)).toBeVisible({ timeout: 15_000 });
  await storeys(two);
  await saved(two);
  await one.context().setOffline(false);
  await expect(one.getByRole("heading", { name: "Este proyecto cambió en dos equipos" })).toBeVisible({ timeout: 20_000 });
  expect(await one.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth)).toBeLessThanOrEqual(0);
  await one.getByRole("button", { name: "Conservar las dos" }).click();
  await expect(one.getByText(/Versión 2,/)).toBeVisible({ timeout: 30_000 });
  await one.goto("/projects");
  await expect(one.getByRole("link", { name: /^Vivienda de 102 m², Puebla/ }).first()).toBeVisible();
  await one.getByRole("listitem").getByRole("link", { name: /102 m², Puebla \(copia\)/ }).last().click();
  await one.getByRole("tab", { name: "Programa", exact: true }).click();
  await expect(one.getByLabel("Avance de Preliminares y excavación")).toHaveValue("40");
});

test("what was made before signing in goes to the account only when asked, and signing out empties the browser", async ({ browser }) => {
  test.setTimeout(120_000);
  const page = await device(browser), path = await make(page, 103);
  await enter(page, "luis@example.com");
  await expect(page.getByText("Solo en este navegador")).toBeVisible();
  await page.getByRole("button", { name: "Guardar en mi cuenta" }).click();
  await saved(page);
  if (await page.getByRole("button", { name: "Abrir menú" }).isVisible()) await page.getByRole("button", { name: "Abrir menú" }).click();
  await page.getByRole("button", { name: "luis@example.com" }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Salir" }).click();
  await expect(page.getByRole("dialog").getByLabel("Correo")).toBeVisible();
  await page.goto(path);
  await expect(page.getByRole("heading", { level: 1, name: "Proyecto no encontrado" })).toBeVisible();
});
