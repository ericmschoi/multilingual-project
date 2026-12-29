import { renderHook } from "@testing-library/react";
import { expect, it } from "vitest";
import { setDraft, settleDraft, useDraft, type Draft } from "./drafts";

const saved = { text: "Sent.", emphasis: [] } as unknown as Parameters<typeof settleDraft>[2];
const sent: Draft = { text: "Sent.", emphasis: [] };
const read = () => renderHook(() => useDraft("k")).result.current;

it("clears a draft that was saved", () => {
  setDraft("k", sent);
  settleDraft("k", sent, saved);
  expect(read()).toBeUndefined();
});

it("keeps what was typed while the request ran", () => {
  setDraft("k", sent);
  setDraft("k", { text: "Sent. More.", emphasis: [] });
  settleDraft("k", sent, saved);
  expect(read()?.text).toBe("Sent. More.");
  setDraft("k", null);
});
