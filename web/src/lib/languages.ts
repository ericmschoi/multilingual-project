import type { Lang } from "@/api/types";

/** `tag` is the value for the HTML lang attribute, which also selects the font. */
export const LANGUAGES: Record<Lang, { name: string; native: string; tag: string }> = {
  en: { name: "English", native: "English", tag: "en" },
  ja: { name: "Japanese", native: "日本語", tag: "ja" },
  zh: { name: "Chinese", native: "中文", tag: "zh-Hans" },
  fr: { name: "French", native: "Français", tag: "fr" },
};

export const LANGS = Object.keys(LANGUAGES) as Lang[];

export function isLang(value: unknown): value is Lang {
  return typeof value === "string" && value in LANGUAGES;
}
