"use client";

import { useSyncExternalStore } from "react";

const listeners = new Set<() => void>();

function subscribe(run: () => void) {
  listeners.add(run);
  window.addEventListener("storage", run);
  return () => {
    listeners.delete(run);
    window.removeEventListener("storage", run);
  };
}

function read(key: string): string | null {
  try {
    return localStorage.getItem(key);
  } catch {
    return null; // storage can be blocked
  }
}

/** A small setting kept in this browser. */
export function useStored(key: string, initial: string): [string, (value: string) => void] {
  const value = useSyncExternalStore(
    subscribe,
    () => read(key) ?? initial,
    () => initial,
  );
  return [
    value,
    (next) => {
      try {
        localStorage.setItem(key, next);
      } catch {
        // The setting then lasts until the page is closed.
      }
      listeners.forEach((run) => run());
    },
  ];
}
