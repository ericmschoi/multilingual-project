import type { LanguageState, Project } from "@/api/types";
import type { StatusTone } from "@/components/ui";
import { percent } from "./format";

interface Text {
  tone: StatusTone;
  text: string;
}

export function languageStatus(state: LanguageState): Text {
  switch (state.status) {
    case "ready":
      return state.needs_render
        ? { tone: "warn", text: "Rebuild needed" }
        : { tone: "ready", text: "Ready" };
    case "running":
      return { tone: "busy", text: percent(state.progress) };
    case "pending":
      return { tone: "idle", text: "Waiting" };
    case "failed":
      return { tone: "error", text: "Failed" };
    case "canceled":
      return { tone: "idle", text: "Canceled" };
  }
}

export function projectStatus(project: Project): Text {
  switch (project.status) {
    case "queued":
      return { tone: "idle", text: "Waiting to start" };
    case "analyzing":
      return { tone: "busy", text: "Analyzing your recording" };
    case "dubbing":
      return { tone: "busy", text: "Dubbing" };
    case "ready":
      return project.languages.some((l) => l.status === "failed")
        ? { tone: "warn", text: "Ready, but a language failed" }
        : { tone: "ready", text: "Ready" };
    case "failed":
      return { tone: "error", text: "Failed" };
    case "canceled":
      return { tone: "idle", text: "Canceled" };
  }
}
