import type { Job, Lang } from "@/api/types";

export const POLL_MS = 1000;

type Progressing = { status: string } | null | undefined;

const ACTIVE = new Set(["queued", "running", "processing", "analyzing", "dubbing"]);

export function isActive(item: Progressing): boolean {
  return item != null && ACTIVE.has(item.status);
}

/** Poll every second while something is running, otherwise stop. */
export function pollDelay(items: Progressing | Progressing[]): number {
  return (Array.isArray(items) ? items : [items]).some(isActive) ? POLL_MS : 0;
}

/** Changes whenever a job ends, so dependent data can be loaded again. */
export function finishedKey(jobs: Job[]): string {
  return jobs
    .filter((j) => !isActive(j))
    .map((j) => j.id)
    .sort()
    .join();
}

type Filter = { kind: Job["kind"]; lang: Lang; segment_id?: number };

/** The most recent matching job. The API lists the newest first. */
export function latestJob(jobs: Job[], want: Filter): Job | undefined {
  return jobs.find(
    (j) =>
      j.kind === want.kind &&
      j.lang === want.lang &&
      (want.segment_id === undefined || j.segment_id === want.segment_id),
  );
}

const STAGES: Record<string, string> = {
  profile: "Measuring your voice",
  consent: "Checking the consent recording",
  separate: "Separating voice and background",
  verify: "Checking that it is your voice",
  transcribe: "Transcribing",
  prosody: "Measuring pitch and loudness",
  translate: "Translating",
  synthesize: "Speaking the translation",
  score: "Scoring the takes",
  mix: "Mixing",
};

export function jobStep(job: Job): string {
  if (job.cancel_requested) return "Stopping after this step";
  if (job.status === "queued") return "Waiting for earlier work to finish";
  return STAGES[job.stage] ?? (job.message || "Starting");
}
