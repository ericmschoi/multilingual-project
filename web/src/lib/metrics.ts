import type { Lang, Metrics } from "@/api/types";
import { percent } from "./format";

export type Grade = "good" | "fair" | "poor";
export type MetricKey = keyof Metrics;

interface MetricInfo {
  key: MetricKey;
  name: string;
  short: string;
  /** What is compared, in one sentence. */
  meaning: string;
  unit: string;
  goodText: string;
  /** Ends of the drawn scale. */
  scale: [number, number];
  good: [number, number];
  fair: [number, number];
  format: (value: number) => string;
}

const two = (v: number) => (v.toFixed(2) === "-0.00" ? "0.00" : v.toFixed(2).replace("-", "−"));
const inside = (v: number, [a, b]: [number, number]) => v >= a && v <= b;

/** `overall` metrics are averages: loudness difference has no sign and pitch range is a match. */
export function metricInfo(lang: Lang, overall: boolean): MetricInfo[] {
  const letters = lang === "ja" || lang === "zh";
  return [
    {
      key: "speaker_similarity",
      name: "Voice similarity",
      short: "Voice",
      meaning: "How much the dub sounds like your voice profile.",
      unit: "score, up to 1",
      goodText: "0.75 or higher",
      scale: [0, 1],
      good: [0.75, 1],
      fair: [0.5, 1],
      format: two,
    },
    {
      key: "mos",
      name: "Naturalness",
      short: "Natural",
      meaning: "Predicted listener rating of how natural the speech sounds.",
      unit: "rating, 1 to 5",
      goodText: "4.0 or higher",
      scale: [1, 5],
      good: [4, 5],
      fair: [3.2, 5],
      format: (v) => v.toFixed(1),
    },
    {
      key: "error_rate",
      name: letters ? "Misheard characters" : "Misheard words",
      short: "Misheard",
      meaning: "Share of the text a speech recognizer got wrong. High values mean unclear speech.",
      unit: "of the text",
      goodText: "10% or lower",
      scale: [0, 0.6],
      good: [0, 0.1],
      fair: [0, 0.25],
      format: percent,
    },
    {
      key: "f0_correlation",
      name: "Pitch movement",
      short: "Pitch",
      meaning: "Whether the pitch rises and falls where yours did.",
      unit: "correlation, −1 to 1",
      goodText: "0.70 or higher",
      scale: [-1, 1],
      good: [0.7, 1],
      fair: [0.3, 1],
      format: two,
    },
    {
      key: "loudness_correlation",
      name: "Loudness movement",
      short: "Loudness",
      meaning: "Whether the dub gets louder and softer where you did.",
      unit: "correlation, −1 to 1",
      goodText: "0.70 or higher",
      scale: [-1, 1],
      good: [0.7, 1],
      fair: [0.4, 1],
      format: two,
    },
    {
      key: "pause_match",
      name: "Pauses",
      short: "Pauses",
      meaning: "Whether pauses inside sentences fall at the same places.",
      unit: "match",
      goodText: "80% or higher",
      scale: [0, 1],
      good: [0.8, 1],
      fair: [0.5, 1],
      format: percent,
    },
    overall
      ? {
          key: "pitch_range_ratio",
          name: "Pitch range",
          short: "Range",
          meaning: "How closely the span between low and high pitch matches yours. Low values can sound flat.",
          unit: "match, up to 1",
          goodText: "0.80 or higher",
          scale: [0, 1],
          good: [0.8, 1],
          fair: [0.65, 1],
          format: two,
        }
      : {
          key: "pitch_range_ratio",
          name: "Pitch range",
          short: "Range",
          meaning: "Span between low and high pitch compared with yours. Below 1 is flatter.",
          unit: "original is 1×",
          goodText: "0.80 to 1.25",
          scale: [0, 2],
          good: [0.8, 1.25],
          fair: [0.65, 1.55],
          format: (v) => `${two(v)}×`,
        },
    {
      key: "loudness_diff_lu",
      name: "Loudness difference",
      short: "Level",
      meaning: overall
        ? "Average gap in loudness between each sentence and its original."
        : "Loudness compared with the original sentence.",
      unit: "LU (loudness units)",
      goodText: overall ? "1.0 or lower" : "within 1.0 of 0",
      scale: overall ? [0, 6] : [-6, 6],
      good: overall ? [0, 1] : [-1, 1],
      fair: overall ? [0, 2.5] : [-2.5, 2.5],
      format: (v) => (overall || Math.abs(v) < 0.05 ? "" : v > 0 ? "+" : "−") + Math.abs(v).toFixed(1),
    },
    {
      key: "ltas_distance_db",
      name: "Tone color difference",
      short: "Tone",
      meaning: "Gap in the balance of low and high frequencies: your timbre, microphone and room.",
      unit: "dB",
      goodText: "3.0 or lower",
      scale: [0, 12],
      good: [0, 3],
      fair: [0, 6],
      format: (v) => v.toFixed(1),
    },
    {
      key: "duration_ratio",
      name: "Length",
      short: "Length",
      meaning: "Length of the dubbed sentence compared with the original.",
      unit: "original is 1×",
      goodText: "0.90 to 1.10",
      scale: [0.5, 1.5],
      good: [0.9, 1.1],
      fair: [0.75, 1.3],
      format: (v) => `${two(v)}×`,
    },
  ];
}

export function grade(info: MetricInfo, value: number): Grade {
  return inside(value, info.good) ? "good" : inside(value, info.fair) ? "fair" : "poor";
}

export const GRADE_TEXT: Record<Grade, string> = { good: "Good", fair: "Fair", poor: "Poor" };
