import { expect, test, type Page } from "@playwright/test";

/** AMON against the real engine and without a language model: it proposes, and only the person changes the project. */
async function open(page: Page, lang = "es") {
  await page.addInitScript((l) => localStorage.setItem("horus-lang", l), lang);
  await page.goto("/projects");
  await page.getByRole("button", { name: lang === "es" ? "Proyecto demostrativo" : "Demonstration project" }).click();
  await page.waitForURL(/\/projects\/[0-9a-f-]{36}/, { timeout: 30_000 });
  await page.getByRole("tab", { name: "AMON", exact: true }).click();
}
const cost = (page: Page) => page.locator("header dl dd").first().innerText();

test("a change is proposed with before and after, and only accepting it makes a version", async ({ page }) => {
  test.setTimeout(90_000);
  await open(page);
  const before = await cost(page), version = await page.getByText(/Versión \d+,/).first().innerText();
  await page.getByLabel("Escribe a AMON").fill("agrega un baño");
  await page.getByRole("button", { name: "Enviar" }).click();
  const card = page.getByRole("region", { name: /baños$/ });
  await expect(card.getByRole("button", { name: "Aceptar" })).toBeVisible({ timeout: 20_000 });
  await expect(page.getByText(/No he cambiado nada/)).toBeVisible();
  expect(await cost(page)).toBe(before);
  expect(await page.getByText(/Versión \d+,/).first().innerText()).toBe(version);
  expect(await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth)).toBeLessThanOrEqual(0);
  const promised = (await card.locator("tbody tr").first().locator("td").nth(1).innerText()).split("\n")[0].match(/\$[\d,]+/)![0];
  await page.getByLabel("Escribe a AMON").fill("sí, acéptalo"); // words do not accept anything
  await page.getByRole("button", { name: "Enviar" }).click();
  await expect(page.getByText(/usa el botón «Aceptar»/)).toBeVisible();
  expect(await cost(page)).toBe(before);
  await card.getByRole("button", { name: "Aceptar" }).click();
  await expect(card.getByText(/Aceptaste una propuesta y es la versión/)).toBeVisible({ timeout: 30_000 });
  expect(await cost(page)).toBe(promised);
  await page.reload();
  await expect(page.getByText("agrega un baño")).toBeVisible(); // the conversation stays with the project
});

test("lowering the cost runs the combinations and answers in the chosen language", async ({ page }) => {
  test.setTimeout(90_000);
  await open(page, "en");
  await page.getByRole("button", { name: "Lower the cost by 5 %" }).click();
  await expect(page.getByText(/^I ran 36/)).toBeVisible({ timeout: 40_000 });
  await expect(page.getByRole("button", { name: "Accept" }).first()).toBeVisible();
  await page.getByLabel("Write to AMON").fill("How much does the cement cost?");
  await page.getByRole("button", { name: "Send" }).click();
  await expect(page.getByRole("heading", { name: "Materials and labour" })).toBeVisible({ timeout: 20_000 });
});
