import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { AbPlayer, sentenceAt, type Media, type Side } from "./ab-player";

/** An audio element that plays in step with fake timers. */
class FakeMedia extends EventTarget {
  duration = NaN;
  readyState = 0;
  preload = "";
  paused = true;
  refuse: Error | null = null;
  private url = "";
  private offset = 0;
  private since = 0;

  get src() {
    return this.url;
  }
  set src(url: string) {
    this.url = url;
  }
  get currentTime() {
    return this.offset + (this.paused ? 0 : (performance.now() - this.since) / 1000);
  }
  set currentTime(time: number) {
    this.offset = time;
    this.since = performance.now();
  }
  load() {
    this.pause();
    this.offset = 0;
    this.readyState = 0;
    this.duration = NaN;
  }
  loaded(duration = 10) {
    this.readyState = 4;
    this.duration = duration;
    this.dispatchEvent(new Event("loadedmetadata"));
  }
  play = vi.fn(async () => {
    if (this.refuse) throw this.refuse;
    this.since = performance.now();
    this.paused = false;
  });
  pause = vi.fn(() => {
    this.offset = this.currentTime;
    this.paused = true;
  });
  removeAttribute() {
    this.url = "";
  }
}

let media: Record<Side, FakeMedia>;
let player: AbPlayer;
let disconnect: () => void;

function make(): { media: Record<Side, FakeMedia>; player: AbPlayer; disconnect: () => void } {
  const elements = { original: new FakeMedia(), dub: new FakeMedia() };
  const made = new AbPlayer(elements as unknown as Record<Side, Media>);
  const end = made.connect();
  made.setSources({ original: "/original", dub: "/dub-1" });
  elements.original.loaded();
  elements.dub.loaded();
  return { media: elements, player: made, disconnect: end };
}

beforeEach(() => {
  vi.useFakeTimers({ toFake: ["requestAnimationFrame", "cancelAnimationFrame", "performance"] });
  ({ media, player, disconnect } = make());
});
afterEach(() => {
  disconnect();
  vi.useRealTimers();
});

describe("AbPlayer", () => {
  it("continues from the same position when switching while playing", async () => {
    player.seek(2);
    await player.play();
    vi.advanceTimersByTime(1500);
    player.switchTo("original");
    expect(media.original.currentTime).toBeCloseTo(3.5, 1);
    expect(media.dub.paused).toBe(true);
    expect(media.original.paused).toBe(false);
    vi.advanceTimersByTime(1000);
    expect(player.getState()).toMatchObject({ side: "original", playing: true });
    expect(player.getState().time).toBeCloseTo(4.5, 1);
  });

  it("keeps the position when switching while paused", async () => {
    player.seek(6);
    player.switchTo("original");
    expect(player.getState()).toMatchObject({ side: "original", playing: false, time: 6 });
    expect(media.original.play).not.toHaveBeenCalled();
    await player.play();
    expect(media.original.currentTime).toBeCloseTo(6, 1);
  });

  it("keeps position and playback when a new render replaces the dub", async () => {
    player.seek(4);
    await player.play();
    player.setSources({ original: "/original", dub: "/dub-2" });
    expect(media.dub.src).toBe("/dub-2");
    media.dub.currentTime = 0; // some browsers ignore a position set before loading
    media.dub.loaded();
    expect(media.dub.currentTime).toBeCloseTo(4, 1);
    expect(player.getState().playing).toBe(true);
  });

  it("stops at the end of a sentence, also after switching sides", async () => {
    player.playRange(1, 3);
    vi.advanceTimersByTime(1000);
    player.switchSide();
    vi.advanceTimersByTime(2000);
    expect(player.getState().playing).toBe(false);
    expect(player.getState().time).toBeCloseTo(3, 1);
  });

  it("forgets the end of the sentence after seeking", async () => {
    player.playRange(1, 2);
    player.seek(5);
    vi.advanceTimersByTime(1000);
    expect(player.getState().playing).toBe(true);
  });

  it("limits seeking to the recording and restarts at the end", async () => {
    player.seek(-3);
    expect(player.getState().time).toBe(0);
    player.seek(99);
    expect(player.getState().time).toBe(10);
    await player.play();
    expect(player.getState().time).toBeLessThan(0.1);
  });

  it("reports a file that cannot be played and stays usable", async () => {
    media.dub.refuse = new DOMException("", "NotSupportedError");
    await player.play();
    expect(player.getState()).toMatchObject({ playing: false, failed: "dub" });
    player.switchTo("original");
    expect(player.getState().failed).toBeNull();
  });

  it("does not take an interrupted start for a failure", async () => {
    media.dub.refuse = new DOMException("", "AbortError");
    await player.play();
    expect(player.getState().failed).toBeNull();
  });

  it("stays on the dub while its address is still loading", () => {
    player.setSources({ original: "/original", dub: null });
    expect(player.getState().side).toBe("dub");
  });

  it("stops when another player starts", async () => {
    const other = make();
    await player.play();
    await other.player.play();
    expect(player.getState().playing).toBe(false);
    expect(other.player.getState().playing).toBe(true);
    other.disconnect();
  });
});

it("sentenceAt finds the sentence that started last", () => {
  const starts = [0.8, 4, 7.2];
  expect([0, 0.8, 3.9, 4, 100].map((t) => sentenceAt(starts, t))).toEqual([-1, 0, 0, 1, 2]);
});
