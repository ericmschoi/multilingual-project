import { describe, expect, it } from "vitest";
import type { Job } from "@/api/types";
import { finishedKey, isActive, jobStep, latestJob, pollDelay, POLL_MS } from "./jobs";

const job = (change: Partial<Job>): Job => ({
  id: "a",
  kind: "regenerate",
  status: "running",
  stage: "",
  progress: 0,
  message: "",
  cancel_requested: false,
  profile_id: null,
  project_id: "p",
  lang: "en",
  segment_id: 0,
  error: null,
  created_at: "2026-01-01T00:00:00Z",
  started_at: null,
  finished_at: null,
  ...change,
});

describe("polling", () => {
  it.each(["queued", "running", "processing", "analyzing", "dubbing"])("continues while %s", (status) =>
    expect(pollDelay({ status })).toBe(POLL_MS),
  );
  it.each(["succeeded", "failed", "canceled", "ready"])("stops when %s", (status) => {
    expect(isActive({ status })).toBe(false);
    expect(pollDelay({ status })).toBe(0);
  });
  it("continues while any item is active", () => {
    expect(pollDelay([{ status: "ready" }, { status: "running" }])).toBe(POLL_MS);
    expect(pollDelay([null, undefined])).toBe(0);
  });
});

it("finishedKey changes when a job ends, not when it progresses", () => {
  const before = finishedKey([job({ progress: 0.1 }), job({ id: "b", status: "succeeded" })]);
  expect(finishedKey([job({ progress: 0.9 }), job({ id: "b", status: "succeeded" })])).toBe(before);
  expect(finishedKey([job({ status: "failed" }), job({ id: "b", status: "succeeded" })])).not.toBe(before);
});

it("latestJob matches kind, language and sentence, newest first", () => {
  const jobs = [
    job({ id: "render", kind: "render", segment_id: null }),
    job({ id: "new", segment_id: 2 }),
    job({ id: "old", segment_id: 2 }),
  ];
  expect(latestJob(jobs, { kind: "regenerate", lang: "en", segment_id: 2 })?.id).toBe("new");
  expect(latestJob(jobs, { kind: "regenerate", lang: "ja", segment_id: 2 })).toBeUndefined();
  expect(latestJob(jobs, { kind: "render", lang: "en" })?.id).toBe("render");
});

it("jobStep puts canceling first and falls back to the message", () => {
  expect(jobStep(job({ cancel_requested: true, stage: "mix" }))).toMatch(/^Stopping/);
  expect(jobStep(job({ status: "queued" }))).toMatch(/^Waiting/);
  expect(jobStep(job({ stage: "mix" }))).toBe("Mixing");
  expect(jobStep(job({ stage: "new-stage", message: "Doing it" }))).toBe("Doing it");
});
