import { ApiError, UNREACHABLE } from "@/api/client";

export interface Problem {
  title: string;
  message: string;
  /** What to do next. */
  advice?: string;
}

const KNOWN: Record<string, { title: string; advice?: string }> = {
  [UNREACHABLE]: {
    title: "Cannot reach the dubbing service",
    advice: "Try again when it is running. Nothing was changed.",
  },
  voice_mismatch: {
    title: "This is not the voice in your profile",
    advice:
      "Use a recording where you do most of the talking, or choose the profile that was made from this voice.",
  },
  consent_mismatch: {
    title: "The consent statement was not recognized",
    advice: "Record it again. Read the whole Korean sentence at a normal pace, close to the microphone.",
  },
  too_short: { title: "Not enough speech", advice: "Add another recording, or record a longer one." },
  too_long: { title: "The recording is too long", advice: "Cut it into shorter files and dub them one by one." },
  no_speech: {
    title: "No Korean speech was found",
    advice: "Play the file to check that your voice is audible, then try again.",
  },
  bad_audio: {
    title: "The file could not be read",
    advice: "Export it again as WAV, MP3 or MP4, then upload the new file.",
  },
  no_profile: { title: "The voice profile is missing", advice: "Create a voice profile, then start again." },
  translation_failed: { title: "The translation failed", advice: "Try this language again." },
  busy: { title: "Other work is still running", advice: "Wait until it ends, or cancel it first." },
  not_ready: { title: "Not ready yet", advice: "Wait until the dub is finished." },
  profile_not_ready: { title: "This voice cannot be used", advice: "Choose or create another voice." },
  interrupted: { title: "The work was interrupted" },
  internal_error: {
    title: "The dubbing service had a problem",
    advice: "Try again. If it fails again, look at the terminal that runs the service.",
  },
  unsupported_type: { title: "This file type is not supported", advice: "Choose another file." },
  empty_file: { title: "The file is empty", advice: "Choose another file." },
  too_large: { title: "The file is too large", advice: "Export a smaller file or cut it into parts." },
  not_found: { title: "This no longer exists", advice: "It may have been deleted." },
};

export function describeProblem(error: unknown): Problem {
  const { code, message } =
    error && typeof error === "object" && "code" in error && "message" in error
      ? { code: String(error.code), message: String(error.message) }
      : { code: "", message: "" };
  const known = KNOWN[code];
  return {
    title: known?.title ?? "Something went wrong",
    message: message || "An unexpected problem stopped this action.",
    advice: known ? known.advice : "Try again.",
  };
}

export function isUnreachable(error: unknown): boolean {
  return error instanceof ApiError && error.code === UNREACHABLE;
}
