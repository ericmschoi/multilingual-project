export type Level = "quiet" | "good" | "loud";

const FLOOR_DB = -60;

export function levelDb(samples: Float32Array): number {
  let sum = 0;
  for (const v of samples) sum += v * v;
  return Math.max(FLOOR_DB, 10 * Math.log10(sum / Math.max(1, samples.length) + 1e-12));
}

export function peak(samples: Float32Array): number {
  let top = 0;
  for (const v of samples) top = Math.max(top, Math.abs(v));
  return top;
}

/** Judge the last seconds of speech, not single moments. */
export function judgeLevel(recentDb: number[], recentPeak: number): Level {
  if (recentPeak >= 0.985) return "loud";
  return Math.max(FLOOR_DB, ...recentDb) < -38 ? "quiet" : "good";
}

/** 0 to 1, for drawing. */
export function levelShare(db: number): number {
  return Math.max(0, Math.min(1, (db - FLOOR_DB) / (0 - FLOOR_DB - 6)));
}
