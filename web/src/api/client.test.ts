import { afterEach, describe, expect, it, vi } from "vitest";
import { call } from "./client";

const answer = (body: BodyInit | null, status = 200) =>
  vi.stubGlobal("fetch", vi.fn(async () => new Response(body, { status })));
afterEach(() => vi.unstubAllGlobals());

describe("call", () => {
  it("returns the JSON body", async () => {
    answer(JSON.stringify({ status: "ok", ffmpeg: true }));
    expect(await call("get", "/api/health", {})).toEqual({ status: "ok", ffmpeg: true });
  });
  it("accepts an empty answer to a deletion", async () => {
    answer(null, 204);
    expect(await call("delete", "/api/projects/{project_id}", { path: { project_id: "x" } })).toBeUndefined();
  });
  it("passes on the error of the API", async () => {
    answer(JSON.stringify({ code: "busy", message: "Wait." }), 409);
    await expect(call("get", "/api/health", {})).rejects.toMatchObject({ code: "busy", status: 409 });
  });
  it.each([500, 502])("treats a %d without details as unreachable", async (status) => {
    answer("Internal Server Error", status);
    await expect(call("get", "/api/health", {})).rejects.toMatchObject({ code: "unreachable" });
  });
  it("treats a network failure as unreachable", async () => {
    vi.stubGlobal("fetch", vi.fn(() => Promise.reject(new TypeError("failed"))));
    await expect(call("get", "/api/health", {})).rejects.toMatchObject({ code: "unreachable" });
  });
});
