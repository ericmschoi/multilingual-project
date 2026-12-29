import type { Lang } from "@/api/types";

export interface Token {
  text: string;
  /** False for spaces and punctuation, which cannot be stressed. */
  word: boolean;
  stressed: boolean;
}

function stressedRanges(text: string, emphasis: string[]): [number, number][] {
  const ranges: [number, number][] = [];
  for (const phrase of emphasis) {
    if (!phrase) continue;
    for (let at = text.indexOf(phrase); at >= 0; at = text.indexOf(phrase, at + phrase.length)) {
      ranges.push([at, at + phrase.length]);
    }
  }
  return ranges;
}

/** Split a translation into words and the characters between them. */
export function tokenize(text: string, lang: Lang, emphasis: string[]): Token[] {
  const ranges = stressedRanges(text, emphasis);
  const token = (part: string, at: number, word: boolean): Token => ({
    text: part,
    word,
    stressed: word && ranges.some(([a, b]) => at < b && at + part.length > a),
  });
  if (lang === "ja" || lang === "zh") {
    const words = new Intl.Segmenter(lang, { granularity: "word" }).segment(text);
    return [...words].map((s) => token(s.segment, s.index, s.isWordLike ?? false));
  }
  // Keep "c'est" and "well-known" whole; leave surrounding punctuation out.
  const out: Token[] = [];
  let end = 0;
  for (const match of text.matchAll(/[\p{L}\p{N}]+(?:['’-][\p{L}\p{N}]+)*/gu)) {
    if (match.index > end) out.push(token(text.slice(end, match.index), end, false));
    out.push(token(match[0], match.index, true));
    end = match.index + match[0].length;
  }
  if (end < text.length) out.push(token(text.slice(end), end, false));
  return out;
}

/** Add a word, or remove every marked phrase that contains it. */
export function toggleEmphasis(emphasis: string[], word: string, stressed: boolean): string[] {
  return stressed ? emphasis.filter((e) => !e.includes(word) && !word.includes(e)) : [...emphasis, word];
}

export function keepExisting(emphasis: string[], text: string): string[] {
  return emphasis.filter((word) => text.includes(word));
}
