import { expect, test } from "@playwright/test";
import { createVoice, recording, startDub } from "./helpers";

test.describe.configure({ mode: "serial" });

const down = { status: 500, contentType: "text/plain", body: "Internal Server Error" };
const failed = { status: 500, json: { code: "internal_error", message: "Something went wrong. See the server log." } };

test("every screen says when the service is down and recovers", async ({ page }) => {
  for (const path of ["/", "/voices", "/new", "/projects/x", "/projects/x/edit/en", "/projects/x/results/en"]) {
    await page.route("**/api/**", (route) => route.fulfill(down));
    await page.goto(path);
    await expect(page.getByText("The dubbing service is not running")).toBeVisible();
    await expect(page.getByRole("alert").filter({ hasText: "Cannot reach the dubbing service" }).first()).toBeVisible();
    await page.unroute("**/api/**");
    await page.getByRole("button", { name: "Try again" }).first().click();
    await expect(page.getByText("Cannot reach the dubbing service")).toHaveCount(0);
    await expect(page.getByText("The dubbing service is not running")).toHaveCount(0);
  }
});

test("a failed upload keeps the form", async ({ page }) => {
  await createVoice(page, "Failure voice");
  await page.goto("/new");
  await page.route("**/api/projects", (route) =>
    route.request().method() === "POST" ? route.fulfill(failed) : route.continue(),
  );
  await page.getByLabel(/Drop a file here/).setInputFiles(recording("input.wav"));
  await page.getByRole("checkbox", { name: "French" }).check();
  await page.getByRole("button", { name: "Start dubbing" }).click();
  await expect(page.getByRole("alert").filter({ hasText: "The dubbing service had a problem" })).toBeVisible();
  await expect(page.getByText("input.wav")).toBeVisible();
  await expect(page.getByRole("checkbox", { name: "French" })).toBeChecked();
  await page.unroute("**/api/projects");
  await page.getByRole("button", { name: "Start dubbing" }).click();
  await expect(page.getByRole("link", { name: "Edit French" })).toBeVisible();
});

test("a large file arrives whole, and one without speech is explained", async ({ page }) => {
  // Two minutes of silence. A proxy in Next.js would cut it at 10 MB.
  const rate = 48_000;
  const bytes = 120 * rate * 2;
  const header = Buffer.alloc(44);
  header.write("RIFF", 0);
  header.writeUInt32LE(36 + bytes, 4);
  header.write("WAVEfmt ", 8);
  header.writeUInt32LE(16, 16);
  header.writeUInt16LE(1, 20);
  header.writeUInt16LE(1, 22);
  header.writeUInt32LE(rate, 24);
  header.writeUInt32LE(rate * 2, 28);
  header.writeUInt16LE(2, 32);
  header.writeUInt16LE(16, 34);
  header.write("data", 36);
  header.writeUInt32LE(bytes, 40);
  await page.goto("/new");
  await page.getByLabel(/Drop a file here/).setInputFiles({
    name: "silence.wav",
    mimeType: "audio/wav",
    buffer: Buffer.concat([header, Buffer.alloc(bytes)]),
  });
  await expect(page.getByText("2 min · 12 MB")).toBeVisible();
  await page.getByRole("checkbox", { name: "English" }).check();
  await page.getByRole("button", { name: "Start dubbing" }).click();
  await expect(page.getByRole("alert").filter({ hasText: "No Korean speech was found" })).toBeVisible();
});

test("a failed regeneration and render can be tried again", async ({ page }) => {
  await startDub(page, "input.wav", ["English"]);
  await page.getByRole("link", { name: "Edit English" }).click();
  await page.getByRole("button", { name: "Edit sentence 1" }).click();
  await page.route("**/regenerate", (route) => route.fulfill(failed));
  await page.getByRole("button", { name: "Regenerate", exact: true }).click();
  await expect(page.getByRole("alert").filter({ hasText: "had a problem" })).toBeVisible();
  await page.unroute("**/regenerate");
  await page.getByRole("button", { name: "Regenerate", exact: true }).click();
  await expect(page.getByRole("button", { name: "Rebuild output" })).toBeEnabled();

  await page.route("**/render", (route) => route.fulfill(failed));
  await page.getByRole("button", { name: "Rebuild output" }).click();
  await expect(page.getByRole("alert").filter({ hasText: "had a problem" })).toBeVisible();
  await page.unroute("**/render");
  await page.getByRole("button", { name: "Rebuild output" }).click();
  await expect(page.getByText("The English output includes all your changes.")).toBeVisible();
});

test("a canceled dub can be started again", async ({ page }) => {
  await startDub(page, "input.wav", ["Japanese", "Chinese"]);
  await page.getByRole("button", { name: "Cancel" }).click();
  await expect(page.getByText("Canceled").first()).toBeVisible();
  await page.getByRole("button", { name: /^(Try again|Dub again)/ }).last().click();
  await expect(page.getByRole("link", { name: /^Edit/ }).last()).toBeVisible();
});

test("a blocked microphone is explained", async ({ page }) => {
  await page.addInitScript(() => {
    navigator.mediaDevices.getUserMedia = () => Promise.reject(new DOMException("", "NotAllowedError"));
  });
  await page.goto("/voices");
  await page.getByRole("button", { name: "Record the statement" }).click();
  await expect(page.getByRole("alert").filter({ hasText: "The browser blocked the microphone" })).toBeVisible();
});

test("demo voices are marked", async ({ page }) => {
  await page.route("**/api/profiles", async (route) => {
    const response = await route.fetch();
    const list = (await response.json()) as object[];
    await route.fulfill({ response, json: list.map((p) => ({ ...p, is_demo: true })) });
  });
  await page.goto("/voices");
  await expect(page.getByText("Demo", { exact: true }).first()).toBeVisible();
  await page.goto("/new");
  await expect(page.getByRole("radio", { name: /Demo voice/ }).first()).toBeVisible();
});
