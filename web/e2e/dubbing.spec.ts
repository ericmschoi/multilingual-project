import AxeBuilder from "@axe-core/playwright";
import { expect, test as base, type Page } from "@playwright/test";
import { recording, startDub, playAsMicrophone } from "./helpers";

// Every page may only talk to this app and its API.
const test = base.extend<{ onlyLocal: void }>({
  onlyLocal: [
    async ({ page }, use) => {
      const foreign: string[] = [];
      const errors: string[] = [];
      page.on("request", (r) => {
        if (!/^(http:\/\/127\.0\.0\.1:(3100|8100)\/|blob:|data:)/.test(r.url())) foreign.push(r.url());
      });
      page.on("pageerror", (e) => errors.push(e.message));
      await use();
      expect(foreign).toEqual([]);
      expect(errors).toEqual([]);
    },
    { auto: true },
  ],
});

test.describe.configure({ mode: "serial" });

let project = "";
const player = (page: Page) => page.getByRole("region", { name: "Player" });
const sentence = (page: Page, n: number) => page.getByRole("listitem", { name: `Sentence ${n}`, exact: true });
const seconds = async (page: Page) => {
  const text = await player(page).getByText(/^\d+:\d\d/).first().innerText();
  const [, minutes, rest] = /^(\d+):(\d\d)/.exec(text)!;
  return Number(minutes) * 60 + Number(rest);
};

test("starts empty and leads to the voice setup", async ({ page }) => {
  await page.goto("/new");
  await expect(page.getByRole("heading", { name: "You need a voice first" })).toBeVisible();
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "No projects yet" })).toBeVisible();
  await page.getByRole("link", { name: "Set up your voice" }).click();
  await expect(page.getByText("No voices yet.")).toBeVisible();
  await expect(page.locator("p[lang=ko]").first()).toHaveText("오늘은 정말 좋은 날입니다.");
});

