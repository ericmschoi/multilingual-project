import type { Prosody, Segment } from "@/api/types";

export interface MelodyScale {
  /** Semitones from the middle line to the edge. */
  range: number;
  loudest: number;
}

const QUIET_DB = 30;

/** One scale for the whole recording, so an excited sentence looks bigger than a calm one. */
export function melodyScale(segments: Pick<Segment, "prosody">[]): MelodyScale {
  const pitch = segments.flatMap((s) => s.prosody.f0_semitones ?? []).map(Math.abs);
  const level = segments.flatMap((s) => s.prosody.loudness_db ?? []);
  pitch.sort((a, b) => a - b);
  const wide = pitch[Math.floor(pitch.length * 0.98)] ?? 0;
  return {
    range: Math.min(14, Math.max(6, wide * 1.1)),
    loudest: level.reduce((a, b) => Math.max(a, b), -90),
  };
}

export interface MelodyPoint {
  x: number;
  y: number;
  /** Half the stroke thickness. */
  half: number;
}

/** Height is pitch and thickness is loudness. Coordinates fill a width x height box. */
export function melodyPoints(
  prosody: Prosody,
  scale: MelodyScale,
  width: number,
  height: number,
): MelodyPoint[] {
  const pitch = prosody.f0_semitones ?? [];
  const level = prosody.loudness_db ?? [];
  const count = Math.max(pitch.length, level.length);
  if (count < 2) return [];
  const at = (list: number[], i: number) => list[Math.round((i / (count - 1)) * (list.length - 1))];
  const thickest = height * 0.13;
  const middle = height / 2;
  return Array.from({ length: count }, (_, i) => {
    const semitones = Math.max(-scale.range, Math.min(scale.range, at(pitch, i) ?? 0));
    const loud = 1 + ((at(level, i) ?? scale.loudest - QUIET_DB / 2) - scale.loudest) / QUIET_DB;
    return {
      x: (i / (count - 1)) * width,
      y: middle - (semitones / scale.range) * (middle - thickest),
      half: Math.max(0.5, Math.min(1, loud) * thickest),
    };
  });
}

const n = (v: number) => Math.round(v * 100) / 100;

/** Closed outline of a line whose thickness varies. */
export function ribbon(points: MelodyPoint[]): string {
  if (points.length < 2) return "";
  const top = points.map((p) => `${n(p.x)} ${n(p.y - p.half)}`);
  const bottom = points.map((p) => `${n(p.x)} ${n(p.y + p.half)}`).reverse();
  return `M${top.join("L")}L${bottom.join("L")}Z`;
}

/** Describe the shape for people who cannot see the drawing. */
export function melodyText(prosody: Prosody): string {
  const pitch = prosody.f0_semitones ?? [];
  if (pitch.length < 6) return "Pitch could not be measured";
  const mean = (list: number[]) => list.reduce((a, b) => a + b, 0) / list.length;
  const third = Math.floor(pitch.length / 3);
  const change = mean(pitch.slice(-third)) - mean(pitch.slice(0, third));
  const move = change > 1.5 ? "rises" : change < -1.5 ? "falls" : "ends near where it starts";
  const sorted = [...pitch].sort((a, b) => a - b);
  const span = sorted[Math.floor(sorted.length * 0.95)]! - sorted[Math.floor(sorted.length * 0.05)]!;
  return `Pitch ${move}, moving over ${span.toFixed(0)} semitones`;
}
