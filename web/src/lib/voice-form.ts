"use client";

import { useSyncExternalStore } from "react";
import type { Take } from "@/components/recorder";

interface VoiceForm {
  statement: Take | null;
  voice: Take[];
  /** The profile that was made from these recordings. */
  madeId: string | null;
}

const EMPTY: VoiceForm = { statement: null, voice: [], madeId: null };

/** Recordings take minutes to make, so they outlive a change of screen. */
let form = EMPTY;
const listeners = new Set<() => void>();

export function updateVoiceForm(change: (form: VoiceForm) => Partial<VoiceForm>): void {
  form = { ...form, ...change(form) };
  listeners.forEach((run) => run());
}

export const resetVoiceForm = () => updateVoiceForm(() => EMPTY);

function subscribe(run: () => void) {
  listeners.add(run);
  return () => listeners.delete(run);
}

export function useVoiceForm(): VoiceForm {
  return useSyncExternalStore(
    subscribe,
    () => form,
    () => EMPTY,
  );
}
