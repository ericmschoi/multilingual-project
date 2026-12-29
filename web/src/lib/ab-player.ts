import { claimPlayback, releasePlayback } from "./exclusive";

export type Side = "original" | "dub";
export type Media = Pick<
  HTMLMediaElement,
  | "currentTime"
  | "duration"
  | "src"
  | "readyState"
  | "preload"
  | "play"
  | "pause"
  | "load"
  | "addEventListener"
  | "removeEventListener"
  | "removeAttribute"
>;

export interface PlayerState {
  side: Side;
  playing: boolean;
  time: number;
  duration: number;
  /** The side whose audio could not be loaded. */
  failed: Side | null;
}

const OTHER: Record<Side, Side> = { original: "dub", dub: "original" };

/**
 * Plays the original and the dub on one timeline. Both files cover the same recording, so
 * switching sides, or loading a new render, continues from the same second.
 */
export class AbPlayer {
  private state: PlayerState = { side: "dub", playing: false, time: 0, duration: 0, failed: null };
  private urls: Record<Side, string | null> = { original: null, dub: null };
  private listeners = new Set<() => void>();
  private stopAt: number | null = null;
  private frame = 0;
  private cleanup: (() => void)[] = [];

  constructor(private media: Record<Side, Media>) {}

  /** Start listening to the audio elements. Returns the function that ends it. */
  connect(): () => void {
    for (const side of ["original", "dub"] as const) {
      this.on(side, "loadedmetadata", () => {
        const element = this.media[side];
        if (side === this.state.side || !this.state.duration) {
          this.set({ duration: element.duration });
        }
        // A position set before the file is known can be lost.
        if (Math.abs(element.currentTime - this.state.time) > 0.05) this.place(side);
      });
      this.on(side, "ended", () => {
        if (side === this.state.side) this.pause();
      });
      this.on(side, "error", () => {
        if (!this.urls[side]) return;
        this.set({ failed: side });
        if (side === this.state.side) this.pause();
      });
      // The system can pause playback, for example when headphones are unplugged.
      this.on(side, "pause", () => {
        if (side === this.state.side && this.state.playing) this.pause();
      });
    }
    return () => {
      this.pause();
      this.cleanup.forEach((run) => run());
      this.cleanup = [];
      this.setSources({ original: null, dub: null });
    };
  }

  private on(side: Side, event: string, run: () => void): void {
    this.media[side].addEventListener(event, run);
    this.cleanup.push(() => this.media[side].removeEventListener(event, run));
  }

  getState = (): PlayerState => this.state;

  subscribe = (listener: () => void): (() => void) => {
    this.listeners.add(listener);
    return () => this.listeners.delete(listener);
  };

  private set(change: Partial<PlayerState>): void {
    this.state = { ...this.state, ...change };
    this.listeners.forEach((run) => run());
  }

  private place(side: Side): void {
    this.media[side].currentTime = this.state.time;
  }

  /** Give both files. Changing one keeps the position and continues playing. */
  setSources(urls: Record<Side, string | null>): void {
    for (const side of ["original", "dub"] as const) {
      if (this.urls[side] === urls[side]) continue;
      const element = this.media[side];
      const resume = this.state.playing && side === this.state.side;
      if (resume) this.pause();
      this.urls[side] = urls[side];
      if (this.state.failed === side) this.set({ failed: null });
      if (urls[side]) {
        element.preload = "metadata";
        element.src = urls[side];
        element.load();
        this.place(side);
        if (resume) void this.play();
      } else {
        element.removeAttribute("src");
        element.load();
      }
    }
  }

  async play(): Promise<void> {
    const { side, time, duration } = this.state;
    if (!this.urls[side]) return;
    claimPlayback(this, () => this.pause());
    if (duration && time >= duration - 0.05) this.set({ time: 0 });
    this.place(side);
    this.set({ playing: true, failed: null });
    this.tick();
    try {
      await this.media[side].play();
    } catch (error) {
      // Switching sides or pausing quickly interrupts play(); that is not a failure.
      if (error instanceof DOMException && error.name === "AbortError") return;
      this.set({ failed: side });
      this.pause();
    }
  }

  pause(): void {
    this.halt();
    this.media[this.state.side].pause();
    releasePlayback(this);
  }

  private halt(): void {
    cancelAnimationFrame(this.frame);
    this.stopAt = null;
    if (this.state.playing) this.set({ playing: false });
  }

  toggle(): void {
    if (this.state.playing) this.pause();
    else void this.play();
  }

  seek(time: number): void {
    this.stopAt = null;
    const end = this.state.duration || Infinity;
    this.set({ time: Math.max(0, Math.min(time, end)) });
    this.place(this.state.side);
  }

  /** Play one stretch, for example a sentence, and stop at its end. */
  playRange(start: number, end: number): void {
    this.seek(start);
    void this.play();
    this.stopAt = end;
  }

  switchTo(side: Side): void {
    const from = this.state.side;
    if (side === from || !this.urls[side]) return;
    const { playing } = this.state;
    const time = playing ? this.media[from].currentTime : this.state.time;
    const duration = this.media[side].duration || this.state.duration;
    // Change the state first, so the pause below is not taken for the system's.
    this.set({ side, time, duration, failed: null });
    this.media[from].pause();
    this.place(side);
    if (playing) {
      const { stopAt } = this;
      void this.play();
      this.stopAt = stopAt;
    }
  }

  switchSide(): void {
    this.switchTo(OTHER[this.state.side]);
  }

  private tick = (): void => {
    cancelAnimationFrame(this.frame);
    if (!this.state.playing) return;
    const element = this.media[this.state.side];
    // Until the file is loaded, the element still reports 0.
    if (element.readyState >= 1) this.set({ time: element.currentTime });
    if (this.stopAt !== null && this.state.time >= this.stopAt) this.pause();
    else this.frame = requestAnimationFrame(this.tick);
  };
}

/** Index of the sentence at a time: the last one that has started. -1 before the first. */
export function sentenceAt(starts: number[], time: number): number {
  let found = -1;
  for (const [i, start] of starts.entries()) if (start <= time + 0.02) found = i;
  return found;
}
