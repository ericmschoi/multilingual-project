import type { Lang } from "@/api/types";

export type Fit = "fits" | "slightly-long" | "too-long";

/** The pipeline speeds speech up by at most this factor and cuts or rewrites what is longer. */
export const MAX_SPEEDUP = 1.12;

export function lengthFit(ratio: number): Fit {
  if (ratio <= 1.005) return "fits";
  return ratio <= MAX_SPEEDUP + 0.005 ? "slightly-long" : "too-long";
}

export const FIT_TEXT: Record<Fit, { label: string; advice: string }> = {
  fits: { label: "Fits", advice: "" },
  "slightly-long": { label: "Slightly long", advice: "It will be spoken a little faster." },
  "too-long": { label: "Too long", advice: "Shorten it, or the end may be cut." },
};

/** Weighs text like spoken_seconds in the pipeline: characters, or a mix of words and letters. */
function units(text: string, lang: Lang): number {
  const words = text.match(/[\p{L}\p{N}]+(?:['’][\p{L}\p{N}]+)*/gu) ?? [];
  const letters = words.join("").length;
  return lang === "ja" || lang === "zh" ? letters : words.length + letters / 4.9;
}

/** Length while typing, scaled from the last ratio the API measured. */
export function estimateRatio(ratio: number, saved: string, draft: string, lang: Lang): number {
  const before = units(saved, lang);
  return before ? (ratio * units(draft, lang)) / before : ratio;
}
