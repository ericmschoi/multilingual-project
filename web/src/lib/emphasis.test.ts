import { describe, expect, it } from "vitest";
import { keepExisting, tokenize, toggleEmphasis } from "./emphasis";

const words = (text: string, lang: "en" | "ja" | "zh" | "fr", emphasis: string[] = []) =>
  tokenize(text, lang, emphasis).filter((t) => t.word);

describe("tokenize", () => {
  it.each(["en", "ja", "zh", "fr"] as const)("keeps every character in %s", (lang) => {
    const text = "“C'est” 今日は 好日子, well-known 3.5!";
    expect(tokenize(text, lang, []).map((t) => t.text).join("")).toBe(text);
  });
  it("keeps contractions and leaves punctuation out", () => {
    expect(words("C'est “vraiment” une well-known fête.", "fr").map((t) => t.text)).toEqual([
      "C'est",
      "vraiment",
      "une",
      "well-known",
      "fête",
    ]);
  });
  it("splits Chinese and Japanese, which have no spaces", () => {
    expect(words("今日は本当にいい日です。", "ja").length).toBeGreaterThan(3);
    expect(words("今天真是个好日子。", "zh").length).toBeGreaterThan(2);
  });
  it("marks all words of a stressed phrase", () => {
    const marked = words("a really good day", "en", ["really good"]).filter((t) => t.stressed);
    expect(marked.map((t) => t.text)).toEqual(["really", "good"]);
  });
  it.each([
    ["Today is a great day at a park.", "en", "a", ["a", "a"]],
    ["This is his.", "en", "is", ["is"]],
    ["Il est jusqu'ici.", "fr", "ici", ["jusqu'ici"]],
    ["今天的天气好。", "zh", "天气", ["天气"]],
  ] as const)("marks in “%s” (%s) only the word %s", (text, lang, stress, marked) => {
    expect(words(text, lang, [stress]).filter((t) => t.stressed).map((t) => t.text)).toEqual(marked);
  });
});

describe("toggleEmphasis", () => {
  it("adds a word", () => expect(toggleEmphasis(["a"], "good", false, "en")).toEqual(["a", "good"]));
  it("removes the phrase that contains the word", () =>
    expect(toggleEmphasis(["really good", "day"], "good", true, "en")).toEqual(["day"]));
  it("drops words that were edited away", () =>
    expect(keepExisting(["good", "day"], "a good time", "en")).toEqual(["good"]));
  it("does not find a deleted word inside another one", () =>
    expect(keepExisting(["a", "day"], "good day", "en")).toEqual(["day"]));
  it("keeps a similar word when one is removed", () =>
    expect(toggleEmphasis(["today", "day"], "today", true, "en")).toEqual(["day"]));
});
