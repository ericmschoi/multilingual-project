import { readFileSync } from "node:fs";
import path from "node:path";
import { expect, type Page } from "@playwright/test";

export const recording = (name: string) => path.resolve(import.meta.dirname, "../../data/fake", name);

/** Replace the microphone with a recording. Browsers and CI machines differ in their fake devices. */
export async function playAsMicrophone(page: Page, name: string): Promise<void> {
  await page.addInitScript((data: string) => {
    navigator.mediaDevices.getUserMedia = async () => {
      const context = new AudioContext();
      const bytes = Uint8Array.from(atob(data), (c) => c.charCodeAt(0));
      const source = context.createBufferSource();
      source.buffer = await context.decodeAudioData(bytes.buffer);
      const output = context.createMediaStreamDestination();
      source.connect(output);
      source.start();
      return output.stream;
    };
  }, readFileSync(recording(name)).toString("base64"));
}

export async function createVoice(page: Page, name: string): Promise<void> {
  await page.goto("/voices");
  await page.getByLabel("Upload a file").setInputFiles(recording("consent.wav"));
  await page.getByLabel("Upload files").setInputFiles(recording("voice.wav"));
  await expect(page.getByText("Recording 1", { exact: true })).toBeVisible();
  await page.getByLabel("Name").fill(name);
  await page.getByRole("button", { name: "Create voice" }).click();
  await expect(page.getByText(`“${name}” is ready`)).toBeVisible();
}

export async function startDub(page: Page, file: string, languages: string[]): Promise<void> {
  await page.goto("/new");
  await page.getByLabel(/Drop a file here/).setInputFiles(recording(file));
  for (const name of languages) await page.getByRole("checkbox", { name }).check();
  await page.getByRole("button", { name: "Start dubbing" }).click();
  await expect(page).toHaveURL(/\/projects\/\w+/);
}