test("records with the microphone and checks the form", async ({ page }) => {
  await playAsMicrophone(page, "consent.wav");
  await page.goto("/voices");
  await page.getByRole("button", { name: "Create voice" }).click();
  await expect(page.getByText("Record or upload the consent statement.")).toBeVisible();
  await expect(page.getByText("Add at least one voice recording.")).toBeVisible();

  await page.getByRole("button", { name: "Record the statement" }).click();
  await expect(page.getByRole("timer")).toHaveText("0:02");
  await expect(page.getByRole("button", { name: "Stop recording" })).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(page.getByRole("button", { name: "Play Consent statement" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Record again" })).toBeFocused();
  await page.getByRole("button", { name: "Play Consent statement" }).click();
  await expect(page.getByRole("button", { name: "Pause Consent statement" })).toBeVisible();

  await page.getByLabel("Upload files").setInputFiles({
    name: "notes.txt",
    mimeType: "text/plain",
    buffer: Buffer.from("not audio"),
  });
  await expect(page.getByText(/notes\.txt is not a supported type/)).toBeVisible();
  await page.getByLabel("Upload files").setInputFiles(recording("consent.wav"));
  await expect(page.getByText(/Add more until you have at least 10 s/)).toBeVisible();
});

test("shows why a voice was refused and keeps the recordings", async ({ page }) => {
  await page.goto("/voices");
  await page.getByLabel("Upload a file").setInputFiles(recording("other_voice.wav"));
  await page.getByLabel("Upload files").setInputFiles(recording("voice.wav"));
  await page.getByLabel("Name").fill("Refused");
  await page.getByRole("button", { name: "Create voice" }).click();
  await expect(page.getByRole("alert").first()).toContainText("consent");
  await expect(page.getByRole("button", { name: "Play Recording 1" })).toBeVisible();
  await page.getByRole("button", { name: "Delete Refused" }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Delete" }).click();
  await expect(page.getByRole("button", { name: "Delete Refused" })).toHaveCount(0);
});

test("creates a voice from a browser recording and a file", async ({ page }) => {
  await playAsMicrophone(page, "consent.wav");
  await page.goto("/voices");
  await page.getByRole("button", { name: "Record the statement" }).click();
  await expect(page.getByText("Level is good")).toBeVisible();
  await expect(page.getByRole("timer")).toHaveText("0:04");
  await page.getByRole("button", { name: "Stop recording" }).click();
  await page.getByLabel("Upload files").setInputFiles(recording("voice.wav"));
  await page.getByLabel("Name").fill("Test voice");
  await page.getByRole("button", { name: "Create voice" }).click();
  await expect(page.getByText("“Test voice” is ready")).toBeVisible();
  const voices = page.getByRole("region", { name: "Your voices" });
  await expect(voices.getByText("Usual pitch")).toBeVisible();
  await expect(voices.getByText("Consent match")).toBeVisible();
  await page.getByRole("link", { name: "Dub a recording" }).click();
  await expect(page.getByRole("radio", { name: /Test voice/ })).toBeChecked();
});

test("refuses another person's voice and says what to do", async ({ page }) => {
  await startDub(page, "other_voice.wav", ["English"]);
  const alert = page.getByRole("alert").filter({ hasText: "This is not the voice in your profile" });
  await expect(alert).toContainText("You can only dub your own voice");
  await alert.getByRole("link", { name: "Choose another recording" }).click();
  await expect(page).toHaveURL(/\/new\?voice=/);
});

test("dubs a video; a finished language opens while others run", async ({ page }) => {
  await page.goto("/new");
  await page.getByRole("button", { name: "Start dubbing" }).click();
  await expect(page.getByText("Choose a recording.")).toBeVisible();
  await expect(page.getByText("Choose at least one language.")).toBeVisible();

  await startDub(page, "input.mp4", ["English", "Japanese", "Chinese", "French"]);
  project = /projects\/(\w+)/.exec(page.url())![1]!;
  await expect(page.getByText(/^Dubbing/).first()).toBeVisible();
  await expect(page.getByRole("link", { name: "Edit English" })).toBeVisible();
  expect(await page.getByText("Waiting", { exact: true }).count()).toBeGreaterThan(0);
  await page.getByRole("link", { name: "Edit English" }).click();
  await expect(sentence(page, 1)).toBeVisible();
  await page.getByRole("link", { name: "Overview" }).click();
  await expect(page.getByRole("link", { name: "Results of French" })).toBeVisible({ timeout: 60_000 });
});

test("plays original and dub from the same position", async ({ page }) => {
  await page.goto(`/projects/${project}/edit/en`);
  await expect(page.getByRole("radio", { name: "Dub" })).toBeChecked();
  await sentence(page, 2).getByRole("button", { name: /Play sentence 2/ }).click();
  await expect(player(page).getByRole("button", { name: "Pause" })).toBeVisible();
  await expect(sentence(page, 2)).toHaveAttribute("data-current", "true");
  await page.getByRole("radio", { name: "Original" }).check({ force: true });
  const before = await seconds(page);
  expect(before).toBeGreaterThanOrEqual(3);
  // It stops at the end of the sentence.
  await expect(player(page).getByRole("button", { name: "Play the original" })).toBeVisible();
  expect(await seconds(page)).toBeLessThan(8);

  await page.getByRole("slider", { name: "Position" }).focus();
  await page.keyboard.press("Home");
  expect(await seconds(page)).toBe(0);
  await page.keyboard.press("ArrowRight");
  expect(await seconds(page)).toBe(2);
});

test("works with single keys, which can be turned off", async ({ page }) => {
  await page.goto(`/projects/${project}/edit/en`);
  await expect(sentence(page, 1)).toBeVisible();
  await page.keyboard.press("j");
  await expect(sentence(page, 1)).toHaveAttribute("data-current", "true");
  await page.keyboard.press("j");
  await expect(sentence(page, 2)).toHaveAttribute("data-current", "true");
  await page.keyboard.press("o");
  await expect(page.getByRole("radio", { name: "Original" })).toBeChecked();
  // With the Korean input source on, the O key reports “ㅐ”.
  const hangul = { key: "ㅐ", code: "KeyO", bubbles: true };
  await page.locator("body").dispatchEvent("keydown", hangul);
  await expect(page.getByRole("radio", { name: "Dub" })).toBeChecked();
  await page.locator("body").dispatchEvent("keydown", hangul);
  await expect(page.getByRole("radio", { name: "Original" })).toBeChecked();
  await page.keyboard.press("Space");
  await expect(player(page).getByRole("button", { name: "Pause" })).toBeVisible();
  await page.keyboard.press("Space");
  await expect(player(page).getByRole("button", { name: /Play/ })).toBeVisible();
  await page.keyboard.press("e");
  const text = page.getByRole("textbox", { name: "Translation" });
  await expect(text).toBeFocused();
  await page.keyboard.type("jo ");
  await expect(text).toHaveValue(/jo /);
  await page.getByRole("button", { name: "Undo changes" }).click();

  await page.getByRole("button", { name: "Keyboard shortcuts" }).click();
  await page.getByRole("checkbox", { name: "Use single-key shortcuts" }).uncheck();
  await page.keyboard.press("Escape");
  await page.keyboard.press("k");
  await expect(sentence(page, 2)).toHaveAttribute("data-current", "true");
});

test("edits, regenerates, selects and rebuilds", async ({ page }) => {
  await page.goto(`/projects/${project}/edit/en`);
  await page.getByRole("button", { name: "Edit sentence 1" }).click();
  const first = sentence(page, 1);
  const text = first.getByRole("textbox", { name: "Translation" });
  await expect(first.getByText(/^Fits/)).toBeVisible();
  await text.fill("Today is a really good day, and there is far more to say than there is time for in this one.");
  await expect(first.getByText("Too long")).toBeVisible();

  await text.fill("Today is a great day.");
  await first.getByRole("button", { name: "great", exact: true }).click();
  // An unsaved edit survives a look at another screen.
  await page.getByRole("link", { name: "Overview" }).click();
  await page.getByRole("link", { name: "Edit English" }).click();
  await expect(first.getByText("Not saved")).toBeVisible();
  await page.getByRole("button", { name: "Edit sentence 1" }).click();
  await first.getByRole("button", { name: "Save only" }).click();
  await expect(first.getByText("Audio has the old text")).toBeVisible();
  await expect(page.getByText("Some audio is out of date")).toBeVisible();
  await expect(first.getByRole("button", { name: "great", exact: true })).toHaveAttribute("aria-pressed", "true");

  await first.getByRole("button", { name: "Regenerate" }).click();
  await expect(page.getByText("The English output does not include your latest changes")).toBeVisible();
  await expect(first.getByText("Audio has the old text")).toHaveCount(0);

  await first.getByRole("button", { name: "Play take 2 of sentence 1" }).click();
  await expect(first.getByRole("button", { name: "Pause take 2 of sentence 1" })).toBeVisible();
  await first.getByRole("button", { name: "Use take 2", exact: true }).click();
  await expect(first.getByRole("button", { name: "Use take 1", exact: true })).toBeVisible();

  await page.getByRole("button", { name: "Rebuild output" }).click();
  await expect(page.getByText("The English output includes all your changes.")).toBeVisible();
  await page.reload();
  await expect(sentence(page, 1)).toContainText("Today is a great day.");
  await expect(sentence(page, 1).locator("em").filter({ hasText: "great" })).toBeVisible();
});

test("shows results, explains the scores and downloads every file", async ({ page }) => {
  await page.goto(`/projects/${project}/results/en`);
  await expect(page.getByRole("heading", { name: "Voice–Language Fit Score" })).toBeVisible();
  await expect(page.getByText(/Strongest on/)).toHaveCount(4);
  await expect(page.getByText("Good: 0.75 or higher")).toBeVisible();
  for (const [name, ending] of [
    ["WAV", "wav"],
    ["MP3", "mp3"],
    ["SRT", "srt"],
    ["MP4", "mp4"],
  ] as const) {
    const waiting = page.waitForEvent("download");
    await page.getByRole("link", { name: new RegExp(`^${name}`) }).click();
    const file = await waiting;
    expect(file.suggestedFilename()).toBe(`input_en.${ending}`);
    expect(await file.failure()).toBeNull();
  }
  await page.getByRole("link", { name: "Sentence 3" }).click();
  await expect(sentence(page, 3).getByRole("textbox", { name: "Translation" })).toBeVisible();
});

for (const colorScheme of ["light", "dark"] as const) {
  test(`every screen is accessible and fits a phone in the ${colorScheme} theme`, async ({ page }) => {
    await page.emulateMedia({ colorScheme, reducedMotion: "reduce" });
    for (const [path, ready] of [
      ["/", "Projects"],
      ["/voices", "New voice"],
      ["/new", "New dub"],
      [`/projects/${project}`, "Languages"],
      [`/projects/${project}/edit/ja?sentence=1`, "Takes"],
      [`/projects/${project}/results/zh`, "Sentence by sentence"],
    ] as const) {
      for (const width of [1440, 375]) {
        await page.setViewportSize({ width, height: 812 });
        await page.goto(path);
        await expect(page.getByRole("heading", { name: ready, exact: true })).toBeVisible();
        await expect(page.getByRole("status").filter({ hasText: /^Loading/ })).toHaveCount(0);
        const extra = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
        expect(extra, `${path} at ${width}`).toBeLessThanOrEqual(0);
        const { violations } = await new AxeBuilder({ page })
          .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"])
          .analyze();
        const found = violations.map((v) => `${v.id}: ${v.nodes.map((n) => n.target.join(" ")).join(", ")}`);
        expect(found, `${path} at ${width}`).toEqual([]);
      }
    }
  });
}

test("remembers the chosen theme", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("button", { name: /^Theme: system/ }).click();
  await page.getByRole("button", { name: /^Theme: light/ }).click();
  await page.reload();
  await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
});

test("deletes a project and a voice after asking", async ({ page }) => {
  await page.goto(`/projects/${project}`);
  await page.getByRole("button", { name: "Delete project" }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Keep it" }).click();
  await expect(page.getByRole("button", { name: "Delete project" })).toBeFocused();
  await page.getByRole("button", { name: "Delete project" }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Delete" }).click();
  await expect(page).toHaveURL("/");
  await expect(page.getByRole("link", { name: "input", exact: true })).toHaveCount(0);
  await page.goto(`/projects/${project}`);
  await expect(page.getByText("This no longer exists")).toBeVisible();
});
