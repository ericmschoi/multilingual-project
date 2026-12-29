"use client";

import { useEffect, useRef, useState } from "react";
import { judgeLevel, levelDb, levelShare, peak, type Level } from "./level";

type State = "idle" | "asking" | "recording";
export type RecorderProblem = "denied" | "missing" | "unsupported" | "failed";

const TYPES = ["audio/webm;codecs=opus", "audio/mp4", "audio/ogg;codecs=opus"];
const ENDINGS: Record<string, string> = { "audio/webm": "webm", "audio/mp4": "m4a", "audio/ogg": "ogg" };
const HISTORY = 80;

function problemOf(error: unknown): RecorderProblem {
  const name = error instanceof DOMException ? error.name : "";
  if (name === "NotAllowedError" || name === "SecurityError") return "denied";
  if (name === "NotFoundError" || name === "OverconstrainedError") return "missing";
  return "failed";
}

/** Record the microphone without the browser's noise reduction and automatic gain. */
export function useRecorder(name: string, onDone: (file: File, seconds: number) => void) {
  const [state, setState] = useState<State>("idle");
  const [problem, setProblem] = useState<RecorderProblem | null>(null);
  const [seconds, setSeconds] = useState(0);
  const [level, setLevel] = useState<Level>("good");
  const [history, setHistory] = useState<number[]>([]);
  const session = useRef<{ recorder: MediaRecorder; end: () => void } | null>(null);
  const closed = useRef(false);

  useEffect(() => {
    closed.current = false;
    return () => {
      closed.current = true;
      session.current?.end();
    };
  }, []);

  async function start() {
    setProblem(null);
    if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === "undefined") {
      setProblem("unsupported");
      return;
    }
    setState("asking");
    let stream: MediaStream;
    try {
      stream = await navigator.mediaDevices.getUserMedia({
        audio: { echoCancellation: false, noiseSuppression: false, autoGainControl: false },
      });
    } catch (error) {
      setProblem(problemOf(error));
      setState("idle");
      return;
    }
    if (closed.current) {
      stream.getTracks().forEach((t) => t.stop());
      return;
    }

    const context = new AudioContext();
    const analyser = context.createAnalyser();
    analyser.fftSize = 2048;
    context.createMediaStreamSource(stream).connect(analyser);
    const samples = new Float32Array(analyser.fftSize);
    const mimeType = TYPES.find((t) => MediaRecorder.isTypeSupported(t));
    const recorder = new MediaRecorder(stream, { mimeType, audioBitsPerSecond: 256_000 });
    const parts: Blob[] = [];
    const levels: number[] = [];
    let clippedAt = -Infinity;
    const began = performance.now();

    const meter = setInterval(() => {
      analyser.getFloatTimeDomainData(samples);
      const now = performance.now();
      if (peak(samples) >= 0.985) clippedAt = now;
      levels.push(levelDb(samples));
      if (levels.length > HISTORY) levels.shift();
      setHistory(levels.map(levelShare));
      setSeconds((now - began) / 1000);
      // Give the speaker a moment before saying that it is too quiet.
      const early = levels.length < 25;
      const judged = judgeLevel(levels.slice(-40), now - clippedAt < 2000 ? 1 : 0);
      setLevel(early && judged === "quiet" ? "good" : judged);
    }, 60);

    const end = () => {
      clearInterval(meter);
      stream.getTracks().forEach((t) => t.stop());
      void context.close();
      session.current = null;
    };
    recorder.ondataavailable = (e) => parts.push(e.data);
    recorder.onerror = () => {
      end();
      setProblem("failed");
      setState("idle");
    };
    recorder.onstop = () => {
      const length = (performance.now() - began) / 1000;
      end();
      if (closed.current) return;
      setState("idle");
      const type = (recorder.mimeType || mimeType || "audio/webm").split(";")[0]!;
      const file = new File(parts, `${name}.${ENDINGS[type] ?? "webm"}`, { type });
      if (file.size) onDone(file, length);
      else setProblem("failed");
    };
    session.current = { recorder, end };
    setHistory([]);
    setSeconds(0);
    recorder.start(1000);
    setState("recording");
  }

  function stop() {
    const recorder = session.current?.recorder;
    if (recorder && recorder.state !== "inactive") recorder.stop();
  }

  return { state, problem, seconds, level, history, start, stop };
}
