import type { Lang, Word } from "@/api/types";
import { tokenize } from "@/lib/emphasis";
import { LANGUAGES } from "@/lib/languages";

/** A translation with its stressed words marked. */
export function MarkedText({ text, emphasis, lang }: { text: string; emphasis: string[]; lang: Lang }) {
  return (
    <span lang={LANGUAGES[lang].tag}>
      {tokenize(text, lang, emphasis).map((t, i) => (t.stressed ? <em key={i}>{t.text}</em> : t.text))}
    </span>
  );
}

/** The Korean sentence. `now` is the index of the word being spoken. */
export function SourceText({ text, words, now = -1 }: { text: string; words: Word[]; now?: number }) {
  if (!words.length) return <span lang="ko">{text}</span>;
  return (
    <span lang="ko">
      {words.map((w, i) => {
        const word = w.text.trim();
        // Words carry their own leading space when they are separate.
        const gap = i > 0 && (/^\s/.test(w.text) || !words.some((x) => /^\s/.test(x.text))) ? " " : "";
        return (
          <span key={i}>
            {gap}
            <span style={i === now ? { textDecoration: "underline 3px", textUnderlineOffset: "0.3em" } : undefined}>
              {w.emphasized ? <em>{word}</em> : word}
            </span>
          </span>
        );
      })}
    </span>
  );
}
