"use client";

import { useEffect, useId, useState } from "react";
import type { Limits } from "@/api/types";
import { checkFile, readSeconds } from "@/lib/files";
import { clock, duration, fileSize } from "@/lib/format";
import { ribbon } from "@/lib/melody";
import type { Level } from "@/lib/level";
import { useRecorder, type RecorderProblem } from "@/lib/use-recorder";
import { Clip } from "./clip";
import { Icon } from "./icon";
import { Button, IconButton, Notice } from "./ui";
import styles from "./recorder.module.css";
import ui from "./ui.module.css";

export interface Take {
  id: string;
  file: File;
  url: string;
  seconds: number | null;
}

export function makeTake(file: File, seconds: number | null): Take {
  return { id: crypto.randomUUID(), file, url: URL.createObjectURL(file), seconds };
}

const PROBLEMS: Record<RecorderProblem, { title: string; advice: string }> = {
  denied: {
    title: "The browser blocked the microphone",
    advice: "Allow the microphone for this page in the address bar, then press Record again.",
  },
  missing: { title: "No microphone was found", advice: "Connect one, then press Record again." },
  unsupported: { title: "This browser cannot record", advice: "Record in another app and upload the file." },
  failed: {
    title: "The recording failed",
    advice: "Close other apps that use the microphone and record again, or upload a file.",
  },
};

const LEVELS: Record<Level, string> = {
  good: "Level is good",
  quiet: "Too quiet. Move closer or raise the input volume.",
  loud: "Too loud. Move back or lower the input volume.",
};

function Meter({ history }: { history: number[] }) {
  const points = history.map((v, i) => ({ x: 320 - (history.length - 1 - i) * 4, y: 24, half: 0.5 + v * 21 }));
  return (
    <svg className={styles.meter} viewBox="0 0 320 48" preserveAspectRatio="none" aria-hidden="true">
      <line x2="320" y1="24" y2="24" />
      <path d={ribbon(points)} />
    </svg>
  );
}

/** Record with the microphone or choose files. */
export function Recorder({
  name,
  recordLabel,
  limits,
  multiple = false,
  onTakes,
}: {
  /** File name of a recording, without its ending. */
  name: string;
  recordLabel: string;
  limits: Limits;
  multiple?: boolean;
  onTakes: (takes: Take[]) => void;
}) {
  const recorder = useRecorder(name, (file, seconds) => onTakes([makeTake(file, seconds)]));
  const [refused, setRefused] = useState<string[]>([]);
  // The stop button disappears after recording; keep the keyboard focus here.
  const [used, setUsed] = useState(false);
  const id = useId();

  async function choose(files: File[]) {
    const good: Take[] = [];
    const bad: string[] = [];
    for (const file of files) {
      const seconds = checkFile(file, limits) ? null : await readSeconds(file);
      const problem = checkFile(file, limits, seconds);
      if (problem) bad.push(problem);
      else good.push(makeTake(file, seconds));
    }
    setRefused(bad);
    if (good.length) onTakes(good);
  }

  if (recorder.state === "recording") {
    return (
      <div className={styles.live}>
        <span className={styles.dot}>
          <Icon name="record" />
          <span className="hidden">Recording</span>
        </span>
        <Meter history={recorder.history} />
        <span className={`${styles.time} number`} role="timer">
          {clock(recorder.seconds)}
        </span>
        <p className={styles.level} data-level={recorder.level} role="status">
          {LEVELS[recorder.level]}
        </p>
        <Button look="primary" onClick={recorder.stop} autoFocus style={{ gridColumn: "1 / -1" }}>
          <Icon name="stop" size={18} /> Stop recording
        </Button>
      </div>
    );
  }

  const problem = recorder.problem && PROBLEMS[recorder.problem];
  return (
    <>
      <div className={styles.controls}>
        <Button
          onClick={() => {
            setRefused([]);
            setUsed(true);
            void recorder.start();
          }}
          autoFocus={used}
          disabled={recorder.state === "asking"}
        >
          <span className={styles.dot} style={{ display: "grid" }}>
            <Icon name="record" />
          </span>
          {recorder.state === "asking" ? "Waiting for the microphone" : recordLabel}
        </Button>
        <span className={`${ui.button} ${styles.file}`}>
          <Icon name="upload" />
          <label htmlFor={id}>{multiple ? "Upload files" : "Upload a file"}</label>
          <input
            id={id}
            type="file"
            accept={limits.extensions.join(",")}
            multiple={multiple}
            onChange={(e) => {
              void choose([...(e.target.files ?? [])]);
              e.target.value = "";
            }}
          />
        </span>
      </div>
      {recorder.state === "asking" && (
        <p role="status">Allow the microphone if the browser or your Mac asks for it.</p>
      )}
      {problem && (
        <Notice tone="error" title={problem.title}>
          <p>{problem.advice}</p>
        </Notice>
      )}
      {refused.length > 0 && (
        <Notice tone="error" title="This file cannot be used">
          {refused.map((text) => (
            <p key={text}>{text}</p>
          ))}
        </Notice>
      )}
    </>
  );
}

export function TakeRow({ take, name, onRemove }: { take: Take; name: string; onRemove: () => void }) {
  return (
    <div className={styles.take}>
      <Clip src={take.url} label={name}>
        <span>
          <span className={styles.takeName}>{name}</span>
          <br />
          <span className="quiet small number">
            {take.seconds !== null && `${duration(take.seconds)} · `}
            {fileSize(take.file.size)}
          </span>
        </span>
      </Clip>
      <IconButton look="plain" icon="trash" label={`Remove ${name}`} onClick={onRemove} />
    </div>
  );
}

/** Free the memory of recordings that are no longer shown. */
export function useTakeUrls(takes: Take[]) {
  const [seen] = useState(() => new Map<string, string>());
  useEffect(() => {
    const now = new Set(takes.map((t) => t.id));
    takes.forEach((t) => seen.set(t.id, t.url));
    for (const [id, url] of seen) {
      if (!now.has(id)) {
        URL.revokeObjectURL(url);
        seen.delete(id);
      }
    }
  }, [takes, seen]);
}
