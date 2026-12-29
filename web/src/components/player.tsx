"use client";

import { useEffect, useMemo, useRef, type KeyboardEvent, type ReactNode } from "react";
import type { Segment } from "@/api/types";
import { sentenceAt, type AbPlayer, type Side } from "@/lib/ab-player";
import { clock } from "@/lib/format";
import type { MelodyScale } from "@/lib/melody";
import { usePlayerValue } from "@/lib/use-player";
import { Icon } from "./icon";
import { Melody } from "./melody";
import styles from "./player.module.css";

const SIDES: { side: Side; name: string }[] = [
  { side: "original", name: "Original" },
  { side: "dub", name: "Dub" },
];

/** Long recordings scroll instead of being squeezed. */
const MIN_PIXELS_PER_SECOND = 14;

export function Player({
  player,
  segments,
  scale,
  available,
  duration,
  dock = false,
  children,
}: {
  player: AbPlayer;
  segments: Segment[];
  scale: MelodyScale;
  available: Record<Side, boolean>;
  duration: number;
  /** Stay at the bottom of the window while the page scrolls. */
  dock?: boolean;
  children?: ReactNode;
}) {
  const side = usePlayerValue(player, (s) => s.side);
  const playing = usePlayerValue(player, (s) => s.playing);
  const failed = usePlayerValue(player, (s) => s.failed);
  return (
    <section
      className={dock ? `${styles.player} ${styles.dock}` : styles.player}
      data-side={side}
      data-dock={dock || undefined}
      aria-label="Player"
    >
      <div className={styles.controls}>
        <button
          type="button"
          className={styles.play}
          aria-label={playing ? "Pause" : `Play the ${side}`}
          disabled={!available[side]}
          onClick={() => player.toggle()}
        >
          <Icon name={playing ? "pause" : "play"} size={24} />
        </button>
        <fieldset className={styles.sides}>
          <legend className="hidden">Listen to</legend>
          {SIDES.map((s) => (
            <label key={s.side} data-side={s.side}>
              <input
                type="radio"
                name="side"
                checked={side === s.side}
                disabled={!available[s.side]}
                onChange={() => player.switchTo(s.side)}
              />
              {s.name}
            </label>
          ))}
        </fieldset>
        <Time player={player} duration={duration} />
        {failed && (
          <p className={styles.failed} role="alert">
            The {failed} could not be played. Press play to try again.
          </p>
        )}
        <div className={styles.end}>{children}</div>
      </div>
      <Timeline player={player} segments={segments} scale={scale} duration={duration} />
    </section>
  );
}

function Time({ player, duration }: { player: AbPlayer; duration: number }) {
  const text = usePlayerValue(player, (s) => clock(s.time));
  return (
    <span className={`${styles.time} number`}>
      {text} <span className="quiet">/ {clock(duration)}</span>
    </span>
  );
}

function Timeline({
  player,
  segments,
  scale,
  duration,
}: {
  player: AbPlayer;
  segments: Segment[];
  scale: MelodyScale;
  duration: number;
}) {
  const head = useRef<HTMLDivElement>(null);
  const scroller = useRef<HTMLDivElement>(null);
  const starts = useMemo(() => segments.map((s) => s.start), [segments]);
  const current = usePlayerValue(player, (s) => sentenceAt(starts, s.time));
  const second = usePlayerValue(player, (s) => Math.floor(s.time));
  const length = Math.max(duration, segments.at(-1)?.end ?? 0, 0.1);
  const share = (time: number) => `${(Math.min(time, length) / length) * 100}%`;

  // The line moves on every frame, so it is updated without rendering.
  useEffect(() => {
    const move = () => {
      const { time, playing } = player.getState();
      const x = Math.min(time / length, 1);
      if (head.current) head.current.style.left = `${x * 100}%`;
      const box = scroller.current;
      if (!box || !playing || box.scrollWidth <= box.clientWidth) return;
      const at = x * box.scrollWidth;
      if (at < box.scrollLeft || at > box.scrollLeft + box.clientWidth * 0.9) {
        box.scrollLeft = at - box.clientWidth * 0.1;
      }
    };
    move();
    return player.subscribe(move);
  }, [player, length]);

  function onKeyDown(event: KeyboardEvent) {
    const { time } = player.getState();
    const step = { ArrowLeft: -2, ArrowDown: -2, ArrowRight: 2, ArrowUp: 2, PageDown: -10, PageUp: 10 }[event.key];
    const to = event.key === "Home" ? 0 : event.key === "End" ? length : step && time + step;
    if (to === undefined) return;
    event.preventDefault();
    player.seek(to);
  }

  return (
    <div className={styles.scroller} ref={scroller}>
      <div
        className={styles.timeline}
        style={{ width: `max(100%, ${Math.round(length * MIN_PIXELS_PER_SECOND)}px)` }}
        role="slider"
        tabIndex={0}
        aria-label="Position"
        aria-valuemin={0}
        aria-valuemax={Math.round(length)}
        aria-valuenow={second}
        aria-valuetext={`${clock(second)}${current >= 0 ? `, sentence ${current + 1}` : ""}`}
        onKeyDown={onKeyDown}
        onClick={(e) => {
          const box = e.currentTarget.getBoundingClientRect();
          player.seek(((e.clientX - box.left) / box.width) * length);
        }}
      >
        {segments.map((s, i) => (
          <div
            key={s.id}
            className={styles.sentence}
            data-current={i === current}
            data-mark={s.stale ? "old" : undefined}
            style={{ left: share(s.start), width: share(s.end - s.start) }}
          >
            <Melody segment={s} scale={scale} height={48} bare />
          </div>
        ))}
        <div ref={head} className={styles.head} />
      </div>
    </div>
  );
}
