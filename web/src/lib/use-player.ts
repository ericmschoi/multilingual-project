"use client";

import { useEffect, useState, useSyncExternalStore } from "react";
import { apiUrl } from "@/api/client";
import { AbPlayer, type PlayerState } from "./ab-player";

/** A player for one language. Render it only in the browser, after the data has loaded. */
export function useAbPlayer(original: string | null, dub: string | null): AbPlayer {
  const [player] = useState(() => new AbPlayer({ original: new Audio(), dub: new Audio() }));
  useEffect(() => player.connect(), [player]);
  useEffect(() => player.setSources({ original: original && apiUrl(original), dub: dub && apiUrl(dub) }), [player, original, dub]);
  return player;
}

/** Follow one primitive value of the player, so that a component renders only when it changes. */
export function usePlayerValue<T extends string | number | boolean | null>(
  player: AbPlayer,
  select: (state: PlayerState) => T,
): T {
  const read = () => select(player.getState());
  return useSyncExternalStore(player.subscribe, read, read);
}
