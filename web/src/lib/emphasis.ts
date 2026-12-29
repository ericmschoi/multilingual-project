import type { Lang } from "@/api/types";

export interface Token {
  text: string;
  /** False for spaces and punctuation, which cannot be stressed. */
  word: boolean;
  stressed: boolean;
}

function split(text: string, lang: Lang): Token[] {
  if (lang === "ja" || lang === "zh") {
    const words = new Intl.Segmenter(lang, { granularity: "word" }).segment(text);
    return [...words].map((s) => ({ text: s.segment, word: s.isWordLike ?? false, stressed: false }));
  }
  // Keep "c'est" and "well-known" whole; leave surrounding punctuation out.
  const out: Token[] = [];
  let end = 0;
  for (const match of text.matchAll(/[\p{L}\p{N}]+(?:['’-][\p{L}\p{N}]+)*/gu)) {
    if (match.index > end) out.push({ text: text.slice(end, match.index), word: false, stressed: false });
    out.push({ text: match[0], word: true, stressed: false });
    end = match.index + match[0].length;
  }
  if (end < text.length) out.push({ text: text.slice(end), word: false, stressed: false });
  return out;
}

/** Where a phrase occurs. In languages with spaces, "a" is not found inside "day". */
function findPhrase(text: string, phrase: string, lang: Lang): [number, number][] {
  const ranges: [number, number][] = [];
  const spaced = lang !== "ja" && lang !== "zh";
  if (!phrase) return ranges;
  for (let at = text.indexOf(phrase); at >= 0; at = text.indexOf(phrase, at + phrase.length)) {
    const end = at + phrase.length;
    const inside = /[\p{L}\p{N}]$/u.test(text.slice(0, at)) || /^[\p{L}\p{N}]/u.test(text.slice(end));
    if (!spaced || !inside) ranges.push([at, end]);
  }
  return ranges;
}

/** Split a translation into words and the characters between them. */
export function tokenize(text: string, lang: Lang, emphasis: string[]): Token[] {
  const tokens = split(text, lang);
  const whole = new Set(emphasis.filter((e) => tokens.some((t) => t.word && t.text === e)));
  // A phrase can cover several words, or a part of one.
  const ranges = emphasis.filter((e) => !whole.has(e)).flatMap((e) => findPhrase(text, e, lang));
  let at = 0;
  return tokens.map((t) => {
    const start = at;
    at += t.text.length;
    const end = at;
    return { ...t, stressed: t.word && (whole.has(t.text) || ranges.some(([a, b]) => start < b && end > a)) };
  });
}

const marks = (phrase: string, text: string, lang: Lang) => tokenize(text, lang, [phrase]).some((t) => t.stressed);

/** Add a word, or remove every marked phrase that contains it. */
export function toggleEmphasis(emphasis: string[], word: string, stressed: boolean, lang: Lang): string[] {
  return stressed ? emphasis.filter((e) => !marks(word, e, lang) && !marks(e, word, lang)) : [...emphasis, word];
}

export function keepExisting(emphasis: string[], text: string, lang: Lang): string[] {
  return emphasis.filter((phrase) => marks(phrase, text, lang));
}
