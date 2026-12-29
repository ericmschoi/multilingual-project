// Screenshots of the running app for docs/reports: node web/scripts/screenshots.mjs [project id]
import { mkdir } from "node:fs/promises";
import { fileURLToPath } from "node:url";
import { chromium } from "@playwright/test";

const base = process.env.WEB_URL ?? "http://127.0.0.1:3000";
const out = fileURLToPath(
  new URL("../../docs/reports/screenshots/", import.meta.url),
);
const id =
  process.argv[2] ??
  (
    await (await fetch(`${base.replace(/:\d+$/, ":8000")}/api/projects`)).json()
  )[0].id;

await mkdir(out, { recursive: true });
const browser = await chromium.launch({
  executablePath: process.env.CHROMIUM_PATH,
});
const page = await browser.newPage({
  viewport: { width: 1280, height: 860 },
  colorScheme: "light",
});
const shot = (name, options = {}) =>
  page.screenshot({ path: `${out}${name}.png`, ...options });
const open = async (path, ready) => {
  await page.goto(base + path);
  await page.getByText(ready).first().waitFor();
  await page.waitForTimeout(1000);
};

await open("/", "New dub");
await shot("0-projects");
await open("/voices", "Reference recording");
await shot("1-voices", { fullPage: true });
await open("/new", "Languages");
await shot("2-new-dub", { fullPage: true });
await open(`/projects/${id}/edit/en`, "Results and downloads");
await shot("3-editor");
await page.setViewportSize({ width: 1280, height: 1500 });
await page.getByRole("button", { name: "Edit sentence" }).nth(1).click();
await page.waitForTimeout(500);
await shot("3-editor-sentence");
await open(`/projects/${id}/results/en`, "Listen and download");
await shot("4-results", { fullPage: true });
await browser.close();
