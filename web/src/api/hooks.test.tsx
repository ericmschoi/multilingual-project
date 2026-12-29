import { act, cleanup, renderHook } from "@testing-library/react";
import { SWRConfig } from "swr";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import type { ReactNode } from "react";
import { useHealth, useJobs, useRefreshWhenJobsEnd, useSegments } from "./hooks";

const wrapper = ({ children }: { children: ReactNode }) => (
  <SWRConfig value={{ provider: () => new Map(), dedupingInterval: 0 }}>{children}</SWRConfig>
);

let status = "running";
let calls: string[] = [];

beforeEach(() => {
  vi.useFakeTimers();
  status = "running";
  calls = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string) => {
      calls.push(url);
      return Response.json(url.includes("/jobs") ? [{ id: "j", status }] : []);
    }),
  );
});
afterEach(() => {
  cleanup();
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

const count = (part: string) => calls.filter((url) => url.includes(part)).length;
const wait = (ms: number) => act(() => vi.advanceTimersByTimeAsync(ms));

it("polls jobs until they end, then reloads the sentences once", async () => {
  renderHook(
    () => {
      const { data } = useJobs("p1");
      useSegments("p1", "en");
      useRefreshWhenJobsEnd("p1", data);
    },
    { wrapper },
  );
  await wait(3200);
  expect(count("/jobs")).toBeGreaterThanOrEqual(3);
  expect(count("/segments")).toBe(1);

  status = "succeeded";
  await wait(1100);
  expect(count("/segments")).toBe(2);

  const before = calls.length;
  await wait(10_000);
  expect(calls.length).toBe(before);
});

it("comes back within seconds after a long outage", async () => {
  let up = false;
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => {
      if (!up) throw new TypeError("Failed to fetch");
      return Response.json({ status: "ok", ffmpeg: true });
    }),
  );
  const { result } = renderHook(
    () => {
      const { data, error } = useHealth();
      return { data, error };
    },
    { wrapper },
  );
  await wait(5 * 60_000);
  expect(result.current.error).toBeDefined();
  up = true;
  await wait(2500);
  expect(result.current.data?.status).toBe("ok");
  expect(result.current.error).toBeUndefined();
});
