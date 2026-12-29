import { describe, expect, it } from "vitest";
import { ApiError, buildUrl } from "@/api/client";
import type { Limits } from "@/api/types";
import { checkFile } from "./files";
import { clock, duration, fileSize } from "./format";
import { judgeLevel } from "./level";
import { melodyPoints, melodyScale, melodyText, ribbon } from "./melody";
import { grade, metricInfo } from "./metrics";
import { describeProblem } from "./problems";

describe("format", () => {
  it("writes times and sizes", () => {
    expect([clock(0), clock(59.99), clock(75), clock(NaN)]).toEqual(["0:00", "0:59", "1:15", "0:00"]);
    expect(clock(75.35, true)).toBe("1:15.3");
    expect([duration(10), duration(60), duration(1805)]).toEqual(["10 s", "1 min", "30 min 5 s"]);
    expect([fileSize(10), fileSize(2_500_000), fileSize(2 ** 31)]).toEqual(["1 KB", "2.5 MB", "2.1 GB"]);
  });
});

describe("checkFile", () => {
  const limits: Limits = {
    max_upload_bytes: 100,
    max_input_seconds: 60,
    min_profile_seconds: 10,
    extensions: [".wav", ".mp4"],
  };
  const file = (name: string, size = 10) => new File([new Uint8Array(size)], name);
  it("accepts allowed files in any case", () => expect(checkFile(file("A.WAV"), limits, 60)).toBeNull());
  it.each([
    [file("a.txt"), null, "not a supported type"],
    [file("noending"), null, "not a supported type"],
    [file("a.wav", 0), null, "is empty"],
    [file("a.wav", 101), null, "The limit is"],
    [file("a.wav"), 61, "1 min 1 s long"],
  ])("explains what is wrong", (f, seconds, text) => expect(checkFile(f, limits, seconds)).toContain(text));
});

describe("metrics", () => {
  const info = (key: string, overall = false) => metricInfo("en", overall).find((m) => m.key === key)!;
  it("grades against the direction of each metric", () => {
    expect(grade(info("speaker_similarity"), 0.8)).toBe("good");
    expect(grade(info("speaker_similarity"), 0.3)).toBe("poor");
    expect(grade(info("error_rate"), 0.05)).toBe("good");
    expect(grade(info("error_rate"), 1.4)).toBe("poor");
    expect(grade(info("loudness_diff_lu"), -2)).toBe("fair");
    expect(grade(info("pitch_range_ratio"), 1.2)).toBe("good");
  });
  it("shows a sign only where the direction is known", () => {
    expect(info("loudness_diff_lu").format(-1.25)).toMatch(/^−1\.[23]$/);
    expect(info("loudness_diff_lu", true).format(1.2)).toBe("1.2");
    expect(info("f0_correlation").format(-0.001)).toBe("0.00");
  });
});

describe("melody", () => {
  const prosody = (f0_semitones: number[], loudness_db: number[]) => ({
    f0_semitones,
    loudness_db,
    pause_before: 0,
    pause_after: 0,
    syllables_per_second: 0,
    energy: "neutral" as const,
  });
  const rising = prosody([-6, -4, -2, 0, 2, 4, 5, 6], [-40, -30, -20, -10, -10, -10, -10, -10]);
  it("draws high pitch at the top and loud speech thick", () => {
    const points = melodyPoints(rising, melodyScale([{ prosody: rising }]), 100, 50);
    expect(points[0]!.y).toBeGreaterThan(points.at(-1)!.y);
    expect(points[0]!.half).toBeLessThan(points.at(-1)!.half);
    expect(points.every((p) => p.y - p.half >= 0 && p.y + p.half <= 50)).toBe(true);
    expect(ribbon(points)).toMatch(/^M.*Z$/);
    expect(melodyText(rising)).toContain("rises");
  });
  it("survives a sentence without measurements", () => {
    const empty = prosody([], []);
    expect(ribbon(melodyPoints(empty, melodyScale([{ prosody: empty }]), 100, 50))).toBe("");
    expect(melodyText(empty)).toMatch(/could not/);
  });
});

it("judges the microphone level", () => {
  expect(judgeLevel([-60, -58], 0)).toBe("quiet");
  expect(judgeLevel([-60, -20], 0.4)).toBe("good");
  expect(judgeLevel([-10], 1)).toBe("loud");
});

it("builds addresses", () => {
  expect(buildUrl("/a/{id}/b/{lang}", { id: "x/y", lang: "en" }, { q: 1, none: undefined })).toBe(
    "/a/x%2Fy/b/en?q=1",
  );
});

it("explains known and unknown errors", () => {
  expect(describeProblem(new ApiError("voice_mismatch", "Text", 409)).title).toMatch(/not the voice/);
  expect(describeProblem({ code: "brand_new", message: "Server text" }).message).toBe("Server text");
  expect(describeProblem(null).advice).toBeTruthy();
});
