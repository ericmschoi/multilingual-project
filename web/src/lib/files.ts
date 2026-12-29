import type { Limits } from "@/api/types";
import { duration, fileSize } from "./format";

export function extension(name: string): string {
  return /\.[^.]+$/.exec(name)?.[0].toLowerCase() ?? "";
}

/** Problem with a chosen file, or null. Uses the rules of the API. */
export function checkFile(file: File, limits: Limits, seconds?: number | null): string | null {
  if (!limits.extensions.includes(extension(file.name))) {
    return `${file.name} is not a supported type. Use ${limits.extensions.join(", ")}.`;
  }
  if (file.size === 0) return `${file.name} is empty. Choose another file.`;
  if (file.size > limits.max_upload_bytes) {
    return `${file.name} is ${fileSize(file.size)}. The limit is ${fileSize(limits.max_upload_bytes)}.`;
  }
  if (seconds && seconds > limits.max_input_seconds) {
    return `${file.name} is ${duration(seconds)} long. The limit is ${duration(limits.max_input_seconds)}.`;
  }
  return null;
}

/** Length in seconds, or null when this browser cannot read the format. */
export function readSeconds(file: File): Promise<number | null> {
  return new Promise((resolve) => {
    const media = document.createElement("video");
    const url = URL.createObjectURL(file);
    const done = (value: number | null) => {
      clearTimeout(timer);
      URL.revokeObjectURL(url);
      resolve(value);
    };
    const timer = setTimeout(() => done(null), 4000);
    media.preload = "metadata";
    media.onloadedmetadata = () => done(Number.isFinite(media.duration) ? media.duration : null);
    media.onerror = () => done(null);
    media.src = url;
  });
}
