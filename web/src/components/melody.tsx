import type { Prosody, Segment } from "@/api/types";
import { melodyPoints, melodyText, ribbon, type MelodyScale } from "@/lib/melody";
import styles from "./melody.module.css";

const WIDTH = 480;

/** The pitch line of a sentence. Its thickness follows the loudness. */
export function Melody({
  segment,
  scale,
  height = 56,
  bare = false,
}: {
  segment: Pick<Segment, "prosody" | "words" | "start" | "end">;
  scale: MelodyScale;
  height?: number;
  /** Only the line, for the overview. */
  bare?: boolean;
}) {
  const { prosody, words, start, end } = segment;
  const x = (time: number) => Math.max(0, Math.min(1, (time - start) / (end - start))) * WIDTH;
  return (
    <svg
      className={styles.melody}
      viewBox={`0 0 ${WIDTH} ${height}`}
      height={height}
      preserveAspectRatio="none"
      {...(bare ? { "aria-hidden": true } : { role: "img", "aria-label": `${melodyText(prosody)}.` })}
    >
      {!bare && (
        <>
          {words
            .filter((w) => w.emphasized)
            .map((w) => (
              <rect
                key={w.start}
                className={styles.stress}
                x={x(w.start)}
                width={x(w.end) - x(w.start)}
                height={height}
              />
            ))}
          {[0.5, height - 0.5].map((y) => (
            <line key={y} className={styles.line} x2={WIDTH} y1={y} y2={y} />
          ))}
          <line className={`${styles.line} ${styles.middle}`} x2={WIDTH} y1={height / 2} y2={height / 2} />
        </>
      )}
      <path className={styles.voice} d={ribbon(melodyPoints(prosody, scale, WIDTH, height))} />
    </svg>
  );
}

const SAMPLE: Prosody = {
  pause_before: 0,
  pause_after: 0,
  syllables_per_second: 0,
  energy: "neutral",
  f0_semitones: [-1, 0, 2, 4, 5, 4, 1, -1, -2, -3, -4, -5],
  loudness_db: [-24, -14, -8, -4, 0, -3, -9, -13, -12, -16, -21, -28],
};

export function MelodyKey() {
  return (
    <p className={styles.key}>
      <svg viewBox="0 0 96 32" aria-hidden="true">
        <line className={`${styles.line} ${styles.middle}`} x2="96" y1="16" y2="16" />
        <path className={styles.voice} d={ribbon(melodyPoints(SAMPLE, { range: 6, loudest: 0 }, 96, 32))} />
      </svg>
      <span>
        Your speech melody: height is pitch, thickness is loudness, and the dashed line is your usual
        pitch. Shaded words are stressed.
      </span>
    </p>
  );
}
