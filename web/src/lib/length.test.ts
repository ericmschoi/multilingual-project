import { describe, expect, it } from "vitest";
import { estimateRatio, lengthFit } from "./length";

describe("lengthFit", () => {
  it.each([
    [0.4, "fits"],
    [1, "fits"],
    [1.01, "slightly-long"],
    [1.12, "slightly-long"],
    [1.13, "too-long"],
    [2.5, "too-long"],
  ])("rates %f as %s", (ratio, fit) => expect(lengthFit(ratio)).toBe(fit));
});

describe("estimateRatio", () => {
  it("ignores punctuation and counts words as well as letters", () => {
    expect(estimateRatio(0.8, "a good day", "“A good day!”", "en")).toBeCloseTo(0.8);
    expect(estimateRatio(0.8, "good day", "good day good day", "en")).toBeCloseTo(1.6);
    expect(estimateRatio(1, "goodday", "good day", "en")).toBeGreaterThan(1.3);
  });
  it("counts characters in Japanese and Chinese", () => {
    expect(estimateRatio(1, "今日は。", "今日", "ja")).toBeCloseTo(2 / 3);
  });
  it("handles empty text", () => {
    expect(estimateRatio(0.8, "", "abc", "en")).toBe(0.8);
    expect(estimateRatio(0.8, "abc", "", "en")).toBe(0);
  });
});
