"use client";

import { useSyncExternalStore } from "react";
import type { Lang, Segment } from "@/api/types";

export interface Draft {
  text: string;
  emphasis: string[];
}

/** Unsaved edits. They outlive a sentence being closed and a change of screen. */
let drafts: Readonly<Record<string, Draft>> = {};
const listeners = new Set<() => void>();

function warn(event: BeforeUnloadEvent) {
  event.preventDefault();
}

export function draftKey(project: string, lang: Lang, segment: number): string {
  return `${project}/${lang}/${segment}`;
}

export function setDraft(key: string, draft: Draft | null): void {
  const rest = { ...drafts };
  delete rest[key];
  drafts = draft ? { ...rest, [key]: draft } : rest;
  window.removeEventListener("beforeunload", warn);
  if (Object.keys(drafts).length) window.addEventListener("beforeunload", warn);
  listeners.forEach((run) => run());
}

/** After `sent` was saved, keep only what was typed since then. */
export function settleDraft(key: string, sent: Draft, saved: NonNullable<Segment["translation"]>): void {
  const now = drafts[key];
  setDraft(key, now && now !== sent ? changed(now, saved) : null);
}

/** Only the sentence with this key renders when its draft changes. */
export function useDraft(key: string): Draft | undefined {
  const read = () => drafts[key];
  return useSyncExternalStore(
    (run) => {
      listeners.add(run);
      return () => listeners.delete(run);
    },
    read,
    read,
  );
}

/** Null when the draft equals the saved translation. */
export function changed(draft: Draft, saved: NonNullable<Segment["translation"]>): Draft | null {
  const same =
    draft.text === saved.text &&
    [...draft.emphasis].sort().join("\n") === [...(saved.emphasis ?? [])].sort().join("\n");
  return same ? null : draft;
}
