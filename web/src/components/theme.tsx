"use client";

import { useStored } from "@/lib/stored";
import { IconButton } from "./ui";

const NEXT = { system: "light", light: "dark", dark: "system" } as const;
type Theme = keyof typeof NEXT;

export function ThemeButton() {
  const [stored, store] = useStored("theme", "system");
  const theme = (stored in NEXT ? stored : "system") as Theme;
  const next = NEXT[theme];
  function change() {
    if (next === "system") delete document.documentElement.dataset.theme;
    else document.documentElement.dataset.theme = next;
    store(next);
  }
  return (
    <IconButton look="plain" icon="theme" label={`Theme: ${theme}. Change to ${next}`} onClick={change} />
  );
}
