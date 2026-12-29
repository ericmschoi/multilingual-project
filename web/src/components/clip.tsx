"use client";

import { useEffect, useRef, useState, type ReactNode } from "react";
import { claimPlayback, releasePlayback } from "@/lib/exclusive";
import { Icon } from "./icon";
import styles from "./clip.module.css";

/** Play button for one short recording. `label` names the recording, for example "take 1". */
export function Clip({ src, label, children }: { src: string; label: string; children?: ReactNode }) {
  const audio = useRef<HTMLAudioElement>(null);
  const [playing, setPlaying] = useState(false);
  const [share, setShare] = useState(0);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    const element = audio.current;
    return () => {
      element?.pause();
      if (element) releasePlayback(element);
    };
  }, [src]);

  function toggle() {
    const element = audio.current;
    if (!element) return;
    if (!element.paused) return element.pause();
    claimPlayback(element, () => element.pause());
    setFailed(false);
    element.play().catch((e: unknown) => {
      if (!(e instanceof DOMException && e.name === "AbortError")) setFailed(true);
    });
  }

  return (
    <div className={styles.clip}>
      <button
        type="button"
        className={styles.button}
        aria-label={`${playing ? "Pause" : "Play"} ${label}`}
        onClick={toggle}
      >
        <svg viewBox="0 0 48 48" aria-hidden="true">
          <circle cx="24" cy="24" r="22.5" pathLength={1} strokeDasharray={`${share} 1`} opacity={share ? 1 : 0} />
        </svg>
        <Icon name={playing ? "pause" : "play"} size={18} />
      </button>
      {/* No captions: the text of every clip is shown next to it. */}
      <audio
        ref={audio}
        src={src}
        preload="none"
        onPlay={() => setPlaying(true)}
        onPause={() => setPlaying(false)}
        onEnded={() => setShare(0)}
        onTimeUpdate={(e) => {
          const { currentTime, duration } = e.currentTarget;
          setShare(Number.isFinite(duration) && duration ? currentTime / duration : 0);
        }}
      />
      {failed ? <span className="small">This recording could not be played.</span> : children}
    </div>
  );
}
